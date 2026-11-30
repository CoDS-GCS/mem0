#!/usr/bin/env python3
"""
build_question_traces.py — per-question trace files for the "disagreement" questions,
one JSON per run per question, plus a "Disagreement questions (traces)" section appended
to each run's README.

A disagreement question is one of the 60 shared question_ids that at least one of the
four runs gets wrong at top_200. The four runs are our two (Luna, GPT-OSS-120B) and Mem0's
two published OSS runs (parasail GPT-OSS-120B, GPT-5). Each question is put in exactly one
group:
  ours_wrong_mem0_right : both our runs FAIL, both Mem0 runs PASS
  ours_wrong_mem0_split : both our runs FAIL, Mem0 runs disagree
  all_wrong             : all four FAIL
  ours_disagree         : exactly one of our two runs PASS
  only_ours_right       : both our runs PASS, >=1 Mem0 run FAIL

Everything is read from the run's own files (longmemeval_results_*.json, eval_trace.jsonl[.gz],
mem0_trace.jsonl[.gz]), the two Mem0 published files, and the dataset. No existing run file is
modified; only <run>/traces/<qid>.json and an appended README section are written.

The ingestion / evidence / search accounting reuses the exact definitions of
diagnose_failures.py and analyze_silent_losses.py (evidence memory = a memory from an add
whose messages include a has_answer turn; silent loss = in the insert batch but absent from
add.response).

Facts only; no interpretation.

Usage:
    python scripts/build_question_traces.py
"""
from __future__ import annotations
import glob
import gzip
import json
import os
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)
PUB = os.path.join(EXP, "memory-benchmarks", "results", "oss")
DATASET = os.path.join(EXP, "data", "longmemeval_s_cleaned.json")
LUNA = os.path.join(EXP, "runs", "lme_A_default_gpt6luna_60q")
OSS = os.path.join(EXP, "runs", "lme_A_default_oss120b_60q")
PUB120B = os.path.join(PUB, "longmemeval_parasail_120b.json")
PUBGPT5 = os.path.join(PUB, "longmemeval_gpt5.json")
CUTS = ["top_200", "top_50", "top_20", "top_10"]

README_MARKER = "## Disagreement questions (traces)"


# ----------------------------------------------------------------------------- io helpers
def opener(p):
    return gzip.open(p, "rt") if p.endswith(".gz") else open(p)


def find_file(run_dir, names):
    for n in names:
        p = os.path.join(run_dir, n)
        if os.path.exists(p):
            return p
    return None


def trace_path(run_dir):
    return find_file(run_dir, ("mem0_trace.jsonl", "mem0_trace.jsonl.gz"))


def eval_path(run_dir):
    return find_file(run_dir, ("eval_trace.jsonl", "eval_trace.jsonl.gz"))


def unified(run_dir):
    f = sorted(glob.glob(os.path.join(run_dir, "longmemeval_results_*.json")))[-1]
    return json.load(open(f))


def qid_from_uid(uid):
    s = uid[len("longmemeval_"):] if uid.startswith("longmemeval_") else uid
    return s.rsplit("_", 1)[0]


def verdict(e, cut):
    r = (e.get("cutoff_results") or {}).get(cut)
    if not r:
        return None
    return r.get("judgment")


def pub_index(path):
    """qid -> eval that actually carries cutoff_results.top_200 (file stores dupes)."""
    d = json.load(open(path))
    idx = {}
    for e in d["evaluations"]:
        if (e.get("cutoff_results") or {}).get("top_200"):
            idx.setdefault(e["question_id"], e)
    return idx


# ------------------------------------------------------------------- dataset / evidence
def dataset_index(ds_path):
    """question_id -> dataset fields we need (content index + evidence sessions + turns)."""
    ds = json.load(open(ds_path))
    byq = {}
    for q in ds:
        ans = set(q["answer_session_ids"])
        date_by_sid = dict(zip(q["haystack_session_ids"], q["haystack_dates"]))
        # content -> (session_id, is_evidence_session, has_answer)
        cidx = {}
        # evidence has_answer turns: text per evidence session
        ev_turns = []  # {session_id, date, role, content}
        for sid, sess in zip(q["haystack_session_ids"], q["haystack_sessions"]):
            for t in sess:
                c = t.get("content")
                if c and c not in cidx:
                    cidx[c] = (sid, sid in ans, bool(t.get("has_answer")))
                if sid in ans and t.get("has_answer"):
                    ev_turns.append({
                        "session_id": sid,
                        "session_date": date_by_sid.get(sid),
                        "role": t.get("role"),
                        "content": c,
                    })
        byq[q["question_id"]] = {
            "cidx": cidx,
            "type": q["question_type"],
            "evidence_sessions": [{"session_id": sid, "session_date": date_by_sid.get(sid)}
                                  for sid in q["answer_session_ids"]],
            "has_answer_turns": ev_turns,
        }
    return byq


# ------------------------------------------------------------------ mem0 trace: ingestion
def ingestion_map(trace, dsidx):
    """
    Single pass over the mem0 trace. Returns:
      mem_by_q[qid] -> list of {memory_id, text, created_at, session_id,
                                is_evidence_session, has_answer_add, lost_silently}
      evmem_by_q[qid] -> set of memory_ids that count as evidence memories
                         (same definition as diagnose_failures: memory from an add whose
                          messages include a has_answer turn)
    Only adds that produced an add.response (HTTP 200) are counted; adds that 500'd have no
    response and were retried, so they are not treated as silent losses (matches
    analyze_silent_losses.py).
    """
    req_msgs = {}            # rid -> [content, ...]
    first_batch = {}         # rid -> [{id, user_id, data, created_at}, ...]
    seen_insert = set()
    stored_ids = defaultdict(set)   # rid -> {stored id, ...}

    with opener(trace) as f:
        for line in f:
            d = json.loads(line)
            rid = d.get("request_id")
            c = d.get("component")
            o = d.get("operation")
            if c == "entry" and o == "add.request":
                msgs = (d.get("inputs") or {}).get("messages") or []
                req_msgs[rid] = [m.get("content") for m in msgs if isinstance(m, dict)]
            elif c == "vector_store" and o == "insert":
                if rid not in seen_insert:
                    seen_insert.add(rid)
                    ins = d.get("inputs") or {}
                    ids = ins.get("ids") or []
                    pls = ins.get("payloads") or []
                    first_batch[rid] = [
                        {"id": (ids[i] if i < len(ids) else None),
                         "user_id": (pls[i] or {}).get("user_id"),
                         "data": (pls[i] or {}).get("data"),
                         "created_at": (pls[i] or {}).get("created_at")}
                        for i in range(max(len(ids), len(pls)))
                    ]
            elif c == "entry" and o == "add.response":
                for r in (d.get("outputs") or {}).get("results") or []:
                    if r.get("id"):
                        stored_ids[rid].add(r["id"])

    mem_by_q = defaultdict(list)
    evmem_by_q = defaultdict(set)
    for rid, batch in first_batch.items():
        if rid not in stored_ids:
            continue  # no add.response => 500 add (retried); skip
        sids = stored_ids[rid]
        msgs = req_msgs.get(rid, [])
        for p in batch:
            mid = p.get("id")
            if not mid:
                continue
            qid = qid_from_uid(p.get("user_id") or "")
            meta = dsidx.get(qid)
            session_id = None
            is_ev_session = False
            has_answer_add = False
            if meta:
                hits = [meta["cidx"].get(c) for c in msgs if meta["cidx"].get(c)]
                if hits:
                    session_id = hits[0][0]
                    is_ev_session = any(h[1] for h in hits)
                    has_answer_add = any(h[2] for h in hits)
            lost = mid not in sids
            mem_by_q[qid].append({
                "memory_id": mid,
                "text": p.get("data") or "",
                "created_at": p.get("created_at"),
                "session_id": session_id,
                "is_evidence_session": is_ev_session,
                "has_answer_add": has_answer_add,
                "lost_silently": lost,
            })
            if has_answer_add:
                evmem_by_q[qid].add(mid)
    return mem_by_q, evmem_by_q


# ------------------------------------------------------------------- eval trace: cost
def cost_map(evalt):
    """question_id -> {answerer_tokens, judge_tokens, answer_ms, search_ms}."""
    per = defaultdict(lambda: {"answerer_tokens": 0, "judge_tokens": 0,
                               "answer_ms": 0.0, "search_ms": 0.0})
    with opener(evalt) as f:
        for line in f:
            d = json.loads(line)
            c = d.get("component")
            o = d.get("operation")
            qid = (d.get("inputs") or {}).get("question_id")
            if not qid:
                continue
            tu = (d.get("outputs") or {}).get("token_usage") or {}
            if c == "answerer" and o == "generate":
                per[qid]["answerer_tokens"] += tu.get("total_tokens", 0) or 0
                per[qid]["answer_ms"] += d.get("duration_ms") or 0
            elif c == "judge" and o == "generate":
                per[qid]["judge_tokens"] += tu.get("total_tokens", 0) or 0
            elif c == "mem0_client" and o == "search":
                per[qid]["search_ms"] = d.get("duration_ms") or 0
    return per


# ------------------------------------------------------------------- group selection
def select_groups(luna_u, oss_u, p120, pg5):
    luna_m = {e["question_id"]: e for e in luna_u["evaluations"]}
    oss_m = {e["question_id"]: e for e in oss_u["evaluations"]}
    order = [e["question_id"] for e in luna_u["evaluations"]]
    group_of = {}
    for qid in order:
        lu = verdict(luna_m[qid], "top_200") == "PASS"
        os_ = verdict(oss_m.get(qid, {}), "top_200") == "PASS"
        p1 = verdict(p120.get(qid, {}), "top_200") == "PASS"
        p5 = verdict(pg5.get(qid, {}), "top_200") == "PASS"
        if lu and os_ and p1 and p5:
            continue  # all four right -> not a disagreement question
        if not lu and not os_ and p1 and p5:
            g = "ours_wrong_mem0_right"
        elif not lu and not os_ and (p1 != p5):
            g = "ours_wrong_mem0_split"
        elif not lu and not os_ and not p1 and not p5:
            g = "all_wrong"
        elif lu != os_:
            g = "ours_disagree"
        elif lu and os_ and not (p1 and p5):
            g = "only_ours_right"
        else:
            g = "UNCLASSIFIED"
        group_of[qid] = g
    return order, group_of


# ------------------------------------------------------------------- per-question record
def build_record(run_name, qid, group, this_u_m, luna_m, oss_m, p120, pg5,
                 dsidx, mem_by_q, evmem_by_q, costs, repaired_ids):
    e = this_u_m[qid]
    meta = dsidx.get(qid, {})

    # --- verdicts ---
    verdicts = {
        "four_runs_top_200": {
            "luna": verdict(luna_m.get(qid, {}), "top_200"),
            "gpt_oss_120b": verdict(oss_m.get(qid, {}), "top_200"),
            "mem0_pub_120b": verdict(p120.get(qid, {}), "top_200"),
            "mem0_pub_gpt5": verdict(pg5.get(qid, {}), "top_200"),
        },
        "this_run_by_cutoff": {c: verdict(e, c) for c in CUTS},
    }

    # --- evidence ---
    evidence = {
        "evidence_sessions": meta.get("evidence_sessions", []),
        "has_answer_turns": meta.get("has_answer_turns", []),
    }

    # --- ingestion (memories from evidence sessions) ---
    ev_mems = [m for m in mem_by_q.get(qid, []) if m["is_evidence_session"]]
    ev_mems = sorted(ev_mems, key=lambda m: (m["session_id"] or "", m["created_at"] or ""))
    ingestion = {
        "n_memories_from_evidence_sessions": len(ev_mems),
        "n_lost_silently": sum(1 for m in ev_mems if m["lost_silently"]),
        "memories": [{
            "text": m["text"],
            "created_at": m["created_at"],
            "session_id": m["session_id"],
            "has_answer_add": m["has_answer_add"],
            "lost_silently": m["lost_silently"],
        } for m in ev_mems],
    }

    # --- search (top 200) ---
    evset = evmem_by_q.get(qid, set())
    results = e["retrieval"]["search_results"]
    search_rows = []
    first_ev_rank = None
    n_ev_in_top200 = 0
    for i, r in enumerate(results):
        is_ev = r.get("id") in evset
        if is_ev:
            n_ev_in_top200 += 1
            if first_ev_rank is None:
                first_ev_rank = i + 1
        search_rows.append({
            "rank": i + 1,
            "score": r.get("score"),
            "text": r.get("memory", ""),
            "created_at": r.get("created_at"),
            "is_evidence": is_ev,
        })
    search = {
        "n_results": len(results),
        "n_evidence_memories_in_top_200": n_ev_in_top200,
        "first_evidence_rank": first_ev_rank,
        "results": search_rows,
    }

    # --- answer and judge ---
    def cutoff_block(ev, cut):
        r = (ev.get("cutoff_results") or {}).get(cut) or {}
        return {"verdict": r.get("judgment"),
                "answer": r.get("generated_answer"),
                "reason": r.get("reason")}
    answer_and_judge = {
        "this_run_by_cutoff": {c: cutoff_block(e, c) for c in CUTS},
        "mem0_pub_120b_top_200_answer": (p120.get(qid, {}).get("cutoff_results", {})
                                         .get("top_200", {}).get("generated_answer")),
        "mem0_pub_gpt5_top_200_answer": (pg5.get(qid, {}).get("cutoff_results", {})
                                         .get("top_200", {}).get("generated_answer")),
    }

    # --- cost ---
    if qid in repaired_ids:
        cost = {
            "recorded": False,
            "reason": ("answer+judge were refilled after the run for this question (its GPT-5 "
                       "step failed mid-run on OpenAI credits); the refill was not captured in "
                       "eval_trace, so answerer/judge tokens are not recorded. See "
                       "metadata.repair_note in longmemeval_results_*.json."),
            "answerer_tokens": "not recorded",
            "judge_tokens": "not recorded",
            "answer_ms": "not recorded",
            "search_ms": "not recorded",
        }
    else:
        c = costs.get(qid)
        if c is None:
            cost = {"recorded": False,
                    "reason": "no answerer/judge/search record for this question_id in eval_trace",
                    "answerer_tokens": "not recorded", "judge_tokens": "not recorded",
                    "answer_ms": "not recorded", "search_ms": "not recorded"}
        else:
            cost = {
                "recorded": True,
                "answerer_tokens": c["answerer_tokens"],
                "judge_tokens": c["judge_tokens"],
                "answer_ms": round(c["answer_ms"], 1),
                "search_ms": round(c["search_ms"], 1),
            }

    return {
        "question": {
            "question_id": qid,
            "question_type": e["question_type"],
            "question": e["question"],
            "question_date": e.get("question_date"),
            "gold_answer": str(e["ground_truth_answer"]),
            "group": group,
        },
        "verdicts": verdicts,
        "evidence": evidence,
        "ingestion": ingestion,
        "search": search,
        "answer_and_judge": answer_and_judge,
        "cost": cost,
    }


# ------------------------------------------------------------------- README section
def readme_section(run_label, order, group_of, records):
    """records: qid -> record dict for this run."""
    lines = [README_MARKER, "",
             f"The {len(group_of)} shared question_ids that at least one of the four runs "
             "(Luna, GPT-OSS-120B, Mem0 published 120B, Mem0 published GPT-5) gets wrong at "
             "top_200. Groups: `ours_wrong_mem0_right`, `ours_wrong_mem0_split`, `all_wrong`, "
             "`ours_disagree`, `only_ours_right`. One trace per question in "
             f"[`traces/`](traces/) for this run ({run_label}). Facts only.", "",
             "| question_id | type | group | our verdict (top_200) | Mem0 120B | Mem0 GPT-5 | "
             "evidence mem created / in top_200 | first evidence rank | trace |",
             "|---|---|---|---|---|---|---|---|---|"]
    for qid in order:
        if qid not in group_of:
            continue
        rec = records[qid]
        v = rec["verdicts"]["four_runs_top_200"]
        this = rec["verdicts"]["this_run_by_cutoff"]["top_200"]
        ing = rec["ingestion"]
        sr = rec["search"]
        created = ing["n_memories_from_evidence_sessions"]
        in200 = sr["n_evidence_memories_in_top_200"]
        fer = sr["first_evidence_rank"]
        lines.append(
            f"| `{qid}` | {rec['question']['question_type']} | {group_of[qid]} | "
            f"{this} | {v['mem0_pub_120b']} | {v['mem0_pub_gpt5']} | "
            f"{created} / {in200} | {fer if fer is not None else '—'} | "
            f"[traces/{qid}.json](traces/{qid}.json) |")
    lines.append("")
    return "\n".join(lines)


def append_readme(run_dir, section):
    path = os.path.join(run_dir, "README.md")
    text = open(path).read()
    idx = text.find(README_MARKER)
    if idx != -1:
        text = text[:idx].rstrip() + "\n"
    else:
        text = text.rstrip() + "\n"
    text = text + "\n" + section + "\n"
    open(path, "w").write(text)


# ------------------------------------------------------------------- main
def main():
    dsidx = dataset_index(DATASET)
    luna_u = unified(LUNA)
    oss_u = unified(OSS)
    p120 = pub_index(PUB120B)
    pg5 = pub_index(PUBGPT5)
    luna_m = {e["question_id"]: e for e in luna_u["evaluations"]}
    oss_m = {e["question_id"]: e for e in oss_u["evaluations"]}

    order, group_of = select_groups(luna_u, oss_u, p120, pg5)
    from collections import Counter
    counts = Counter(group_of.values())
    print(f"selected {len(group_of)} disagreement questions:")
    for g in ["ours_wrong_mem0_right", "ours_wrong_mem0_split", "all_wrong",
              "ours_disagree", "only_ours_right"]:
        ids = [q for q in order if group_of.get(q) == g]
        print(f"  {g:24} {counts.get(g, 0):2}  {ids}")

    # Luna repaired question_ids, for the cost "not recorded" note
    import re
    luna_repaired = set()
    m = re.search(r"repaired_question_ids=\[([^\]]*)\]", luna_u["metadata"].get("repair_note", ""))
    if m:
        luna_repaired = set(x.strip().strip("'\"") for x in m.group(1).split(",") if x.strip())

    runs = [
        ("lme_A_default_gpt6luna_60q", LUNA, luna_u, luna_m, luna_repaired),
        ("lme_A_default_oss120b_60q", OSS, oss_u, oss_m, set()),
    ]
    for run_name, run_dir, this_u, this_m, repaired in runs:
        print(f"\n=== {run_name}: reading traces ...")
        mem_by_q, evmem_by_q = ingestion_map(trace_path(run_dir), dsidx)
        costs = cost_map(eval_path(run_dir))
        tdir = os.path.join(run_dir, "traces")
        os.makedirs(tdir, exist_ok=True)
        records = {}
        for qid in order:
            if qid not in group_of:
                continue
            rec = build_record(run_name, qid, group_of[qid], this_m, luna_m, oss_m,
                                p120, pg5, dsidx, mem_by_q, evmem_by_q, costs, repaired)
            records[qid] = rec
            json.dump(rec, open(os.path.join(tdir, f"{qid}.json"), "w"),
                      indent=2, ensure_ascii=False)
        section = readme_section(run_name, order, group_of, records)
        append_readme(run_dir, section)
        print(f"wrote {len(records)} traces to {tdir} and README section")


if __name__ == "__main__":
    main()
