# Failed-question bundle

One folder per FAILED question from two audited runs; each folder holds the audit markdown (`<qid>.md`) and a per-question trace (`<qid>.trace.json`).

Built by `scripts/build_failed_bundle.py` (read-only; re-run to refresh).

_Note: the `<qid>.md` files are copied verbatim from `audit/<run>/questions/`; their in-document relative links (to `../../../runs/...` and `./<qid>.json`) resolve against that original location, not this bundle. The co-located `<qid>.trace.json` is the self-contained artifact for this bundle._

## lmeC_oss120b — LongMemEval, session-date, 60q (gpt-oss-120b)

10 failed questions. `trace.json` is copied verbatim from the run's own per-question trace (`runs/lme_C_sessiondate_oss120b_60q/traces/<qid>.json`).

| qid | type | cutoffs failed |
|---|---|---|
| [0a995998](lmeC_oss120b/0a995998/0a995998.md) | multi-session | 10 |
| [0f05491a](lmeC_oss120b/0f05491a/0f05491a.md) | knowledge-update | 10 |
| [2ce6a0f2](lmeC_oss120b/2ce6a0f2/2ce6a0f2.md) | multi-session | 50, 20, 10 |
| [4c36ccef](lmeC_oss120b/4c36ccef/4c36ccef.md) | single-session-assistant | 20 |
| [618f13b2](lmeC_oss120b/618f13b2/618f13b2.md) | knowledge-update | 10 |
| [7405e8b1](lmeC_oss120b/7405e8b1/7405e8b1.md) | multi-session | 200, 50, 20, 10 |
| [778164c6](lmeC_oss120b/778164c6/778164c6.md) | single-session-assistant | 10 |
| [81507db6](lmeC_oss120b/81507db6/81507db6.md) | multi-session | 20, 10 |
| [a40e080f](lmeC_oss120b/a40e080f/a40e080f.md) | single-session-assistant | 10 |
| [gpt4_d12ceb0e](lmeC_oss120b/gpt4_d12ceb0e/gpt4_d12ceb0e.md) | multi-session | 10 |

## runC_locomo — LoCoMo conv0, session-date (gpt-4o-mini)

11 failed questions. LoCoMo ingests the whole conversation under one `user_id`, so there is no per-question run trace; `trace.json` is built to the same schema from the audit record plus raw `mem0_trace.jsonl.gz` (real add_records) and `eval_trace.jsonl.gz` (per-cutoff answerer tokens/latency).

LoCoMo→lmeC field mapping: `category`→`question_type`; evidence `source_turns`→`evidence.has_answer_turns`; per-memory `dump_line`→`snapshot_line`; a single shared `dump/` instead of per-question `store_snapshot/`; `add_records` are scoped to each question's evidence/gold memory ids; judge tokens are not recorded in this run.

| qid | category | label | add_records | first evidence rank |
|---|---|---|---|---|
| [conv0_q11](runC_locomo/conv0_q11/conv0_q11.md) | multi-hop | NEVER_STORED | 3 | — |
| [conv0_q133](runC_locomo/conv0_q133/conv0_q133.md) | single-hop | NEVER_STORED | 1 | — |
| [conv0_q138](runC_locomo/conv0_q138/conv0_q138.md) | single-hop | ANSWERED_WRONG | 5 | 5 |
| [conv0_q140](runC_locomo/conv0_q140/conv0_q140.md) | single-hop | NEVER_STORED | 1 | — |
| [conv0_q26](runC_locomo/conv0_q26/conv0_q26.md) | temporal | NEVER_STORED | 1 | — |
| [conv0_q32](runC_locomo/conv0_q32/conv0_q32.md) | multi-hop | ANSWERED_WRONG | 64 | 2 |
| [conv0_q37](runC_locomo/conv0_q37/conv0_q37.md) | multi-hop | ANSWERED_WRONG | 20 | 2 |
| [conv0_q40](runC_locomo/conv0_q40/conv0_q40.md) | multi-hop | ANSWERED_WRONG | 16 | 1 |
| [conv0_q66](runC_locomo/conv0_q66/conv0_q66.md) | multi-hop | ANSWERED_WRONG | 5 | 7 |
| [conv0_q85](runC_locomo/conv0_q85/conv0_q85.md) | single-hop | ANSWERED_WRONG | 29 | 67 |
| [conv0_q94](runC_locomo/conv0_q94/conv0_q94.md) | single-hop | JUDGED_WRONG | 2 | 7 |
