add ❌ → date ✅ → maintenance n.a. → search ❌ (best evidence rank NR/200) → answer ❌ (evidence not in prompt) → judge ✅

# conv0_q140 — single-hop — NEVER_STORED

## Question
| field | value |
|---|---|
| question | What did the posters at the poetry reading say? |
| gold | "Trans Lives Matter" |
| our answer (top_200) | Affirming, supportive messages about self-expression and celebrating transgender identities—signaling it was a safe, empowering space for everyone. |
| verdict | WRONG |
| judge reason | The generated answer does not include the specific slogan “Trans Lives Matter” or a clear paraphrase of it, providing only vague supportive themes instead. |

## Source turns (dataset)
- **D17:19** · Caroline · 10:31 am on 13 October, 2023: "It was a transgender poetry reading where transgender people shared their stories through poetry. It was extra special 'cause it was a safe place for self-expression and it was really empowering to hear others share and celebrate their identities."
    - _[image caption] a photography of a sign that says trans lives matter_

## Memories created from the source turns
_Attribution from the recorded add() mapping; 'contains gold?' = exact gold string ""Trans Lives Matter"", case-insensitive._

| source turn | id | created_at | contains gold? | rank in top-200 | dump line | text |
|---|---|---|---|---|---|---|
| D17:19 | `bb42f041` | 2023-10-13 | no | 14 | L690 | Caroline attended a transgender poetry reading on October 6, 2023, where transgender individuals shared their stories through poetry. She found it empowering and special as it provided a safe space for self-expression and celebration of identities. |

### Other memories that contain the gold (not from a source turn)

none

**Answer memories (contain gold): stored 0, retrieved 0** (in the recorded top-200).

## What search returned (recorded top-200)
- query: What did the posters at the poetry reading say?
- best evidence rank: NR (no answer-memory in top-200)
- full 200 in [./conv0_q140.json](./conv0_q140.json); ★ = answer memory (contains gold)

| rank | score | created_at | text |
|---|---|---|---|
| 1 | 0.7875 | 2023-10-13 | Caroline felt the poetry reading was special because it provided a safe space for self-expression and celebration of identities. |
| 2 | 0.7634 | 2023-10-13 | Caroline shared a drawing of a woman in a dress, inspired by the transgender pride and strength she felt at the poetry reading. |
| 3 | 0.6094 | 2023-10-13 | Caroline described the atmosphere of the poetry reading as electric with energy and support, and was inspired to create art afterward. |
| 4 | 0.6078 | 2023-10-13 | Caroline described the poetry reading as electric with energy and support, inspiring her to create some art afterward. |
| 5 | 0.6059 | 2023-10-13 | Caroline described the energy in the room during the poetry reading as electric, filled with support and inspiration. |
| 6 | 0.5988 | 2023-10-13 | Caroline described the poetry reading as electric with energy and support, inspiring her to create art. |
| 7 | 0.5936 | 2023-10-13 | Caroline attended a poetry reading on October 6, 2023, and found it to be a powerful experience. |
| 8 | 0.5906 | 2023-10-13 | Melanie has not attended a poetry reading before and is curious about Caroline's recent experience at one. |
| 9 | 0.5764 | 2023-10-13 | Caroline attended a transgender poetry reading on October 6, 2023, where transgender individuals shared their stories through poetry, creating a powerful and empowering atmosphere. |
| 10 | 0.5728 | 2023-10-13 | Caroline attended a transgender poetry reading on October 6, 2023, where transgender individuals shared their stories through poetry, creating a powerful and empowering atmosphere for self-expression. |

## What the answerer was given and said (recorded)
- **no answer memory in the top-200**, so the answer-bearing fact was not in the answerer prompt.
  - the gold string ""Trans Lives Matter"" is absent from the recorded prompt (eval_trace line 1688).
- recorded answer: (empty)

## Label
**NEVER_STORED** · failed_operation **add** · `mem0/memory/main.py:_add_to_vector_store (fact extraction via gpt-4o-mini; the image caption WAS in the add input, mem0_trace add.request line 7437, but no fact was extracted from it)`

The poster text WAS sent to add(): the recorded add.request (mem0_trace line 7437) ends '…[Sharing image - query: transgender poetry reading trans pride flags. The image shows: a photography of a sign that says trans lives matter]'. gpt-4o-mini extracted only the poetry-reading event (bb42f041) and no memory holds the slogan, so with nothing stored search and answer cannot recover it; the loss is at extraction (add), not the harness input.

## Links
- record: [./conv0_q140.json](./conv0_q140.json)
- dump: [memories](../dump/memories.jsonl) · [entities](../dump/entities.jsonl) · [history](../dump/history.jsonl) · [messages](../dump/messages.jsonl) · [schema](../dump/schema.md)
- results file (evaluation #140): [../../../runs/2026-11-14_0302-locomo-conv0-session-date/locomo_results_20261114_060432_repaired.json](../../../runs/2026-11-14_0302-locomo-conv0-session-date/locomo_results_20261114_060432_repaired.json)
- eval_trace: ../../../runs/2026-11-14_0302-locomo-conv0-session-date/eval_trace.jsonl.gz (answerer top_200 at line 1688)
- mem0_trace: ../../../runs/2026-11-14_0302-locomo-conv0-session-date/mem0_trace.jsonl.gz (add.request/response lines in the .json)
- run README: [../../../runs/2026-11-14_0302-locomo-conv0-session-date/README.md](../../../runs/2026-11-14_0302-locomo-conv0-session-date/README.md)
