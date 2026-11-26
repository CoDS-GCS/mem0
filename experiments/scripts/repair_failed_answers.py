#!/usr/bin/env python3
"""
repair_failed_answers.py — refill GPT-5 answer+judge for LongMemEval questions whose
answerer/judge failed mid-run (e.g. the OpenAI key ran out of credits), WITHOUT
re-ingesting and WITHOUT touching questions that already have a real answer.

What it does, for the failed questions only:
  * reuses the retrieval ALREADY captured for that question during the run
    (retrieval.search_results, the top-200 the run pulled from this run's Qdrant
    collection). Search had succeeded for these questions — only the GPT-5
    answer+judge step failed — so the faithful repair is to regenerate answer+judge
    from the captured retrieval, not to replace good retrieval with a fresh,
    approximate-NN-drifted search. (A live re-search was verified to work but its
    ordering drifts below the top few ranks because Qdrant HNSW is approximate.)
  * regenerates answer + judge at every cutoff via the benchmark's own
    apply_longmemeval_answerer_judge_to_saved_result (identical prompts/models to
    the run: answerer gpt-5, judge gpt-5).
  * rewrites that question's per-question predict file.
  * rebuilds the unified longmemeval_results_*.json from all per-question files and
    recomputes metrics. The pre-repair unified file is backed up to <name>.json.bak.

A question is "failed" iff any cutoff has an empty generated_answer.

Usage (benchmark venv):
  experiments/memory-benchmarks/.venv/bin/python \
    experiments/scripts/repair_failed_answers.py \
    --run experiments/runs/lme_A_default_gpt6luna_60q
"""
from __future__ import annotations

import argparse
import asyncio
import glob
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)
MB = os.path.join(EXP, "memory-benchmarks")
sys.path.insert(0, MB)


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


async def main_async():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--answerer-model", default=None)
    ap.add_argument("--judge-model", default=None)
    ap.add_argument("--concurrency", type=int, default=4)
    args = ap.parse_args()

    run_dir = os.path.abspath(args.run)
    load_env(os.path.join(MB, ".env"))
    if not os.environ.get("OPENAI_API_KEY"):
        sys.exit("OPENAI_API_KEY not set (looked in memory-benchmarks/.env)")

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

    # metrics before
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

    # rebuild unified from all per-question predict files, preserving original order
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

    # confirm completeness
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


if __name__ == "__main__":
    asyncio.run(main_async())
