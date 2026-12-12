#!/usr/bin/env python3
"""Generate the audit index pages from audit/audit.json + the generated
question records + the store dump. Never typed by hand.

Writes:
  audit/<run>/AUDIT.md   setup line, Step-2 update/delete table + code-capability
                         line, label and failed_operation counts, and the index
                         (qid | category | label | failed_operation | best evidence
                          rank | answer memories retrieved/stored | one-line cause)
  audit/AUDIT.md         label x run, failed_operation x run, ADD/UPDATE/DELETE per
                         run, links to each run

Scope: runs present in audit.json (Run C only in this pass). lmeA is excluded.
Run (from experiments/):
  /shared_mnt/loubna/venv-analysis/bin/python audit/build_index.py
Read-only.
"""

import collections
import json
from pathlib import Path

EXPERIMENTS = Path(__file__).resolve().parents[1]
AUDIT = EXPERIMENTS / "audit"

# recorded setup per run (manifest.json / dump schema.md)
SETUP = {
    "runC_locomo": {
        "title": "Run C — LoCoMo conv0, session-date",
        "run_dir": "2026-11-14_0302-locomo-conv0-session-date",
        "mem0_commit": "46c6add (code/session-date)",
        "extraction": "gpt-4o-mini", "embedder": "text-embedding-3-small",
        "dates": "session dates ON (forward_timestamp=1; created_at = session datetime)",
        "answerer": "gpt-5", "judge": "gpt-5", "top_k": 200,
    },
}
# mem0 update/delete capability (code, separate from what happened in the run)
CAPABILITY = ("Mem0 **can** update and delete: `mem0/memory/main.py:_update_memory` (L2052) and "
              "`_delete_memory` (L2114), chosen per fact by the extractor inside "
              "`_add_to_vector_store` (ADD/UPDATE/DELETE/NONE). In this run the extractor emitted only ADD.")


def load_failures():
    return json.load(open(AUDIT / "audit.json"))["failures"]


def load_q(run, qid):
    return json.load(open(AUDIT / run / "questions" / f"{qid}.json"))


def history_counts(run):
    rows = [json.loads(l) for l in (AUDIT / run / "dump" / "history.jsonl").read_text().splitlines() if l.strip()]
    ev = collections.Counter(r["event"] for r in rows)
    ex = {}
    for r in rows:
        ex.setdefault(r["event"], r["id"])
    return ev, ex, len(rows)


def rank_str(v):
    return str(v) if isinstance(v, int) else "NR"


def cell(s):
    return (str(s) if s is not None else "").replace("\n", " ").replace("|", "\\|")


def per_run_md(run, fails):
    s = SETUP[run]
    ev, ex, total = history_counts(run)
    labels = collections.Counter(f["label"] for f in fails)
    ops = collections.Counter(f["failed_operation"] for f in fails)
    L = [f"# {s['title']} — audit", "",
         f"**Setup.** mem0 {s['mem0_commit']} · extraction {s['extraction']} · embedder {s['embedder']} · "
         f"{s['dates']} · answerer {s['answerer']} · judge {s['judge']} · top_k {s['top_k']}. "
         f"Store dump: [dump/schema.md](dump/schema.md).", "",
         f"Failures audited: **{len(fails)}** (all top_200 FAIL for this run).", "",
         "## Step 2 — updates and deletes (history.jsonl)", "",
         "| event | count | example record id |", "|---|---|---|"]
    for e in ("ADD", "UPDATE", "DELETE"):
        L.append(f"| {e} | {ev.get(e, 0)} | {ex.get(e, '—')} |")
    L += [f"| **total** | **{total}** | |", "",
          f"_Code capability:_ {CAPABILITY}", "",
          "## Counts", "",
          "| label | n |", "|---|---|"]
    for lab, n in labels.most_common():
        L.append(f"| {lab} | {n} |")
    L += ["", "| failed_operation | n |", "|---|---|"]
    for op, n in ops.most_common():
        L.append(f"| {op} | {n} |")
    sec = [f for f in fails if f.get("secondary_label")]
    if sec:
        L += ["", "**Secondary labels** (primary counted above; listed, not double-counted): "
              + "; ".join(f"{f['qid']} → {f['secondary_label']} ({f['secondary_failed_operation']})" for f in sec) + "."]
    L += ["", "## Index", "",
          "| qid | category | label | failed_operation | best evidence rank | answer mem retrieved/stored | cause |",
          "|---|---|---|---|---|---|---|"]
    for f in fails:
        o = load_q(run, f["qid"])
        br = rank_str(o["retrieval"]["best_evidence_rank"])
        rs = f"{o['answer_memories_retrieved']}/{o['answer_memories_stored']}"
        L.append(f"| [{f['qid']}](questions/{f['qid']}.md) | {f['category']} | {f['label']} | {f['failed_operation']} | "
                 f"{br} | {rs} | {f['cause_oneline']} |")
    L.append("")

    # answer-stage detail table (recorded)
    astage = [f for f in fails if f["failed_operation"] == "answer"]
    if astage:
        L += ["## Answer-stage failures (model, prompt or context)", "",
              "Recorded per-question detail for the answer-stage failures.", "",
              "| qid | verdict @10/@20/@50/@200 | gold-memory ranks in prompt | prompt tokens | answer @200 (first 80) | judge reason (first 80) |",
              "|---|---|---|---|---|---|"]
        for f in astage:
            o = load_q(run, f["qid"])
            cuts = o["answers_by_cutoff"]
            verd = " / ".join(str(cuts[c]["verdict"]) for c in ("top_10", "top_20", "top_50", "top_200"))
            ranks = sorted(x["rank"] for x in o["retrieval"]["top_200"] if x["is_answer_memory"])
            rtxt = ", ".join(str(r) for r in ranks[:12]) + (f" (+{len(ranks)-12} more)" if len(ranks) > 12 else "")
            rtxt = rtxt or "none in top-200"
            tu = (o["answerer"].get("token_usage") or {}).get("prompt_tokens", "not recorded")
            a80 = cell((cuts["top_200"]["generated_answer"] or "")[:80]) or "(empty)"
            j80 = cell((cuts["top_200"]["reason"] or "")[:80])
            L.append(f"| [{f['qid']}](questions/{f['qid']}.md) | {verd} | {rtxt} | {tu} | {a80} | {j80} |")
        L.append("")
    return "\n".join(L)


def top_md(by_run):
    runs = list(by_run)
    all_labels = ["NEVER_STORED", "WRONG_VALUE_OR_DATE", "DUPLICATE_OR_CONFLICT", "NOT_RETRIEVED", "ANSWERED_WRONG", "JUDGED_WRONG"]
    all_ops = ["add", "maintenance", "search", "answer", "judge"]
    L = ["# Failure audit", "",
         "Per-question failure audit of Mem0's stores. **Scope: Run C (LoCoMo conv0, session-date).** "
         "lmeA is out of scope for this pass. Every claim in a question file is backed by a recorded source "
         "(store dump, results file, eval_trace / mem0_trace, dataset).", "",
         "## Labels x run", "",
         "| label | " + " | ".join(runs) + " |", "|---|" + "---|" * len(runs)]
    for lab in all_labels:
        row = [str(sum(1 for f in by_run[r] if f["label"] == lab)) for r in runs]
        if any(x != "0" for x in row):
            L.append(f"| {lab} | " + " | ".join(row) + " |")
    L += ["", "## failed_operation x run", "",
          "| failed_operation | " + " | ".join(runs) + " |", "|---|" + "---|" * len(runs)]
    for op in all_ops:
        row = [str(sum(1 for f in by_run[r] if f["failed_operation"] == op)) for r in runs]
        if any(x != "0" for x in row):
            L.append(f"| {op} | " + " | ".join(row) + " |")
    sec_all = [f for r in runs for f in by_run[r] if f.get("secondary_label")]
    if sec_all:
        L += ["", "**Secondary labels** (primary counted above; listed, not double-counted): "
              + "; ".join(f"{f['qid']} → {f['secondary_label']} ({f['secondary_failed_operation']})" for f in sec_all) + "."]
    L += ["", "## history events per run (ADD / UPDATE / DELETE)", "",
          "| run | ADD | UPDATE | DELETE |", "|---|---|---|---|"]
    for r in runs:
        ev, _, _ = history_counts(r)
        L.append(f"| {r} | {ev.get('ADD',0)} | {ev.get('UPDATE',0)} | {ev.get('DELETE',0)} |")

    # failure-source summary (one source per failure, from failed_operation)
    SRC = {"add": "Mem0 — add (extraction)", "search": "Mem0 — search (ranking)",
           "maintenance": "Mem0 — maintenance", "input": "harness input",
           "answer": "answer stage (model, prompt or context)", "judge": "judge (LLM)"}
    ORDER = ["Mem0 — add (extraction)", "Mem0 — search (ranking)", "Mem0 — maintenance",
             "harness input", "answer stage (model, prompt or context)", "judge (LLM)", "benchmark error"]
    bucket = collections.defaultdict(list)
    for f in [x for r in runs for x in by_run[r]]:
        bucket[SRC.get(f["failed_operation"], f["failed_operation"])].append(f["qid"])
    L += ["", "## Failure source (one per failure)", "",
          "| failure source | count | qids |", "|---|---|---|"]
    for src in ORDER:
        qids = bucket.get(src, [])
        L.append(f"| {src} | {len(qids)} | {', '.join(qids) if qids else '—'} |")
    L += ["",
          "_Notes:_ **New labels** — NOT_IN_INPUT ('the fact was never sent to add()') was considered for conv0_q133 and "
          "conv0_q140, but the recorded add.request content (mem0_trace lines 6980 and 7437) shows the image captions WERE "
          "sent ('The image shows: …'), so no new label was needed; both stay NEVER_STORED (extraction). No new labels were "
          "created. conv0_q94 is counted under judge (LLM) because the judge produced the FAIL verdict, but its root defect is "
          "a benchmark question that misattributes the hand-painted bowl to Melanie (see its `trace_vs_dump`)."]
    L += ["", "## Runs", ""]
    for r in runs:
        s = SETUP[r]
        L.append(f"- **{r}** — [{r}/AUDIT.md]({r}/AUDIT.md) · {len(by_run[r])} failures · "
                 f"run: [../runs/{s['run_dir']}/README.md](../runs/{s['run_dir']}/README.md)")
    L.append("")
    return "\n".join(L)


def main():
    fails = load_failures()
    by_run = collections.OrderedDict()
    for f in fails:
        by_run.setdefault(f["run"], []).append(f)
    for run, rf in by_run.items():
        (AUDIT / run / "AUDIT.md").write_text(per_run_md(run, rf))
        print(f"wrote audit/{run}/AUDIT.md ({len(rf)} failures)")
    (AUDIT / "AUDIT.md").write_text(top_md(by_run))
    print("wrote audit/AUDIT.md")


if __name__ == "__main__":
    main()
