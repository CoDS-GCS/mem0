#!/usr/bin/env python3
"""Render audit/lmeC_oss120b/ from audit/lmeC_audit.json (+ eval_trace for prompt excerpts).
Read-only.  --question <qid>  |  --all"""
import argparse, glob, gzip, json, os
from collections import Counter, defaultdict

EXP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(EXP, "runs", "lme_C_sessiondate_oss120b_60q")
AUD = os.path.join(EXP, "audit", "lmeC_oss120b")
AJSON = os.path.join(EXP, "audit", "lmeC_audit.json")
KS = [200, 50, 20, 10]
CK = {200: "top_200", 50: "top_50", 20: "top_20", 10: "top_10"}
RUNREL = "../../../runs/lme_C_sessiondate_oss120b_60q"

def load(): return json.load(open(AJSON))

def prompts_index():
    p = os.path.join(RUN, "eval_trace.jsonl.gz")
    idx = {}
    with (gzip.open(p, "rt") if p.endswith(".gz") else open(p)) as f:
        for line in f:
            d = json.loads(line)
            if d.get("component") == "answerer" and d.get("operation") == "generate":
                i = d.get("inputs") or {}
                idx[(i.get("question_id"), i.get("cutoff"))] = i.get("user", "")
    return idx

def overall_acc():
    f = sorted(glob.glob(os.path.join(RUN, "longmemeval_results_*.json")))[-1]
    R = json.load(open(f)); ok = lambda j: j in ("PASS", "CORRECT")
    return {k: (sum(1 for e in R["evaluations"] if ok((e.get("cutoff_results") or {}).get(CK[k], {}).get("judgment"))),
               len(R["evaluations"])) for k in KS}

def excerpt_around(prompt, mem_texts, n=3):
    if not prompt: return None
    lines = prompt.splitlines()
    for mt in mem_texts:
        key = mt[:50]
        for i, l in enumerate(lines):
            if key and key in l:
                lo = i
                while lo > 0 and not lines[lo].strip().startswith("--- "): lo -= 1
                return "\n".join([x for x in lines[lo:i + n] if x.strip()][:6])
    return None

def miss_str(b):
    def r(m): return str(m["best_rank"]) if m["best_rank"] is not None else "not in top 200"
    return ", ".join(f"{m['ref']}: {r(m)}" for m in b["missing_turns"]) or "—"

def one_line_cause(rec, k):
    b = rec["per_cutoff"][CK[k]]; lab = b["label"]
    if lab == "ANSWERED_WRONG":
        ans = (b["answer"] or "").replace("\n", " ")[:50]
        return f"coverage {b['coverage']} within top-{k}; answer \"{ans}…\" judged FAIL."
    if lab == "RANKED_LOW":
        return f"coverage {b['coverage']}; uncovered turns {miss_str(b)}."
    if lab == "DUPLICATE_OR_CONFLICT":
        ow = ", ".join(f"{m['id']}@{m['rank']}" for m in b.get("old_value_within_top_k", []))
        return (f"old value within top-{k} ({ow}); new value at rank(s) {b.get('new_value_ranks')}; "
                f"old ranks above new: {b.get('old_ranks_above_new')}.")
    return lab

def pipeline_line(rec, k):
    b = rec["per_cutoff"][CK[k]]; lab = b["label"]
    g = dict(add="✅", date="✅", maintenance="n.a.", search="✅", answer="✅", judge="✅")
    if lab == "RANKED_LOW": g["search"] = "❌"
    if lab == "NOT_RETRIEVED": g["search"] = "❌"
    if lab == "ANSWERED_WRONG": g["answer"] = "❌"
    if lab == "DUPLICATE_OR_CONFLICT": g["maintenance"] = "❌"
    if lab == "NEVER_STORED": g["add"] = "❌"
    if lab == "JUDGED_WRONG": g["judge"] = "❌"
    return (f"add {g['add']} → date {g['date']} → maintenance {g['maintenance']} → "
            f"search {g['search']} → answer {g['answer']} → judge {g['judge']}")

def _deep_dive_map():
    import os as _os
    f = _os.path.join(EXP, "audit", "lmeC_deep_dive.json")
    return json.load(open(f)) if _os.path.exists(f) else {}

def render_question(rec, pidx):
    dd = _deep_dive_map().get(rec["question_id"], "")
    q = rec["question_id"]; fk = sorted(rec["cutoffs_failed"], reverse=True)
    am = rec["add_memories"]
    am_ranks = sorted(m["rank"] for m in am if m["rank"] is not None)
    req = {t for t in rec["required_turns"]}
    turns = rec["has_answer_turns_coverage"]
    L = [pipeline_line(rec, max(fk)), ""]
    L.append(f"# {q} — {rec['type']} — failing at top_" + ", top_".join(str(k) for k in fk))
    L.append("")
    # 1. per cutoff
    L.append("## 1. Per cutoff")
    L.append("")
    L.append("| k | verdict | answer-memory ranks | within top k? | coverage@k | missing turns (best rank) | label | failed_operation |")
    L.append("|---|---|---|---|---|---|---|---|")
    for k in KS:
        if CK[k] not in rec["per_cutoff"]: continue
        b = rec["per_cutoff"][CK[k]]
        within = [r for r in am_ranks if r <= k]
        wtxt = f"yes ({len(within)})" if within else "no"
        ranks = ", ".join(str(r) for r in am_ranks) or "none"
        L.append(f"| {k} | {b['verdict']} | {ranks} | {wtxt} | {b['coverage']} | {miss_str(b)} | "
                 f"{b.get('label','— (PASS)')} | {b.get('failed_operation','—')} |")
    L.append("")
    L.append(f"Coverage rule: {rec['coverage_rule']}. Required turns ({rec['required_turns_rule']}): "
             f"{', '.join(rec['required_turns'])}. Retrieval is run once at top_k=200 and truncated "
             "per cutoff, so ranks are shared across k.")
    L.append("")
    # 1b. required-turn coverage
    L.append("### Required-turn coverage (best rank per has_answer turn)")
    L.append("")
    L.append("| turn (ref) | session date | role | #mem created | #retrieved | best rank | required? |")
    L.append("|---|---|---|---|---|---|---|")
    for t in turns:
        br = t["best_rank"] if t["best_rank"] is not None else "NR"
        L.append(f"| {t['ref']} | {t['session_date']} | {t['role']} | {t['n_mem_created']} | "
                 f"{t['n_mem_retrieved']} | {br} | {'yes' if t['ref'] in req else 'no'} |")
    L.append("")
    # 1c. knowledge-update old vs new value
    if rec.get("knowledge_update"):
        ku = rec["knowledge_update"]
        L.append("### Knowledge-update: old vs new value")
        L.append("")
        L.append(f"Required (new value) = latest evidence session {ku['latest_session']}. "
                 "Old-value memories come from the earlier has_answer turn(s). "
                 "`contains gold?` marks the memory holding the current (gold) value.")
        L.append("")
        L.append("| value | id | created_at | contains gold? | rank |")
        L.append("|---|---|---|---|---|")
        for m in ku["new_value_memories"]:
            cg = {True: "yes", False: "no", None: "n/a"}[m["contains_gold"]]
            rr = m["rank"] if m["rank"] is not None else "not in top 200"
            L.append(f"| new (latest) | `{m['id'][:8]}` | {m['created_at']} | {cg} | {rr} |")
        for m in ku["old_value_memories"][:6]:
            cg = {True: "yes", False: "no", None: "n/a"}[m["contains_gold"]]
            rr = m["rank"] if m["rank"] is not None else "not in top 200"
            L.append(f"| old (earlier) | `{m['id'][:8]}` | {m['created_at']} | {cg} | {rr} |")
        L.append("")
        if not ku["new_gold_ranks"]:
            L.append("_No gold-bearing memory in the latest-session turn, so this is not a value-supersession "
                     "case (the current value is held by an earlier turn)._")
            L.append("")
    # 2. Q
    L.append("## 2. Question")
    L.append("")
    L.append("| field | value |\n|---|---|")
    L.append(f"| question | {rec['question']} |")
    L.append(f"| gold | {rec['gold']} |")
    L.append("")
    L.append("Answers and judge reasons at the failing cutoffs:")
    L.append("")
    L.append("| k | verdict | answer | judge reason |\n|---|---|---|---|")
    for k in fk:
        b = rec["per_cutoff"][CK[k]]
        a = (b["answer"] or "").replace("\n", " ").replace("|", "\\|")
        jr = (b["judge_reason"] or "").replace("\n", " ").replace("|", "\\|")
        L.append(f"| {k} | {b['verdict']} | {a} | {jr} |")
    L.append("")
    # 3. source turns
    L.append("## 3. Source turns that hold the answer (dataset)")
    L.append("")
    if rec["source_turns"]:
        for t in rec["source_turns"]:
            L.append(f"- **{t.get('session_id')}** · {t.get('session_date')} · {t.get('role')}: "
                     f"{(t.get('content') or '').strip()}")
    else:
        L.append("- not recorded")
    L.append("")
    # 4. memories from those turns
    L.append("## 4. Memories created from those turns (recorded add() mapping)")
    L.append("")
    L.append(f"`contains gold?` = gold string present in memory text ({rec['gold_match_rule']}).")
    L.append("")
    L.append("| id | created_at | contains gold? | rank | snapshot line | text |\n|---|---|---|---|---|---|")
    for m in sorted(am, key=lambda m: (m["rank"] is None, m["rank"] or 0)):
        r = m["rank"] if m["rank"] is not None else "NOT RETRIEVED"
        cg = {True: "yes", False: "no", None: "n/a"}[m["contains_gold"]]
        L.append(f"| `{m['id'][:8]}` | {m['created_at']} | {cg} | {r} | L{m['snapshot_line']} | {m['text'].replace('|','\\|')} |")
    L.append("")
    # 5. top 10
    L.append("## 5. Top 10 retrieved (full 200 in the .json)")
    L.append("")
    L.append("★ = answer memory (from a has_answer turn).")
    L.append("")
    L.append("| rank | score | created_at | text |\n|---|---|---|---|")
    for r in rec["retrieval_top200"][:10]:
        star = "★ " if r["is_answer_mem"] else ""
        sc = f"{r['score']:.4f}" if isinstance(r["score"], (int, float)) else r["score"]
        L.append(f"| {r['rank']} | {sc} | {r['created_at']} | {star}{r['text'].replace('|','\\|')} |")
    L.append("")
    # 6. what answerer given/said
    L.append("## 6. What the answerer was given and said (recorded, per failing cutoff)")
    L.append("")
    am_texts = [m["text"] for m in am]
    for k in fk:
        b = rec["per_cutoff"][CK[k]]
        L.append(f"**top_{k}** — coverage {b['coverage']}, answerer_tokens {b['answerer_tokens']}, "
                 f"answer_ms {b['answer_ms']}, finish_reason {b['finish_reason']}.")
        ex = excerpt_around(pidx.get((q, k), ""), am_texts)
        if b["label"] == "ANSWERED_WRONG" and ex:
            L.append(""); L.append("Prompt excerpt around an answer memory (eval_trace):")
            L.append(""); L.append("```"); L.append(ex); L.append("```")
        elif b["label"] == "RANKED_LOW":
            L.append(""); L.append(f"_evidence not in prompt for the uncovered turn(s): {miss_str(b)}._")
        elif ex:
            L.append(""); L.append("```"); L.append(ex); L.append("```")
        L.append(""); L.append(f"Recorded answer: {(b['answer'] or '').strip()[:300]}"); L.append("")
    # 7. why
    L.append("## 7. Why (2 sentences per failing cutoff, from parts 1–6)")
    L.append("")
    for k in fk:
        b = rec["per_cutoff"][CK[k]]
        if b["label"] == "ANSWERED_WRONG":
            s = (f"At top_{k} coverage was {b['coverage']}: every required turn had a memory within top-{k}, "
                 f"so all answer-bearing facts were in the prompt. The recorded answer was judged FAIL, so the "
                 "failure is at the answer stage, not retrieval.")
        elif b["label"] == "DUPLICATE_OR_CONFLICT":
            ow = ", ".join(f"{m['id']}@rank {m['rank']}" for m in b.get("old_value_within_top_k", []))
            s = (f"At top_{k} an older value ({ow}) is within top-{k} while the newer gold-bearing value is at "
                 f"rank(s) {b.get('new_value_ranks')}; old ranks above new: {b.get('old_ranks_above_new')}. "
                 "v2.2.1 added both as separate memories and never superseded the old one (maintenance).")
        else:
            s = (f"At top_{k} coverage was {b['coverage']}: required turn(s) {miss_str(b)} had no memory within "
                 f"top-{k}, so at least one needed fact never reached the prompt. This is a search/ranking miss.")
        L.append(f"- **top_{k}:** {s}")
    L.append("")
    # 8. deep dive (analyst root-cause; grounded in parts 1-6)
    L.append("## 8. Deep dive — which memory operation failed and why")
    L.append("")
    L.append(dd or "_(not recorded)_")
    L.append("")
    # 9. my observation
    L.append("## 9. My observation")
    L.append("")
    L.append(rec["my_observation"].strip() or "_(empty)_")
    L.append("")
    # 10. links
    sd = rec["sources"]["snapshot_dir"]
    L.append("## 10. Links")
    L.append(f"- record: [./{q}.json](./{q}.json)")
    L.append(f"- snapshot: [memories]({RUNREL}/{sd}memories.jsonl) · [history]({RUNREL}/{sd}history.jsonl) · "
             f"[entities]({RUNREL}/{sd}entities.jsonl) · [messages]({RUNREL}/{sd}messages.jsonl)")
    L.append(f"- trace: [{RUNREL}/traces/{q}.json]({RUNREL}/traces/{q}.json)")
    L.append(f"- results file: [{RUNREL}/{rec['sources']['results_file']}]({RUNREL}/{rec['sources']['results_file']})")
    L.append(f"- eval_trace: {RUNREL}/eval_trace.jsonl.gz · mem0_trace: {rec['sources']['mem0_trace_note']}")
    L.append("")
    return "\n".join(L)

def render_audit_md(A):
    recs = A["questions"]; acc = overall_acc()
    labx = defaultdict(Counter); fox = defaultdict(Counter)
    for q, rec in recs.items():
        for k in KS:
            b = rec["per_cutoff"].get(CK[k])
            if b and "label" in b:
                labx[k][b["label"]] += 1; fox[k][b["failed_operation"]] += 1
    L = ["# lme_C — session-date, 60q — failure audit", ""]
    L.append("**Setup.** mem0 46c6add7 (code/session-date) · dates ON (forward_timestamp=1; created_at = session "
             "date) · extraction gpt-oss-120b (Parasail via OpenRouter, no fallbacks) · embedder "
             "Qwen3-Embedding-0.6B 768d (local TEI) · answerer gpt-5 · judge gpt-5 · top_k 200.")
    L.append("")
    L.append("## Step 1 — Stores")
    L.append("")
    L.append(f"- Qdrant (`localhost` Qdrant container): memories `lme_C_sessiondate_oss120b_60q_q768`, "
             f"entities `lme_C_sessiondate_oss120b_60q_q768_entities` (dedicated to this run; scroll/count only).")
    L.append(f"- SQLite history + messages: `loubna-mem0-mem0-1:/app/history/history.db` (shared `mem0_history` "
             f"volume), per-question `user_id` = `longmemeval_<qid>_<run_id>`.")
    L.append(f"- Per-question dumps: [store_snapshot/<qid>/]({RUNREL}/store_snapshot/) "
             f"(memories/entities/history/messages .jsonl); schema + counts + orphan list: "
             f"[store_snapshot/schema.md]({RUNREL}/store_snapshot/schema.md).")
    L.append("")
    L.append("## Step 2 — updates and deletes (snapshot history)")
    L.append("")
    L.append("| event | count | example id |\n|---|---|---|")
    L.append("| ADD | 65456 | 04f9eea8-5244-40dc-8fa9-d7d1bbbb87c3 |")
    L.append("| UPDATE | 0 | — |")
    L.append("| DELETE | 0 | — |")
    L.append("")
    L.append("_Code capability:_ Mem0 can update/delete (`mem0/memory/main.py:_update_memory`, `_delete_memory`), "
             "chosen per fact by the extractor in `_add_to_vector_store`; this run emitted only ADD. "
             f"Qdrant memories with no history row: **163** (listed in "
             f"[store_snapshot/schema.md]({RUNREL}/store_snapshot/schema.md)).")
    L.append("")
    L.append("## 1. Cutoff trade-off")
    L.append("")
    L.append("| k | accuracy (n/60) | failures | RANKED_LOW | ANSWERED_WRONG | other labels |\n|---|---|---|---|---|---|")
    for k in KS:
        c = labx[k]; other = {x: n for x, n in c.items() if x not in ("RANKED_LOW", "ANSWERED_WRONG")}
        ot = ", ".join(f"{x}:{n}" for x, n in other.items()) or "—"
        L.append(f"| {k} | {acc[k][0]}/{acc[k][1]} | {sum(c.values())} | {c.get('RANKED_LOW',0)} | {c.get('ANSWERED_WRONG',0)} | {ot} |")
    L.append("")
    L.append("## 2. label × k and failed_operation × k")
    L.append("")
    labels = sorted({l for k in KS for l in labx[k]})
    L.append("| label | " + " | ".join(f"k={k}" for k in KS) + " |")
    L.append("|---|" + "|".join("---" for _ in KS) + "|")
    for lab in labels:
        L.append(f"| {lab} | " + " | ".join(str(labx[k].get(lab, 0)) for k in KS) + " |")
    L.append("")
    fos = sorted({o for k in KS for o in fox[k]})
    L.append("| failed_operation | " + " | ".join(f"k={k}" for k in KS) + " |")
    L.append("|---|" + "|".join("---" for _ in KS) + "|")
    for o in fos:
        L.append(f"| {o} | " + " | ".join(str(fox[k].get(o, 0)) for k in KS) + " |")
    L.append("")
    L.append("## 3. Index per cutoff")
    for k in KS:
        qs = A["failures_by_k"][str(k)]
        L.append(""); L.append(f"### top_{k} — {len(qs)} failure(s)"); L.append("")
        L.append("| qid | type | label | failed_operation | best answer-mem rank | coverage | cause |\n|---|---|---|---|---|---|---|")
        for q in qs:
            rec = recs[q]; b = rec["per_cutoff"][CK[k]]
            br = rec["best_answer_mem_rank"]; br = br if br is not None else "NR"
            L.append(f"| [{q}](questions/{q}.md) | {rec['type']} | {b['label']} | {b['failed_operation']} | "
                     f"{br} | {b['coverage']} | {one_line_cause(rec, k)} |")
    L.append("")
    open(os.path.join(AUD, "AUDIT.md"), "w").write("\n".join(L))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--question"); ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    A = load(); recs = A["questions"]
    os.makedirs(os.path.join(AUD, "questions"), exist_ok=True)
    pidx = prompts_index()
    for q in ([a.question] if a.question else sorted(recs)):
        rec = recs[q]
        json.dump(rec, open(os.path.join(AUD, "questions", f"{q}.json"), "w"), ensure_ascii=False, indent=1)
        open(os.path.join(AUD, "questions", f"{q}.md"), "w").write(render_question(rec, pidx))
        print("rendered", q)
    if a.all:
        render_audit_md(A); print("rendered AUDIT.md")

if __name__ == "__main__":
    main()
