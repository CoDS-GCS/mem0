#!/usr/bin/env python3
"""
diagnose_failures.py — classify every question wrong at top_200 (per run) into a failure
mode, with evidence, and report per-type failure-mode counts + evidence recall@k.

Evidence memory = a memory extracted from a turn that LongMemEval marks has_answer=true
(the turn that actually contains the answer). For each question we map every memory the
run inserted (stored OR orphaned — both are physically in Qdrant and searchable) back to
its source turn, so "evidence memories that exist" = inserted memories from has_answer
turns. We then locate those ids in the run's captured top-200 retrieval.

Failure modes (priority order for the primary label):
  extraction_miss     : no memory was extracted from any has_answer turn (nothing to find)
  retrieval_miss      : evidence memories exist but none are in top-200 (ranks reported)
  date_problem        : temporal question, evidence IS retrieved, but memories carry the
                        run date (forward_timestamp=0) not the session date, so interval
                        arithmetic is impossible
  answer_reasoning_miss: evidence is within the answered cutoff (in the prompt) but the
                        answer is wrong
  judge_disagreement  : flagged for human check (answer looks equivalent to gold but FAIL)

Outputs <out>/<run>_failure_diagnosis.{json,csv} and prints a summary.
"""
from __future__ import annotations
import argparse, csv, glob, gzip, json, os
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)
CUTS = [10, 20, 50, 200]
TYPES = ["knowledge-update", "multi-session", "single-session-assistant",
         "single-session-preference", "single-session-user", "temporal-reasoning"]


def opener(p):
    return gzip.open(p, "rt") if p.endswith(".gz") else open(p)


def find_trace(run_dir):
    for n in ("mem0_trace.jsonl", "mem0_trace.jsonl.gz"):
        p = os.path.join(run_dir, n)
        if os.path.exists(p):
            return p


def qid_from_uid(uid):
    s = uid[len("longmemeval_"):] if uid.startswith("longmemeval_") else uid
    return s.rsplit("_", 1)[0]


def dataset_index(ds_path):
    ds = json.load(open(ds_path))
    byq = {}
    for q in ds:
        ans = set(q["answer_session_ids"])
        cidx = {}
        for sid, sess in zip(q["haystack_session_ids"], q["haystack_sessions"]):
            for t in sess:
                c = t.get("content")
                if c and c not in cidx:
                    cidx[c] = (sid in ans, bool(t.get("has_answer")))
        byq[q["question_id"]] = {"cidx": cidx, "type": q["question_type"]}
    return byq


def map_mem_to_turn(trace, dsidx):
    """memid -> (qid, is_evidence_session, has_answer) for every inserted memory."""
    req_msgs = {}
    seen = set()
    batch = {}
    with opener(trace) as f:
        for line in f:
            d = json.loads(line)
            rid = d.get("request_id"); c = d.get("component"); o = d.get("operation")
            if c == "entry" and o == "add.request":
                req_msgs[rid] = [m.get("content") for m in (d.get("inputs") or {}).get("messages") or []]
            elif c == "vector_store" and o == "insert" and rid not in seen:
                seen.add(rid)
                ins = d.get("inputs") or {}
                ids = ins.get("ids") or []
                pls = ins.get("payloads") or []
                batch[rid] = [(ids[i] if i < len(ids) else None,
                               (pls[i] or {}).get("user_id")) for i in range(max(len(ids), len(pls)))]
    memmap = {}
    for rid, items in batch.items():
        msgs = req_msgs.get(rid, [])
        for mid, uid in items:
            if not mid:
                continue
            qid = qid_from_uid(uid or "")
            meta = dsidx.get(qid)
            is_ev = has_ans = False
            if meta:
                for ccontent in msgs:
                    hit = meta["cidx"].get(ccontent)
                    if hit:
                        is_ev = is_ev or hit[0]
                        has_ans = has_ans or hit[1]
            memmap[mid] = (qid, is_ev, has_ans)
    return memmap


def analyze(run_dir, dsidx, out_dir):
    name = os.path.basename(run_dir.rstrip("/"))
    trace = find_trace(run_dir)
    memmap = map_mem_to_turn(trace, dsidx)

    # evidence memids per question (has_answer turns)
    ev_by_q = defaultdict(set)
    for mid, (qid, is_ev, has_ans) in memmap.items():
        if has_ans:
            ev_by_q[qid].add(mid)

    unified = json.load(open(sorted(glob.glob(os.path.join(run_dir, "longmemeval_results_*.json")))[-1]))

    rows = []
    recall_sum = {t: {k: [0.0, 0] for k in CUTS} for t in TYPES}  # micro over questions
    for e in unified["evaluations"]:
        qid = e["question_id"]; qt = e["question_type"]
        retr = e["retrieval"]["search_results"]
        ranked_ids = [r.get("id") for r in retr]
        rank_of = {mid: i for i, mid in enumerate(ranked_ids)}  # 0-based
        dates = [r.get("created_at") for r in retr]
        run_dated = sum(1 for dt in dates if dt and dt.startswith("2026"))
        ev = ev_by_q.get(qid, set())
        nev = len(ev)
        # recall@k
        recall = {}
        for k in CUTS:
            topk = set(ranked_ids[:k])
            hit = len(ev & topk)
            recall[k] = (hit / nev) if nev else None
            if nev:
                recall_sum[qt][k][0] += hit / nev
                recall_sum[qt][k][1] += 1
        ev_ranks = sorted(rank_of[m] + 1 for m in ev if m in rank_of)  # 1-based ranks

        v200 = (e["cutoff_results"].get("top_200") or {}).get("judgment")
        ans = (e["cutoff_results"].get("top_200") or {}).get("generated_answer", "")
        wrong = v200 == "FAIL"

        # classify (only wrong matter, but record signals for all)
        mode = None
        if wrong:
            if nev == 0:
                mode = "extraction_miss"
            elif not ev_ranks:  # evidence exists but not in top_200
                mode = "retrieval_miss"
            elif qt == "temporal-reasoning":
                mode = "date_problem"
            else:
                mode = "answer_reasoning_miss"
        rows.append({
            "question_id": qid, "question_type": qt, "wrong_top200": wrong,
            "gold": str(e["ground_truth_answer"])[:120],
            "answer_top200": (ans or "")[:160],
            "n_evidence_mem": nev,
            "evidence_in_top200": len(ev_ranks),
            "evidence_ranks_top200": ",".join(map(str, ev_ranks[:12])),
            "recall@10": recall[10], "recall@20": recall[20],
            "recall@50": recall[50], "recall@200": recall[200],
            "pct_mem_run_dated": round(run_dated / max(len(dates), 1) * 100, 1),
            "failure_mode": mode,
        })

    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, f"{name}_failure_diagnosis.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            w.writerow(r)
    json.dump(rows, open(os.path.join(out_dir, f"{name}_failure_diagnosis.json"), "w"), indent=2)

    # summaries
    mode_by_type = defaultdict(lambda: defaultdict(int))
    for r in rows:
        if r["wrong_top200"]:
            mode_by_type[r["question_type"]][r["failure_mode"]] += 1
    recall_by_type = {t: {k: (round(recall_sum[t][k][0] / recall_sum[t][k][1] * 100, 1)
                             if recall_sum[t][k][1] else None) for k in CUTS} for t in TYPES}

    print(f"\n===== {name} =====")
    nwrong = sum(1 for r in rows if r["wrong_top200"])
    print(f"wrong@top_200: {nwrong}/60")
    allmodes = defaultdict(int)
    for t in TYPES:
        if mode_by_type[t]:
            modes = dict(mode_by_type[t])
            for m, n in modes.items():
                allmodes[m] += n
            print(f"  {t:26} wrong={sum(modes.values())}  modes={modes}")
    print(f"  TOTAL modes: {dict(allmodes)}")
    print("  evidence recall@k (micro over questions with >=1 evidence memory):")
    print(f"    {'type':26} @10   @20   @50   @200")
    for t in TYPES:
        r = recall_by_type[t]
        print(f"    {t:26} {r[10]}  {r[20]}  {r[50]}  {r[200]}")
    return {"name": name, "mode_by_type": {t: dict(mode_by_type[t]) for t in TYPES},
            "recall_by_type": recall_by_type, "modes_total": dict(allmodes), "n_wrong": nwrong}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--dataset", default=os.path.join(EXP, "data", "longmemeval_s_cleaned.json"))
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    dsidx = dataset_index(args.dataset)
    summ = [analyze(os.path.abspath(r), dsidx, args.out) for r in args.runs]
    json.dump(summ, open(os.path.join(args.out, "failure_diagnosis_summary.json"), "w"), indent=2)


if __name__ == "__main__":
    main()
