# Run C — LoCoMo conv0, session-date — audit

**Setup.** mem0 46c6add (code/session-date) · extraction gpt-4o-mini · embedder text-embedding-3-small · session dates ON (forward_timestamp=1; created_at = session datetime) · answerer gpt-5 · judge gpt-5 · top_k 200. Store dump: [dump/schema.md](dump/schema.md).

Failures audited: **11** (all top_200 FAIL for this run).

## Step 2 — updates and deletes (history.jsonl)

| event | count | example record id |
|---|---|---|
| ADD | 771 | 3a53293f-e014-4196-8a56-8016842dc237 |
| UPDATE | 0 | — |
| DELETE | 0 | — |
| **total** | **771** | |

_Code capability:_ Mem0 **can** update and delete: `mem0/memory/main.py:_update_memory` (L2052) and `_delete_memory` (L2114), chosen per fact by the extractor inside `_add_to_vector_store` (ADD/UPDATE/DELETE/NONE). In this run the extractor emitted only ADD.

## Counts

| label | n |
|---|---|
| ANSWERED_WRONG | 6 |
| NEVER_STORED | 4 |
| JUDGED_WRONG | 1 |

| failed_operation | n |
|---|---|
| answer | 6 |
| add | 4 |
| judge | 1 |

**Secondary labels** (primary counted above; listed, not double-counted): conv0_q11 → NOT_RETRIEVED (search).

## Index

| qid | category | label | failed_operation | best evidence rank | answer mem retrieved/stored | cause |
|---|---|---|---|---|---|---|
| [conv0_q11](questions/conv0_q11.md) | multi-hop | NEVER_STORED | add | NR | 0/2 | Extraction dropped the apposition 'my home country, Sweden' from D4:3 to 'grandma in Sweden'; no memory states Caroline's home country is Sweden, so the home-country→Sweden hop was never stored. |
| [conv0_q26](questions/conv0_q26.md) | temporal | NEVER_STORED | add | NR | 0/0 | Extraction dropped 'this book I read last year' from D7:8; no memory holds the 2022 reading year. |
| [conv0_q32](questions/conv0_q32.md) | multi-hop | ANSWERED_WRONG | answer | 2 | 66/84 | All 3 event memories are in the prompt, but the answerer returned empty (completion hit the 4096-token cap). |
| [conv0_q37](questions/conv0_q37.md) | multi-hop | ANSWERED_WRONG | answer | 2 | 22/23 | Melanie's sunset painting is retrieved and in the prompt, but the answerer returned a different, later abstract blue painting. |
| [conv0_q40](questions/conv0_q40.md) | multi-hop | ANSWERED_WRONG | answer | 1 | 22/22 | Both 2023 beach visits are retrieved and in the prompt (ranks 1-3 and 18) but the answerer counted 1, not 2. |
| [conv0_q66](questions/conv0_q66.md) | multi-hop | ANSWERED_WRONG | answer | 7 | 5/5 | The 'roast marshmallows, tell stories' memory is retrieved and in the prompt (rank 14) but the answerer answered only about hiking. |
| [conv0_q85](questions/conv0_q85.md) | single-hop | ANSWERED_WRONG | answer | 67 | 10/46 | The 'researching adoption agencies' memory is in the top-200 and prompt (rank 102; best adoption rank 67) but the answerer omitted it. |
| [conv0_q94](questions/conv0_q94.md) | single-hop | JUDGED_WRONG | judge | 7 | 1/2 | Answer contains the exact gold 'art and self-expression'; judged FAIL on a referent the question itself gets wrong. |
| [conv0_q133](questions/conv0_q133.md) | single-hop | NEVER_STORED | add | NR | 0/0 | The cafe-sign caption WAS sent to add() (mem0_trace L6980: 'The image shows: ...not being able to leave') but gpt-4o-mini extracted no memory of the sign text. |
| [conv0_q138](questions/conv0_q138.md) | single-hop | ANSWERED_WRONG | answer | 5 | 4/4 | The abstract-blue painting memory is retrieved and in the prompt (rank 5) but the answerer returned a different Caroline painting. |
| [conv0_q140](questions/conv0_q140.md) | single-hop | NEVER_STORED | add | NR | 0/0 | The poster caption 'trans lives matter' WAS sent to add() (mem0_trace L7437) but gpt-4o-mini extracted no memory of the poster text. |

## Answer-stage failures (model, prompt or context)

Recorded per-question detail for the answer-stage failures.

| qid | verdict @10/@20/@50/@200 | gold-memory ranks in prompt | prompt tokens | answer @200 (first 80) | judge reason (first 80) |
|---|---|---|---|---|---|
| [conv0_q32](questions/conv0_q32.md) | CORRECT / CORRECT / CORRECT / WRONG | 2, 3, 4, 8, 9, 10, 11, 12, 13, 15, 16, 17 (+54 more) | 8710 | (empty) | The generated answer is empty and does not mention Pride parade, school speech,  |
| [conv0_q37](questions/conv0_q37.md) | CORRECT / CORRECT / WRONG / WRONG | 2, 5, 7, 8, 12, 16, 17, 21, 30, 31, 33, 35 (+10 more) | 8102 | An abstract painting with peaceful blue streaks to convey tranquility (around Oc | The gold answer is 'sunset,' but the generated answer describes an abstract blue |
| [conv0_q40](questions/conv0_q40.md) | WRONG / WRONG / CORRECT / WRONG | 1, 2, 3, 7, 14, 15, 18, 20, 21, 30, 35, 44 (+10 more) | 8909 | 1 | The gold answer is 2, but the generated answer says 1, so it contains no correct |
| [conv0_q66](questions/conv0_q66.md) | WRONG / WRONG / WRONG / WRONG | 7, 10, 13, 14, 16 | 8308 | She hikes in the mountains with her family, exploring the forests and taking in  | The generated answer mentions hiking and enjoying views but does not include roa |
| [conv0_q85](questions/conv0_q85.md) | WRONG / WRONG / WRONG / WRONG | 67, 97, 102, 105, 108, 111, 115, 135, 165, 200 | 8243 | Caroline planned to attend a transgender/LGBTQ conference in July 2023, host an  | The generated plans (conference, art show, and nature outing) do not include or  |
| [conv0_q138](questions/conv0_q138.md) | CORRECT / CORRECT / WRONG / WRONG | 5, 87, 161, 162 | 8790 | A painting with colorful brushstrokes on a red-and-blue background that symboliz | The generated answer lacks the abstract style, blue streaks, and the detail that |
