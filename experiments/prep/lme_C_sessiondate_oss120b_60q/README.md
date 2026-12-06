# lme_C_sessiondate_oss120b_60q

Full **60-question** LongMemEval run, identical to `lme_A_default_oss120b_60q` except
**session dates are forwarded to Mem0** — a memory's `created_at` (and the extractor's
Observation Date) is the 2023 date the conversation took place, not today's machine clock.

This is the full-set counterpart of the 16-question probe `lme_B_sessiondate_oss120b_16q`.

## The one change (vs lme_A_default_oss120b_60q)

| | lme_A_default_oss120b_60q (baseline) | lme_C_sessiondate_oss120b_60q (this run) |
|---|---|---|
| Mem0 code | `94c3fe9` (OSS `add()` rejects `timestamp`) | `code/session-date` = `46c6add7` (OSS `add()` accepts `timestamp` as the session date) |
| `MEM0_FORWARD_TIMESTAMP` | `0` (server drops the per-session timestamp) | `1` (server forwards it to `add(timestamp=...)`) |
| Stored `created_at` / Observation Date | today's machine clock (observed `2026-11-18…`) | the 2023 session date |

Mechanism (identical to `lme_B_sessiondate_oss120b_16q`): the harness computes a per-session
unix epoch and passes it to `mem0.add(messages, user_id, timestamp=session_timestamp)`
(`benchmarks/longmemeval/run.py`). The OSS REST server forwards that `timestamp` into core
`add()` only when `MEM0_FORWARD_TIMESTAMP=1` (`docker/mem0/main.py`), and core `add()`
accepts it only on `code/session-date` (`46c6add7`). Both the branch and the flag are
required; neither alone changes the baseline.

**Everything else is identical to lme_A, verified against its manifest:** extraction =
gpt-oss-120b via OpenRouter pinned to Parasail (`allow_fallbacks=false`), reasoning default,
`max_tokens=16000`; embedder = `Qwen/Qwen3-Embedding-0.6B` @ `97b0c614…` on local HF TEI at
768d; Qdrant vector store; GPT-5 answerer and judge (official OpenAI); `top_k=200`, cutoffs
`200,50,20,10`; `--max-workers 10`; trace on. The dry-run manifest diff vs lme_A differs only
in `mem0_commit` and `forward_timestamp` (plus the mechanical `run_name`/`collection_name`/
`sample_args`/`experiments_commit`, and three newer descriptive endpoint fields that record —
not change — the same routing).

## Questions: exactly lme_A's 60

`prep/lme_C_sessiondate_oss120b_60q/question_ids.txt` was written from
`lme_A_default_oss120b_60q`'s unified results JSON (the actual 60 `question_id`s it scored),
**not** by re-sampling `--per-type 10 --seed 42`. Selection is explicit via
`--question-ids-file`; the dry-run confirmed all 60 are a subset of lme_A's set.

## Why this run: the 16-question probe already showed the effect

`lme_B_sessiondate_oss120b_16q` ran 16 of these questions (the 12 that failed at top_200 in
lme_A plus 4 temporal questions that passed) with this exact mechanism. Result: **top_200 rose
from 4/16 to 15/16** — 11 of the 12 failures recovered, no regressions among the 4 passes.
The sole holdout (`7405e8b1`) failed for reasons orthogonal to dates (a missing "first order"
attribute in extraction + answerer abstention; its date *was* corrected by forwarding). This
full 60-question run measures the effect on the complete set rather than the failure-enriched
probe, so its headline accuracy is directly comparable to lme_A's.

## Isolation / safety

Dedicated Qdrant collections `lme_C_sessiondate_oss120b_60q_q768` (+ `_entities`), confirmed
free of overlap with lme_A/lme_B/control at launch. History/messages rows land in the shared
`mem0_history` volume under fresh per-question `user_id`s (`longmemeval_<qid>_<run_id>`) and are
filtered to this run by start time in `store_facts.json`. Reference store size (from lme_A):
~67k memories, ~214k entities.
