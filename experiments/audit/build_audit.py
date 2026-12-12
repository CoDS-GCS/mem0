#!/usr/bin/env python3
"""Generate the per-question audit artifacts from audit/audit.json.

RULE: record, don't infer. Every item comes from a recorded source and the
output says which:
  - store dump   audit/<run>/dump/*.jsonl                         (file + line)
  - run records  results file (evaluation index) + eval_trace.jsonl.gz (answerer
                 prompt) + the per-turn add() mapping:
                   runC  -> mem0_trace.jsonl.gz add.request/add.response pairs
                   lmeA  -> bundles_local/luna_vs_oss_retrieval/oss_intermediate.json.gz
                            (built from mem0_trace by extract_trace.py; one add()
                             per user/assistant turn pair, run.py:313-329,451)
  - dataset      question / gold / evidence turns
Retrieval order, ranks and scores are read from the results-file top-200.
Memories are attributed to turns via the recorded add() mapping (ids straight
from the trace, no memory-text matching).

Writes per failure:
  audit/<run>/questions/<qid>.json   full record (whole top-200 included)
  audit/<run>/questions/<qid>.md     8-part read view (top-200 kept in .json)

Run (from experiments/):
  /shared_mnt/loubna/venv-analysis/bin/python audit/build_audit.py [qid ...]
Read-only. No LLM, no store access.
"""

import gzip
import json
import re
import sys
from pathlib import Path

EXPERIMENTS = Path(__file__).resolve().parents[1]
AUDIT = EXPERIMENTS / "audit"
BUNDLE = EXPERIMENTS / "bundles_local" / "luna_vs_oss_retrieval" / "oss_intermediate.json.gz"
EMOJI = {"ok": "✅", "fail": "❌", "na": "n.a."}

RUNS = {
    "runC_locomo": {
        "benchmark": "locomo",
        "dir": EXPERIMENTS / "runs" / "2026-11-14_0302-locomo-conv0-session-date",
        "results": "locomo_results_20261114_060432_repaired.json",
        "eval_trace": "eval_trace.jsonl.gz",
        "mem0_trace": "mem0_trace.jsonl.gz",
        "dataset": EXPERIMENTS / "memory-benchmarks" / "datasets" / "locomo" / "locomo10.json",
        "conv_idx": 0,
    },
    "lmeA_oss120b": {
        "benchmark": "longmemeval",
        "dir": EXPERIMENTS / "runs" / "lme_A_default_oss120b_60q",
        "results": "longmemeval_results_20261118_190008.json",
        "eval_trace": "eval_trace.jsonl.gz",
        "traces": "traces",
        "add_mapping": "bundles_local/luna_vs_oss_retrieval/oss_intermediate.json.gz",
    },
}

_CACHE = {}


def norm(s):
    return re.sub(r"\s+", " ", s or "").strip().lower()


# ---------- loaders (memoized) ----------
def dump_memories(run):
    key = ("mem", run)
    if key not in _CACHE:
        idx = {}
        for i, line in enumerate((AUDIT / run / "dump" / "memories.jsonl").read_text().splitlines(), 1):
            if line.strip():
                r = json.loads(line)
                idx[r["id"]] = (i, r)
        _CACHE[key] = idx
    return _CACHE[key]


def results_index(run_cfg):
    key = ("res", run_cfg["results"])
    if key not in _CACHE:
        d = json.load(open(run_cfg["dir"] / run_cfg["results"]))
        _CACHE[key] = {e["question_id"]: (i, e) for i, e in enumerate(d["evaluations"])}
    return _CACHE[key]


def eval_trace_index(run_cfg):
    key = ("evt", str(run_cfg["dir"]))
    if key in _CACHE:
        return _CACHE[key]
    idx = {}
    path = run_cfg["dir"] / run_cfg.get("eval_trace", "")
    if path.exists():
        with gzip.open(path, "rt") as f:
            for ln, line in enumerate(f, 1):
                r = json.loads(line)
                ins = r.get("inputs")
                if not isinstance(ins, dict) or not ins.get("question_id"):
                    continue
                e = idx.setdefault(ins["question_id"], {"answerer": {}})
                if r["component"] == "answerer" and r["operation"] == "generate":
                    out = r.get("outputs") or {}
                    e["answerer"][ins.get("cutoff")] = {
                        "line": ln, "user": ins.get("user"), "answer": out.get("answer"),
                        "token_usage": out.get("token_usage"), "finish_reason": out.get("finish_reason"),
                    }
    _CACHE[key] = idx
    return idx


def locomo_turns(run_cfg):
    key = ("turns", str(run_cfg["dir"]))
    if key in _CACHE:
        return _CACHE[key]
    conv = json.load(open(run_cfg["dataset"]))[run_cfg["conv_idx"]]["conversation"]
    turns, by_norm = {}, {}
    for k in conv:
        m = re.match(r"session_(\d+)$", k)
        if not m:
            continue
        s = int(m.group(1))
        sd = conv.get(f"session_{s}_date_time", "")
        for t in conv[k]:
            rec = {"ref": t["dia_id"], "session": s, "session_date": sd,
                   "speaker": t.get("speaker"), "text": t.get("text", ""),
                   "image_caption": t.get("blip_caption") or None}
            turns[t["dia_id"]] = rec
            if rec["text"]:
                by_norm[norm(rec["text"])] = rec
    _CACHE[key] = (turns, by_norm)
    return _CACHE[key]


def locomo_add_mapping(run_cfg):
    """mem_id -> {dia_id, session_date, speaker, content, req_line, resp_line}."""
    key = ("addmap", str(run_cfg["dir"]))
    if key in _CACHE:
        return _CACHE[key]
    reqs, resps = {}, {}
    with gzip.open(run_cfg["dir"] / run_cfg["mem0_trace"], "rt") as f:
        for ln, line in enumerate(f, 1):
            r = json.loads(line)
            if r.get("component") != "entry":
                continue
            if r["operation"] == "add.request":
                c = " ".join(m.get("content", "") for m in r["inputs"]["messages"])
                reqs[r["request_id"]] = (ln, c)
            elif r["operation"] == "add.response":
                resps[r["request_id"]] = (ln, r["outputs"].get("results") or [])
    _, by_norm = locomo_turns(run_cfg)
    norm_turns = list(by_norm.items())

    def dia(content):
        nc = norm(content)
        for nt, rec in norm_turns:
            if nt and nt in nc:
                return rec
        return None

    mem2turn = {}
    calls = {}  # rid -> info incl created ids
    for rid, (ln, c) in reqs.items():
        rl, res = resps.get(rid, (None, []))
        trec = dia(c)
        info = {"content": c, "req_line": ln, "resp_line": rl,
                "dia_id": (trec or {}).get("ref", "not recorded"),
                "session_date": (trec or {}).get("session_date"),
                "speaker": (trec or {}).get("speaker"),
                "created": [(m["id"], m.get("memory"), m.get("event")) for m in res]}
        calls[rid] = info
        for m in res:
            mem2turn[m["id"]] = info
    _CACHE[key] = (mem2turn, calls)
    return _CACHE[key]


def lmea_add_mapping():
    """For lmeA: user_id -> [reqs]; mem_id -> req; from the recorded bundle."""
    key = ("lmeadd",)
    if key in _CACHE:
        return _CACHE[key]
    reqs = json.load(gzip.open(BUNDLE, "rt"))["reqs"]
    user2reqs, mem2req = {}, {}
    for rid, r in reqs.items():
        uid = r.get("user_id")
        rec = {"rid": rid, "user_id": uid, "msgs_text": r.get("msgs_text", ""),
               "norm": norm(r.get("msgs_text", "")), "mems": r.get("mems", [])}
        user2reqs.setdefault(uid, []).append(rec)
        for mid, txt in r.get("mems", []):
            mem2req[mid] = rec
    _CACHE[key] = (user2reqs, mem2req)
    return _CACHE[key]


# ---------- gold match ----------
def gold_test(gold, rule):
    typ = rule.get("type", "exact")
    if typ == "exact":
        needle = (gold or "").strip().lower()
        return (lambda t: bool(needle) and needle in (t or "").lower()), \
               f'exact gold string "{gold}", case-insensitive', (gold or "").strip()
    kws = [k.lower() for k in rule["keywords"]]
    mode = rule.get("mode", "any")
    desc = f'key words {rule["keywords"]} ({mode})'
    test = (lambda t: all(k in (t or "").lower() for k in kws)) if mode == "all" \
        else (lambda t: any(k in (t or "").lower() for k in kws))
    needle = max(rule["keywords"], key=len)  # most distinctive keyword for the prompt check
    return test, desc, needle


def mem_fields(run, mid, id_to_rank, contains_gold):
    idx = dump_memories(run)
    ln, rec = idx.get(mid, (None, None))
    return {"id": mid, "text": (rec or {}).get("data"), "created_at": (rec or {}).get("created_at"),
            "contains_gold": contains_gold((rec or {}).get("data")),
            "rank_in_top_200": id_to_rank.get(mid, "NOT RETRIEVED"),
            "dump_line": ln, "in_dump": ln is not None}


# ---------- build one failure ----------
def build_one(fail, run_cfg):
    run = fail["run"]
    qid = fail["qid"]
    res_i, e = results_index(run_cfg)[qid]
    gold = e.get("ground_truth_answer")
    user_id = e.get("user_id")
    sr = e["retrieval"]["search_results"]
    id_to_rank = {r["id"]: i + 1 for i, r in enumerate(sr)}
    contains_gold, gold_desc, needle = gold_test(gold, fail["match_rule"])
    memidx = dump_memories(run)

    gold_ids = {mid for mid, (ln, m) in memidx.items()
                if m.get("user_id") == user_id and contains_gold(m.get("data"))}

    # --- source turns + their created memories ---
    source_turn_ids = set()
    if run_cfg["benchmark"] == "locomo":
        turns, _ = locomo_turns(run_cfg)
        mem2turn, calls = locomo_add_mapping(run_cfg)
        # reverse: dia_id -> created ids
        dia_created = {}
        for info in calls.values():
            if info["dia_id"] != "not recorded":
                dia_created.setdefault(info["dia_id"], info)
        source_turns = []
        for ref in (e.get("evidence") or []):
            for rr in re.split(r"[;,]\s*", ref):
                rr = rr.strip()
                t = turns.get(rr)
                if not t:
                    source_turns.append({"ref": rr, "note": "not recorded in dataset turns", "created": []})
                    continue
                info = dia_created.get(rr)
                created = []
                note = None if info else "add() call not recorded for this turn"
                if info:
                    for mid, mtext, ev in info["created"]:
                        source_turn_ids.add(mid)
                        f = mem_fields(run, mid, id_to_rank, contains_gold)
                        f.update({"event": ev, "add_request_line": info["req_line"], "add_response_line": info["resp_line"]})
                        created.append(f)
                source_turns.append({"ref": t["ref"], "speaker": t["speaker"], "session_date": t["session_date"],
                                     "text": t["text"], "image_caption": t.get("image_caption"),
                                     "note": note, "created": created})
    else:
        source_turns, source_turn_ids = lmea_source_turns(fail, run_cfg, e, user_id, id_to_rank, contains_gold)

    # --- other gold memories (contain gold, not from a source turn) ---
    other_gold = []
    for mid in sorted(gold_ids - source_turn_ids):
        f = mem_fields(run, mid, id_to_rank, contains_gold)
        if run_cfg["benchmark"] == "locomo":
            info = locomo_add_mapping(run_cfg)[0].get(mid)
            f["from_turn"] = (info or {}).get("dia_id", "not recorded")
            f["from_turn_date"] = (info or {}).get("session_date")
            f["add_request_line"] = (info or {}).get("req_line")
            f["add_response_line"] = (info or {}).get("resp_line")
        else:
            req = lmea_add_mapping()[1].get(mid)
            f["from_turn"] = (req or {}).get("msgs_text", "not recorded")[:70] if req else "not recorded"
            f["from_add_request"] = (req or {}).get("rid")
        other_gold.append(f)

    answer_memories_stored = len(gold_ids)
    answer_memories_retrieved = len([1 for mid in gold_ids if mid in id_to_rank])
    g_ranks = [id_to_rank[i] for i in gold_ids if i in id_to_rank]
    best_evidence_rank = min(g_ranks) if g_ranks else None

    retrieved = [{"rank": i + 1, "score": r.get("score"), "created_at": r.get("created_at"),
                  "memory_id": r.get("id"), "text": r.get("memory"),
                  "is_answer_memory": r.get("id") in gold_ids} for i, r in enumerate(sr)]

    # answerer prompt + answer (recorded)
    ans = eval_trace_index(run_cfg).get(qid, {}).get("answerer", {})
    a200 = ans.get(200) or ans.get("top_200")
    if a200 and a200.get("user"):
        u = a200["user"]
        if needle and needle.lower() in u.lower():
            i = u.lower().find(needle.lower())
            prompt_evidence = {"in_prompt": True, "excerpt": u[max(0, i - 160):i + 160], "eval_trace_line": a200["line"]}
        else:
            prompt_evidence = {"in_prompt": False, "needle": needle, "eval_trace_line": a200["line"]}
        recorded_answer, answerer_line = a200.get("answer"), a200["line"]
        token_usage, finish_reason = a200.get("token_usage"), a200.get("finish_reason")
    else:
        prompt_evidence = {"in_prompt": "not recorded" + (" (see linked trace)" if run_cfg["benchmark"] == "longmemeval" else "")}
        recorded_answer, answerer_line, token_usage, finish_reason = None, None, None, None

    def cut(c):
        cr = e["cutoff_results"].get(c, {})
        return {"verdict": cr.get("judgment") or cr.get("verdict"),
                "generated_answer": cr.get("generated_answer") or cr.get("answer"), "reason": cr.get("reason")}
    cutoffs = {c: cut(c) for c in ("top_10", "top_20", "top_50", "top_200")}

    return {
        "run": run, "question_id": qid, "category": fail["category"], "benchmark": run_cfg["benchmark"],
        "question": e["question"], "question_date": e.get("question_date"), "gold": gold, "user_id": user_id,
        "answers_by_cutoff": cutoffs, "evidence_turn_refs": e.get("evidence"),
        "source_turns": source_turns, "other_gold_memories": other_gold, "gold_match_rule": gold_desc,
        "answer_memories_stored": answer_memories_stored, "answer_memories_retrieved": answer_memories_retrieved,
        "retrieval": {"search_query": e["retrieval"].get("search_query"), "n_results": len(sr),
                      "best_evidence_rank": best_evidence_rank, "top_200": retrieved},
        "answerer": {"prompt_evidence": prompt_evidence, "recorded_answer_top_200": recorded_answer,
                     "eval_trace_answerer_line_top_200": answerer_line,
                     "token_usage": token_usage, "finish_reason": finish_reason},
        "label": fail["label"], "failed_operation": fail["failed_operation"],
        "failed_operation_filefunc": fail["failed_operation_filefunc"],
        "secondary_label": fail.get("secondary_label"),
        "secondary_failed_operation": fail.get("secondary_failed_operation"),
        "secondary_filefunc": fail.get("secondary_filefunc"),
        "pipeline": fail["pipeline"], "cause": fail["cause"], "trace_vs_dump": fail.get("trace_vs_dump"),
        "sources": {"results_file": run_cfg["results"], "results_evaluation_index": res_i,
                    "eval_trace_file": run_cfg.get("eval_trace"), "mem0_trace_file": run_cfg.get("mem0_trace"),
                    "add_mapping": run_cfg.get("add_mapping"), "dump_dir": f"audit/{run}/dump/"},
    }


def lmea_source_turns(fail, run_cfg, e, user_id, id_to_rank, contains_gold):
    """lmeA: answer turns from traces/<qid>.json; memories per turn pair from the bundle."""
    run = fail["run"]
    qid = fail["qid"]
    user2reqs, _ = lmea_add_mapping()
    ureqs = user2reqs.get(user_id, [])
    tpath = run_cfg["dir"] / run_cfg["traces"] / f"{qid}.json"
    answer_turns = []
    if tpath.exists():
        answer_turns = json.load(open(tpath)).get("evidence", {}).get("has_answer_turns", [])
    source_turns, seen = [], set()
    for t in answer_turns:
        nt = norm(t.get("content"))
        matched = [r for r in ureqs if nt and nt in r["norm"]]
        created = []
        note = None if matched else "add() record not found for this turn in the bundle"
        for r in matched:
            for mid, mtext in r["mems"]:
                if mid in seen:
                    continue
                seen.add(mid)
                f = mem_fields(run, mid, id_to_rank, contains_gold)
                f["add_request_id"] = r["rid"]
                created.append(f)
        source_turns.append({"ref": t.get("session_id"), "speaker": t.get("role"),
                             "session_date": t.get("session_date"), "text": t.get("content"),
                             "note": note, "created": created})
    if not source_turns:
        source_turns = [{"ref": "not recorded", "note": f"no answer turns in traces/{qid}.json", "created": []}]
    return source_turns, seen


# ---------- render ----------
def pipeline_line(obj):
    p = obj["pipeline"]
    br = obj["retrieval"]["best_evidence_rank"]
    search = f"search {'✅' if p['search']=='ok' else '❌'} (best evidence rank {br if br else 'NR'}/200)"
    answer = "answer ❌ (evidence not in prompt)" if (p["answer"] == "fail" and br is None) else f"answer {EMOJI[p['answer']]}"
    return (f"add {EMOJI[p['add']]} → date {EMOJI[p['date']]} → maintenance {EMOJI[p['maintenance']]} "
            f"→ {search} → {answer} → judge {EMOJI[p['judge']]}")


def cell(s):
    return (str(s) if s is not None else "").replace("\n", " ").replace("|", "\\|")


def mem_row(prefix, m):
    dl = f"L{m['dump_line']}" if m.get("dump_line") else "not in dump"
    return (f"| {prefix} | `{(m['id'] or '?')[:8]}` | {str(m.get('created_at'))[:10]} | "
            f"{'yes' if m['contains_gold'] else 'no'} | {m['rank_in_top_200']} | {dl} | {cell(m['text'])} |")


def render_md(obj, run_cfg):
    qid = obj["question_id"]
    rundir = run_cfg["dir"].name
    r = obj["retrieval"]
    top200 = obj["answers_by_cutoff"]["top_200"]
    is_lme = obj["benchmark"] == "longmemeval"
    L = [pipeline_line(obj), "", f"# {qid} — {obj['category']} — {obj['label']}", ""]
    # Part 2
    L += ["## Question", "| field | value |", "|---|---|", f"| question | {cell(obj['question'])} |"]
    if is_lme and obj["question_date"]:
        L.append(f"| question date | {cell(obj['question_date'])} |")
    L += [f"| gold | {cell(obj['gold'])} |",
          f"| our answer (top_200) | {cell(top200['generated_answer'])} |",
          f"| verdict | {top200['verdict']} |",
          f"| judge reason | {cell(top200['reason'])} |", ""]
    # Part 3
    L.append("## Source turns (dataset)")
    rows = [t for t in obj["source_turns"] if t.get("text") or t.get("note")]
    if not rows:
        L.append("not recorded")
    for t in obj["source_turns"]:
        if t.get("text"):
            L.append(f"- **{t['ref']}** · {t.get('speaker')} · {t.get('session_date')}: \"{cell(t['text'])}\"")
            if t.get("image_caption"):
                L.append(f"    - _[image caption] {t['image_caption']}_")
        elif t.get("note"):
            L.append(f"- **{t['ref']}** — {t['note']}")
    L.append("")
    # Part 4
    L += ["## Memories created from the source turns",
          f"_Attribution from the recorded add() mapping; 'contains gold?' = {obj['gold_match_rule']}._", "",
          "| source turn | id | created_at | contains gold? | rank in top-200 | dump line | text |",
          "|---|---|---|---|---|---|---|"]
    any_row = False
    for t in obj["source_turns"]:
        if t.get("note") and not t.get("created"):
            L.append(f"| {t['ref']} | — | — | — | — | — | {t['note']} |"); any_row = True
        for m in t.get("created", []):
            L.append(mem_row(t["ref"], m)); any_row = True
    if not any_row:
        L.append("| — | — | — | — | — | — | none recorded |")
    L += ["", "### Other memories that contain the gold (not from a source turn)", ""]
    if obj["other_gold_memories"]:
        L += ["| from turn | id | created_at | contains gold? | rank in top-200 | dump line | text |",
              "|---|---|---|---|---|---|---|"]
        for m in obj["other_gold_memories"]:
            L.append(mem_row(cell(m.get("from_turn")), m))
    else:
        L.append("none")
    L += ["", f"**Answer memories (contain gold): stored {obj['answer_memories_stored']}, "
          f"retrieved {obj['answer_memories_retrieved']}** (in the recorded top-200).", ""]
    if is_lme:
        L += ["_LongMemEval ingests one add() per user/assistant turn pair (run.py:313-329,451); "
              "attribution and ids are from bundles_local/luna_vs_oss_retrieval/oss_intermediate.json.gz "
              "(built from mem0_trace by extract_trace.py)._", ""]
    # Part 5
    L += ["## What search returned (recorded top-200)",
          f"- query: {cell(r['search_query'])}",
          f"- best evidence rank: {r['best_evidence_rank'] if r['best_evidence_rank'] else 'NR (no answer-memory in top-200)'}",
          f"- full 200 in [./{qid}.json](./{qid}.json); ★ = answer memory (contains gold)", "",
          "| rank | score | created_at | text |", "|---|---|---|---|"]
    for x in r["top_200"][:10]:
        star = "★ " if x["is_answer_memory"] else ""
        sc = f"{x['score']:.4f}" if isinstance(x["score"], (int, float)) else cell(x["score"])
        L.append(f"| {star}{x['rank']} | {sc} | {str(x['created_at'])[:10]} | {cell(x['text'])} |")
    L.append("")
    # Part 6
    L.append("## What the answerer was given and said (recorded)")
    pe = obj["answerer"]["prompt_evidence"]
    br = r["best_evidence_rank"]
    etl = pe.get("eval_trace_line")
    if br:
        L.append(f"- an answer memory is in the top-200 (rank {br}), so it was in the answerer prompt.")
        if pe.get("in_prompt") is True:
            L.append(f"  > …{cell(pe['excerpt'])}… _(gold in recorded prompt, eval_trace line {etl})_")
        elif pe.get("in_prompt") is False:
            L.append(f"  - the gold string \"{pe['needle']}\" is not verbatim in the recorded prompt (eval_trace line {etl}).")
    else:
        L.append("- **no answer memory in the top-200**, so the answer-bearing fact was not in the answerer prompt.")
        if pe.get("in_prompt") is False:
            L.append(f"  - the gold string \"{pe['needle']}\" is absent from the recorded prompt (eval_trace line {etl}).")
        elif pe.get("in_prompt") is True:
            L.append(f"  - a match-rule keyword appears in the prompt but not in an answer-bearing memory (eval_trace line {etl}).")
        elif pe.get("in_prompt") not in (True, False):
            L.append(f"  - prompt: {pe.get('in_prompt')}")
    raw = obj["answerer"]["recorded_answer_top_200"]
    if raw and "ANSWER:" in raw:
        shown, tail = raw[raw.rfind("ANSWER:") + 7:].strip(), " (full chain-of-thought in .json)"
    elif raw:
        shown, tail = raw[:300], ("" if len(raw) <= 300 else " …(full in .json)")
    else:
        shown, tail = None, ""
    L.append(f"- recorded answer: {cell(shown) or '(empty)' if raw is not None else 'not recorded (see results file / linked trace)'}{tail}")
    tu = obj["answerer"].get("token_usage")
    if tu:
        L.append(f"- recorded token usage: prompt {tu.get('prompt_tokens')} / completion {tu.get('completion_tokens')} / "
                 f"total {tu.get('total_tokens')} · finish_reason: {obj['answerer'].get('finish_reason') if obj['answerer'].get('finish_reason') is not None else 'not recorded'}")
    L.append("")
    # Part 7
    L += ["## Label", f"**{obj['label']}** · failed_operation **{obj['failed_operation']}** · `{obj['failed_operation_filefunc']}`"]
    if obj.get("secondary_label"):
        sfx = f" · `{obj['secondary_filefunc']}`" if obj.get("secondary_filefunc") else ""
        L.append(f"_Secondary label:_ **{obj['secondary_label']}** · failed_operation **{obj.get('secondary_failed_operation')}**{sfx}")
    L += ["", obj["cause"]]
    if obj.get("trace_vs_dump"):
        L += ["", f"_Sources disagree:_ {obj['trace_vs_dump']}"]
    L.append("")
    # Part 8
    s = obj["sources"]
    L += ["## Links", f"- record: [./{qid}.json](./{qid}.json)",
          "- dump: [memories](../dump/memories.jsonl) · [entities](../dump/entities.jsonl) · [history](../dump/history.jsonl) · [messages](../dump/messages.jsonl) · [schema](../dump/schema.md)",
          f"- results file (evaluation #{s['results_evaluation_index']}): [../../../runs/{rundir}/{s['results_file']}](../../../runs/{rundir}/{s['results_file']})"]
    if obj["answerer"]["eval_trace_answerer_line_top_200"]:
        L.append(f"- eval_trace: ../../../runs/{rundir}/{s['eval_trace_file']} (answerer top_200 at line {obj['answerer']['eval_trace_answerer_line_top_200']})")
    if not is_lme:
        L.append(f"- mem0_trace: ../../../runs/{rundir}/{s['mem0_trace_file']} (add.request/response lines in the .json)")
    else:
        L.append(f"- add() mapping: {s['add_mapping']}")
        if (run_cfg["dir"] / "traces" / f"{qid}.json").exists():
            L.append(f"- trace: [../../../runs/{rundir}/traces/{qid}.json](../../../runs/{rundir}/traces/{qid}.json)")
    L += [f"- run README: [../../../runs/{rundir}/README.md](../../../runs/{rundir}/README.md)", ""]
    return "\n".join(L)


def main():
    only = set(sys.argv[1:])
    spec = json.load(open(AUDIT / "audit.json"))
    for fail in spec["failures"]:
        if only and fail["qid"] not in only:
            continue
        run_cfg = RUNS[fail["run"]]
        obj = build_one(fail, run_cfg)
        qdir = AUDIT / fail["run"] / "questions"
        qdir.mkdir(parents=True, exist_ok=True)
        (qdir / f"{fail['qid']}.json").write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")
        (qdir / f"{fail['qid']}.md").write_text(render_md(obj, run_cfg))
        print(f"wrote {fail['run']}/{fail['qid']}  label={fail['label']} best_rank={obj['retrieval']['best_evidence_rank']} "
              f"gold_stored={obj['answer_memories_stored']} gold_retrieved={obj['answer_memories_retrieved']}")


if __name__ == "__main__":
    main()
