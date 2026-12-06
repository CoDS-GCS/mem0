#!/usr/bin/env python3
"""Build audit/lmeC_audit.json for runs/lme_C_sessiondate_oss120b_60q — read-only.

Labels per (qid,cutoff) use PER-TURN COVERAGE from recorded add records + ranks:
  - map each has_answer source turn to the memories created from its add() pair
    (add_records.session_messages contains the turn content -> memory_ids_created),
  - best rank per turn = min retrieval rank among those memories (None if none retrieved),
  - required turns = all has_answer turns; for knowledge-update, only the turn(s) in the
    latest evidence session (newest value),
  - coverage@k = required turns with best rank <= k / required turns,
  - coverage@k < 100%  -> RANKED_LOW  (failed_operation search),
    coverage@k = 100%  -> ANSWERED_WRONG (failed_operation answer).
Everything is copied from a recorded source; nothing is inferred.
"""
import glob, json, os
from collections import Counter

EXP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(EXP, "runs", "lme_C_sessiondate_oss120b_60q")
OUT = os.path.join(EXP, "audit", "lmeC_audit.json")
KS = [("top_200", 200), ("top_50", 50), ("top_20", 20), ("top_10", 10)]

def results():
    f = sorted(glob.glob(os.path.join(RUN, "longmemeval_results_*.json")))[-1]
    return os.path.basename(f), json.load(open(f))

def is_pass(j): return j in ("PASS", "CORRECT")

FILEFUNC = {
 "add": "benchmarks/longmemeval/run.py:ingest_question -> POST /memories -> mem0/memory/main.py:_add_to_vector_store",
 "maintenance": "mem0/memory/main.py:_update_memory (L2052) / _delete_memory (L2114) — capability exists but v2.2.1 @46c6add7 emitted only ADD this run, so an old value is never superseded",
 "search": "mem0/memory/main.py:_search_vector_store -> mem0/utils/scoring.py:score_and_rank",
 "answer": "benchmarks/longmemeval/run.py:process_question_answerer -> prompts.py:get_answer_generation_prompt -> LLMClient.generate",
 "judge": "benchmarks/longmemeval/run.py (judge) -> prompts.py:JUDGE_PROMPT -> LLMClient.generate",
}
FO = {"RANKED_LOW": "search", "DUPLICATE_OR_CONFLICT": "maintenance", "NOT_RETRIEVED": "search", "ANSWERED_WRONG": "answer",
      "NEVER_STORED": "add", "JUDGED_WRONG": "judge"}

def main():
    rfile, R = results()
    C = {e["question_id"]: e for e in R["evaluations"]}
    order = [e["question_id"] for e in R["evaluations"]]
    fails = {k: [q for q in order if not is_pass((C[q].get("cutoff_results") or {}).get(ck, {}).get("judgment"))]
             for ck, k in KS}
    allf = sorted(set().union(*fails.values()))

    records = {}
    for q in allf:
        e = C[q]
        tr = json.load(open(os.path.join(RUN, "traces", f"{q}.json")))
        qtype = e["question_type"]
        gold = str(e.get("ground_truth_answer")); gl = gold.lower()

        # id -> rank (recorded top-200)
        rank_of = {}
        top = []
        am_ids = {m["memory_id"] for m in tr["answer_memories"]}
        for i, r in enumerate((e.get("retrieval") or {}).get("search_results") or []):
            rank_of[r.get("id")] = i + 1
            top.append({"rank": i + 1, "score": r.get("score"), "id": r.get("id"),
                        "created_at": r.get("created_at"), "text": r.get("memory", ""),
                        "is_answer_mem": r.get("id") in am_ids})

        # text -> created_at for display of answer memories
        am = [{"id": m["memory_id"], "text": m["text"], "created_at": m["created_at"],
               "session_id": m["session_id"], "rank": m["retrieval_rank"],
               "snapshot_line": m["snapshot_line"], "lost_silently": m["lost_silently"],
               "contains_gold": (gl in m["text"].lower()) if gold and gold != "None" else None}
              for m in tr["answer_memories"]]
        am_by_id = {m["id"]: m for m in am}

        # map each has_answer turn -> memories from its add() pair -> best rank
        adds = tr["add_records"]
        turns = []
        for i, t in enumerate(tr["evidence"]["has_answer_turns"]):
            content = t.get("content")
            memids = []
            for a in adds:
                if content in (a.get("session_messages") or []):
                    memids += a.get("memory_ids_created") or []
            memids = list(dict.fromkeys(memids))
            tranks = sorted(rank_of[m] for m in memids if m in rank_of)
            turns.append({
                "ref": f"{t.get('session_id')}#{i+1}", "session_id": t.get("session_id"),
                "session_date": t.get("session_date"), "role": t.get("role"),
                "content": content, "n_mem_created": len(memids),
                "n_mem_retrieved": len(tranks),
                "best_rank": tranks[0] if tranks else None, "mem_ranks": tranks,
            })

        # required turns
        if qtype == "knowledge-update" and turns:
            latest = max(t["session_date"] or "" for t in turns)
            required = [t for t in turns if (t["session_date"] or "") == latest]
            required_rule = f"knowledge-update: latest evidence session only ({latest})"
        else:
            required = turns
            required_rule = "all has_answer turns"
        req_refs = {t["ref"] for t in required}

        # knowledge-update: old value (earlier has_answer turns) vs new value (latest session)
        ku = None
        if qtype == "knowledge-update" and turns:
            new_turns = [t for t in turns if t["ref"] in req_refs]
            old_turns = [t for t in turns if t["ref"] not in req_refs]
            def _mids(ts):
                out = []
                for t in ts:
                    for a in adds:
                        if t["content"] in (a.get("session_messages") or []):
                            out += a.get("memory_ids_created") or []
                return list(dict.fromkeys(out))
            new_ids, old_ids = _mids(new_turns), _mids(old_turns)
            new_gold = [am_by_id[m] for m in new_ids if m in am_by_id and am_by_id[m]["contains_gold"]
                        and am_by_id[m]["rank"] is not None]
            old_val = [am_by_id[m] for m in old_ids if m in am_by_id and not am_by_id[m]["contains_gold"]]
            def _row(m):
                return {"id": m["id"], "created_at": m["created_at"], "rank": m["rank"],
                        "contains_gold": m["contains_gold"], "text": m["text"]}
            ku = {"latest_session": max(t["session_date"] or "" for t in turns),
                  "new_value_memories": [_row(am_by_id[m]) for m in new_ids if m in am_by_id],
                  "old_value_memories": sorted([_row(m) for m in old_val],
                                               key=lambda r: (r["rank"] is None, r["rank"] or 0)),
                  "new_gold_ranks": sorted(m["rank"] for m in new_gold)}

        # per cutoff
        aj = tr["answer_and_judge"]["by_cutoff"]
        per = {}
        for ck, k in KS:
            cr = (e.get("cutoff_results") or {}).get(ck) or {}
            if not cr: continue
            verdict = cr.get("judgment")
            covered = [t for t in required if t["best_rank"] is not None and t["best_rank"] <= k]
            missing = [t for t in required if t not in covered]
            cov_n, cov_d = len(covered), len(required)
            blk = {"k": k, "verdict": verdict,
                   "answer": cr.get("generated_answer"), "judge_reason": cr.get("reason"),
                   "answerer_tokens": aj[ck].get("answerer_tokens"), "answer_ms": aj[ck].get("answer_ms"),
                   "judge_tokens": aj[ck].get("judge_tokens"), "judge_ms": aj[ck].get("judge_ms"),
                   "finish_reason": "not recorded",
                   "coverage": f"{cov_n}/{cov_d}",
                   "coverage_pct": (100.0 * cov_n / cov_d) if cov_d else None,
                   "missing_turns": [{"ref": t["ref"], "session_date": t["session_date"],
                                      "best_rank": t["best_rank"]}
                                     for t in missing],
                   "n_answer_mem": len(am), "conflicting_versions":
                       len([c for c in Counter(m["text"] for m in am).values() if c > 1]) > 0}
            if not is_pass(verdict):
                lab = "ANSWERED_WRONG" if (cov_d and cov_n == cov_d) else "RANKED_LOW"
                # knowledge-update override: a newer gold-bearing value exists, and a non-gold
                # earlier-turn (old-value) memory is within top-k -> stale value never superseded.
                if ku and ku["new_gold_ranks"]:
                    old_within = [m for m in ku["old_value_memories"]
                                  if m["rank"] is not None and m["rank"] <= k]
                    if old_within:
                        lab = "DUPLICATE_OR_CONFLICT"
                        blk["old_value_within_top_k"] = [{"id": m["id"][:8], "rank": m["rank"],
                                                          "created_at": m["created_at"]} for m in old_within]
                        blk["new_value_ranks"] = ku["new_gold_ranks"]
                        blk["old_ranks_above_new"] = min(m["rank"] for m in old_within) < min(ku["new_gold_ranks"])
                blk["label"] = lab
                blk["failed_operation"] = FO[lab]
                blk["failed_operation_filefunc"] = FILEFUNC[FO[lab]]
            per[ck] = blk

        records[q] = {
            "run": "lme_C_sessiondate_oss120b_60q", "question_id": q, "type": qtype,
            "benchmark": "longmemeval", "question": e["question"],
            "question_date": e.get("question_date"), "gold": gold, "user_id": e.get("user_id"),
            "gold_match_rule": "exact gold string, case-insensitive substring of memory text",
            "coverage_rule": ("per-turn: required turns with a memory at rank<=k / required turns; "
                              "<100% -> RANKED_LOW (search), =100% -> ANSWERED_WRONG (answer)"),
            "required_turns_rule": required_rule,
            "cutoffs_failed": [k for ck, k in KS if q in fails[k]],
            "source_turns": tr["evidence"]["has_answer_turns"],
            "has_answer_turns_coverage": turns,
            "required_turns": [t["ref"] for t in required],
            "add_memories": am,
            "n_answer_mem_stored": len(am), "n_answer_mem_retrieved": sum(1 for m in am if m["rank"] is not None),
            "best_answer_mem_rank": min((m["rank"] for m in am if m["rank"] is not None), default=None),
            "retrieval_top200": top, "knowledge_update": ku, "per_cutoff": per, "my_observation": "",
            "sources": {"results_file": rfile, "trace": f"traces/{q}.json",
                        "snapshot_dir": f"store_snapshot/{q}/", "eval_trace": "eval_trace.jsonl.gz",
                        "mem0_trace_note": "mem0_trace.jsonl.gz not committed (311.6 MB); on the VM in the run dir"},
        }
    audit = {"run": "lme_C_sessiondate_oss120b_60q", "results_file": rfile,
             "cutoffs": [k for _, k in KS],
             "failures_by_k": {str(k): sorted(fails[k]) for _, k in KS},
             "distinct_failing_qids": allf, "questions": records}
    json.dump(audit, open(OUT, "w"), ensure_ascii=False, indent=1)
    # concise label summary per (qid,k)
    print("wrote", OUT)
    for q in allf:
        rc = records[q]
        cells = []
        for ck, k in KS:
            b = rc["per_cutoff"].get(ck)
            if b and "label" in b:
                cells.append(f"k{k}:{b['label'][:4]}({b['coverage']})")
        print(f"  {q:16} {rc['type']:26} " + "  ".join(cells))

if __name__ == "__main__":
    main()
