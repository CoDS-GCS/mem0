# lme_A_default_gpt6luna_60q

LongMemEval run — extraction **gpt-6-luna** via Sub2API subscription-backed gateway (OpenAI-compatible), NOT the official OpenAI API. Compared against our **gpt-oss-120b** run `lme_A_default_oss120b_60q` on their 60 shared question_ids.

## 1. Setup — this run vs the reference run

| field | lme_A_default_gpt6luna_60q | lme_A_default_oss120b_60q |
|---|---|---|
| extraction model | gpt-6-luna | gpt-oss-120b |
| extraction endpoint | Sub2API subscription-backed gateway (OpenAI-compatible), NOT the official OpenAI API | — |
| extraction provider | Sub2API subscription gateway (OpenAI-compatible), model gpt-6-luna | Parasail via OpenRouter (allow_fallbacks=false) |
| extraction max_tokens | 16000 (raised; Luna reasoning tokens count within completion) | 16000 (raised; GPT-OSS reasoning counts against it) |
| reasoning | default (mem0 sends none; gateway/model default) | default (mem0 sends none; GPT-OSS/OpenRouter default) |
| answerer | gpt-5 | gpt-5 |
| judge | gpt-5 | gpt-5 |
| answerer/judge endpoint | official OpenAI API | — |
| embedder | Qwen/Qwen3-Embedding-0.6B @ 97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3 (768d) via real HuggingFace TEI | Qwen/Qwen3-Embedding-0.6B @ 97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3 (768d) via real HuggingFace TEI |
| embedding dims | 768 | 768 |
| top_k | 200 | 200 |
| cutoffs | 200,50,20,10 | 200,50,20,10 |
| Mem0 version | 94c3fe9 | 94c3fe9 |
| collection | lme_A_default_gpt6luna_60q_q768 | lme_A_default_oss120b_60q_q768 |

## 2. Accuracy on the same 60 question_ids — per type, per cutoff

| type | this @200 | this @50 | this @20 | this @10 | ref @200 | ref @50 | ref @20 | ref @10 |
|---|---|---|---|---|---|---|---|---|
| knowledge-update | 90.0% (9/10) | 100.0% (10/10) | 80.0% (8/10) | 90.0% (9/10) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) | 90.0% (9/10) |
| multi-session | 50.0% (5/10) | 50.0% (5/10) | 50.0% (5/10) | 50.0% (5/10) | 50.0% (5/10) | 50.0% (5/10) | 50.0% (5/10) | 30.0% (3/10) |
| single-session-assistant | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) | 90.0% (9/10) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) | 80.0% (8/10) |
| single-session-preference | 100.0% (10/10) | 100.0% (10/10) | 70.0% (7/10) | 90.0% (9/10) | 90.0% (9/10) | 70.0% (7/10) | 60.0% (6/10) | 50.0% (5/10) |
| single-session-user | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) |
| temporal-reasoning | 40.0% (4/10) | 30.0% (3/10) | 30.0% (3/10) | 40.0% (4/10) | 40.0% (4/10) | 40.0% (4/10) | 30.0% (3/10) | 40.0% (4/10) |
| **overall** | 80.0% (48/60) | 80.0% (48/60) | 71.7% (43/60) | 76.7% (46/60) | 80.0% (48/60) | 76.7% (46/60) | 73.3% (44/60) | 65.0% (39/60) |

Columns: `this` = lme_A_default_gpt6luna_60q (gpt-6-luna), `ref` = lme_A_default_oss120b_60q (gpt-oss-120b).

## 3. Flips (top_200)

| bucket | count |
|---|---|
| both right | 47 |
| both wrong | 11 |
| only this run right | 1 |
| only reference right | 1 |

- **only lme_A_default_gpt6luna_60q right** (1): `0a34ad58`
- **only lme_A_default_oss120b_60q right** (1): `184da446`

## 4. Run facts (measured)

| metric | value |
|---|---|
| wall time (trace span) | 31h 15m 12s (112,513s) |
| add calls made | 15,510 |
| add calls without response (rate-limit/quota/gateway) | 427 |
| memories stored | 30,165 |
| memories per add | 2.0 |
| adds that stored 0 memories | 685 (4.5%) |
| extraction LLM calls | 15,506 |
| extraction tokens — input / output / total | 258,717,200 / 4,030,605 / 262,747,805 |
| reasoning tokens | reported within completion tokens (not separately summed) |
| cut-offs (finish_reason=length) | 0 |
| parse failures | 105 |
| extraction LLM errors | 105 |
| search latency (avg) | 778.4 ms |

## 5. Cost

Source: OpenRouter / OpenAI / Sub2API billing, entered by Loubna.

| component | model / endpoint | cost (USD) |
|---|---|---|
| extraction | gpt-6-luna via Sub2API subscription-backed gateway (OpenAI-compatible), NOT the official OpenAI API | _fill in_ |
| answerer + judge | gpt-5 via official OpenAI API | _fill in_ |
| **total** | | _fill in_ |

## 6. Large artifacts not committed (over GitHub's 100 MB limit)

| file | size | sha256 |
|---|---|---|
| `mem0_trace.jsonl.gz` | 301,392,579 bytes (301.4 MB) | `bf4a381aa90b0ab694168230ab23668e3b8079cfa11289c5dd40bbe8060322a9` |

## Memory store

Measured 2026-11-26. Written by run_longmemeval.sh at end of run. Qdrant collection is this run's; history/messages counts are rows in the shared mem0_history volume created during the run.

**Qdrant** (collection dedicated to this run):

- memories: **31,165** in `lme_A_default_gpt6luna_60q_q768`
- entities: **154,332** points in `lme_A_default_gpt6luna_60q_q768_entities`. Mem0 stores entities in a parallel `<collection>_entities` collection, each linking back to memory ids.

**History DB** (mem0_history docker volume -> /app/history/history.db (SQLite)):

- `history` table: **30,165** rows for this run — one row per stored memory (memory_id, new_memory=<fact text>, event); no raw conversation
- `messages` table: **600** rows for this run — messages table holds raw user/assistant text but only a bounded recent buffer, NOT the full haystack

## Observations

<!-- written by hand -->

## Disagreement questions (traces)

The 16 shared question_ids that at least one of the four runs (Luna, GPT-OSS-120B, Mem0 published 120B, Mem0 published GPT-5) gets wrong at top_200. Groups: `ours_wrong_mem0_right`, `ours_wrong_mem0_split`, `all_wrong`, `ours_disagree`, `only_ours_right`. One trace per question in [`traces/`](traces/) for this run (lme_A_default_gpt6luna_60q). Facts only.

| question_id | type | group | our verdict (top_200) | Mem0 120B | Mem0 GPT-5 | evidence mem created / in top_200 | first evidence rank | trace |
|---|---|---|---|---|---|---|---|---|
| `0a995998` | multi-session | ours_wrong_mem0_split | FAIL | PASS | FAIL | 38 / 7 | 1 | [traces/0a995998.json](traces/0a995998.json) |
| `0a34ad58` | single-session-preference | ours_disagree | PASS | PASS | PASS | 21 / 6 | 1 | [traces/0a34ad58.json](traces/0a34ad58.json) |
| `184da446` | knowledge-update | ours_disagree | FAIL | PASS | PASS | 39 / 7 | 1 | [traces/184da446.json](traces/184da446.json) |
| `195a1a1b` | single-session-preference | only_ours_right | PASS | FAIL | PASS | 17 / 2 | 5 | [traces/195a1a1b.json](traces/195a1a1b.json) |
| `1c0ddc50` | single-session-preference | only_ours_right | PASS | PASS | FAIL | 20 / 3 | 4 | [traces/1c0ddc50.json](traces/1c0ddc50.json) |
| `2ce6a0f2` | multi-session | ours_wrong_mem0_right | FAIL | PASS | PASS | 66 / 13 | 6 | [traces/2ce6a0f2.json](traces/2ce6a0f2.json) |
| `4dfccbf8` | temporal-reasoning | ours_wrong_mem0_right | FAIL | PASS | PASS | 25 / 1 | 1 | [traces/4dfccbf8.json](traces/4dfccbf8.json) |
| `7405e8b1` | multi-session | all_wrong | FAIL | FAIL | FAIL | 29 / 6 | 1 | [traces/7405e8b1.json](traces/7405e8b1.json) |
| `81507db6` | multi-session | ours_wrong_mem0_right | FAIL | PASS | PASS | 72 / 5 | 1 | [traces/81507db6.json](traces/81507db6.json) |
| `982b5123` | temporal-reasoning | ours_wrong_mem0_right | FAIL | PASS | PASS | 28 / 5 | 1 | [traces/982b5123.json](traces/982b5123.json) |
| `caf03d32` | single-session-preference | only_ours_right | PASS | FAIL | FAIL | 12 / 4 | 1 | [traces/caf03d32.json](traces/caf03d32.json) |
| `gpt4_1d4ab0c9` | temporal-reasoning | ours_wrong_mem0_right | FAIL | PASS | PASS | 36 / 9 | 1 | [traces/gpt4_1d4ab0c9.json](traces/gpt4_1d4ab0c9.json) |
| `gpt4_59149c77` | temporal-reasoning | ours_wrong_mem0_right | FAIL | PASS | PASS | 37 / 7 | 1 | [traces/gpt4_59149c77.json](traces/gpt4_59149c77.json) |
| `gpt4_7ddcf75f` | temporal-reasoning | ours_wrong_mem0_right | FAIL | PASS | PASS | 10 / 2 | 1 | [traces/gpt4_7ddcf75f.json](traces/gpt4_7ddcf75f.json) |
| `gpt4_85da3956` | temporal-reasoning | ours_wrong_mem0_right | FAIL | PASS | PASS | 15 / 3 | 1 | [traces/gpt4_85da3956.json](traces/gpt4_85da3956.json) |
| `gpt4_d12ceb0e` | multi-session | ours_wrong_mem0_split | FAIL | FAIL | PASS | 40 / 7 | 5 | [traces/gpt4_d12ceb0e.json](traces/gpt4_d12ceb0e.json) |

