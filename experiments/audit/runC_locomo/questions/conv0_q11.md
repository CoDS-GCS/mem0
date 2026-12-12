add ❌ → date ✅ → maintenance n.a. → search ❌ (best evidence rank NR/200) → answer ❌ (evidence not in prompt) → judge ✅

# conv0_q11 — multi-hop — NEVER_STORED

## Question
| field | value |
|---|---|
| question | Where did Caroline move from 4 years ago? |
| gold | Sweden |
| our answer (top_200) | From her home country. |
| verdict | WRONG |
| judge reason | The generated answer is vague ('her home country') and does not mention Sweden, so it includes none of the gold answer's items. |

## Source turns (dataset)
- **D3:13** · Caroline · 7:55 pm on 9 June, 2023: "Yeah, I'm really lucky to have them. They've been there through everything, I've known these friends for 4 years, since I moved from my home country. Their love and help have been so important especially after that tough breakup. I'm super thankful. Who supports you, Mel?"
- **D4:3** · Caroline · 10:37 am on 27 June, 2023: "Thanks, Melanie! This necklace is super special to me - a gift from my grandma in my home country, Sweden. She gave it to me when I was young, and it stands for love, faith and strength. It's like a reminder of my roots and all the love and support I get from my family."

## Memories created from the source turns
_Attribution from the recorded add() mapping; 'contains gold?' = exact gold string "Sweden", case-insensitive._

| source turn | id | created_at | contains gold? | rank in top-200 | dump line | text |
|---|---|---|---|---|---|---|
| D3:13 | `fd231397` | 2023-06-09 | no | 1 | L67 | Caroline has known her friends for 4 years since moving from her home country, and their love and support have been crucial for her, especially after a tough breakup. |
| D3:13 | `d4584b49` | 2023-06-09 | no | NOT RETRIEVED | L61 | Caroline feels super thankful for her friends' support during challenging times. |
| D4:3 | `a06ebadb` | 2023-06-27 | yes | NOT RETRIEVED | L88 | Caroline's necklace, featuring a cross and a heart, is a special gift from her grandma in Sweden, given to her when she was young. It symbolizes love, faith, and strength, serving as a reminder of her roots and the support she receives from her family. |

### Other memories that contain the gold (not from a source turn)

| from turn | id | created_at | contains gold? | rank in top-200 | dump line | text |
|---|---|---|---|---|---|---|
| D4:4 | `1e759356` | 2023-06-27 | yes | NOT RETRIEVED | L72 | Caroline treasures a necklace featuring a cross and a heart, which was a gift from her grandma in Sweden, symbolizing love, faith, and strength. |

**Answer memories (contain gold): stored 2, retrieved 0** (in the recorded top-200).

## What search returned (recorded top-200)
- query: Where did Caroline move from 4 years ago?
- best evidence rank: NR (no answer-memory in top-200)
- full 200 in [./conv0_q11.json](./conv0_q11.json); ★ = answer memory (contains gold)

| rank | score | created_at | text |
|---|---|---|---|
| 1 | 0.6425 | 2023-06-09 | Caroline has known her friends for 4 years since moving from her home country, and their love and support have been crucial for her, especially after a tough breakup. |
| 2 | 0.5964 | 2023-06-09 | Caroline participated in a school event around June 2, 2023, where she talked about her transgender journey and encouraged students to get involved in the LGBTQ community, reflecting on her progress since starting her transition three years ago. |
| 3 | 0.5674 | 2023-09-13 | Caroline started playing acoustic guitar about five years ago, finding it a great way to express herself and escape into her emotions. |
| 4 | 0.5674 | 2023-08-28 | Caroline started playing acoustic guitar about five years ago, finding it a great way to express herself and escape into her emotions. |
| 5 | 0.5674 | 2023-08-28 | Caroline started playing acoustic guitar about five years ago, finding it a great way to express herself and escape into her emotions. |
| 6 | 0.5671 | 2023-08-28 | Caroline plays acoustic guitar, which she started about five years ago, and finds it a great way to express herself and escape into her emotions. |
| 7 | 0.5481 | 2023-06-27 | Caroline has a hand-painted bowl made by a friend for her 18th birthday ten years ago, which holds sentimental value and reminds her of art and self-expression. |
| 8 | 0.5132 | 2023-08-28 | Caroline has been playing acoustic guitar for about five years, using it as a way to express her emotions and escape into her feelings. |
| 9 | 0.5124 | 2023-08-28 | Caroline has been playing acoustic guitar for about five years, using it as a way to express herself and escape into her emotions. |
| 10 | 0.5124 | 2023-08-28 | Caroline has been playing acoustic guitar for about five years, using it as a way to express herself and escape into her emotions. |

## What the answerer was given and said (recorded)
- **no answer memory in the top-200**, so the answer-bearing fact was not in the answerer prompt.
  - the gold string "Sweden" is absent from the recorded prompt (eval_trace line 527).
- recorded answer: From her home country. (full chain-of-thought in .json)
- recorded token usage: prompt 8682 / completion 1113 / total 9795 · finish_reason: not recorded

## Label
**NEVER_STORED** · failed_operation **add** · `mem0/memory/main.py:_add_to_vector_store (fact extraction via gpt-4o-mini); mem0 ref code/session-date @46c6add`
_Secondary label:_ **NOT_RETRIEVED** · failed_operation **search** · `mem0/utils/scoring.py:score_and_rank (invoked by mem0/memory/main.py:_search_vector_store); mem0 ref code/session-date @46c6add`

D4:3 ('a gift from my grandma in my home country, Sweden') produced one memory, a06ebadb, which records 'grandma in Sweden' — the grandma's location — and drops the apposition that Sweden is Caroline's own home country. The D3:13 memory fd231397 (rank 1) says Caroline 'moved from her home country' but never names Sweden, so no single memory joins 'moved from home country' with 'home country = Sweden', and no memory states Caroline moved from Sweden. The primary loss is at extraction (NEVER_STORED / add). Secondarily, the two 'grandma in Sweden' memories (a06ebadb, 1e759356) are themselves absent from the recorded top-200, so a retrieval miss (NOT_RETRIEVED / search) also stands — recorded as secondary_label.

## Links
- record: [./conv0_q11.json](./conv0_q11.json)
- dump: [memories](../dump/memories.jsonl) · [entities](../dump/entities.jsonl) · [history](../dump/history.jsonl) · [messages](../dump/messages.jsonl) · [schema](../dump/schema.md)
- results file (evaluation #11): [../../../runs/2026-11-14_0302-locomo-conv0-session-date/locomo_results_20261114_060432_repaired.json](../../../runs/2026-11-14_0302-locomo-conv0-session-date/locomo_results_20261114_060432_repaired.json)
- eval_trace: ../../../runs/2026-11-14_0302-locomo-conv0-session-date/eval_trace.jsonl.gz (answerer top_200 at line 527)
- mem0_trace: ../../../runs/2026-11-14_0302-locomo-conv0-session-date/mem0_trace.jsonl.gz (add.request/response lines in the .json)
- run README: [../../../runs/2026-11-14_0302-locomo-conv0-session-date/README.md](../../../runs/2026-11-14_0302-locomo-conv0-session-date/README.md)
