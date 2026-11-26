#!/usr/bin/env python3
"""
analyze_silent_losses.py — per-run accounting of silently lost memories and entities,
mapped back to the LongMemEval question and the conversation turn that produced them.

Definitions (read-only, from the run's mem0 trace + the dataset):
  * A memory is EXTRACTED if the extraction LLM proposed it (it appears in the first
    vector_store.insert batch for its add — hash-dedup already applied upstream).
  * A memory is STORED if its id is returned in the add.response results (= the
    persisted_records the server linked into history and handed back).
  * A memory is LOST (silent) if it was in the insert batch but not in add.response —
    i.e. its per-record insert timed out while >=1 sibling persisted, so the add still
    returned 200. (Adds where ALL records failed returned 500 and were retried, so they
    are not silent losses.)
  * Entities: attempted = ids in entity_store.insert events; lost = those in insert
    events that timed out (duration >= 5000 ms; the Qdrant client timeout). Entity
    insert failures are swallowed with a warning, so every lost entity is silent.

Mapping: within one add (request_id), the insert-payload user_id -> question_id, and the
add.request messages -> the dataset turn(s) (matched by exact turn content) -> session_id,
whether that session is an evidence (answer) session, and whether the turn has_answer.

Outputs (to --out dir): <run>_lost_memories.csv, and a printed summary.
"""
from __future__ import annotations
import argparse, csv, gzip, json, os, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)


def opener(p):
    return gzip.open(p, "rt") if p.endswith(".gz") else open(p)


def find_trace(run_dir):
    for n in ("mem0_trace.jsonl", "mem0_trace.jsonl.gz"):
        p = os.path.join(run_dir, n)
        if os.path.exists(p):
            return p
    sys.exit(f"no mem0 trace in {run_dir}")


def qid_from_uid(uid):
    # longmemeval_<qid>_<runhash>; qid itself may contain '_' (e.g. gpt4_abc123)
    s = uid[len("longmemeval_"):] if uid.startswith("longmemeval_") else uid
    return s.rsplit("_", 1)[0]


def build_dataset_index(ds_path):
    ds = json.load(open(ds_path))
    byq = {}
    for q in ds:
        ans = set(q["answer_session_ids"])
        # content -> (session_id, turn_idx, is_evidence, has_answer)
        cidx = {}
        for sid, sess in zip(q["haystack_session_ids"], q["haystack_sessions"]):
            for ti, t in enumerate(sess):
                c = t.get("content")
                if c and c not in cidx:
                    cidx[c] = (sid, ti, sid in ans, bool(t.get("has_answer")))
        byq[q["question_id"]] = {"cidx": cidx, "ans": ans, "type": q["question_type"]}
    return byq


def analyze(run_dir, ds_index, out_dir):
    trace = find_trace(run_dir)
    run_name = os.path.basename(run_dir.rstrip("/"))
    TO = 5000.0

    req_msgs = {}                 # rid -> [content,...]
    first_batch = {}             # rid -> list of payloads (id,user_id,data)
    seen_insert = set()
    stored_ids = defaultdict(set)  # rid -> set(stored ids)
    ent_attempted = 0
    ent_lost = 0

    with opener(trace) as f:
        for line in f:
            d = json.loads(line)
            rid = d.get("request_id"); c = d.get("component"); o = d.get("operation")
            if c == "entry" and o == "add.request":
                msgs = (d.get("inputs") or {}).get("messages") or []
                req_msgs[rid] = [m.get("content") for m in msgs if isinstance(m, dict)]
            elif c == "vector_store" and o == "insert":
                if rid not in seen_insert:
                    seen_insert.add(rid)
                    ins = d.get("inputs") or {}
                    ids = ins.get("ids") or []
                    pls = ins.get("payloads") or []
                    # ids and payloads are parallel lists; pair them
                    first_batch[rid] = [
                        {"id": (ids[i] if i < len(ids) else None),
                         "user_id": (pls[i] or {}).get("user_id"),
                         "data": (pls[i] or {}).get("data")}
                        for i in range(max(len(ids), len(pls)))
                    ]
            elif c == "entry" and o == "add.response":
                for r in (d.get("outputs") or {}).get("results") or []:
                    if r.get("id"):
                        stored_ids[rid].add(r["id"])
            elif c == "entity_store" and o == "insert":
                ids = (d.get("inputs") or {}).get("ids") or []
                ent_attempted += len(ids)
                if (d.get("duration_ms") or 0) >= TO:
                    ent_lost += len(ids)

    # memory accounting + mapping
    extracted = stored = lost = 0
    lost_rows = []
    only_in_resp_adds = set(stored_ids) | set(first_batch)
    for rid in only_in_resp_adds:
        batch = first_batch.get(rid, [])
        if not batch:
            continue
        sids = stored_ids.get(rid, set())
        # an add that produced an add.response is a "200" add; 500 adds have no response
        if rid not in stored_ids:
            continue  # no add.response => 500 add (retried); not a silent loss
        extracted += len(batch)
        stored += len(sids)
        lost_payloads = [p for p in batch if p.get("id") not in sids]
        lost += len(lost_payloads)
        if not lost_payloads:
            continue
        msgs = req_msgs.get(rid, [])
        for p in lost_payloads:
            uid = p.get("user_id", "")
            qid = qid_from_uid(uid)
            meta = ds_index.get(qid)
            sid = turn = is_ev = has_ans = None
            if meta:
                for c in msgs:
                    hit = meta["cidx"].get(c)
                    if hit:
                        sid, turn, is_ev, ha = hit
                        is_ev = is_ev or (is_ev is True)
                        has_ans = (has_ans or ha) if has_ans is not None else ha
                # recompute cleanly
                evs = [meta["cidx"].get(c) for c in msgs if meta["cidx"].get(c)]
                if evs:
                    sid = evs[0][0]; turn = evs[0][1]
                    is_ev = any(e[2] for e in evs)
                    has_ans = any(e[3] for e in evs)
            lost_rows.append({
                "question_id": qid,
                "question_type": meta["type"] if meta else "?",
                "session_id": sid, "turn_idx": turn,
                "is_evidence_session": is_ev, "has_answer_turn": has_ans,
                "memory_id": p.get("id"),
                "memory_text": (p.get("data") or "")[:300],
                "request_id": rid,
            })

    os.makedirs(out_dir, exist_ok=True)
    csv_path = os.path.join(out_dir, f"{run_name}_lost_memories.csv")
    with open(csv_path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(lost_rows[0].keys()) if lost_rows else
                           ["question_id","question_type","session_id","turn_idx",
                            "is_evidence_session","has_answer_turn","memory_id","memory_text","request_id"])
        w.writeheader()
        for r in lost_rows:
            w.writerow(r)

    # questions where a lost memory hit an evidence session or has_answer turn
    q_evidence = sorted({r["question_id"] for r in lost_rows if r["is_evidence_session"]})
    q_hasans = sorted({r["question_id"] for r in lost_rows if r["has_answer_turn"]})
    mapped = sum(1 for r in lost_rows if r["session_id"])

    print(f"\n===== {run_name} =====")
    print(f"MEMORIES  extracted={extracted}  stored={stored}  lost(silent)={lost}  "
          f"({lost/extracted*100:.2f}% of extracted)" if extracted else "no memories")
    print(f"ENTITIES  insert_attempted={ent_attempted}  lost_to_timeout={ent_lost}  "
          f"({ent_lost/ent_attempted*100:.2f}%)" if ent_attempted else "no entities")
    print(f"lost memories mapped to a turn: {mapped}/{len(lost_rows)}")
    print(f"distinct questions with >=1 lost memory: {len({r['question_id'] for r in lost_rows})}")
    print(f"questions with a lost memory from an EVIDENCE session ({len(q_evidence)}): {q_evidence}")
    print(f"questions with a lost memory from a HAS_ANSWER turn ({len(q_hasans)}): {q_hasans}")
    print(f"csv -> {csv_path}")
    return {
        "run": run_name, "mem_extracted": extracted, "mem_stored": stored, "mem_lost": lost,
        "ent_attempted": ent_attempted, "ent_lost": ent_lost,
        "q_evidence": q_evidence, "q_hasanswer": q_hasans,
        "n_lost_rows": len(lost_rows),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--dataset", default=os.path.join(EXP, "data", "longmemeval_s_cleaned.json"))
    ap.add_argument("--out", default="/tmp/silent_losses")
    args = ap.parse_args()
    idx = build_dataset_index(args.dataset)
    summ = [analyze(os.path.abspath(r), idx, args.out) for r in args.runs]
    json.dump(summ, open(os.path.join(args.out, "silent_losses_summary.json"), "w"), indent=2)
    print(f"\nsummary -> {os.path.join(args.out, 'silent_losses_summary.json')}")


if __name__ == "__main__":
    main()
