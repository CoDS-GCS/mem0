#!/usr/bin/env python3
"""
build_failed_bundle.py — assemble a self-contained bundle of the FAILED questions from
two audited runs, one folder per failed question holding its audit markdown and a
per-question trace.json.

Layout (under experiments/audit/failed_bundle/):
    lmeC_oss120b/<qid>/<qid>.md
    lmeC_oss120b/<qid>/<qid>.trace.json
    runC_locomo/<qid>/<qid>.md
    runC_locomo/<qid>/<qid>.trace.json
    INDEX.md

lmeC_oss120b (LongMemEval): the .md is copied from audit/lmeC_oss120b/questions/<qid>.md
and the trace.json is copied verbatim from the run's own per-question trace
(runs/lme_C_sessiondate_oss120b_60q/traces/<qid>.json), which already carries the schema
[question, verdicts, evidence, ingestion, add_records, answer_memories, search,
answer_and_judge, snapshot_links] produced by scripts/capture_lme_run.py.

runC_locomo (LoCoMo): LoCoMo ingests the whole conversation under ONE user_id, so there is
no per-question run trace. We build one matching the lmeC schema from the run's own files:
  - the audit record audit/runC_locomo/questions/<qid>.json (verified, trace-derived facts:
    question, gold, answers_by_cutoff, source/evidence turns + the memories each created with
    retrieval ranks and dump lines, full top_200 retrieval, answerer token_usage),
  - the raw mem0_trace.jsonl.gz, re-read to recover REAL add_records (request_id,
    session_messages, memory_ids_created, created_ats) scoped to each question's memories,
  - the raw eval_trace.jsonl.gz for per-cutoff answerer tokens + latency.
Facts only; no interpretation beyond what the audit record already recorded. The LoCoMo->lmeC
field mapping (category->question_type, source_turns->has_answer_turns, dump_line->snapshot_line,
shared dump/ instead of per-question store_snapshot) is documented in INDEX.md.

Usage:
    python scripts/build_failed_bundle.py
"""
from __future__ import annotations
import glob
import gzip
import json
import os
import shutil
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)
AUDIT = os.path.join(EXP, "audit")
OUT = os.path.join(AUDIT, "failed_bundle")

LMEC_QDIR = os.path.join(AUDIT, "lmeC_oss120b", "questions")
LMEC_RUN = os.path.join(EXP, "runs", "lme_C_sessiondate_oss120b_60q")
LMEC_TRACES = os.path.join(LMEC_RUN, "traces")

RUNC_QDIR = os.path.join(AUDIT, "runC_locomo", "questions")
RUNC_RUN = os.path.join(EXP, "runs", "2026-11-14_0302-locomo-conv0-session-date")
RUNC_TRACE = os.path.join(RUNC_RUN, "mem0_trace.jsonl.gz")
RUNC_EVAL = os.path.join(RUNC_RUN, "eval_trace.jsonl.gz")

CUTS = ["top_200", "top_50", "top_20", "top_10"]


def opener(p):
    return gzip.open(p, "rt") if p.endswith(".gz") else open(p)


def failed_qids(qdir):
    return sorted(os.path.splitext(os.path.basename(p))[0]
                  for p in glob.glob(os.path.join(qdir, "*.md")))


# --------------------------------------------------------------------------- runC: raw traces
def runC_add_records(trace_file):
    """request_id -> {user_id, timestamp_sent, session_messages, memory_ids_created, created_ats}.

    Only adds that produced an add.response are kept (mirrors capture_lme_run.add_records_by_qid).
    """
    req_msgs, req_ts, req_uid, first_batch, seen = {}, {}, {}, {}, set()
    stored = defaultdict(list)
    created_at_of = {}
    with opener(trace_file) as f:
        for line in f:
            d = json.loads(line)
            rid, c, o = d.get("request_id"), d.get("component"), d.get("operation")
            ins = d.get("inputs") or {}
            if c == "entry" and o == "add.request":
                req_msgs[rid] = [m.get("content") for m in (ins.get("messages") or [])
                                 if isinstance(m, dict)]
                req_uid[rid] = ins.get("user_id")
                if "timestamp" in ins:
                    req_ts[rid] = ins.get("timestamp")
            elif c == "vector_store" and o == "insert" and rid not in seen:
                seen.add(rid)
                ids, pls = ins.get("ids") or [], ins.get("payloads") or []
                for i in range(max(len(ids), len(pls))):
                    mid = ids[i] if i < len(ids) else None
                    if mid:
                        created_at_of[mid] = (pls[i] or {}).get("created_at") if i < len(pls) else None
                first_batch[rid] = True
            elif c == "entry" and o == "add.response":
                for r in (d.get("outputs") or {}).get("results") or []:
                    if r.get("id"):
                        stored[rid].append(r["id"])
    recs = {}
    for rid in first_batch:
        if rid not in stored:
            continue
        ids = stored[rid]
        recs[rid] = {
            "request_id": rid,
            "user_id": req_uid.get(rid),
            "timestamp_sent": req_ts.get(rid),
            "session_messages": req_msgs.get(rid, []),
            "memory_ids_created": ids,
            "created_ats": sorted({created_at_of.get(m) for m in ids if created_at_of.get(m)}),
        }
    return recs


def runC_answerer_cost(eval_file):
    """question_id -> {cutoff(int) -> {answerer_tokens, answer_ms}}. (judge is not recorded.)"""
    per = defaultdict(lambda: defaultdict(lambda: {"answerer_tokens": 0, "answer_ms": 0.0}))
    with opener(eval_file) as f:
        for line in f:
            d = json.loads(line)
            if d.get("component") == "answerer" and d.get("operation") == "generate":
                ins = d.get("inputs") or {}
                qid, cut = ins.get("question_id"), ins.get("cutoff")
                if qid is None or cut is None:
                    continue
                tu = (d.get("outputs") or {}).get("token_usage") or {}
                per[qid][cut]["answerer_tokens"] += tu.get("total_tokens", 0) or 0
                per[qid][cut]["answer_ms"] += d.get("duration_ms") or 0
    return per


def _rank(v):
    return None if v in (None, "NOT RETRIEVED") else v


def build_runC_trace(rec, add_recs, cost):
    """Compose a trace.json matching the lmeC schema from a runC audit record + raw traces."""
    qid = rec["question_id"]

    # --- memories created from evidence (source) turns: ingestion + has_answer turns ---
    has_answer_turns = []
    ingestion_mems = []
    relevant_ids = set()
    for t in rec.get("source_turns", []):
        has_answer_turns.append({
            "ref": t.get("ref"), "session_date": t.get("session_date"),
            "role": t.get("speaker"), "content": t.get("text"),
            "image_caption": t.get("image_caption"),
        })
        for m in t.get("created", []):
            relevant_ids.add(m["id"])
            ingestion_mems.append({
                "text": m.get("text"), "created_at": m.get("created_at"),
                "session_id": t.get("ref"), "has_answer_add": True,
                "lost_silently": not m.get("in_dump", True),
            })

    # --- answer memories: gold-bearing memories (from evidence turns + other gold memories) ---
    answer_memories = []
    for t in rec.get("source_turns", []):
        for m in t.get("created", []):
            if m.get("contains_gold"):
                answer_memories.append({
                    "memory_id": m["id"], "text": m.get("text"),
                    "created_at": m.get("created_at"), "session_id": t.get("ref"),
                    "retrieval_rank": _rank(m.get("rank_in_top_200")),
                    "lost_silently": not m.get("in_dump", True),
                    "snapshot_line": m.get("dump_line"),
                })
    for m in rec.get("other_gold_memories", []) or []:
        relevant_ids.add(m["id"])
        answer_memories.append({
            "memory_id": m["id"], "text": m.get("text"),
            "created_at": m.get("created_at"), "session_id": m.get("from_turn"),
            "retrieval_rank": _rank(m.get("rank_in_top_200")),
            "lost_silently": not m.get("in_dump", True),
            "snapshot_line": m.get("dump_line"),
        })

    # --- search (full top_200 from the audit record) ---
    results = rec.get("retrieval", {}).get("top_200", []) or []
    search_rows, first_ev, n_ev = [], None, 0
    for r in results:
        is_ev = bool(r.get("is_answer_memory"))
        if is_ev:
            n_ev += 1
            first_ev = first_ev or r.get("rank")
        search_rows.append({
            "rank": r.get("rank"), "score": r.get("score"), "id": r.get("memory_id"),
            "text": r.get("text"), "created_at": r.get("created_at"), "is_evidence": is_ev,
        })

    # --- real add_records scoped to this question's memories ---
    q_adds = []
    for rid, a in add_recs.items():
        if relevant_ids.intersection(a["memory_ids_created"]):
            q_adds.append(a)
    q_adds.sort(key=lambda a: (a["created_ats"][0] if a["created_ats"] else "", a["request_id"]))

    # --- answer + judge per cutoff (verdict/answer/reason from audit; tokens from eval_trace) ---
    abc = rec.get("answers_by_cutoff", {})
    qcost = cost.get(qid, {})

    def cutoff_block(cut):
        r = abc.get(cut, {}) or {}
        c = qcost.get(int(cut.split("_")[1]), {})
        return {
            "verdict": r.get("verdict"), "answer": r.get("generated_answer"),
            "reason": r.get("reason"),
            "answerer_tokens": c.get("answerer_tokens", "not recorded"),
            "judge_tokens": "not recorded",
            "answer_ms": round(c["answer_ms"], 1) if c.get("answer_ms") else "not recorded",
            "judge_ms": "not recorded",
        }

    # --- evidence sessions (unique dated refs from source turns) ---
    seen_sess, ev_sessions = set(), []
    for t in rec.get("source_turns", []):
        key = t.get("ref")
        if key and key not in seen_sess:
            seen_sess.add(key)
            ev_sessions.append({"session_id": key, "session_date": t.get("session_date")})

    line_idx = {m["memory_id"]: m["snapshot_line"] for m in answer_memories if m.get("snapshot_line")}

    return {
        "question": {
            "question_id": qid, "question_type": rec.get("category"),
            "question": rec.get("question"), "question_date": rec.get("question_date"),
            "gold_answer": str(rec.get("gold")),
        },
        "verdicts": {
            "this_run_by_cutoff": {c: (abc.get(c, {}) or {}).get("verdict") for c in CUTS},
        },
        "evidence": {
            "evidence_sessions": ev_sessions,
            "has_answer_turns": has_answer_turns,
        },
        "ingestion": {
            "n_memories_from_evidence_sessions": len(ingestion_mems),
            "n_lost_silently": sum(1 for m in ingestion_mems if m["lost_silently"]),
            "memories": ingestion_mems,
        },
        "add_records": q_adds,
        "answer_memories": answer_memories,
        "search": {
            "n_results": len(results), "n_evidence_memories_in_top_200": n_ev,
            "first_evidence_rank": first_ev, "results": search_rows,
        },
        "answer_and_judge": {"by_cutoff": {c: cutoff_block(c) for c in CUTS}},
        "snapshot_links": {
            "memories_jsonl": "../../../runC_locomo/dump/memories.jsonl",
            "entities_jsonl": "../../../runC_locomo/dump/entities.jsonl",
            "history_jsonl": "../../../runC_locomo/dump/history.jsonl",
            "messages_jsonl": "../../../runC_locomo/dump/messages.jsonl",
            "memory_id_to_line": line_idx,
            "note": ("LoCoMo conv0 is stored under one shared user_id; dump/ is the single "
                     "conversation-wide store. memory_id_to_line indexes dump/memories.jsonl."),
        },
    }


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT, exist_ok=True)

    # ---------- lmeC: copy md + run trace verbatim ----------
    lmeC = failed_qids(LMEC_QDIR)
    lmeC_rows = []
    for qid in lmeC:
        qdir = os.path.join(OUT, "lmeC_oss120b", qid)
        os.makedirs(qdir, exist_ok=True)
        shutil.copy2(os.path.join(LMEC_QDIR, f"{qid}.md"), os.path.join(qdir, f"{qid}.md"))
        src_trace = os.path.join(LMEC_TRACES, f"{qid}.json")
        shutil.copy2(src_trace, os.path.join(qdir, f"{qid}.trace.json"))
        rec = json.load(open(os.path.join(LMEC_QDIR, f"{qid}.json")))
        lmeC_rows.append((qid, rec.get("type", ""), ", ".join(str(c) for c in rec.get("cutoffs_failed", []))))
    print(f"lmeC_oss120b: {len(lmeC)} failed questions bundled (md + trace copied)")

    # ---------- runC: copy md + build trace ----------
    runC = failed_qids(RUNC_QDIR)
    add_recs = runC_add_records(RUNC_TRACE)
    cost = runC_answerer_cost(RUNC_EVAL)
    runC_rows = []
    for qid in runC:
        qdir = os.path.join(OUT, "runC_locomo", qid)
        os.makedirs(qdir, exist_ok=True)
        shutil.copy2(os.path.join(RUNC_QDIR, f"{qid}.md"), os.path.join(qdir, f"{qid}.md"))
        rec = json.load(open(os.path.join(RUNC_QDIR, f"{qid}.json")))
        trace = build_runC_trace(rec, add_recs, cost)
        json.dump(trace, open(os.path.join(qdir, f"{qid}.trace.json"), "w"),
                  ensure_ascii=False, indent=1)
        runC_rows.append((qid, rec.get("category", ""), rec.get("label", ""),
                          len(trace["add_records"]), trace["search"]["first_evidence_rank"]))
    print(f"runC_locomo: {len(runC)} failed questions bundled (md copied, trace built)")

    # ---------- INDEX.md ----------
    L = ["# Failed-question bundle", "",
         "One folder per FAILED question from two audited runs; each folder holds the audit "
         "markdown (`<qid>.md`) and a per-question trace (`<qid>.trace.json`).", "",
         "Built by `scripts/build_failed_bundle.py` (read-only; re-run to refresh).", "",
         "_Note: the `<qid>.md` files are copied verbatim from `audit/<run>/questions/`; their "
         "in-document relative links (to `../../../runs/...` and `./<qid>.json`) resolve against "
         "that original location, not this bundle. The co-located `<qid>.trace.json` is the "
         "self-contained artifact for this bundle._", "",
         "## lmeC_oss120b — LongMemEval, session-date, 60q (gpt-oss-120b)", "",
         f"{len(lmeC)} failed questions. `trace.json` is copied verbatim from the run's own "
         "per-question trace (`runs/lme_C_sessiondate_oss120b_60q/traces/<qid>.json`).", "",
         "| qid | type | cutoffs failed |", "|---|---|---|"]
    for qid, t, cf in lmeC_rows:
        L.append(f"| [{qid}](lmeC_oss120b/{qid}/{qid}.md) | {t} | {cf} |")
    L += ["",
          "## runC_locomo — LoCoMo conv0, session-date (gpt-4o-mini)", "",
          f"{len(runC)} failed questions. LoCoMo ingests the whole conversation under one "
          "`user_id`, so there is no per-question run trace; `trace.json` is built to the same "
          "schema from the audit record plus raw `mem0_trace.jsonl.gz` (real add_records) and "
          "`eval_trace.jsonl.gz` (per-cutoff answerer tokens/latency).", "",
          "LoCoMo→lmeC field mapping: `category`→`question_type`; evidence `source_turns`→"
          "`evidence.has_answer_turns`; per-memory `dump_line`→`snapshot_line`; a single shared "
          "`dump/` instead of per-question `store_snapshot/`; `add_records` are scoped to each "
          "question's evidence/gold memory ids; judge tokens are not recorded in this run.", "",
          "| qid | category | label | add_records | first evidence rank |", "|---|---|---|---|---|"]
    for qid, cat, lab, nadd, fer in runC_rows:
        L.append(f"| [{qid}](runC_locomo/{qid}/{qid}.md) | {cat} | {lab} | {nadd} | "
                 f"{fer if fer is not None else '—'} |")
    L.append("")
    open(os.path.join(OUT, "INDEX.md"), "w").write("\n".join(L))
    print(f"wrote {os.path.join(OUT, 'INDEX.md')}")


if __name__ == "__main__":
    main()
