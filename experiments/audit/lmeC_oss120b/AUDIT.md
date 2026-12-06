# lme_C — session-date, 60q — failure audit

**Setup.** mem0 46c6add7 (code/session-date) · dates ON (forward_timestamp=1; created_at = session date) · extraction gpt-oss-120b (Parasail via OpenRouter, no fallbacks) · embedder Qwen3-Embedding-0.6B 768d (local TEI) · answerer gpt-5 · judge gpt-5 · top_k 200.

## Step 1 — Stores

- Qdrant (`localhost` Qdrant container): memories `lme_C_sessiondate_oss120b_60q_q768`, entities `lme_C_sessiondate_oss120b_60q_q768_entities` (dedicated to this run; scroll/count only).
- SQLite history + messages: `loubna-mem0-mem0-1:/app/history/history.db` (shared `mem0_history` volume), per-question `user_id` = `longmemeval_<qid>_<run_id>`.
- Per-question dumps: [store_snapshot/<qid>/](../../../runs/lme_C_sessiondate_oss120b_60q/store_snapshot/) (memories/entities/history/messages .jsonl); schema + counts + orphan list: [store_snapshot/schema.md](../../../runs/lme_C_sessiondate_oss120b_60q/store_snapshot/schema.md).

## Step 2 — updates and deletes (snapshot history)

| event | count | example id |
|---|---|---|
| ADD | 65456 | 04f9eea8-5244-40dc-8fa9-d7d1bbbb87c3 |
| UPDATE | 0 | — |
| DELETE | 0 | — |

_Code capability:_ Mem0 can update/delete (`mem0/memory/main.py:_update_memory`, `_delete_memory`), chosen per fact by the extractor in `_add_to_vector_store`; this run emitted only ADD. Qdrant memories with no history row: **163** (listed in [store_snapshot/schema.md](../../../runs/lme_C_sessiondate_oss120b_60q/store_snapshot/schema.md)).

## 1. Cutoff trade-off

| k | accuracy (n/60) | failures | RANKED_LOW | ANSWERED_WRONG | other labels |
|---|---|---|---|---|---|
| 200 | 59/60 | 1 | 0 | 1 | — |
| 50 | 58/60 | 2 | 0 | 2 | — |
| 20 | 56/60 | 4 | 1 | 3 | — |
| 10 | 51/60 | 9 | 4 | 4 | DUPLICATE_OR_CONFLICT:1 |

## 2. label × k and failed_operation × k

| label | k=200 | k=50 | k=20 | k=10 |
|---|---|---|---|---|
| ANSWERED_WRONG | 1 | 2 | 3 | 4 |
| DUPLICATE_OR_CONFLICT | 0 | 0 | 0 | 1 |
| RANKED_LOW | 0 | 0 | 1 | 4 |

| failed_operation | k=200 | k=50 | k=20 | k=10 |
|---|---|---|---|---|
| answer | 1 | 2 | 3 | 4 |
| maintenance | 0 | 0 | 0 | 1 |
| search | 0 | 0 | 1 | 4 |

## 3. Index per cutoff

### top_200 — 1 failure(s)

| qid | type | label | failed_operation | best answer-mem rank | coverage | cause |
|---|---|---|---|---|---|---|
| [7405e8b1](questions/7405e8b1.md) | multi-session | ANSWERED_WRONG | answer | 1 | 2/2 | coverage 2/2 within top-200; answer "The information provided is not enough. We know yo…" judged FAIL. |

### top_50 — 2 failure(s)

| qid | type | label | failed_operation | best answer-mem rank | coverage | cause |
|---|---|---|---|---|---|---|
| [2ce6a0f2](questions/2ce6a0f2.md) | multi-session | ANSWERED_WRONG | answer | 2 | 4/4 | coverage 4/4 within top-50; answer "You attended 3 art-related events: the Art Afterno…" judged FAIL. |
| [7405e8b1](questions/7405e8b1.md) | multi-session | ANSWERED_WRONG | answer | 1 | 2/2 | coverage 2/2 within top-50; answer "I don’t have any info on a discount for your first…" judged FAIL. |

### top_20 — 4 failure(s)

| qid | type | label | failed_operation | best answer-mem rank | coverage | cause |
|---|---|---|---|---|---|---|
| [2ce6a0f2](questions/2ce6a0f2.md) | multi-session | ANSWERED_WRONG | answer | 2 | 4/4 | coverage 4/4 within top-20; answer "3…" judged FAIL. |
| [4c36ccef](questions/4c36ccef.md) | single-session-assistant | ANSWERED_WRONG | answer | 6 | 1/1 | coverage 1/1 within top-20; answer "La Pergola. If you want a cozier vibe, I also sugg…" judged FAIL. |
| [7405e8b1](questions/7405e8b1.md) | multi-session | ANSWERED_WRONG | answer | 1 | 2/2 | coverage 2/2 within top-20; answer "The information provided is not enough. I know you…" judged FAIL. |
| [81507db6](questions/81507db6.md) | multi-session | RANKED_LOW | search | 5 | 2/3 | coverage 2/3; uncovered turns answer_da3c1266_1#1: 37. |

### top_10 — 9 failure(s)

| qid | type | label | failed_operation | best answer-mem rank | coverage | cause |
|---|---|---|---|---|---|---|
| [0a995998](questions/0a995998.md) | multi-session | RANKED_LOW | search | 4 | 1/3 | coverage 1/3; uncovered turns answer_afa9873b_2#1: 24, answer_afa9873b_3#2: 14. |
| [0f05491a](questions/0f05491a.md) | knowledge-update | DUPLICATE_OR_CONFLICT | maintenance | 3 | 1/1 | old value within top-10 (7123ed0e@3); new value at rank(s) [4, 19]; old ranks above new: True. |
| [2ce6a0f2](questions/2ce6a0f2.md) | multi-session | RANKED_LOW | search | 2 | 1/4 | coverage 1/4; uncovered turns answer_901a6763_2#1: 18, answer_901a6763_4#2: 13, answer_901a6763_3#4: 14. |
| [618f13b2](questions/618f13b2.md) | knowledge-update | ANSWERED_WRONG | answer | 3 | 1/1 | coverage 1/1 within top-10; answer "7 times.…" judged FAIL. |
| [7405e8b1](questions/7405e8b1.md) | multi-session | ANSWERED_WRONG | answer | 1 | 2/2 | coverage 2/2 within top-10; answer "The information provided is not enough. I know you…" judged FAIL. |
| [778164c6](questions/778164c6.md) | single-session-assistant | ANSWERED_WRONG | answer | 4 | 1/1 | coverage 1/1 within top-10; answer "Escovitch Fish.…" judged FAIL. |
| [81507db6](questions/81507db6.md) | multi-session | RANKED_LOW | search | 5 | 1/3 | coverage 1/3; uncovered turns answer_da3c1266_1#1: 37, answer_da3c1266_2#3: 14. |
| [a40e080f](questions/a40e080f.md) | single-session-assistant | ANSWERED_WRONG | answer | 1 | 1/1 | coverage 1/1 within top-10; answer "The information provided is not enough—I don’t hav…" judged FAIL. |
| [gpt4_d12ceb0e](questions/gpt4_d12ceb0e.md) | multi-session | RANKED_LOW | search | 1 | 1/3 | coverage 1/3; uncovered turns answer_2504635e_3#1: 15, answer_2504635e_1#3: 13. |
