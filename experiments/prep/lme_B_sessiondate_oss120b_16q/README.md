# lme_B_sessiondate_oss120b_16q

LongMemEval rerun of **16 questions** from `runs/lme_A_default_oss120b_60q`, changing
**exactly one thing: session dates are forwarded to Mem0** so a memory's `created_at`
(and the extractor's Observation Date) is the 2023 date the conversation took place,
instead of today's machine clock.

## The one change (vs lme_A_default_oss120b_60q)

| | lme_A_default_oss120b_60q (baseline) | lme_B_sessiondate_oss120b_16q (this run) |
|---|---|---|
| Mem0 code | `94c3fe9` (OSS `add()` rejects `timestamp`) | `code/session-date` = `46c6add7` (OSS `add()` accepts `timestamp` as the session date) |
| `MEM0_FORWARD_TIMESTAMP` | `0` (server drops the per-session timestamp) | `1` (server forwards it to `add(timestamp=...)`) |
| Stored `created_at` / Observation Date | today's machine clock (observed `2026-11-18...`) | the 2023 session date |

Mechanism (unchanged from the LoCoMo `runs/2026-11-14_0302-locomo-conv0-session-date` run):
the harness already computes a per-session unix epoch and passes it to
`mem0.add(messages, user_id, timestamp=session_timestamp)`
(`benchmarks/longmemeval/run.py`). The OSS REST server only forwards that `timestamp`
into the core `add()` call when `MEM0_FORWARD_TIMESTAMP=1`
(`docker/mem0/main.py`), and core `add()` only *accepts* a `timestamp` on the
`code/session-date` branch (commit `46c6add7`, "feat(memory): accept add() timestamp as
session date (OSS)"), which sets `created_at`/`updated_at` and the extractor's Observation
Date from it. `94c3fe9` raises on a `timestamp`, so both the branch **and** the flag are
required; neither alone changes the baseline.

**Everything else is identical to lme_A_default_oss120b_60q:** extraction = gpt-oss-120b via
OpenRouter pinned to Parasail (no fallbacks), reasoning default, `max_tokens=16000`;
embedder = `Qwen/Qwen3-Embedding-0.6B` on local HF TEI at 768d; Qdrant vector store;
GPT-5 answerer and judge (official OpenAI); `top_k=200`, cutoffs `200,50,20,10`;
`--max-workers 10`; trace on.

## The 16 questions

**12 that FAILED at top_200 in lme_A** (checking whether session dates recover them):

| question_id | type |
|---|---|
| 2ce6a0f2 | multi-session |
| 81507db6 | multi-session |
| 4dfccbf8 | temporal-reasoning |
| 982b5123 | temporal-reasoning |
| gpt4_1d4ab0c9 | temporal-reasoning |
| gpt4_59149c77 | temporal-reasoning |
| gpt4_7ddcf75f | temporal-reasoning |
| gpt4_85da3956 | temporal-reasoning |
| 0a995998 | multi-session |
| 0a34ad58 | single-session-preference |
| 7405e8b1 | multi-session |
| gpt4_d12ceb0e | multi-session |

**4 temporal questions that PASSED at top_200 in lme_A** (regression checks):

| question_id | type |
|---|---|
| 71017277 | temporal-reasoning |
| a3045048 | temporal-reasoning |
| gpt4_2c50253f | temporal-reasoning |
| gpt4_2d58bcd6 | temporal-reasoning |

Selection is explicit via `--question-ids-file` (see
`prep/lme_B_sessiondate_oss120b_16q/question_ids.txt`), not stratified sampling, so the
set is exactly these 16 regardless of seed.
