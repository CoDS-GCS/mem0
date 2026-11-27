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
