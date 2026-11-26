#!/usr/bin/env python3
"""
build_bundle.py — assemble the Overleaf results bundle (plain text only, < 20 MB, no keys,
no big traces) at bundles_local/bundle_lme_results.tgz.

Pieces (all numbers derived from run result files, store_facts.json, the mem0/eval traces,
Mem0's published result files, and the dataset):
  results.tex + CSVs        both runs per type @200/50/20/10; Mem0 pub 120B & GPT-5 on the
                            same 60 ids and on all 500; empty paper (Platform) table; flips
  storage.tex / .csv        both runs (+ LoCoMo default if a store record exists)
  tokens_latency.tex / .csv both runs; cost (GPT-OSS filled, Luna left blank)
  traces/<run>/<qid>.json   every failed question: Q, gold, answers+verdicts/cutoff,
                            failure mode, top-10 retrieved (score/date/evidence), tok+lat
  published_per_question.{csv,json}, per_question_provenance.json
  *_lost_memories.csv, *_failure_diagnosis.csv, diagnosis.md
  README.md                 every file + its source path
"""
from __future__ import annotations
import csv, glob, gzip, json, os, statistics, subprocess, sys, tarfile
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)
PUB = os.path.join(EXP, "memory-benchmarks", "results", "oss")
LUNA = os.path.join(EXP, "runs", "lme_A_default_gpt6luna_60q")
OSS = os.path.join(EXP, "runs", "lme_A_default_oss120b_60q")
CUTS = ["top_200", "top_50", "top_20", "top_10"]
CUTN = {"top_200": 200, "top_50": 50, "top_20": 20, "top_10": 10}
TYPES = ["knowledge-update", "multi-session", "single-session-assistant",
         "single-session-preference", "single-session-user", "temporal-reasoning"]
STAGE = os.path.join(EXP, "bundles_local", "_bundle_stage")


def opener(p):
    return gzip.open(p, "rt") if p.endswith(".gz") else open(p)


def trace_path(run):
    for n in ("mem0_trace.jsonl", "mem0_trace.jsonl.gz"):
        if os.path.exists(os.path.join(run, n)):
            return os.path.join(run, n)


def eval_path(run):
    for n in ("eval_trace.jsonl", "eval_trace.jsonl.gz"):
        if os.path.exists(os.path.join(run, n)):
            return os.path.join(run, n)


def unified(run):
    return json.load(open(sorted(glob.glob(os.path.join(run, "longmemeval_results_*.json")))[-1]))


def pct(vals, p):
    if not vals:
        return None
    s = sorted(vals)
    return round(s[min(len(s) - 1, int(len(s) * p))], 1)


# ---------------------------------------------------------------- trace-derived stats
def run_stats(run):
    """extraction tokens, add latency, entities by type/unique, add counts."""
    ext_in = ext_out = ext_tot = 0
    add_durs = []
    add_calls = 0
    ent_by_type = defaultdict(int)
    ent_unique = set()
    with opener(trace_path(run)) as f:
        for line in f:
            d = json.loads(line)
            c = d.get("component"); o = d.get("operation")
            if c == "llm" and o == "generate_response":
                tu = (d.get("outputs") or {}).get("token_usage") or {}
                ext_in += tu.get("prompt_tokens", 0) or 0
                ext_out += tu.get("completion_tokens", 0) or 0
                ext_tot += tu.get("total_tokens", 0) or 0
            elif c == "entry" and o == "add.response":
                add_calls += 1
                if d.get("duration_ms") is not None:
                    add_durs.append(d["duration_ms"])
            elif c == "entity_store" and o == "insert":
                for p in (d.get("inputs") or {}).get("payloads") or []:
                    if not isinstance(p, dict):
                        continue
                    ent_by_type[p.get("entity_type", "?")] += 1
                    t = (p.get("data") or "").strip().lower()
                    if t:
                        ent_unique.add(t)
    return {
        "ext_in": ext_in, "ext_out": ext_out, "ext_tot": ext_tot,
        "add_calls": add_calls,
        "add_p50": pct(add_durs, 0.50), "add_p95": pct(add_durs, 0.95),
        "add_mean": round(statistics.mean(add_durs), 1) if add_durs else None,
        "ent_by_type": dict(ent_by_type), "ent_unique": len(ent_unique),
        "ent_total": sum(ent_by_type.values()),
    }


def eval_stats(run):
    """answerer/judge tokens, answer + search latency; per question_id too."""
    ans_tok = jud_tok = 0
    ans_durs, jud_durs = [], []
    per_q = defaultdict(lambda: {"ans_tok": 0, "jud_tok": 0, "ans_ms": 0.0, "search_ms": 0.0})
    search_durs = []
    with opener(eval_path(run)) as f:
        for line in f:
            d = json.loads(line)
            c = d.get("component"); o = d.get("operation")
            tu = (d.get("outputs") or {}).get("token_usage") or {}
            qid = (d.get("inputs") or {}).get("question_id")
            if c == "answerer" and o == "generate":
                ans_tok += tu.get("total_tokens", 0) or 0
                if d.get("duration_ms"):
                    ans_durs.append(d["duration_ms"])
                if qid:
                    per_q[qid]["ans_tok"] += tu.get("total_tokens", 0) or 0
                    per_q[qid]["ans_ms"] += d.get("duration_ms") or 0
            elif c == "judge" and o == "generate":
                jud_tok += tu.get("total_tokens", 0) or 0
                if d.get("duration_ms"):
                    jud_durs.append(d["duration_ms"])
                if qid:
                    per_q[qid]["jud_tok"] += tu.get("total_tokens", 0) or 0
            elif c == "mem0_client" and o == "search":
                if d.get("duration_ms"):
                    search_durs.append(d["duration_ms"])
                if qid:
                    per_q[qid]["search_ms"] = d.get("duration_ms") or 0
    return {
        "ans_tok": ans_tok, "jud_tok": jud_tok,
        "ans_p50": pct(ans_durs, 0.50), "ans_p95": pct(ans_durs, 0.95),
        "ans_mean": round(statistics.mean(ans_durs), 1) if ans_durs else None,
        "search_p50": pct(search_durs, 0.50), "search_p95": pct(search_durs, 0.95),
        "search_mean": round(statistics.mean(search_durs), 1) if search_durs else None,
        "per_q": per_q,
    }


def wall_seconds(run):
    t0 = t1 = None
    with opener(trace_path(run)) as f:
        for line in f:
            d = json.loads(line)
            t = d.get("time")
            if t:
                if t0 is None or t < t0:
                    t0 = t
                if t1 is None or t > t1:
                    t1 = t
    from datetime import datetime
    if t0 and t1:
        return (datetime.fromisoformat(t1) - datetime.fromisoformat(t0)).total_seconds()
    return None


# ---------------------------------------------------------------- latex helpers
def booktabs(caption, label, header, rows, colspec=None):
    ncol = len(header)
    colspec = colspec or ("l" + "r" * (ncol - 1))
    L = [r"\begin{table}[t]", r"\centering", f"\\caption{{{caption}}}", f"\\label{{{label}}}",
         f"\\begin{{tabular}}{{{colspec}}}", r"\toprule",
         " & ".join(header) + r" \\", r"\midrule"]
    for r in rows:
        L.append(" & ".join(str(x) for x in r) + r" \\")
    L += [r"\bottomrule", r"\end{tabular}", r"\end{table}", ""]
    return "\n".join(L)


def main():
    os.makedirs(STAGE, exist_ok=True)
    out = os.path.join(EXP, "bundles_local")
    os.makedirs(out, exist_ok=True)

    # 1) run the three analysis scripts into the stage
    for script, extra in [("build_per_question_table.py", ["--luna", LUNA, "--oss", OSS]),
                          ("analyze_silent_losses.py", ["--runs", LUNA, OSS]),
                          ("diagnose_failures.py", ["--runs", LUNA, OSS])]:
        cmd = [sys.executable, os.path.join(HERE, script)] + extra + ["--out", STAGE]
        subprocess.run(cmd, check=True)

    rows = json.load(open(os.path.join(STAGE, "published_per_question.json")))
    pertype = json.load(open(os.path.join(STAGE, "pertype_from_table.json")))
    losses = {s["run"]: s for s in json.load(open(os.path.join(STAGE, "silent_losses_summary.json")))}

    # 2) results.tex + per-type CSV (all numbers from the per-question table)
    def cell(col, t=None):
        d = pertype[col]["by_type"][t] if t else pertype[col]["overall"]
        return f"{d[0]}/{d[1]}"
    # published all-500 by type from their files
    pub120_all = json.load(open(os.path.join(PUB, "longmemeval_parasail_120b.json")))["metrics_by_cutoff"]["top_200"]["overall"]
    pub5_all = json.load(open(os.path.join(PUB, "longmemeval_gpt5.json")))["metrics_by_cutoff"]["top_200"]["overall"]

    with open(os.path.join(STAGE, "pertype_accuracy.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["question_type", "column", "cutoff", "correct", "total"])
        for t in TYPES + ["overall"]:
            for col in ["luna", "oss"]:
                for cut in CUTS:
                    d = (pertype[f"{col}_{cut}"]["by_type"][t] if t != "overall"
                         else pertype[f"{col}_{cut}"]["overall"])
                    w.writerow([t, col, cut, d[0], d[1]])
            for col in ["pub120b", "pubgpt5"]:
                d = (pertype[f"{col}_top_200"]["by_type"][t] if t != "overall"
                     else pertype[f"{col}_top_200"]["overall"])
                w.writerow([t, col, "top_200", d[0], d[1]])

    tex = [r"\documentclass{article}", r"\usepackage{booktabs}", r"\usepackage[margin=1in]{geometry}",
           r"\begin{document}",
           r"\section*{LongMemEval --- 60-question subset (per-type 10, seed 42)}", ""]
    # main per-type table @200
    hdr = ["type", "Luna", "GPT-OSS", "pub 120B", "pub GPT-5"]
    body = [[t.replace("single-session-", "ss-"), cell("luna_top_200", t), cell("oss_top_200", t),
             cell("pub120b_top_200", t), cell("pubgpt5_top_200", t)] for t in TYPES]
    body.append([r"\textbf{overall}", cell("luna_top_200"), cell("oss_top_200"),
                 cell("pub120b_top_200"), cell("pubgpt5_top_200")])
    tex.append(booktabs("Accuracy by type at top\\_200 on the same 60 question\\_ids. "
                        "All values recomputed from published\\_per\\_question.csv.",
                        "tab:acc200", hdr, body))
    # our runs across cutoffs
    hdr2 = ["type"] + [f"Lu@{CUTN[c]}" for c in CUTS] + [f"OS@{CUTN[c]}" for c in CUTS]
    body2 = [[t.replace("single-session-", "ss-")] + [cell(f"luna_{c}", t) for c in CUTS]
             + [cell(f"oss_{c}", t) for c in CUTS] for t in TYPES]
    body2.append([r"\textbf{overall}"] + [cell(f"luna_{c}") for c in CUTS] + [cell(f"oss_{c}") for c in CUTS])
    tex.append(booktabs("Our two runs across cutoffs (same 60).", "tab:cutoffs", hdr2, body2))
    # published all 500
    hdr3 = ["model", "overall (all 500)", "accuracy"]
    body3 = [["Mem0 pub GPT-OSS-120B", f"{pub120_all['correct']}/{pub120_all['total']}", f"{pub120_all['accuracy']:.1f}\\%"],
             ["Mem0 pub GPT-5", f"{pub5_all['correct']}/{pub5_all['total']}", f"{pub5_all['accuracy']:.1f}\\%"]]
    tex.append(booktabs("Mem0 published runs on the full 500 (their files, top\\_200).",
                        "tab:pub500", hdr3, body3))
    # empty paper table
    body4 = [[t.replace("single-session-", "ss-"), "", ""] for t in TYPES] + [[r"\textbf{overall}", "", ""]]
    tex.append(booktabs("Mem0 paper (Platform) numbers --- TO FILL IN BY HAND.",
                        "tab:paper", ["type", "Platform acc.", "notes"], body4))
    # flips luna vs oss
    flips_lu = [r["question_id"] for r in rows
                if r["luna_top_200_verdict"] == "PASS" and r["oss_top_200_verdict"] == "FAIL"]
    flips_os = [r["question_id"] for r in rows
                if r["oss_top_200_verdict"] == "PASS" and r["luna_top_200_verdict"] == "FAIL"]
    tex.append(booktabs("Luna vs GPT-OSS per-question flips at top\\_200.", "tab:flips",
                        ["bucket", "count", "question\\_ids"],
                        [["only Luna right", len(flips_lu), ", ".join(flips_lu).replace("_", r"\_") or "--"],
                         ["only GPT-OSS right", len(flips_os), ", ".join(flips_os).replace("_", r"\_") or "--"]]))
    tex.append(r"\end{document}")
    open(os.path.join(STAGE, "results.tex"), "w").write("\n".join(tex))

    # 3) storage
    runs = [("lme_A_default_gpt6luna_60q", LUNA), ("lme_A_default_oss120b_60q", OSS)]
    locomo = glob.glob(os.path.join(EXP, "runs", "*locomo*default*"))
    st_rows = []
    rs_cache = {}
    for name, run in runs:
        sf = json.load(open(os.path.join(run, "store_facts.json")))
        rs = run_stats(run); rs_cache[name] = rs
        lo = losses[name]
        st_rows.append({
            "run": name,
            "add_calls": rs["add_calls"],
            "memories_stored": sf["qdrant"]["memories"],
            "memories_linked_history": sf["history_db"]["history_table_rows_this_run"],
            "memories_per_add": round(lo["mem_stored"] / rs["add_calls"], 2) if rs["add_calls"] else "",
            "mem_extracted": lo["mem_extracted"], "mem_lost_silent": lo["mem_lost"],
            "entities_total": rs["ent_total"], "entities_unique": rs["ent_unique"],
            "entities_lost_timeout": lo["ent_lost"],
            "history_rows_ADD": sf["history_db"]["history_table_rows_this_run"],
            "messages_rows": sf["history_db"]["messages_table_rows_this_run"],
            "entities_by_type": ";".join(f"{k}={v}" for k, v in sorted(rs["ent_by_type"].items(), key=lambda x: -x[1])),
        })
    # LoCoMo default: include if a store record (store_snapshot) exists
    locomo_note = "no LoCoMo default store record found"
    for ld in locomo:
        snap = os.path.join(ld, "store_snapshot")
        mf, ef = os.path.join(snap, "memories.jsonl"), os.path.join(snap, "entities.jsonl")
        if not (os.path.exists(mf) and os.path.exists(ef)):
            continue
        ents = [json.loads(l) for l in open(ef)]
        ebt = defaultdict(int); eu = set()
        for e in ents:
            ebt[e.get("entity_type", "?")] += 1
            if e.get("data"):
                eu.add(e["data"].strip().lower())
        nmem = sum(1 for _ in open(mf))
        st_rows.append({
            "run": os.path.basename(ld), "add_calls": "n/a",
            "memories_stored": nmem, "memories_linked_history": "n/a",
            "memories_per_add": "n/a", "mem_extracted": "n/a", "mem_lost_silent": "n/a",
            "entities_total": len(ents), "entities_unique": len(eu),
            "entities_lost_timeout": "n/a", "history_rows_ADD": "n/a", "messages_rows": "n/a",
            "entities_by_type": ";".join(f"{k}={v}" for k, v in sorted(ebt.items(), key=lambda x: -x[1])),
        })
        locomo_note = f"{os.path.basename(ld)} included (store_snapshot: {nmem} memories, {len(ents)} entities)"
        break
    with open(os.path.join(STAGE, "storage.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(st_rows[0].keys()))
        w.writeheader()
        for r in st_rows:
            w.writerow(r)
    stex = [r"\documentclass{article}", r"\usepackage{booktabs}", r"\usepackage[margin=1in]{geometry}",
            r"\begin{document}", r"\section*{Storage}", ""]
    has_locomo = len(st_rows) > 2
    hdr = ["metric", "Luna", "GPT-OSS"] + (["LoCoMo default"] if has_locomo else [])
    keys = [("add calls", "add_calls"), ("memories stored (Qdrant)", "memories_stored"),
            ("memories extracted", "mem_extracted"), ("silent losses (orphaned, searchable)", "mem_lost_silent"),
            ("memories per add", "memories_per_add"), ("history rows (event=ADD)", "history_rows_ADD"),
            ("messages rows", "messages_rows"), ("entities total", "entities_total"),
            ("entities unique", "entities_unique"), ("entities lost to timeout (orphaned)", "entities_lost_timeout")]
    brows = [[lab, st_rows[0][k], st_rows[1][k]] + ([st_rows[2][k]] if has_locomo else []) for lab, k in keys]
    stex.append(booktabs("Storage. (LoCoMo default: %s.)" % locomo_note, "tab:storage", hdr, brows))
    stex.append(r"\end{document}")
    open(os.path.join(STAGE, "storage.tex"), "w").write("\n".join(stex))

    # 4) tokens_latency
    tl_rows = []
    es_cache = {}
    for name, run in runs:
        rs = rs_cache[name]
        es = eval_stats(run); es_cache[name] = es
        ws = wall_seconds(run)
        nq = 60
        tl_rows.append({
            "run": name,
            "extraction_tok_total": rs["ext_tot"], "extraction_tok_per_add": round(rs["ext_tot"] / rs["add_calls"]) if rs["add_calls"] else "",
            "answerer_tok_total": es["ans_tok"], "answerer_tok_per_q": round(es["ans_tok"] / nq),
            "judge_tok_total": es["jud_tok"], "judge_tok_per_q": round(es["jud_tok"] / nq),
            "add_ms_p50": rs["add_p50"], "add_ms_p95": rs["add_p95"], "add_ms_mean": rs["add_mean"],
            "search_ms_p50": es["search_p50"], "search_ms_p95": es["search_p95"], "search_ms_mean": es["search_mean"],
            "answer_ms_p50": es["ans_p50"], "answer_ms_p95": es["ans_p95"], "answer_ms_mean": es["ans_mean"],
            "wall_seconds": round(ws) if ws else "",
        })
    with open(os.path.join(STAGE, "tokens_latency.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(tl_rows[0].keys()))
        w.writeheader()
        for r in tl_rows:
            w.writerow(r)
    # cost csv (GPT-OSS filled; Luna blank)
    with open(os.path.join(STAGE, "cost.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["run", "extraction_usd", "answer_judge_usd", "total_usd"])
        w.writerow(["lme_A_default_oss120b_60q", "24.97", "9.95", "34.92"])
        w.writerow(["lme_A_default_gpt6luna_60q", "FILL_IN", "FILL_IN", "FILL_IN"])
    ttex = [r"\documentclass{article}", r"\usepackage{booktabs}", r"\usepackage[margin=1in]{geometry}",
            r"\begin{document}", r"\section*{Tokens, latency, cost}", "",
            r"\emph{Luna latencies reflect a single-slot extraction gateway and shared-VM "
            r"contention (MemClaw, Nov 25 09:00--12:00 UTC); not comparable to GPT-OSS.}", ""]
    hdr = ["metric", "Luna", "GPT-OSS"]
    keys = [("extraction tok (total)", "extraction_tok_total"), ("extraction tok / add", "extraction_tok_per_add"),
            ("answerer tok (total)", "answerer_tok_total"), ("answerer tok / question", "answerer_tok_per_q"),
            ("judge tok (total)", "judge_tok_total"), ("judge tok / question", "judge_tok_per_q"),
            ("add ms p50/p95/mean", None), ("search ms p50/p95/mean", None),
            ("answer ms p50/p95/mean", None), ("wall seconds", "wall_seconds")]
    brows = []
    for lab, k in keys:
        if k:
            brows.append([lab, tl_rows[0][k], tl_rows[1][k]])
        elif lab.startswith("add"):
            brows.append([lab, f"{tl_rows[0]['add_ms_p50']}/{tl_rows[0]['add_ms_p95']}/{tl_rows[0]['add_ms_mean']}",
                          f"{tl_rows[1]['add_ms_p50']}/{tl_rows[1]['add_ms_p95']}/{tl_rows[1]['add_ms_mean']}"])
        elif lab.startswith("search"):
            brows.append([lab, f"{tl_rows[0]['search_ms_p50']}/{tl_rows[0]['search_ms_p95']}/{tl_rows[0]['search_ms_mean']}",
                          f"{tl_rows[1]['search_ms_p50']}/{tl_rows[1]['search_ms_p95']}/{tl_rows[1]['search_ms_mean']}"])
        elif lab.startswith("answer"):
            brows.append([lab, f"{tl_rows[0]['answer_ms_p50']}/{tl_rows[0]['answer_ms_p95']}/{tl_rows[0]['answer_ms_mean']}",
                          f"{tl_rows[1]['answer_ms_p50']}/{tl_rows[1]['answer_ms_p95']}/{tl_rows[1]['answer_ms_mean']}"])
    ttex.append(booktabs("Tokens and latency, both runs.", "tab:toklat", hdr, brows))
    ttex.append(booktabs("Cost (USD). Luna rows to be filled from billing.", "tab:cost",
                         ["run", "extraction", "answer+judge", "total"],
                         [["GPT-OSS", "24.97", "9.95", "34.92"], ["Luna", "--", "--", "--"]]))
    ttex.append(r"\end{document}")
    open(os.path.join(STAGE, "tokens_latency.tex"), "w").write("\n".join(ttex))

    # 5) traces/ per failed question
    # evidence memids per run from the failure diagnosis csv (already has ranks) + retrieval
    for name, run in runs:
        u = unified(run)
        diag = {r["question_id"]: r for r in json.load(open(os.path.join(STAGE, f"{name}_failure_diagnosis.json")))}
        es = es_cache[name]
        tdir = os.path.join(STAGE, "traces", name)
        os.makedirs(tdir, exist_ok=True)
        for e in u["evaluations"]:
            qid = e["question_id"]
            if (e["cutoff_results"].get("top_200") or {}).get("judgment") != "FAIL":
                continue
            dg = diag.get(qid, {})
            top10 = []
            for i, r in enumerate(e["retrieval"]["search_results"][:10]):
                top10.append({"rank": i + 1, "score": round(r.get("score", 0), 4),
                              "created_at": r.get("created_at"), "memory": r.get("memory", "")[:400]})
            pq = es["per_q"].get(qid, {})
            rec = {
                "run": name, "question_id": qid, "question_type": e["question_type"],
                "question": e["question"], "gold_answer": str(e["ground_truth_answer"]),
                "failure_mode": dg.get("failure_mode"),
                "n_evidence_mem": dg.get("n_evidence_mem"),
                "evidence_in_top200": dg.get("evidence_in_top200"),
                "evidence_ranks_top200": dg.get("evidence_ranks_top200"),
                "recall_at": {k: dg.get(f"recall@{k}") for k in (10, 20, 50, 200)},
                "cutoff_results": {c: {"verdict": (e["cutoff_results"].get(c) or {}).get("judgment"),
                                       "answer": (e["cutoff_results"].get(c) or {}).get("generated_answer", "")}
                                   for c in CUTS},
                "tokens_latency": {"answerer_tok": pq.get("ans_tok"), "judge_tok": pq.get("jud_tok"),
                                   "answer_ms": round(pq.get("ans_ms", 0), 1), "search_ms": round(pq.get("search_ms", 0), 1)},
                "top10_retrieved": top10,
            }
            json.dump(rec, open(os.path.join(tdir, f"{qid}.json"), "w"), indent=2, ensure_ascii=False)

    # 6) diagnosis.md + README + copy existing csvs already in STAGE
    import shutil
    shutil.copy2(os.path.join(LUNA, "diagnosis.md"), os.path.join(STAGE, "diagnosis.md"))

    files = sorted(os.path.relpath(os.path.join(dp, fn), STAGE)
                   for dp, _, fns in os.walk(STAGE) for fn in fns)
    readme = ["# LongMemEval results bundle", "",
              "Plain-text artifacts for the Luna vs GPT-OSS-120B write-up. Every number is",
              "recomputed from the files listed below; no API keys, no large traces.", "",
              "## Files", ""]
    srcmap = {
        "results.tex": "scripts/build_bundle.py from published_per_question.csv",
        "pertype_accuracy.csv": "per-type counts from published_per_question.csv",
        "published_per_question.csv": "scripts/build_per_question_table.py (both runs' results + Mem0 published files, top_200)",
        "published_per_question.json": "same as above, full answers",
        "per_question_provenance.json": "exact source files/fields",
        "storage.tex": "store_facts.json + mem0 trace", "storage.csv": "store_facts.json + mem0 trace",
        "tokens_latency.tex": "mem0 trace (extraction) + eval trace (answer/judge/search)",
        "tokens_latency.csv": "same", "cost.csv": "OpenRouter/OpenAI billing (GPT-OSS); Luna to fill",
        "diagnosis.md": "scripts/diagnose_failures.py (step 2)",
        "lme_A_default_gpt6luna_60q_lost_memories.csv": "scripts/analyze_silent_losses.py",
        "lme_A_default_oss120b_60q_lost_memories.csv": "scripts/analyze_silent_losses.py",
        "lme_A_default_gpt6luna_60q_failure_diagnosis.csv": "scripts/diagnose_failures.py",
        "lme_A_default_oss120b_60q_failure_diagnosis.csv": "scripts/diagnose_failures.py",
        "silent_losses_summary.json": "scripts/analyze_silent_losses.py",
        "failure_diagnosis_summary.json": "scripts/diagnose_failures.py",
    }
    for f in files:
        src = srcmap.get(f, "traces/: scripts/build_bundle.py (per failed question)" if f.startswith("traces/") else "")
        readme.append(f"- `{f}` — {src}")
    open(os.path.join(STAGE, "README.md"), "w").write("\n".join(readme) + "\n")

    # 7) drop any stray json summaries we don't want? keep all (plain text). tar it.
    tgz = os.path.join(out, "bundle_lme_results.tgz")
    with tarfile.open(tgz, "w:gz") as tar:
        tar.add(STAGE, arcname="bundle_lme_results")
    size = os.path.getsize(tgz)
    print(f"\nwrote {tgz}  ({size/1e6:.2f} MB, {len(files)} files)")
    assert size < 20 * 1024 * 1024, "bundle exceeds 20 MB"


if __name__ == "__main__":
    main()
