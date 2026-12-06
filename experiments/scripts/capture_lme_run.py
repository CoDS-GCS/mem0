#!/usr/bin/env python3
"""capture_lme_run.py <run_dir> — post-run, read-only audit capture for a LongMemEval run.

Writes three things into the run dir (or --out DIR):

  1. store_snapshot/<qid>/{memories,entities,history,messages}.jsonl  (per-question store;
     each question has its own user_id) + store_snapshot/schema.md (fields, per-question and
     total row counts, ADD/UPDATE/DELETE counts, and Qdrant memories with no history row).
  2. traces/<qid>.json for ALL questions — same shape as lme_A's traces/<qid>.json, plus:
       - add_records: each add() turn-pair -> memory ids created (from mem0_trace)
       - answer_memories: evidence (has_answer) memories with created_at and retrieval rank
       - search.results: full top-200 (rank, score, id, text, created_at, is_evidence)
       - answer_and_judge.by_cutoff: verdict/answer/reason + answerer & judge tokens + latency
       - snapshot_links: paths + memory_id -> line number in this question's memories.jsonl
  3. compare_A_vs_C.md — accuracy per type and cutoff, per-question flips (fixed/regressed/
     same), the date questions, and the 12 lme_A failures. Facts only.

Read-only on the live stores: Qdrant is scroll/count only; the SQLite history.db is `docker cp`'d
out and queried in read-only mode. Nothing is written back, re-ingested, or sent to an LLM.

GUARDS (refuse to run until the run is actually finished):
  - a longmemeval_results_*.json exists in <run_dir>, and
  - no benchmark process is alive (run_longmemeval.sh / lme_entry.py / benchmarks.longmemeval).
Override with --force (used only for the lme_A dry-run, which is already finished).

Usage:
    /shared_mnt/loubna/venv-analysis/bin/python scripts/capture_lme_run.py \
        runs/lme_C_sessiondate_oss120b_60q
    # dry-run on a finished run, writing elsewhere:
    ... scripts/capture_lme_run.py runs/lme_A_default_oss120b_60q --out /tmp/capA --force
"""
from __future__ import annotations

import argparse
import datetime
import glob
import json
import os
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP))
sys.path.insert(0, str(EXP / "scripts"))

from qdrant_client import QdrantClient, models  # noqa: E402

# Reuse the exact record shapes + read-only SQLite helpers from the audit dumper,
# and the exact ingestion/evidence/dataset accounting from the trace builder.
from audit.dump_stores import (  # noqa: E402
    ent_record,
    history_rows_for,
    mem_record,
    messages_rows_for,
    read_qdrant_port,
    ro_conn,
    scroll_points,
    write_jsonl,
)
from build_question_traces import (  # noqa: E402
    CUTS,
    dataset_index,
    eval_path,
    ingestion_map,
    opener,
    trace_path,
)

# Baseline run C is compared against. Fixed: the published 60-question dates-off run.
LME_A_DIR = EXP / "runs" / "lme_A_default_oss120b_60q"

# "Date questions" set for the compare doc. Defaults to the temporal-reasoning type;
# override with --date-questions "id1,id2,...". (The 60-set has 10 temporal-reasoning.)
DEFAULT_DATE_QUESTION_TYPE = "temporal-reasoning"


# ----------------------------------------------------------------------------- run io
def unified_path(run_dir: Path) -> Path | None:
    fs = sorted(glob.glob(str(run_dir / "longmemeval_results_*.json")))
    return Path(fs[-1]) if fs else None


def load_unified(run_dir: Path) -> dict:
    p = unified_path(run_dir)
    if not p:
        raise SystemExit(f"no longmemeval_results_*.json in {run_dir}")
    return json.load(open(p))


def eval_by_qid(uni: dict) -> dict:
    """qid -> evaluation (the one carrying cutoff_results.top_200 if duplicated)."""
    out = {}
    for e in uni["evaluations"]:
        if (e.get("cutoff_results") or {}).get("top_200") or e["question_id"] not in out:
            out[e["question_id"]] = e
    return out


def verdict(e: dict, cut: str):
    return ((e.get("cutoff_results") or {}).get(cut) or {}).get("judgment")


def is_pass(j) -> bool:
    return j == "PASS" or j == "CORRECT"


# ----------------------------------------------------------------------------- guards
def benchmark_running() -> list[str]:
    try:
        out = subprocess.run(
            ["pgrep", "-af", "run_longmemeval.sh|lme_entry.py|benchmarks.longmemeval"],
            capture_output=True, text=True,
        ).stdout
    except FileNotFoundError:
        out = ""
    hits = []
    for line in out.splitlines():
        # ignore this capture process itself
        if "capture_lme_run.py" in line:
            continue
        if any(t in line for t in ("run_longmemeval.sh", "lme_entry.py", "benchmarks.longmemeval")):
            hits.append(line)
    return hits


# ----------------------------------------------------------------------------- history copy
def copy_history_fresh(cache_dir: Path) -> Path:
    """docker cp the shared history.db out fresh (no stale cache), queried read-only."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    dst = cache_dir / "history_capture.db"
    if dst.exists():
        dst.unlink()
    subprocess.run(
        ["docker", "cp", "loubna-mem0-mem0-1:/app/history/history.db", str(dst)],
        check=True,
    )
    return dst


# ----------------------------------------------------------------------------- add records
def add_records_by_qid(trace_file: str, qid_of_uid: dict) -> dict:
    """request_id-grouped add() provenance: each turn pair -> memory ids created.

    Returns qid -> list of {request_id, user_id, session_messages (contents),
    timestamp_sent, memory_ids_created, created_ats}. Only adds with an add.response
    are included (500'd adds were retried). Mirrors ingestion_map's trace reading.
    """
    req_msgs, req_ts, first_batch, seen_insert = {}, {}, {}, set()
    stored = defaultdict(list)
    with opener(trace_file) as f:
        for line in f:
            d = json.loads(line)
            rid, c, o = d.get("request_id"), d.get("component"), d.get("operation")
            if c == "entry" and o == "add.request":
                ins = d.get("inputs") or {}
                req_msgs[rid] = [m.get("content") for m in (ins.get("messages") or [])
                                 if isinstance(m, dict)]
                if "timestamp" in ins:
                    req_ts[rid] = ins.get("timestamp")
            elif c == "vector_store" and o == "insert" and rid not in seen_insert:
                seen_insert.add(rid)
                ins = d.get("inputs") or {}
                ids, pls = ins.get("ids") or [], ins.get("payloads") or []
                first_batch[rid] = [
                    {"id": ids[i] if i < len(ids) else None,
                     "user_id": (pls[i] or {}).get("user_id") if i < len(pls) else None,
                     "created_at": (pls[i] or {}).get("created_at") if i < len(pls) else None}
                    for i in range(max(len(ids), len(pls)))
                ]
            elif c == "entry" and o == "add.response":
                for r in (d.get("outputs") or {}).get("results") or []:
                    if r.get("id"):
                        stored[rid].append(r["id"])
    out = defaultdict(list)
    for rid, batch in first_batch.items():
        if rid not in stored:
            continue
        uid = next((b["user_id"] for b in batch if b.get("user_id")), None)
        qid = qid_of_uid.get(uid)
        if qid is None:
            continue
        created = [b["created_at"] for b in batch if b.get("id")]
        out[qid].append({
            "request_id": rid,
            "user_id": uid,
            "timestamp_sent": req_ts.get(rid),
            "session_messages": req_msgs.get(rid, []),
            "memory_ids_created": stored[rid],
            "created_ats": sorted(set(c for c in created if c)),
        })
    return out


# ----------------------------------------------------------------------------- per-cutoff cost
def cost_by_qid_cutoff(evalt: str) -> dict:
    """qid -> {cutoff -> {answerer_tokens, judge_tokens, answer_ms, judge_ms}} + per-q search_ms."""
    per = defaultdict(lambda: defaultdict(lambda: {
        "answerer_tokens": 0, "judge_tokens": 0, "answer_ms": 0.0, "judge_ms": 0.0}))
    search_ms = {}
    order = []  # search records carry no question_id; map by first-seen question order
    with opener(evalt) as f:
        for line in f:
            d = json.loads(line)
            c, o = d.get("component"), d.get("operation")
            ins, out = d.get("inputs") or {}, d.get("outputs") or {}
            qid, cut = ins.get("question_id"), ins.get("cutoff")
            tu = (out.get("token_usage") or {}).get("total_tokens", 0) or 0
            if c == "answerer" and o == "generate" and qid and cut:
                per[qid][cut]["answerer_tokens"] += tu
                per[qid][cut]["answer_ms"] += d.get("duration_ms") or 0
                if qid not in order:
                    order.append(qid)
            elif c == "judge" and o == "generate" and qid and cut:
                per[qid][cut]["judge_tokens"] += tu
                per[qid][cut]["judge_ms"] += d.get("duration_ms") or 0
    return per, search_ms


# ----------------------------------------------------------------------------- store snapshot
def capture_store(run_dir: Path, out_dir: Path, uni: dict, qids: list[str],
                  qid_user: dict, with_vectors: bool) -> dict:
    manifest = json.load(open(run_dir / "manifest.json"))
    mem_coll = manifest["collection_name"]
    ent_coll = mem_coll + "_entities"
    port = read_qdrant_port()
    client = QdrantClient(host="localhost", port=port, timeout=300)
    full_mem = client.count(mem_coll, exact=True).count
    full_ent = client.count(ent_coll, exact=True).count

    hist_db = copy_history_fresh(out_dir / ".cache")
    snap_root = out_dir / "store_snapshot"
    snap_root.mkdir(parents=True, exist_ok=True)

    totals = Counter()
    events = Counter()
    per_q_counts = {}
    orphans = []  # (qid, memory_id)
    mem_line_index = {}  # qid -> {memory_id: line_no}

    for qid in qids:
        uid = qid_user[qid]
        flt = models.Filter(must=[models.FieldCondition(
            key="user_id", match=models.MatchValue(value=uid))])
        mem_pts = scroll_points(client, mem_coll, flt=flt, with_vectors=with_vectors)
        ent_pts = scroll_points(client, ent_coll, flt=flt, with_vectors=False)
        memories = [mem_record(p) for p in mem_pts]
        memories.sort(key=lambda m: (m["created_at"] or "", m["id"]))
        entities = [ent_record(p) for p in ent_pts]
        entities = list({e["id"]: e for e in entities}.values())
        entities.sort(key=lambda e: (e["data"] or "", e["id"]))
        mem_ids = [m["id"] for m in memories]

        with ro_conn(hist_db) as conn:
            history = history_rows_for(conn, mem_ids)
            messages = messages_rows_for(conn, [uid])
        history.sort(key=lambda r: (r["created_at"] or "", r["memory_id"] or "", r["id"]))
        messages.sort(key=lambda r: (r["created_at"] or "", r["id"]))

        # orphans: a stored memory with no history row
        mids_with_hist = {r["memory_id"] for r in history}
        for m in memories:
            m["is_orphan_no_history"] = m["id"] not in mids_with_hist
            if m["is_orphan_no_history"]:
                orphans.append((qid, m["id"]))
        mem_line_index[qid] = {m["id"]: i + 1 for i, m in enumerate(memories)}
        for r in history:
            events[r["event"]] += 1

        qdir = snap_root / qid
        qdir.mkdir(parents=True, exist_ok=True)
        write_jsonl(qdir / "memories.jsonl", memories)
        write_jsonl(qdir / "entities.jsonl", entities)
        write_jsonl(qdir / "history.jsonl", history)
        write_jsonl(qdir / "messages.jsonl", messages)

        per_q_counts[qid] = dict(memories=len(memories), entities=len(entities),
                                 history=len(history), messages=len(messages),
                                 orphans=sum(1 for m in memories if m["is_orphan_no_history"]))
        for k, v in per_q_counts[qid].items():
            totals[k] += v

    schema = render_store_schema(run_dir, manifest, port, qids, qid_user, per_q_counts,
                                 totals, events, orphans, full_mem, full_ent, with_vectors)
    (snap_root / "schema.md").write_text(schema)
    return {"per_q": per_q_counts, "totals": dict(totals), "events": dict(events),
            "orphans": orphans, "mem_line_index": mem_line_index,
            "full_mem": full_mem, "full_ent": full_ent,
            "mem_coll": mem_coll, "ent_coll": ent_coll, "port": port}


def render_store_schema(run_dir, manifest, port, qids, qid_user, per_q, totals, events,
                        orphans, full_mem, full_ent, with_vectors):
    ev = ", ".join(f"{k}={v}" for k, v in sorted(events.items())) or "none"
    rows = "\n".join(
        f"| {q} | `{qid_user[q]}` | {per_q[q]['memories']} | {per_q[q]['entities']} | "
        f"{per_q[q]['history']} | {per_q[q]['messages']} | {per_q[q]['orphans']} |"
        for q in qids)
    orphan_block = "\n".join(f"- {q} / `{mid}`" for q, mid in orphans) or "- (none)"
    return f"""# {run_dir.name} — per-question store snapshot

Generated by `scripts/capture_lme_run.py` (read-only), export UTC \
{datetime.datetime.now(tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}.

## Stores
- Qdrant `localhost:{port}` — memories `{manifest['collection_name']}` (dedicated to this run),
  entities `{manifest['collection_name']}_entities`. Scroll/count only (read-only).
- SQLite history + messages — `docker cp` of `loubna-mem0-mem0-1:/app/history/history.db`
  (shared volume), queried read-only; rows selected by this run's per-question `user_id`s.
- Mem0 code ref `{manifest.get('mem0_ref')}` commit `{manifest.get('mem0_commit')}`;
  forward_timestamp={manifest.get('forward_timestamp')}; embedder dims={manifest.get('embedding_dims')};
  vectors fetched for memories: {with_vectors}.

## Scope
Each question is stored under its own `user_id` (`longmemeval_<qid>_<run_id>`); this snapshot
dumps every question in the run's results file, one directory per question.

## Per-question row counts
| qid | user_id | memories | entities | history | messages | orphans (no history) |
|---|---|---|---|---|---|---|
{rows}

## Totals (this snapshot)
| store | rows |
|---|---|
| memories | {totals['memories']} |
| entities | {totals['entities']} |
| history | {totals['history']} ({ev}) |
| messages | {totals['messages']} |
| orphan memories (no history row) | {totals['orphans']} |

History events across all questions: {ev}.

## Full-store counts (reference)
| collection | rows |
|---|---|
| {manifest['collection_name']} | {full_mem} |
| {manifest['collection_name']}_entities | {full_ent} |

## Qdrant memories with NO history row (orphans), by question / id
{orphan_block}

## Fields
### memories.jsonl
`id`, `data` (fact text), `text_lemmatized` (BM25 input), `created_at`/`updated_at`
(session date when forward_timestamp=1, else run time), `hash`, `user_id`,
`attributed_to` (when set), `embedding_dims`, `bm25_entries`, `is_orphan_no_history`.
### entities.jsonl
`id`, `data` (entity label), `entity_type` (TOPIC/PROPER/QUOTED/IDENTIFIER),
`linked_memory_ids`, `user_id`.
### history.jsonl (SQLite `history`)
`id`, `memory_id`, `old_memory`/`new_memory`, `event` (ADD/UPDATE/DELETE),
`created_at`/`updated_at`, `is_deleted`, `actor_id`, `role`.
### messages.jsonl (SQLite `messages`)
`id`, `session_scope` (`user_id=<uid>`), `role`, `content` (bounded recent buffer, NOT the
full haystack), `name`, `created_at`.
"""


# ----------------------------------------------------------------------------- traces
def capture_traces(run_dir: Path, out_dir: Path, uni: dict, a_eval: dict, qids: list[str],
                   qid_user: dict, store_info: dict):
    dsidx = dataset_index(str(EXP / "data" / "longmemeval_s_cleaned.json"))
    tr = trace_path(str(run_dir))
    ev = eval_path(str(run_dir))
    mem_by_q, evmem_by_q = ingestion_map(tr, dsidx) if tr else ({}, {})
    qid_of_uid = {v: k for k, v in qid_user.items()}
    adds_by_q = add_records_by_qid(tr, qid_of_uid) if tr else {}
    costs, _ = cost_by_qid_cutoff(ev) if ev else ({}, {})
    this = eval_by_qid(uni)

    tdir = out_dir / "traces"
    tdir.mkdir(parents=True, exist_ok=True)
    rel = os.path.relpath(out_dir / "store_snapshot", tdir)

    for qid in qids:
        e = this[qid]
        meta = dsidx.get(qid, {})
        evset = evmem_by_q.get(qid, set())
        results = (e.get("retrieval") or {}).get("search_results") or []
        rank_of = {}
        search_rows = []
        first_ev = None
        n_ev = 0
        for i, r in enumerate(results):
            rid_ = r.get("id")
            rank_of[rid_] = i + 1
            is_ev = rid_ in evset
            if is_ev:
                n_ev += 1
                first_ev = first_ev or (i + 1)
            search_rows.append({"rank": i + 1, "score": r.get("score"), "id": rid_,
                                "text": r.get("memory", ""), "created_at": r.get("created_at"),
                                "is_evidence": is_ev})

        ev_mems = sorted((m for m in mem_by_q.get(qid, []) if m["is_evidence_session"]),
                         key=lambda m: (m["session_id"] or "", m["created_at"] or ""))
        line_idx = store_info["mem_line_index"].get(qid, {})
        answer_memories = [{
            "memory_id": m["memory_id"], "text": m["text"], "created_at": m["created_at"],
            "session_id": m["session_id"], "retrieval_rank": rank_of.get(m["memory_id"]),
            "lost_silently": m["lost_silently"],
            "snapshot_line": line_idx.get(m["memory_id"]),
        } for m in mem_by_q.get(qid, []) if m["has_answer_add"]]

        def cutoff_block(cut):
            r = (e.get("cutoff_results") or {}).get(cut) or {}
            # eval_trace tags answerer/judge with the integer cutoff (200/50/20/10);
            # CUTS here are strings ("top_200"), so map back to the int key.
            c = (costs.get(qid, {}) or {}).get(int(cut.split("_")[1]), {})
            return {"verdict": r.get("judgment"), "answer": r.get("generated_answer"),
                    "reason": r.get("reason"),
                    "answerer_tokens": c.get("answerer_tokens", "not recorded"),
                    "judge_tokens": c.get("judge_tokens", "not recorded"),
                    "answer_ms": round(c["answer_ms"], 1) if c.get("answer_ms") else "not recorded",
                    "judge_ms": round(c["judge_ms"], 1) if c.get("judge_ms") else "not recorded"}

        rec = {
            "question": {
                "question_id": qid, "question_type": e["question_type"],
                "question": e["question"], "question_date": e.get("question_date"),
                "gold_answer": str(e.get("ground_truth_answer")),
            },
            "verdicts": {
                "this_run_by_cutoff": {c: verdict(e, c) for c in CUTS},
                "lme_A_top_200": verdict(a_eval.get(qid, {}), "top_200"),
            },
            "evidence": {
                "evidence_sessions": meta.get("evidence_sessions", []),
                "has_answer_turns": meta.get("has_answer_turns", []),
            },
            "ingestion": {
                "n_memories_from_evidence_sessions": len(ev_mems),
                "n_lost_silently": sum(1 for m in ev_mems if m["lost_silently"]),
                "memories": [{"text": m["text"], "created_at": m["created_at"],
                              "session_id": m["session_id"], "has_answer_add": m["has_answer_add"],
                              "lost_silently": m["lost_silently"]} for m in ev_mems],
            },
            "add_records": adds_by_q.get(qid, []),
            "answer_memories": answer_memories,
            "search": {
                "n_results": len(results), "n_evidence_memories_in_top_200": n_ev,
                "first_evidence_rank": first_ev, "results": search_rows,
            },
            "answer_and_judge": {"by_cutoff": {c: cutoff_block(c) for c in CUTS}},
            "snapshot_links": {
                "memories_jsonl": f"{rel}/{qid}/memories.jsonl",
                "entities_jsonl": f"{rel}/{qid}/entities.jsonl",
                "history_jsonl": f"{rel}/{qid}/history.jsonl",
                "messages_jsonl": f"{rel}/{qid}/messages.jsonl",
                "memory_id_to_line": line_idx,
            },
        }
        json.dump(rec, open(tdir / f"{qid}.json", "w"), ensure_ascii=False, indent=1)
    return len(qids)


# ----------------------------------------------------------------------------- compare
def capture_compare(out_dir: Path, run_dir: Path, c_uni: dict, a_uni: dict,
                    date_qids: list[str]):
    A = eval_by_qid(a_uni)
    C = eval_by_qid(c_uni)
    qids = [e["question_id"] for e in c_uni["evaluations"]]
    qtype = {q: C[q]["question_type"] for q in qids}

    # accuracy per type x cutoff
    def acc_table(E, order):
        by = defaultdict(lambda: defaultdict(lambda: [0, 0]))  # type -> cut -> [correct,total]
        for q in order:
            for c in CUTS:
                j = verdict(E[q], c)
                if j is None:
                    continue
                by[qtype[q]][c][1] += 1
                if is_pass(j):
                    by[qtype[q]][c][0] += 1
        return by
    aA, aC = acc_table(A, qids), acc_table(C, qids)
    types = sorted({qtype[q] for q in qids})

    def overall(E):
        out = {}
        for c in CUTS:
            cor = sum(1 for q in qids if is_pass(verdict(E[q], c)))
            tot = sum(1 for q in qids if verdict(E[q], c) is not None)
            out[c] = (cor, tot)
        return out
    oA, oC = overall(A), overall(C)

    # flips at top_200
    fixed, regressed, same_pass, same_fail = [], [], [], []
    for q in qids:
        a, c = is_pass(verdict(A[q], "top_200")), is_pass(verdict(C[q], "top_200"))
        if a and c:
            same_pass.append(q)
        elif not a and not c:
            same_fail.append(q)
        elif c and not a:
            fixed.append(q)
        else:
            regressed.append(q)
    a_fails = [q for q in qids if not is_pass(verdict(A[q], "top_200"))]

    def vline(q):
        return (f"| {q} | {qtype[q]} | " +
                " | ".join(f"{verdict(A[q], c)}→{verdict(C[q], c)}" for c in CUTS) + " |")

    L = []
    L.append(f"# Comparison: lme_A_default_oss120b_60q (A) vs {run_dir.name} (C)")
    L.append("")
    L.append(f"A = `{a_uni.get('metadata',{}).get('mem0_commit','94c3fe9')}` forward_timestamp=0; "
             f"C = session dates forwarded. Same 60 question_ids, same models/embedder/top_k. "
             "Facts only; no interpretation.")
    L.append("")
    L.append("## 1. Accuracy (J) — overall and per type, A→C at each cutoff")
    L.append("")
    L.append("Overall (correct/total):")
    L.append("")
    L.append("| cutoff | A | C |")
    L.append("|---|---|---|")
    for c in CUTS:
        L.append(f"| {c} | {oA[c][0]}/{oA[c][1]} | {oC[c][0]}/{oC[c][1]} |")
    L.append("")
    L.append("Per type (A→C correct count, out of count-in-type):")
    L.append("")
    L.append("| type | " + " | ".join(CUTS) + " |")
    L.append("|---|" + "|".join("---" for _ in CUTS) + "|")
    for t in types:
        cells = []
        for c in CUTS:
            ca, ta = aA[t][c]
            cc, tc = aC[t][c]
            cells.append(f"{ca}→{cc} / {ta}")
        L.append(f"| {t} | " + " | ".join(cells) + " |")
    L.append("")
    L.append("## 2. Flips at top_200 (match by question_id)")
    L.append("")
    L.append(f"- fixed (A FAIL → C PASS): {len(fixed)} — {', '.join(fixed) or '(none)'}")
    L.append(f"- regressed (A PASS → C FAIL): {len(regressed)} — {', '.join(regressed) or '(none)'}")
    L.append(f"- same PASS: {len(same_pass)}")
    L.append(f"- same FAIL: {len(same_fail)} — {', '.join(same_fail) or '(none)'}")
    L.append("")
    L.append("## 3. Date questions (A→C by cutoff)")
    L.append("")
    L.append(f"Set ({len(date_qids)}): {', '.join(date_qids)}")
    L.append("")
    L.append("| qid | type | " + " | ".join(CUTS) + " |")
    L.append("|---|---|" + "|".join("---" for _ in CUTS) + "|")
    for q in date_qids:
        if q in C:
            L.append(vline(q))
    L.append("")
    L.append("## 4. The 12 lme_A failures at top_200 (A→C by cutoff)")
    L.append("")
    L.append(f"lme_A top_200 failures ({len(a_fails)}): {', '.join(a_fails)}")
    L.append("")
    L.append("| qid | type | " + " | ".join(CUTS) + " |")
    L.append("|---|---|" + "|".join("---" for _ in CUTS) + "|")
    for q in a_fails:
        L.append(vline(q))
    L.append("")
    L.append("## 5. All lme_C failures at top_200")
    L.append("")
    c_fails = [q for q in qids if not is_pass(verdict(C[q], "top_200"))]
    dateset = set(date_qids)
    L.append(f"lme_C top_200 failures ({len(c_fails)}); each qid links to its trace:")
    L.append("")
    L.append("| qid | type | lme_A verdict | lme_C verdict | in the 8 date questions? |")
    L.append("|---|---|---|---|---|")
    for q in c_fails:
        L.append(f"| [{q}](traces/{q}.json) | {qtype[q]} | {verdict(A[q], 'top_200')} "
                 f"| {verdict(C[q], 'top_200')} | {'yes' if q in dateset else 'no'} |")
    L.append("")
    (out_dir / "compare_A_vs_C.md").write_text("\n".join(L))
    return {"fixed": fixed, "regressed": regressed,
            "same_pass": len(same_pass), "same_fail": same_fail}


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--out", default=None, help="output root (default: the run dir)")
    ap.add_argument("--force", action="store_true", help="skip the finished-run guards")
    ap.add_argument("--no-vectors", action="store_true",
                    help="skip fetching Qdrant vectors (embedding_dims/bm25_entries become null)")
    ap.add_argument("--date-questions", default=None,
                    help="comma-separated qids for compare §3 (default: all temporal-reasoning)")
    args = ap.parse_args()

    run_dir = Path(args.run_dir).resolve()
    out_dir = Path(args.out).resolve() if args.out else run_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    # guards
    up = unified_path(run_dir)
    if not up:
        raise SystemExit(f"GUARD: no longmemeval_results_*.json in {run_dir} — run not finished.")
    if not args.force:
        running = benchmark_running()
        if running:
            raise SystemExit("GUARD: a benchmark process is still alive:\n  " +
                             "\n  ".join(running) + "\n(use --force only on a finished run).")

    c_uni = load_unified(run_dir)
    a_uni = load_unified(LME_A_DIR)
    a_eval = eval_by_qid(a_uni)
    qids = [e["question_id"] for e in c_uni["evaluations"]]
    qid_user = {e["question_id"]: e["user_id"] for e in c_uni["evaluations"]}
    missing_uid = [q for q in qids if not qid_user.get(q)]
    if missing_uid:
        raise SystemExit(f"results missing user_id for: {missing_uid}")

    if args.date_questions:
        date_qids = [s.strip() for s in args.date_questions.split(",") if s.strip()]
    else:
        date_qids = [e["question_id"] for e in c_uni["evaluations"]
                     if e["question_type"] == DEFAULT_DATE_QUESTION_TYPE]

    print(f"run={run_dir.name} out={out_dir} questions={len(qids)} "
          f"date_questions={len(date_qids)} force={args.force}")
    print("[1/3] store snapshot …")
    store_info = capture_store(run_dir, out_dir, c_uni, qids, qid_user,
                               with_vectors=not args.no_vectors)
    print(f"      memories={store_info['totals']['memories']} "
          f"entities={store_info['totals']['entities']} "
          f"history={store_info['totals']['history']} events={store_info['events']} "
          f"orphans={store_info['totals']['orphans']}")
    print("[2/3] per-question traces …")
    n = capture_traces(run_dir, out_dir, c_uni, a_eval, qids, qid_user, store_info)
    print(f"      wrote {n} traces/<qid>.json")
    print("[3/3] compare_A_vs_C.md …")
    cmp = capture_compare(out_dir, run_dir, c_uni, a_uni, date_qids)
    print(f"      fixed={len(cmp['fixed'])} regressed={len(cmp['regressed'])} "
          f"same_fail={len(cmp['same_fail'])}")
    print("done:", out_dir)


if __name__ == "__main__":
    main()
