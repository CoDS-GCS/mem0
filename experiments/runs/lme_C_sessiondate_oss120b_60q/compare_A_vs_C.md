# Comparison: lme_A_default_oss120b_60q (A) vs lme_C_sessiondate_oss120b_60q (C)

A = `94c3fe9` forward_timestamp=0; C = session dates forwarded. Same 60 question_ids, same models/embedder/top_k. Facts only; no interpretation.

## 1. Accuracy (J) — overall and per type, A→C at each cutoff

Overall (correct/total):

| cutoff | A | C |
|---|---|---|
| top_200 | 48/60 | 59/60 |
| top_50 | 46/60 | 58/60 |
| top_20 | 44/60 | 56/60 |
| top_10 | 39/60 | 51/60 |

Per type (A→C correct count, out of count-in-type):

| type | top_200 | top_50 | top_20 | top_10 |
|---|---|---|---|---|
| knowledge-update | 10→10 / 10 | 10→10 / 10 | 10→10 / 10 | 9→8 / 10 |
| multi-session | 5→9 / 10 | 5→8 / 10 | 5→7 / 10 | 3→5 / 10 |
| single-session-assistant | 10→10 / 10 | 10→10 / 10 | 10→9 / 10 | 8→8 / 10 |
| single-session-preference | 9→10 / 10 | 7→10 / 10 | 6→10 / 10 | 5→10 / 10 |
| single-session-user | 10→10 / 10 | 10→10 / 10 | 10→10 / 10 | 10→10 / 10 |
| temporal-reasoning | 4→10 / 10 | 4→10 / 10 | 3→10 / 10 | 4→10 / 10 |

## 2. Flips at top_200 (match by question_id)

- fixed (A FAIL → C PASS): 11 — 0a34ad58, 0a995998, 2ce6a0f2, 4dfccbf8, 982b5123, 81507db6, gpt4_1d4ab0c9, gpt4_7ddcf75f, gpt4_59149c77, gpt4_d12ceb0e, gpt4_85da3956
- regressed (A PASS → C FAIL): 0 — (none)
- same PASS: 48
- same FAIL: 1 — 7405e8b1

## 3. Date questions (A→C by cutoff)

Set (8): 4dfccbf8, 982b5123, gpt4_1d4ab0c9, gpt4_59149c77, gpt4_7ddcf75f, gpt4_85da3956, 2ce6a0f2, 81507db6

| qid | type | top_200 | top_50 | top_20 | top_10 |
|---|---|---|---|---|---|
| 4dfccbf8 | temporal-reasoning | FAIL→PASS | FAIL→PASS | FAIL→PASS | FAIL→PASS |
| 982b5123 | temporal-reasoning | FAIL→PASS | FAIL→PASS | FAIL→PASS | FAIL→PASS |
| gpt4_1d4ab0c9 | temporal-reasoning | FAIL→PASS | FAIL→PASS | FAIL→PASS | FAIL→PASS |
| gpt4_59149c77 | temporal-reasoning | FAIL→PASS | FAIL→PASS | FAIL→PASS | FAIL→PASS |
| gpt4_7ddcf75f | temporal-reasoning | FAIL→PASS | FAIL→PASS | FAIL→PASS | FAIL→PASS |
| gpt4_85da3956 | temporal-reasoning | FAIL→PASS | FAIL→PASS | FAIL→PASS | FAIL→PASS |
| 2ce6a0f2 | multi-session | FAIL→PASS | FAIL→FAIL | FAIL→FAIL | FAIL→FAIL |
| 81507db6 | multi-session | FAIL→PASS | FAIL→PASS | FAIL→FAIL | FAIL→FAIL |

## 4. The 12 lme_A failures at top_200 (A→C by cutoff)

lme_A top_200 failures (12): 0a34ad58, 0a995998, 2ce6a0f2, 4dfccbf8, 7405e8b1, 982b5123, 81507db6, gpt4_1d4ab0c9, gpt4_7ddcf75f, gpt4_59149c77, gpt4_d12ceb0e, gpt4_85da3956

| qid | type | top_200 | top_50 | top_20 | top_10 |
|---|---|---|---|---|---|
| 0a34ad58 | single-session-preference | FAIL→PASS | FAIL→PASS | PASS→PASS | FAIL→PASS |
| 0a995998 | multi-session | FAIL→PASS | FAIL→PASS | FAIL→PASS | FAIL→FAIL |
| 2ce6a0f2 | multi-session | FAIL→PASS | FAIL→FAIL | FAIL→FAIL | FAIL→FAIL |
| 4dfccbf8 | temporal-reasoning | FAIL→PASS | FAIL→PASS | FAIL→PASS | FAIL→PASS |
| 7405e8b1 | multi-session | FAIL→FAIL | FAIL→FAIL | FAIL→FAIL | FAIL→FAIL |
| 982b5123 | temporal-reasoning | FAIL→PASS | FAIL→PASS | FAIL→PASS | FAIL→PASS |
| 81507db6 | multi-session | FAIL→PASS | FAIL→PASS | FAIL→FAIL | FAIL→FAIL |
| gpt4_1d4ab0c9 | temporal-reasoning | FAIL→PASS | FAIL→PASS | FAIL→PASS | FAIL→PASS |
| gpt4_7ddcf75f | temporal-reasoning | FAIL→PASS | FAIL→PASS | FAIL→PASS | FAIL→PASS |
| gpt4_59149c77 | temporal-reasoning | FAIL→PASS | FAIL→PASS | FAIL→PASS | FAIL→PASS |
| gpt4_d12ceb0e | multi-session | FAIL→PASS | FAIL→PASS | FAIL→PASS | FAIL→FAIL |
| gpt4_85da3956 | temporal-reasoning | FAIL→PASS | FAIL→PASS | FAIL→PASS | FAIL→PASS |

## 5. All lme_C failures at top_200

lme_C top_200 failures (1); each qid links to its trace:

| qid | type | lme_A verdict | lme_C verdict | in the 8 date questions? |
|---|---|---|---|---|
| [7405e8b1](traces/7405e8b1.json) | multi-session | FAIL | FAIL | no |
