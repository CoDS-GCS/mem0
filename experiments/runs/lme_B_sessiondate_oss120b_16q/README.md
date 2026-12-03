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

---

# Results

Run finished `2026-12-01 23:03`. Dates were genuinely forwarded (stored `created_at`
is the 2023 session date, e.g. `2023-03-08T20:12:00+00:00`; the control stores the 2026
clock). Baselines for comparison: `lme_A_default_oss120b_60q` (the original 60q run, dates
off, `94c3fe9`) and `lme_B_control_nodate_oss120b_16q` (same image `46c6add7`, flag off —
the correct same-session control).

## Headline: forwarding session dates recovers 11 of the 12 failures

**top_200 on these 16: Run B = 15/16 (93.8%)** vs control 4/16 and lme_A 4/16.

| cutoff | lme_A (dates off) | control (dates off) | **Run B (dates on)** |
|---|---|---|---|
| top_200 | 4/16 | 4/16 | **15/16** |
| top_50  | — | 3/16 | **13/16** |
| top_20  | — | 5/16 | **12/16** |
| top_10  | — | 3/16 | **10/16** |

The gain is not just from retrieving more: even at top_10 it is 10/16 vs 3/16.

## Per-question verdicts at top_200

Full machine-readable detail (generated answer + judge reason per question) in
[`traces/top200_cutoff_results_16q.json`](traces/top200_cutoff_results_16q.json).

| question_id | type | lme_A | control | **Run B** | |
|---|---|---|---|---|---|
| 2ce6a0f2 | multi-session | FAIL | FAIL | **PASS** | ✅ recovered |
| 81507db6 | multi-session | FAIL | FAIL | **PASS** | ✅ recovered |
| 4dfccbf8 | temporal | FAIL | FAIL | **PASS** | ✅ recovered |
| 982b5123 | temporal | FAIL | FAIL | **PASS** | ✅ recovered |
| gpt4_1d4ab0c9 | temporal | FAIL | FAIL | **PASS** | ✅ recovered |
| gpt4_59149c77 | temporal | FAIL | FAIL | **PASS** | ✅ recovered |
| gpt4_7ddcf75f | temporal | FAIL | FAIL | **PASS** | ✅ recovered |
| gpt4_85da3956 | temporal | FAIL | FAIL | **PASS** | ✅ recovered |
| 0a995998 | multi-session | FAIL | FAIL | **PASS** | ✅ recovered |
| 0a34ad58 | single-pref | FAIL | PASS | **PASS** | ✅ recovered (passed in control too) |
| gpt4_d12ceb0e | multi-session | FAIL | FAIL | **PASS** | ✅ recovered |
| **7405e8b1** | **multi-session** | **FAIL** | **FAIL** | **FAIL** | ❌ sole holdout |
| 71017277 | temporal | PASS | FAIL | **PASS** | no regression (control dipped on noise) |
| a3045048 | temporal | PASS | PASS | **PASS** | no regression |
| gpt4_2c50253f | temporal | PASS | PASS | **PASS** | no regression |
| gpt4_2d58bcd6 | temporal | PASS | PASS | **PASS** | no regression |

The 4 regression-check questions all still PASS — forwarding dates caused **no regressions**.

**Noise floor:** the dates-off control differs from lme_A on 2/16 questions (`0a34ad58`
FAIL→PASS, `71017277` PASS→FAIL) purely from pipeline nondeterminism (gpt-oss-120b
extraction + GPT-5 answerer/judge). The 11-question swing from dates is far outside that
±2 band, so the effect is real; don't over-read any single borderline question.

## The sole holdout: 7405e8b1 (multi-session) — why dates didn't fix it

Full trace: [`traces/7405e8b1.json`](traces/7405e8b1.json).

**Question:** *"Did I receive a higher percentage discount on my first order from HelloFresh,
compared to my first UberEats order?"* **Gold:** *Yes.*
Evidence lives in two sessions: HelloFresh (2023-05-23) and UberEats (2023-05-28).

**Run B's answer (FAIL, all cutoffs):** *"I know your first HelloFresh order had 40% off,
but I don't have the discount from your first UberEats order. Share that percentage and
I'll compare."*

**Dates ON did fix the date grounding** — this is the interesting part:

| | UberEats discount memory |
|---|---|
| lme_A / control (dates **off**) | "User received a 20% discount on an UberEats order **around November 11, 2026**." ← extractor grounded "last week" to the machine clock |
| Run B (dates **on**) | "User … notes that they received a 20% discount on an UberEats order **during the week of May 28, 2023**." ← correct |

So the date corruption that dates-ON is designed to fix *was* fixed here. The question
still fails for reasons orthogonal to dates:

1. **It isn't a temporal question.** It needs the *UberEats first-order discount percentage*,
   not the ordering/recency of events. Correct dates don't supply a missing fact.
2. **Extraction dropped the "first order" binding for UberEats.** The source said "last week
   I got 20% off my UberEats order" (no "first"), and other memories record the user using
   UberEats *heavily* — counter-evidence that this was a first order. So memory legitimately
   holds "a 20% discount on **an** UberEats order", not "first UberEats order = 20%".
3. **The answerer abstained.** Retrieval succeeded (HelloFresh 40% @ score 0.92 and UberEats
   20% @ 0.88 both in the top results), but GPT-5 refused to assume the 20% was the first-order
   discount and returned "not enough information" instead of comparing.
4. **Gold-label caveat.** The gold "Yes" itself assumes UberEats first-order = 20%, an
   inference the source never states and the answerer declines to make.

**Bottom line:** session dates are necessary for the temporal/multi-session questions that
hinge on *when* (11/12 recovered), but 7405e8b1 fails on *what* — a missing first-order
attribute in extraction plus answerer conservatism — which date forwarding cannot address.
