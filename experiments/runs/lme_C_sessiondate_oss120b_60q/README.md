# lme_C_sessiondate_oss120b_60q

Full 60-question LongMemEval run, identical to `lme_A_default_oss120b_60q` except that
**session dates are forwarded to Mem0**. Results file:
[`longmemeval_results_20261206_065657.json`](longmemeval_results_20261206_065657.json).

## 1. Setup — the one change vs lme_A

Both runs: extraction gpt-oss-120b via OpenRouter pinned to Parasail (`allow_fallbacks=false`),
reasoning default, `max_tokens=16000`; embedder `Qwen/Qwen3-Embedding-0.6B` 768d via local HF
TEI; Qdrant; GPT-5 answerer and judge (official OpenAI); `top_k=200`, cutoffs `200,50,20,10`;
`--max-workers 10`. Full config: [`manifest.json`](manifest.json).

| | lme_A_default_oss120b_60q | lme_C_sessiondate_oss120b_60q |
|---|---|---|
| Mem0 commit (`manifest.json` → `mem0_commit`) | `94c3fe9…` (v2.2.1) | `46c6add7…` (`code/session-date`) |
| `MEM0_FORWARD_TIMESTAMP` (`manifest.json` → `forward_timestamp`) | `0` | `1` |

Questions: the 60 `question_id`s are exactly lme_A's 60 — written to
`prep/lme_C_sessiondate_oss120b_60q/question_ids.txt` from lme_A's results file (not
re-sampled) and selected with `--question-ids-file`; the pre-run dry-run confirmed subset =
60/60 against lme_A.

## 2. How session dates reach Mem0 (authors separated)

### a. The harness sends a `timestamp` with `add()` — upstream code, not ours
`benchmarks/longmemeval/run.py:451`
`response = await mem0.add(messages, user_id, timestamp=session_timestamp)`, where
`session_timestamp = parse_longmemeval_date(date_str)` (`run.py:411`, parser at `run.py:271`).
`git blame` attributes line 451 to commit `77292fdf` — *"Squashed 'experiments/memory-benchmarks/'
content from commit 4b61c5d3"*, i.e. it came in from **upstream `mem0ai/memory-benchmarks`
@ `4b61c5d3`** via `git subtree`. We did not write it.

### b. The `MEM0_FORWARD_TIMESTAMP` flag — **ours**, not upstream Mem0
`docker/mem0/main.py:233` `FORWARD_TIMESTAMP = os.getenv("MEM0_FORWARD_TIMESTAMP", "0")…`,
`:285-286` `if FORWARD_TIMESTAMP and req.timestamp is not None: params["timestamp"] = req.timestamp`,
and the `AddRequest.timestamp` field at `:243`. `git blame` attributes all three lines to
commit **`145bb12a`** (`g-loubna`, 2026-11-13, *"run: forward session timestamp to Mem0 server
behind MEM0_FORWARD_TIMESTAMP"*). **This is our code.** Stock Mem0's server has no such flag and
no `timestamp` field on `AddRequest`; with the flag off (lme_A) the per-session timestamp is
dropped at the server and never reaches the SDK.

### c. Core Mem0 accepting the timestamp — our commit `46c6add7`
On stock v2.2.1, `Memory.add(timestamp=…)` raises (OSS rejects the parameter). Commit
`46c6add7` (`code/session-date`, `g-loubna`) changes `mem0/memory/main.py`:
- adds `_session_datetime_from_timestamp()` (`main.py:314`) — epoch / ISO / datetime → UTC datetime;
- in `_add_to_vector_store` (sync `main.py`, async `AsyncMemory._add_to_vector_store`): sets the
  stored memory's **`created_at`/`updated_at` from the session datetime** (`main.py:1072-1078`,
  async `:2761-2767`) instead of `datetime.now()`;
- passes the session date as the extractor's **Observation Date** via
  `generate_additive_extraction_prompt(…, timestamp=observation_date)` (`main.py:984-991`,
  async `:2677-2684`).

### d. What the answerer sees
`benchmarks/longmemeval/prompts.py:210` `get_answer_generation_prompt(...)` groups memories by
`created_at`: `:236-241` reads each result's `created_at`, converts it with `_to_human_date`
(`:158`) and emits a `--- <date> ---` header before that group. So the memory's stored
`created_at` is printed to the answerer verbatim. Real excerpt from this run's `eval_trace`
(question `0e5e2d1a`, cutoff 200):

```
--- Saturday, May 20, 2023 ---
- Assistant recommended implementing metrics and analytics to measure sales and marketing performance, …
- User plans to launch a new apparel business in Los Angeles …
--- Sunday, May 21, 2023 ---
- User plans to attend the Governors Ball Music Festival in New York City in early June 2023 …
```

### e. Step / author / behaviour

| step | whose code | stock Mem0 v2.2.1 | lme_C |
|---|---|---|---|
| harness computes session epoch, passes `timestamp=` to `add()` | upstream memory-benchmarks (`4b61c5d3`) | same call made | same call made |
| server receives `timestamp`, forwards to SDK | **ours (`145bb12a`)** | no such field/flag → timestamp dropped | `MEM0_FORWARD_TIMESTAMP=1` → `params["timestamp"]` set |
| SDK `add(timestamp=…)` | **ours (`46c6add7`)** | raises (OSS rejects `timestamp`) | accepted |
| extractor Observation Date | **ours (`46c6add7`)** | machine clock (`datetime.now`) | session date |
| stored `created_at`/`updated_at` | **ours (`46c6add7`)** | run time (machine clock) | session date |
| answerer prompt date headers | upstream memory-benchmarks | run-time dates | 2023 session dates |

Mem0's hosted Platform accepts a timestamp on add() (https://docs.mem0.ai/platform/features/timestamp); commits `145bb12a` and `46c6add7` give the OSS server and core the equivalent.

### f. Mem0's published OSS GPT-OSS-120B run and dates
The published result file
`memory-benchmarks/results/oss/longmemeval_parasail_120b.json`
carries **no stored memories**: each evaluation's `retrieval` has only
`search_query, search_latency_ms, total_results, search_results_count` and
`search_results: 0` (no memory text, no `created_at`). It records answers and verdicts only,
so it contains no evidence of what dates its memories used. Its run timestamp
(`metadata.timestamp`) is `20260407_003728` (2026-04-07); the v2.2.1 release commit `94c3fe9`
is dated **2026-09-25** — the published run predates the v2.2.1 commit by ~5.5 months.

## 3. Accuracy on the same 60 questions (top_200)

Per type n/10 (pct), overall n/60 (pct). "Mem0 GPT-OSS-120B" = their published verdicts
(`memory-benchmarks/results/oss/longmemeval_parasail_120b.json`) for our 60 `question_id`s
only (all 60 present in that file).

| type | lme_C | lme_A | Mem0 GPT-OSS-120B |
|---|---|---|---|
| knowledge-update | 10/10 (100%) | 10/10 (100%) | 10/10 (100%) |
| multi-session | 9/10 (90%) | 5/10 (50%) | 8/10 (80%) |
| single-session-assistant | 10/10 (100%) | 10/10 (100%) | 10/10 (100%) |
| single-session-preference | 10/10 (100%) | 9/10 (90%) | 8/10 (80%) |
| single-session-user | 10/10 (100%) | 10/10 (100%) | 10/10 (100%) |
| temporal-reasoning | 10/10 (100%) | 4/10 (40%) | 10/10 (100%) |
| **overall** | **59/60 (98.3%)** | **48/60 (80.0%)** | **56/60 (93.3%)** |

## 4. lme_C failures per cutoff

Verdicts/answers from lme_C's results file; `lme_A@k` from lme_A's results file;
`Mem0-120B@200` from `longmemeval_parasail_120b.json`. qid links to its per-question trace
(produced by `scripts/capture_lme_run.py`).

**top_200** — 1 failure; 1 also failed in lme_A@200; 0 new (none passed in lme_A).

| qid | type | lme_A@200 | Mem0-120B@200 | lme_C answer@200 (first 80) | trace |
|---|---|---|---|---|---|
| 7405e8b1 | multi-session | FAIL | FAIL | `The information provided is not enough. We know your HelloFresh first order had ` | [trace](traces/7405e8b1.json) |

**top_50** — 2 failures; 2 also failed in lme_A@50; 0 new.

| qid | type | lme_A@50 | Mem0-120B@200 | lme_C answer@50 (first 80) | trace |
|---|---|---|---|---|---|
| 2ce6a0f2 | multi-session | FAIL | PASS | `You attended 3 art-related events: the Art Afternoon volunteering (Feb 17), the ` | [trace](traces/2ce6a0f2.json) |
| 7405e8b1 | multi-session | FAIL | FAIL | `I don’t have any info on a discount for your first UberEats order. I only see th` | [trace](traces/7405e8b1.json) |

**top_20** — 4 failures; 3 also failed in lme_A@20; 1 new (4c36ccef passed in lme_A@20).

| qid | type | lme_A@20 | Mem0-120B@200 | lme_C answer@20 (first 80) | trace |
|---|---|---|---|---|---|
| 2ce6a0f2 | multi-session | FAIL | PASS | `3` | [trace](traces/2ce6a0f2.json) |
| 4c36ccef | single-session-assistant | PASS | PASS | `La Pergola. If you want a cozier vibe, I also suggested Roscioli.` | [trace](traces/4c36ccef.json) |
| 7405e8b1 | multi-session | FAIL | FAIL | `The information provided is not enough. I know you got 40% off your first HelloF` | [trace](traces/7405e8b1.json) |
| 81507db6 | multi-session | FAIL | PASS | `2` | [trace](traces/81507db6.json) |

**top_10** — 9 failures; 7 also failed in lme_A@10; 2 new (618f13b2, a40e080f passed in lme_A@10).

| qid | type | lme_A@10 | Mem0-120B@200 | lme_C answer@10 (first 80) | trace |
|---|---|---|---|---|---|
| 0a995998 | multi-session | FAIL | PASS | `1 item — the navy blue blazer at the dry cleaner.` | [trace](traces/0a995998.json) |
| 0f05491a | knowledge-update | FAIL | PASS | `300 stars within 12 months.` | [trace](traces/0f05491a.json) |
| 2ce6a0f2 | multi-session | FAIL | PASS | `0` | [trace](traces/2ce6a0f2.json) |
| 618f13b2 | knowledge-update | PASS | PASS | `7 times.` | [trace](traces/618f13b2.json) |
| 778164c6 | single-session-assistant | FAIL | PASS | `Escovitch Fish.` | [trace](traces/778164c6.json) |
| 7405e8b1 | multi-session | FAIL | FAIL | `The information provided is not enough. I know your HelloFresh first order had 4` | [trace](traces/7405e8b1.json) |
| 81507db6 | multi-session | FAIL | PASS | `2` | [trace](traces/81507db6.json) |
| a40e080f | single-session-assistant | PASS | PASS | `The information provided is not enough—I don’t have the names of those two compa` | [trace](traces/a40e080f.json) |
| gpt4_d12ceb0e | multi-session | FAIL | FAIL | `The information provided is not enough. I only know your parents’ ages: mom 55, ` | [trace](traces/gpt4_d12ceb0e.json) |

## 5. Links
- [`manifest.json`](manifest.json) — full run config
- [`longmemeval_results_20261206_065657.json`](longmemeval_results_20261206_065657.json) — unified results
- [`compare_A_vs_C.md`](compare_A_vs_C.md) — A vs C accuracy, flips, date questions, failures *(written by `scripts/capture_lme_run.py`)*
- [`traces/`](traces/) — per-question traces for all 60 *(written by the capture script)*
- [`store_snapshot/schema.md`](store_snapshot/schema.md) — per-question store dump schema + counts *(written by the capture script)*

Logs (gzipped, like lme_A): [`console.log.gz`](console.log.gz) (0.32 MB), [`server.log.gz`](server.log.gz) (1.23 MB), [`eval_trace.jsonl.gz`](eval_trace.jsonl.gz) (2.90 MB). The extraction trace `mem0_trace.jsonl.gz` is **not committed (311.6 MB > 50 MB)**; it is on the VM at `/shared_mnt/loubna/mem0/experiments/runs/lme_C_sessiondate_oss120b_60q/mem0_trace.jsonl.gz`.

*(The capture-produced files — `compare_A_vs_C.md`, `traces/`, `store_snapshot/` — do not exist
until `scripts/capture_lme_run.py runs/lme_C_sessiondate_oss120b_60q` is run; the links above
resolve once it has.)*
