#!/usr/bin/env python3
"""Snapshot Mem0's three stores (Qdrant memories, Qdrant entities, SQLite
history + messages) for the two audited runs, read-only, into
audit/<run>/dump/ as JSON-lines plus a schema.md.

Run (from experiments/):
    /shared_mnt/loubna/venv-analysis/bin/python audit/dump_stores.py

Read-only guarantees
--------------------
- Qdrant: only scroll/count calls; nothing is written, updated or deleted.
- SQLite history.db is *copied out* of the container with `docker cp` to
  audit/.cache/<run>_history.db and every query runs against that copy, opened
  in read-only mode (file:...?mode=ro). The live DB in the volume is never
  opened by this script.

Scope per run (from the task spec)
----------------------------------
- runC_locomo : the full store for user_id locomo_0_3e48fbac.
- lmeA_oss120b: only the stores (user_ids) of the 12 audited (top_200 FAIL)
  questions, PLUS every memory that has no history row (the 104 orphans,
  whatever question they belong to). schema.md also reports full-store counts.

Nothing here calls an LLM or re-ingests anything.
"""

import datetime
import json
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

from qdrant_client import QdrantClient, models

EXPERIMENTS = Path(__file__).resolve().parents[1]
ENV_FILE = EXPERIMENTS / "memory-benchmarks" / ".env"
AUDIT = EXPERIMENTS / "audit"
CACHE = AUDIT / ".cache"

MEM0_CONTAINER = "loubna-mem0-mem0-1"
HISTORY_DB_IN_CONTAINER = "/app/history/history.db"
HISTORY_VOLUME = "loubna-mem0_mem0_history"

# --- the 12 lmeA audited question ids are not hard-coded; they are derived
#     from the results file (top_200 FAIL) and checked against this count. ---
LME_USER_FMT = "longmemeval_{qid}_8da3076b"

RUNS = {
    "runC_locomo": {
        "dir": EXPERIMENTS / "runs" / "2026-11-14_0302-locomo-conv0-session-date",
        "results": "locomo_results_20261114_060432_repaired.json",
        "mem_collection": "memories",
        "ent_collection": "memories_entities",
        "shared_collection": True,
        "scope": "full",
        "user_ids": ["locomo_0_3e48fbac"],
        "mem0_commit": "46c6add7633cc4a4a04f9120b675c00cc1114a74",
        "mem0_ref": "code/session-date",
        "config": {
            "extraction_llm": "gpt-4o-mini",
            "embedder": "text-embedding-3-small",
            "answerer": "gpt-5",
            "judge": "gpt-5",
            "forward_timestamp": "1 (session date on; created_at = session datetime)",
            "top_k": 200,
        },
        "expected_fail": 11,
    },
    "lmeA_oss120b": {
        "dir": EXPERIMENTS / "runs" / "lme_A_default_oss120b_60q",
        "results": "longmemeval_results_20261118_190008.json",
        "mem_collection": "lme_A_default_oss120b_60q_q768",
        "ent_collection": "lme_A_default_oss120b_60q_q768_entities",
        "shared_collection": False,
        "scope": "audited_plus_orphans",
        "mem0_commit": "94c3fe9f238f3dbf29c9ce98643bd71eb13077cd",
        "mem0_ref": "94c3fe9",
        "config": {
            "extraction_llm": "gpt-oss-120b (openai/gpt-oss-120b, Parasail via OpenRouter)",
            "embedder": "Qwen/Qwen3-Embedding-0.6B (768d) via HF TEI",
            "answerer": "gpt-5",
            "judge": "gpt-5",
            "forward_timestamp": "0 (session date off; created_at = run datetime)",
            "top_k": 200,
        },
        "expected_fail": 12,
    },
}


def read_qdrant_port() -> int:
    for line in ENV_FILE.read_text().splitlines():
        line = line.strip()
        if line.startswith("QDRANT_PORT="):
            return int(line.split("=", 1)[1].strip())
    raise SystemExit(f"QDRANT_PORT not found in {ENV_FILE}")


def failed_qids(results_path: Path) -> list[str]:
    d = json.load(open(results_path))
    out = []
    for e in d["evaluations"]:
        cr = e["cutoff_results"]["top_200"]
        j = cr.get("judgment")
        ok = (j == "CORRECT") if j in ("CORRECT", "WRONG") else (j == "PASS")
        if not ok:
            out.append(e["question_id"])
    return out


def _dense_and_bm25(vec):
    """Return (dense_len, bm25_entries) from a point's vector field, defensively."""
    dense_len = None
    bm25_entries = None
    if vec is None:
        return dense_len, bm25_entries
    if isinstance(vec, dict):
        for name, v in vec.items():
            if name == "bm25" or (hasattr(v, "indices")):
                if hasattr(v, "indices"):
                    bm25_entries = len(v.indices)
            elif isinstance(v, list) and name in ("", "dense", "text-dense"):
                dense_len = len(v)
            elif isinstance(v, list) and dense_len is None:
                dense_len = len(v)
    elif isinstance(vec, list):
        dense_len = len(vec)
    return dense_len, bm25_entries


def scroll_points(client, collection, flt=None, with_vectors=False, ids=None):
    """Scroll all points (optionally filtered), or fetch explicit ids."""
    if ids is not None:
        pts = []
        ids = list(ids)
        for i in range(0, len(ids), 256):
            pts.extend(
                client.retrieve(
                    collection_name=collection,
                    ids=ids[i : i + 256],
                    with_payload=True,
                    with_vectors=with_vectors,
                )
            )
        return pts
    pts = []
    offset = None
    while True:
        batch, offset = client.scroll(
            collection_name=collection,
            scroll_filter=flt,
            limit=256,
            offset=offset,
            with_payload=True,
            with_vectors=with_vectors,
        )
        pts.extend(batch)
        if offset is None:
            break
    return pts


def mem_record(p):
    vec = p.vector if with_vectors_supported(p) else None
    dense_len, bm25 = _dense_and_bm25(vec)
    rec = {
        "id": str(p.id),
        "data": p.payload.get("data"),
        "text_lemmatized": p.payload.get("text_lemmatized"),
        "created_at": p.payload.get("created_at"),
        "updated_at": p.payload.get("updated_at"),
        "hash": p.payload.get("hash"),
        "user_id": p.payload.get("user_id"),
    }
    if "attributed_to" in p.payload:
        rec["attributed_to"] = p.payload.get("attributed_to")
    rec["embedding_dims"] = dense_len
    rec["bm25_entries"] = bm25
    return rec


def with_vectors_supported(p):
    return getattr(p, "vector", None) is not None


def ent_record(p):
    return {
        "id": str(p.id),
        "data": p.payload.get("data"),
        "entity_type": p.payload.get("entity_type"),
        "linked_memory_ids": p.payload.get("linked_memory_ids") or [],
        "user_id": p.payload.get("user_id"),
    }


def copy_history_db(run_key) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    dst = CACHE / "shared_history.db"
    # one shared DB; copy once per invocation (idempotent overwrite)
    if not dst.exists():
        subprocess.run(
            ["docker", "cp", f"{MEM0_CONTAINER}:{HISTORY_DB_IN_CONTAINER}", str(dst)],
            check=True,
        )
    return dst


def ro_conn(db_path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)


def history_rows_for(conn, memory_ids):
    ids = list(memory_ids)
    rows = []
    cols = "id,memory_id,old_memory,new_memory,event,created_at,updated_at,is_deleted,actor_id,role"
    for i in range(0, len(ids), 900):
        chunk = ids[i : i + 900]
        q = f"select {cols} from history where memory_id in ({','.join('?'*len(chunk))})"
        for r in conn.execute(q, chunk):
            rows.append(dict(zip(cols.split(","), r)))
    return rows


def messages_rows_for(conn, user_ids):
    scopes = [f"user_id={u}" for u in user_ids]
    cols = "id,session_scope,role,content,name,created_at"
    q = f"select {cols} from messages where session_scope in ({','.join('?'*len(scopes))})"
    return [dict(zip(cols.split(","), r)) for r in conn.execute(q, scopes)]


def write_jsonl(path: Path, rows):
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main():
    port = read_qdrant_port()
    client = QdrantClient(host="localhost", port=port, timeout=120)
    export_utc = datetime.datetime.now(tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    for run_key, cfg in RUNS.items():
        print(f"\n=== {run_key} ===")
        out = AUDIT / run_key / "dump"
        out.mkdir(parents=True, exist_ok=True)
        results_path = cfg["dir"] / cfg["results"]
        fails = failed_qids(results_path)
        assert len(fails) == cfg["expected_fail"], (
            f"{run_key}: found {len(fails)} top_200 failures, expected {cfg['expected_fail']}: {fails}"
        )

        mem_coll = cfg["mem_collection"]
        ent_coll = cfg["ent_collection"]
        full_mem = client.count(mem_coll, exact=True).count
        full_ent = client.count(ent_coll, exact=True).count

        if cfg["scope"] == "full":
            user_ids = cfg["user_ids"]
        else:
            user_ids = [LME_USER_FMT.format(qid=q) for q in fails]

        # --- memories ---
        mem_points = []
        for uid in user_ids:
            flt = models.Filter(
                must=[models.FieldCondition(key="user_id", match=models.MatchValue(value=uid))]
            )
            mem_points += scroll_points(client, mem_coll, flt=flt, with_vectors=True)
        audited_ids = {str(p.id) for p in mem_points}

        orphan_ids = set()
        if cfg["scope"] == "audited_plus_orphans":
            # all memory ids in the dedicated collection
            all_pts = scroll_points(client, mem_coll, with_vectors=False)
            all_ids = {str(p.id) for p in all_pts}
            hist_db = copy_history_db(run_key)
            with ro_conn(hist_db) as conn:
                run_hist_ids = set()
                ids = list(all_ids)
                for i in range(0, len(ids), 900):
                    chunk = ids[i : i + 900]
                    q = f"select distinct memory_id from history where memory_id in ({','.join('?'*len(chunk))})"
                    run_hist_ids.update(r[0] for r in conn.execute(q, chunk))
            orphan_ids = all_ids - run_hist_ids
            print(f"  collection ids={len(all_ids)} with history={len(run_hist_ids)} orphans={len(orphan_ids)}")
            extra = orphan_ids - audited_ids
            if extra:
                mem_points += scroll_points(client, mem_coll, ids=extra, with_vectors=True)

        memories = [mem_record(p) for p in mem_points]
        for m in memories:
            m["is_orphan_no_history"] = m["id"] in orphan_ids
        memories.sort(key=lambda m: (m["created_at"] or "", m["id"]))
        dumped_mem_ids = {m["id"] for m in memories}

        # --- entities (scoped to the audited user_ids; also any entity linking an orphan) ---
        ent_points = []
        if cfg["shared_collection"] or cfg["scope"] == "full":
            for uid in user_ids:
                flt = models.Filter(
                    must=[models.FieldCondition(key="user_id", match=models.MatchValue(value=uid))]
                )
                ent_points += scroll_points(client, ent_coll, flt=flt)
        else:
            for uid in user_ids:
                flt = models.Filter(
                    must=[models.FieldCondition(key="user_id", match=models.MatchValue(value=uid))]
                )
                ent_points += scroll_points(client, ent_coll, flt=flt)
        entities = [ent_record(p) for p in ent_points]
        # de-dup by id (an entity could be picked up twice)
        entities = list({e["id"]: e for e in entities}.values())
        entities.sort(key=lambda e: (e["data"] or "", e["id"]))

        # --- history + messages (from the read-only copy) ---
        hist_db = copy_history_db(run_key)
        with ro_conn(hist_db) as conn:
            history = history_rows_for(conn, dumped_mem_ids)
            messages = messages_rows_for(conn, user_ids)
        history.sort(key=lambda r: (r["created_at"] or "", r["memory_id"] or "", r["id"]))
        messages.sort(key=lambda r: (r["session_scope"] or "", r["created_at"] or "", r["id"]))

        hist_events = {}
        for r in history:
            hist_events[r["event"]] = hist_events.get(r["event"], 0) + 1

        write_jsonl(out / "memories.jsonl", memories)
        write_jsonl(out / "entities.jsonl", entities)
        write_jsonl(out / "history.jsonl", history)
        write_jsonl(out / "messages.jsonl", messages)

        # --- schema.md ---
        schema = render_schema(
            run_key, cfg, export_utc, user_ids, port,
            counts=dict(
                memories=len(memories), entities=len(entities),
                history=len(history), messages=len(messages),
                orphans=len(orphan_ids), audited_mem=len(audited_ids),
            ),
            full=dict(memories=full_mem, entities=full_ent),
            hist_events=hist_events,
        )
        (out / "schema.md").write_text(schema)
        print(
            f"  memories={len(memories)} entities={len(entities)} "
            f"history={len(history)} {hist_events} messages={len(messages)}"
        )


def render_schema(run_key, cfg, export_utc, user_ids, port, counts, full, hist_events):
    c = cfg["config"]
    uid_block = "\n".join(f"  - `{u}`" for u in user_ids)
    scope_line = (
        "full store for the user_id"
        if cfg["scope"] == "full"
        else "the 12 audited (top_200 FAIL) user_ids + all 104 orphan memories (no history row)"
    )
    ev = ", ".join(f"{k}={v}" for k, v in sorted(hist_events.items())) or "none"
    lines = f"""# {run_key} — store dump schema & counts

Generated by `audit/dump_stores.py` (read-only), export UTC {export_utc}.

## Where each store lives
- Qdrant: container `loubna-mem0-qdrant-1`, volume `loubna-mem0_qdrant_data`, reached at `localhost:{port}`.
  - memories collection: `{cfg['mem_collection']}`{" (shared across runs; filtered by user_id)" if cfg['shared_collection'] else " (dedicated to this run)"}
  - entities collection: `{cfg['ent_collection']}`
- SQLite history + messages: container `{MEM0_CONTAINER}`, volume `{HISTORY_VOLUME}` -> `{HISTORY_DB_IN_CONTAINER}` (shared across runs; filtered to this run).
  Queried read-only against a `docker cp` copy at `audit/.cache/shared_history.db`.
- Mem0 code: ref `{cfg['mem0_ref']}`, commit `{cfg['mem0_commit']}`.
- Config: extraction={c['extraction_llm']}; embedder={c['embedder']}; answerer={c['answerer']}; judge={c['judge']}; forward_timestamp={c['forward_timestamp']}; top_k={c['top_k']}.

## Scope of this dump
{scope_line}.

User id(s):
{uid_block}

## Row counts (this dump)
| file | rows |
|---|---|
| memories.jsonl | {counts['memories']} |
| entities.jsonl | {counts['entities']} |
| history.jsonl | {counts['history']} ({ev}) |
| messages.jsonl | {counts['messages']} |

## Full-store counts (for reference)
| store | full-store rows |
|---|---|
| Qdrant memories ({cfg['mem_collection']}) | {full['memories']} |
| Qdrant entities ({cfg['ent_collection']}) | {full['entities']} |
"""
    if cfg["scope"] == "audited_plus_orphans":
        lines += f"""
Of this dump's memories, {counts['audited_mem']} belong to the 12 audited user_ids and {counts['orphans']} are orphan memories with no history row (field `is_orphan_no_history=true`; some overlap the audited user_ids).
"""
    lines += """
## Fields
### memories.jsonl
- `id` — point id in the memories collection
- `data` — the fact text as stored by Mem0
- `text_lemmatized` — lemmatized words used for BM25
- `created_at` / `updated_at` — timestamps (session date for runC; run date for lmeA)
- `hash` — Mem0 content hash
- `user_id` — owning Mem0 user id
- `attributed_to` — who/what the fact is attributed to (only when Mem0 set it)
- `embedding_dims` — length of the dense vector
- `bm25_entries` — number of sparse BM25 entries (null if none)
- `is_orphan_no_history` — true if the point has no row in the history table (lmeA only)

### entities.jsonl
- `id` — point id in the entities collection
- `data` — entity name/label
- `entity_type` — Mem0's classification (TOPIC / PROPER / QUOTED / IDENTIFIER)
- `linked_memory_ids` — memory ids linked to this entity
- `user_id` — owning Mem0 user id

### history.jsonl (SQLite `history` table)
- `id` — history row id
- `memory_id` — the memory this event is about
- `old_memory` / `new_memory` — fact text before/after (ADD sets new only)
- `event` — ADD / UPDATE / DELETE
- `created_at` / `updated_at` — event timestamps
- `is_deleted` — tombstone flag
- `actor_id` / `role` — actor metadata

### messages.jsonl (SQLite `messages` table)
- `id` — message row id
- `session_scope` — `user_id=<uid>`
- `role` — user / assistant
- `content` — raw message text (bounded recent buffer, ~10 per user; NOT the full haystack)
- `name` — optional speaker name
- `created_at` — message timestamp
"""
    return lines


if __name__ == "__main__":
    sys.exit(main())
