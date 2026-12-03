#!/usr/bin/env python3
"""
repair_failed_answers.py — refill GPT-5 answer+judge for benchmark questions whose
answerer/judge (and, for LoCoMo, sometimes the search) failed mid-run because the
OpenAI key ran out of credits, WITHOUT re-ingesting and WITHOUT touching questions
that already have a real judged result.

Two modes:

--mode longmemeval (default)
  Search had succeeded for the failed questions — only the GPT-5 answer+judge step
  failed — so the faithful repair regenerates answer+judge from the retrieval ALREADY
  captured for that question during the run (retrieval.search_results). It rewrites
  each per-question predict file and rebuilds the unified longmemeval_results_*.json
  in place, backing the original up to <name>.json.bak. A question is "failed" iff any
  cutoff has an empty generated_answer.

--mode locomo
  Targets an EXPLICIT list of question ids (default conv0_q140..conv0_q151 for Run C).
  For those ids the OpenAI credits ran out during the run, so search AND answer+judge
  failed:
    * q140: search had already been captured (200 results) — reuse the captured
      retrieval, regenerate answer+judge only (no re-search).
    * q141..q151: the search itself returned 0 results (embedding call timed out), so
      there is nothing captured to reuse. Re-search the UNCHANGED store (top_k 200)
      through a Mem0 server serving exactly Run C's config, then answer+judge.
  Never recomputes a generic "failed" set, so a genuinely-judged empty answer elsewhere
  (e.g. conv0_q32) is never touched. Writes a NEW
  locomo_results_<ts>_repaired.json next to the original (the original is never
  overwritten) with metadata.repair_note. Evidence is not passed to the judge, matching
  Run C (its manifest extra_args is empty, i.e. no --with-evidence).

Usage (benchmark venv):
  # LongMemEval (unchanged):
  experiments/memory-benchmarks/.venv/bin/python experiments/scripts/repair_failed_answers.py \
    --run experiments/runs/lme_A_default_gpt6luna_60q

  # LoCoMo Run C — dry run (no API, no server), then the real run after a smoke check:
  experiments/memory-benchmarks/.venv/bin/python experiments/scripts/repair_failed_answers.py \
    --mode locomo --run experiments/runs/2026-11-14_0302-locomo-conv0-session-date --dry-run
"""
from __future__ import annotations

import argparse
import asyncio
import glob
import json
import os
import shutil
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)
MB = os.path.join(EXP, "memory-benchmarks")
sys.path.insert(0, MB)

# Run C's missing window: the 12 questions whose answer/judge (q140) or whole
# search+answer+judge (q141..q151) failed when OpenAI credits ran out.
LOCOMO_DEFAULT_TARGETS = [f"conv0_q{n}" for n in range(140, 152)]


def load_env(path):
    if not os.path.exists(path):
        return
    for line in open(path):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k, v.strip().strip('"').strip("'"))


def failed_qids(unified):
    bad = []
    for e in unified["evaluations"]:
        cr = e.get("cutoff_results") or {}
        if any((r or {}).get("generated_answer", "") == "" for r in cr.values()):
            bad.append(e["question_id"])
    return bad


# =============================================================================
# Token / cost estimation (dry run only; no API)
# =============================================================================

def _tokenizer():
    try:
        import tiktoken
        try:
            return tiktoken.encoding_for_model("gpt-5")
        except Exception:
            return tiktoken.get_encoding("o200k_base")
    except Exception:
        return None


def _ntok(enc, text: str) -> int:
    if not text:
        return 0
    if enc is not None:
        return len(enc.encode(text))
    return max(1, len(text) // 4)  # ~4 chars/token fallback


def estimate_locomo_cost(unified, targets, cutoffs, cutoff_label, build_prompt_fn,
                         price_in, price_out, out_tok_answerer, out_tok_judge):
    """Data-driven-ish estimate. Answerer input tokens are measured on prompts we can
    actually build (q140 captured + a sample of questions that have retrieval), then
    applied to every target*cutoff. Output tokens (incl. gpt-5 reasoning) are assumed."""
    enc = _tokenizer()
    by_id = {e["question_id"]: e for e in unified["evaluations"]}

    # Mean answerer-input tokens per cutoff, measured over questions that DO have
    # captured retrieval (so prompts are representative of a real top_200/50/20/10).
    sampled = [e for e in unified["evaluations"]
               if (e.get("retrieval") or {}).get("search_results")][:24]
    per_cutoff_in = {}
    for c in cutoffs:
        lab = cutoff_label(c)
        vals = []
        for e in sampled:
            formatted = e["retrieval"]["search_results"][:c]
            qa = {"question": e["question"], "category": e["category"],
                  "answer": str(e["ground_truth_answer"]), "evidence": e.get("evidence", [])}
            prompt = build_prompt_fn(e, qa, formatted)
            vals.append(_ntok(enc, prompt))
        per_cutoff_in[lab] = (sum(vals) / len(vals)) if vals else 0.0

    n_answerer = len(targets) * len(cutoffs)
    n_judge = len(targets) * len(cutoffs)
    n_search = sum(1 for t in targets
                   if not (by_id.get(t, {}).get("retrieval") or {}).get("search_results"))

    in_tok = sum(per_cutoff_in[cutoff_label(c)] for c in cutoffs) * len(targets)
    # judge input is small & roughly constant; approximate from the templates we build
    judge_in_each = 400  # question + gold + generated answer + rubric, typical
    in_tok += n_judge * judge_in_each
    out_tok = n_answerer * out_tok_answerer + n_judge * out_tok_judge

    cost = in_tok / 1e6 * price_in + out_tok / 1e6 * price_out
    return {
        "n_search": n_search, "n_answerer": n_answerer, "n_judge": n_judge,
        "n_gpt5_calls": n_answerer + n_judge,
        "in_tok": int(in_tok), "out_tok": int(out_tok),
        "per_cutoff_in": {k: int(v) for k, v in per_cutoff_in.items()},
        "cost": cost, "tokenizer": "tiktoken" if enc else "chars/4 fallback",
    }


# =============================================================================
# LongMemEval mode (original behaviour, unchanged)
# =============================================================================

async def run_longmemeval(args):
    run_dir = os.path.abspath(args.run)
    from benchmarks.common.llm_client import LLMClient
    from benchmarks.common.utils import save_result_json, cutoff_label
    from benchmarks.longmemeval.run import (
        apply_longmemeval_answerer_judge_to_saved_result,
        compute_longmemeval_metrics,
    )

    manifest = json.load(open(os.path.join(run_dir, "manifest.json")))
    cutoffs = [int(x) for x in str(manifest.get("top_k_cutoffs", "200,50,20,10")).split(",")]
    answerer_model = args.answerer_model or manifest.get("answerer_model", "gpt-5")
    judge_model = args.judge_model or manifest.get("judge_model", "gpt-5")

    unified_files = sorted(glob.glob(os.path.join(run_dir, "longmemeval_results_*.json")))
    unified_path = unified_files[-1]
    unified = json.load(open(unified_path))
    order = [e["question_id"] for e in unified["evaluations"]]

    bad = failed_qids(unified)
    print(f"run: {run_dir}")
    print(f"unified: {os.path.basename(unified_path)}  ({len(order)} questions)")
    print(f"answerer={answerer_model}  judge={judge_model}  cutoffs={cutoffs}")
    print(f"failed questions to repair: {len(bad)}")
    for q in bad:
        print("   ", q)
    if not bad:
        print("nothing to repair.")
        return

    before = compute_longmemeval_metrics(unified["evaluations"], cutoffs)

    predict_dir = os.path.join(run_dir, f"predicted_{manifest['run_name']}")
    answerer = LLMClient(model=answerer_model, provider="openai", rpm=200)
    judge = LLMClient(model=judge_model, provider="openai", rpm=200)

    sem = asyncio.Semaphore(args.concurrency)

    async def repair_one(qid):
        path = os.path.join(predict_dir, f"{qid}.json")
        data = json.loads(open(path).read())
        n = len(data.get("retrieval", {}).get("search_results", []))
        async with sem:
            await apply_longmemeval_answerer_judge_to_saved_result(
                data, answerer, judge, cutoffs,
            )
        save_result_json(path, data)
        t200 = data["cutoff_results"]["top_200"]
        print(f"  repaired {qid}: nres={n} top200={t200['judgment']} "
              f"ans={t200['generated_answer'][:60]!r}")
        return qid

    await asyncio.gather(*[repair_one(q) for q in bad])

    evals = []
    for qid in order:
        p = os.path.join(predict_dir, f"{qid}.json")
        evals.append(json.loads(open(p).read()))
    unified["evaluations"] = evals
    unified["metrics_by_cutoff"] = compute_longmemeval_metrics(evals, cutoffs)
    unified.setdefault("metadata", {})["repair_note"] = (
        f"answer+judge refilled for {len(bad)} questions whose GPT-5 step failed "
        f"mid-run (OpenAI credits); retrieval reused from the run's captured "
        f"search_results; other questions untouched. repaired_question_ids={bad}"
    )

    backup = unified_path + ".bak"
    if not os.path.exists(backup):
        shutil.copy2(unified_path, backup)
    save_result_json(unified_path, unified)

    after = unified["metrics_by_cutoff"]
    print(f"\nbacked up original -> {os.path.basename(backup)}")
    print("overall accuracy  before -> after:")
    for c in cutoffs:
        lab = cutoff_label(c)
        b = before[lab]["overall"]; a = after[lab]["overall"]
        print(f"  {lab:8} {b['correct']}/{b['total']} ({b['accuracy']:.1f}%)"
              f"  ->  {a['correct']}/{a['total']} ({a['accuracy']:.1f}%)")

    missing = []
    for e in evals:
        cr = e.get("cutoff_results") or {}
        for c in cutoffs:
            lab = cutoff_label(c)
            r = cr.get(lab)
            if not r or r.get("generated_answer", "") == "" or r.get("judgment") not in ("PASS", "FAIL"):
                missing.append((e["question_id"], lab))
    print(f"\ncompleteness: {len(evals)} questions; cutoffs with empty answer/verdict: {len(missing)}")
    if missing:
        print("  STILL MISSING:", missing[:20])


# =============================================================================
# LoCoMo mode (Run C repair)
# =============================================================================

def _qa_from_result(e: dict) -> dict:
    """Rebuild the qa dict apply_locomo_judge_to_saved_result needs, from the saved
    per-question result — no need to reload the dataset."""
    return {
        "question": e["question"],
        "category": e["category"],
        "answer": str(e["ground_truth_answer"]),
        "evidence": e.get("evidence", []),
    }


async def run_locomo(args):
    run_dir = os.path.abspath(args.run)
    from benchmarks.common.utils import cutoff_label
    from benchmarks.locomo.run import get_answer_generation_prompt  # noqa: for dry-run prompt sizing

    unified_files = sorted(glob.glob(os.path.join(run_dir, "locomo_results_*.json")))
    unified_files = [p for p in unified_files if not p.endswith("_repaired.json")]
    if not unified_files:
        sys.exit("no locomo_results_*.json found in run dir")
    unified_path = unified_files[-1]
    unified = json.load(open(unified_path))
    meta = unified.get("metadata", {})
    cutoffs = [int(str(c).replace("top_", "")) for c in meta.get("top_k_cutoffs",
              ["top_10", "top_20", "top_50", "top_200"])]
    cutoffs = sorted(cutoffs)

    manifest = json.load(open(os.path.join(run_dir, "manifest.json")))
    answerer_model = args.answerer_model or manifest.get("answerer_model") or meta.get("answerer_model", "gpt-5")
    judge_model = args.judge_model or manifest.get("judge_model") or meta.get("judge_model", "gpt-5")

    by_id = {e["question_id"]: e for e in unified["evaluations"]}
    targets = args.question_ids or LOCOMO_DEFAULT_TARGETS
    # Hard guard: never touch conv0_q32 (a real judged result).
    assert "conv0_q32" not in targets, "refusing: conv0_q32 is a real judged result"
    missing_ids = [t for t in targets if t not in by_id]
    if missing_ids:
        sys.exit(f"target ids not present in results: {missing_ids}")

    need_search = [t for t in targets
                   if not (by_id[t].get("retrieval") or {}).get("search_results")]
    have_capture = [t for t in targets if t not in need_search]

    print(f"run: {run_dir}")
    print(f"unified (original, read-only): {os.path.basename(unified_path)}  "
          f"({len(unified['evaluations'])} questions)")
    print(f"answerer={answerer_model}  judge={judge_model}  provider=openai  cutoffs={cutoffs}")
    print(f"targets: {len(targets)}  ->  {targets}")
    print(f"  from captured retrieval (no re-search): {have_capture}")
    print(f"  re-search needed (empty capture):       {need_search}")

    def build_prompt(e, qa, formatted):
        return get_answer_generation_prompt(
            e["question"], formatted,
            reference_date=e.get("reference_date"),
            user_profile=e.get("user_profile"),
        )

    if args.dry_run:
        est = estimate_locomo_cost(
            unified, targets, cutoffs, cutoff_label, build_prompt,
            args.price_in, args.price_out, args.out_tok_answerer, args.out_tok_judge,
        )
        print("\n=== DRY RUN (no API, no server, no writes) ===")
        print(f"  re-search calls (q141..q151, top_k=200): {est['n_search']}  "
              f"(each embeds the query via text-embedding-3-small on the server; BM25 is local)")
        print(f"  GPT-5 answerer calls: {est['n_answerer']}  (= {len(targets)} ids x {len(cutoffs)} cutoffs)")
        print(f"  GPT-5 judge calls:    {est['n_judge']}")
        print(f"  GPT-5 calls total:    {est['n_gpt5_calls']}")
        print(f"  est. answerer input tokens / cutoff (mean over captured questions): {est['per_cutoff_in']}")
        print(f"  est. input tokens total:  ~{est['in_tok']:,}")
        print(f"  est. output tokens total: ~{est['out_tok']:,}  "
              f"(assumed {args.out_tok_answerer}/answerer, {args.out_tok_judge}/judge incl. reasoning)")
        print(f"  tokenizer: {est['tokenizer']}")
        print(f"  est. cost @ ${args.price_in}/1M in + ${args.price_out}/1M out: ~${est['cost']:.2f}")
        print("  NOTE: a rough upper-bound estimate; actual gpt-5 reasoning tokens vary.")
        return

    # ---- real run: needs the server + OpenAI key ----
    load_env(os.path.join(MB, ".env"))
    if not os.environ.get("OPENAI_API_KEY"):
        sys.exit("OPENAI_API_KEY not set (looked in memory-benchmarks/.env)")
    host = args.mem0_host or os.environ.get("MEM0_HOST", "http://localhost:8888")
    user_id = by_id[targets[0]]["user_id"]

    from benchmarks.common.llm_client import LLMClient
    from benchmarks.common.mem0_client import Mem0Client, format_search_results
    from benchmarks.locomo.run import apply_locomo_judge_to_saved_result, compute_locomo_metrics

    async def probe_q140(mem0):
        """Live-search q140 (whose top-200 was captured) and compare. Returns
        (overlap, top10_same, fresh_ids, cap_ids). This proves the server really serves
        Run C's store (collection 'memories', text-embedding-3-small 1536d, this user_id)
        and not some other run's collection — guarding against burning GPT-5 calls on an
        empty re-search."""
        cap = by_id["conv0_q140"]["retrieval"]["search_results"]
        cap_ids = [r.get("id") or r.get("memory_id") for r in cap][:200]
        raw = await mem0.search(by_id["conv0_q140"]["question"], user_id, top_k=200, score_debug=True)
        fresh, _ = format_search_results(raw)
        fresh_ids = [r.get("id") or r.get("memory_id") for r in fresh][:200]
        overlap = len(set(cap_ids) & set(fresh_ids))
        return overlap, (cap_ids[:10] == fresh_ids[:10]), fresh_ids, cap_ids

    # ---- smoke check: re-search q140 and compare ----
    if args.smoke:
        async with Mem0Client(mode="oss", host=host) as mem0:
            overlap, top10_same, fresh_ids, cap_ids = await probe_q140(mem0)
        print(f"\n=== SMOKE CHECK (server at {host}, user_id={user_id}) ===")
        print(f"  q140 captured top-200: {len(cap_ids)}   fresh top-200: {len(fresh_ids)}")
        print(f"  top-200 ID overlap: {overlap}/200 ({overlap/2:.1f}%)")
        print(f"  top-10 identical & same order: {top10_same}")
        print(f"  fresh top-10 ids:    {fresh_ids[:10]}")
        print(f"  captured top-10 ids: {cap_ids[:10]}")
        if overlap < args.min_overlap:
            print(f"\n  FAIL: overlap {overlap} < --min-overlap {args.min_overlap}. The server is NOT "
                  f"serving Run C's store (wrong collection/embedder?). Do NOT run --confirm.")
        else:
            print("\n  OK. Re-run with --confirm (drop --smoke) to repair.")
        return

    if not args.confirm:
        sys.exit("refusing to write without --confirm (run with --smoke first, then --confirm)")

    answerer = LLMClient(model=answerer_model, provider="openai", rpm=args.rpm)
    judge = LLMClient(model=judge_model, provider="openai", rpm=args.rpm)

    before = compute_locomo_metrics(unified["evaluations"], cutoffs)

    # Work on deep copies of the target evaluations; everything else stays byte-identical.
    repaired_by_id = {}
    sem = asyncio.Semaphore(args.concurrency)

    async with Mem0Client(mode="oss", host=host) as mem0:
        # Guard: never spend GPT-5 calls unless the server really serves Run C's store.
        overlap, top10_same, fresh_ids, cap_ids = await probe_q140(mem0)
        print(f"server precheck (user_id={user_id}): q140 top-200 overlap {overlap}/200 "
              f"({overlap/2:.1f}%), top-10 identical={top10_same}")
        if overlap < args.min_overlap:
            sys.exit(f"ABORT: q140 overlap {overlap} < --min-overlap {args.min_overlap}. The server "
                     f"at {host} is not serving Run C's store (wrong collection/embedder?). "
                     f"No GPT-5 calls made, nothing written.")

        async def repair_one(qid):
            e = json.loads(json.dumps(by_id[qid]))  # deep copy
            qa = _qa_from_result(e)
            if qid in need_search:
                raw = await mem0.search(e["question"], user_id, top_k=200, score_debug=True)
                formatted, query_debug = format_search_results(raw)
                e["retrieval"]["search_results"] = formatted
                e["retrieval"]["total_results"] = len(formatted)
                e["retrieval"]["repaired_research"] = True
                if query_debug:
                    e["retrieval"]["query_debug"] = query_debug
            async with sem:
                await apply_locomo_judge_to_saved_result(
                    e, qa, e["conversation_idx"], answerer, judge, cutoffs, None,
                )
            t200 = e["cutoff_results"][cutoff_label(200)]
            n = len(e["retrieval"]["search_results"])
            print(f"  repaired {qid}: nres={n} top200={t200['judgment']} "
                  f"ans={t200['generated_answer'][:60]!r}")
            repaired_by_id[qid] = e

        await asyncio.gather(*[repair_one(q) for q in targets])

    # Rebuild evaluations in original order, swapping in only the repaired targets.
    evals = [repaired_by_id.get(e["question_id"], e) for e in unified["evaluations"]]
    repaired = dict(unified)
    repaired["evaluations"] = evals
    repaired["metrics_by_cutoff"] = compute_locomo_metrics(evals, cutoffs)
    repaired.setdefault("metadata", {})
    repaired["metadata"] = dict(repaired["metadata"])
    repaired["metadata"]["repair_note"] = {
        "repaired_question_ids": targets,
        "reason": ("OpenAI credits ran out mid-run: for conv0_q140 the answer/judge step "
                   "failed; for conv0_q141..conv0_q151 the search embedding call also failed "
                   "(returned 0 results), so answer+judge ran over empty context."),
        "method": ("re-search on the UNCHANGED store (same Qdrant 'memories' collection, "
                   "771 memories under user_id=%s, verified identical to store_snapshot) for "
                   "conv0_q141..conv0_q151 via a Mem0 server serving exactly Run C's config "
                   "(mem0 commit 46c6add7, text-embedding-3-small 1536d, BM25 on); captured "
                   "top-200 retrieval reused for conv0_q140 (no re-search). answer+judge "
                   "regenerated at top_200/50/20/10 with Run C's prompts and gpt-5 answerer+"
                   "judge, no evidence passed to the judge (matching Run C). No re-ingestion; "
                   "conv0_q32 and all other questions untouched.") % user_id,
        "date": date.today().isoformat(),
        "original_file": os.path.basename(unified_path),
    }

    repaired_path = unified_path.replace(".json", "_repaired.json")
    assert repaired_path != unified_path
    with open(repaired_path, "w") as fh:
        json.dump(repaired, fh, indent=2)

    after = repaired["metrics_by_cutoff"]
    print(f"\nwrote NEW file -> {os.path.basename(repaired_path)}  (original untouched)")
    print("Run C overall accuracy over 152  original -> repaired:")
    for c in sorted(cutoffs, reverse=True):
        lab = cutoff_label(c)
        b = before[lab]["overall"]; a = after[lab]["overall"]
        print(f"  {lab:8} {b['correct']}/{b['total']} ({b['accuracy']:.2f}%)"
              f"  ->  {a['correct']}/{a['total']} ({a['accuracy']:.2f}%)")

    # completeness of the 12 targets
    bad = []
    for qid in targets:
        e = repaired_by_id[qid]
        for c in cutoffs:
            r = e["cutoff_results"].get(cutoff_label(c), {})
            if r.get("generated_answer", "") == "" or r.get("judgment") not in ("CORRECT", "WRONG"):
                bad.append((qid, cutoff_label(c)))
    print(f"\ncompleteness: {len(targets)} targets; cutoffs still empty/unjudged: {len(bad)}")
    if bad:
        print("  STILL MISSING:", bad)


async def main_async():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["longmemeval", "locomo"], default="longmemeval")
    ap.add_argument("--run", required=True)
    ap.add_argument("--answerer-model", default=None)
    ap.add_argument("--judge-model", default=None)
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--rpm", type=int, default=200)
    # locomo-only
    ap.add_argument("--question-ids", nargs="*", default=None,
                    help="override the target ids (default conv0_q140..conv0_q151)")
    ap.add_argument("--mem0-host", default=None, help="override MEM0_HOST")
    ap.add_argument("--dry-run", action="store_true", help="print call count + cost estimate, no API")
    ap.add_argument("--smoke", action="store_true", help="locomo: re-search q140 and compare to capture, then stop")
    ap.add_argument("--confirm", action="store_true", help="locomo: actually write the repaired file")
    ap.add_argument("--min-overlap", type=int, default=100,
                    help="locomo: min q140 top-200 ID overlap required to trust the server (default 100/200)")
    ap.add_argument("--price-in", type=float, default=1.25, help="USD per 1M input tokens (gpt-5)")
    ap.add_argument("--price-out", type=float, default=10.0, help="USD per 1M output tokens (gpt-5)")
    ap.add_argument("--out-tok-answerer", type=int, default=700, help="assumed output tokens/answerer call")
    ap.add_argument("--out-tok-judge", type=int, default=300, help="assumed output tokens/judge call")
    args = ap.parse_args()

    if args.mode == "locomo":
        await run_locomo(args)
    else:
        await run_longmemeval(args)


if __name__ == "__main__":
    asyncio.run(main_async())
