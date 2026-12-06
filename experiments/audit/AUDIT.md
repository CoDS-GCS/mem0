# Failure audit

Per-question failure audit of Mem0's stores. **Scope: Run C (LoCoMo conv0, session-date).** lmeA is out of scope for this pass. Every claim in a question file is backed by a recorded source (store dump, results file, eval_trace / mem0_trace, dataset).

## Labels x run

| label | runC_locomo |
|---|---|
| NEVER_STORED | 3 |
| NOT_RETRIEVED | 1 |
| ANSWERED_WRONG | 6 |
| JUDGED_WRONG | 1 |

## failed_operation x run

| failed_operation | runC_locomo |
|---|---|
| add | 3 |
| search | 1 |
| answer | 6 |
| judge | 1 |

## history events per run (ADD / UPDATE / DELETE)

| run | ADD | UPDATE | DELETE |
|---|---|---|---|
| runC_locomo | 771 | 0 | 0 |

## Failure source (one per failure)

| failure source | count | qids |
|---|---|---|
| Mem0 — add (extraction) | 3 | conv0_q26, conv0_q133, conv0_q140 |
| Mem0 — search (ranking) | 1 | conv0_q11 |
| Mem0 — maintenance | 0 | — |
| harness input | 0 | — |
| answer stage (model, prompt or context) | 6 | conv0_q32, conv0_q37, conv0_q40, conv0_q66, conv0_q85, conv0_q138 |
| judge (LLM) | 1 | conv0_q94 |
| benchmark error | 0 | — |

_Notes:_ **New labels** — NOT_IN_INPUT ('the fact was never sent to add()') was considered for conv0_q133 and conv0_q140, but the recorded add.request content (mem0_trace lines 6980 and 7437) shows the image captions WERE sent ('The image shows: …'), so no new label was needed; both stay NEVER_STORED (extraction). No new labels were created. conv0_q94 is counted under judge (LLM) because the judge produced the FAIL verdict, but its root defect is a benchmark question that misattributes the hand-painted bowl to Melanie (see its `trace_vs_dump`).

## Runs

- **runC_locomo** — [runC_locomo/AUDIT.md](runC_locomo/AUDIT.md) · 11 failures · run: [../runs/2026-11-14_0302-locomo-conv0-session-date/README.md](../runs/2026-11-14_0302-locomo-conv0-session-date/README.md)
- **lmeC_oss120b** — [lmeC_oss120b/AUDIT.md](lmeC_oss120b/AUDIT.md) · 10 distinct failing questions, audited per cutoff (k=10/20/50/200) · run: [../runs/lme_C_sessiondate_oss120b_60q/README.md](../runs/lme_C_sessiondate_oss120b_60q/README.md)
