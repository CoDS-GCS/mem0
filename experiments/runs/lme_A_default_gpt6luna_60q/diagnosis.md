# Diagnosis — why our GPT-OSS run trails Mem0's published GPT-OSS-120B on the same 60 questions

Evidence only. Numbers come from the two runs' `longmemeval_results_*.json`, Mem0's
`results/oss/longmemeval_parasail_120b.json`, the mem0 traces, and the dataset
(`data/longmemeval_s_cleaned.json`). Reproduced by `scripts/diagnose_failures.py` and
`scripts/build_per_question_table.py`; per-question rows in
`*_failure_diagnosis.csv` and `published_per_question.csv`.

## 1. Where the gap is (same 60 question_ids, top_200)

| type | our Luna | our GPT-OSS | Mem0 pub 120B | Mem0 pub GPT-5 | our gap to pub-120B |
|---|---|---|---|---|---|
| knowledge-update | 9/10 | 10/10 | 10/10 | 10/10 | 0 |
| multi-session | 5/10 | 5/10 | **8/10** | 8/10 | **−3** |
| single-session-assistant | 10/10 | 10/10 | 10/10 | 10/10 | 0 |
| single-session-preference | 10/10 | 9/10 | 8/10 | 8/10 | **+1** (we win) |
| single-session-user | 10/10 | 10/10 | 10/10 | 10/10 | 0 |
| temporal-reasoning | 4/10 | 4/10 | **10/10** | 10/10 | **−6** |
| **overall** | **48/60** | **48/60** | **56/60** | **56/60** | **−8** |

The 8-question deficit is **entirely temporal-reasoning (−6) and multi-session (−3)**,
partly offset by preference (+1). Our two runs (Luna, GPT-OSS) fail on the **same
questions with the same mode**, so this is a harness/config effect, not a model effect.

## 2. Failure-mode classification of every wrong@top_200 question

A question's "evidence memories" = memories the run extracted from turns the dataset
marks `has_answer=true`. We map every inserted memory id back to its source turn, then
locate those ids in the run's captured top-200 retrieval.

| run | wrong@200 | extraction_miss | retrieval_miss | date_problem | answer/reasoning_miss | judge_disagreement |
|---|---|---|---|---|---|---|
| Luna | 12 | 0 | 0 | **6** | 6 | 0 |
| GPT-OSS | 12 | 0 | 0 | **6** | 6 | 0 |

- **No extraction misses and no retrieval misses at top_200**: for every wrong question
  the evidence memories were extracted and were present in the top-200 context
  (`evidence_in_top200` ≥ 1 for all; recall@200 ≥ 0.4). The failures are downstream of
  retrieval.
- Date_problem = all 6 temporal failures/run. Answer/reasoning_miss = 5 multi-session
  + 1 other (Luna: knowledge-update `184da446` used the pre-update value 200 vs 220;
  GPT-OSS: preference `0a34ad58` answered the literal request instead of stating the
  preference).

## 3. The temporal gap is a date bug (`forward_timestamp=0`) — 6/6 temporal failures

Both runs set **`forward_timestamp=0`**, so every memory's `created_at` is the **ingest
wall-clock (Nov 24–25 2026)**, not the session date (2023). `pct_mem_run_dated = 100%`
for every temporal question. The answerer groups memories under date headings built from
`created_at` (`_to_human_date`), so it sees every event dated Nov 2026 and cannot compute
intervals. The generated answers say so outright:

| question | gold | our answer (verbatim) |
|---|---|---|
| `gpt4_1d4ab0c9` | 24 days | "0 days. Both happened on **November 25, 2026**." (Luna) / "0 days." (OSS) |
| `gpt4_59149c77` | 7 days | "1 day." (Luna) / "0 days — both were on **November 18, 2026**." (OSS) |
| `gpt4_7ddcf75f` | 3 days ago | "you haven't gone yet … that **Nov 26, 2026** …" (Luna) / "your rafting trip was on **Nov 18, 2026** …" (OSS) |
| `982b5123` | Five months ago | "booked it around **June 2026** — about 37 months from now" (OSS) |

Mem0's published 120B scores **10/10** on these same temporal questions, which is only
possible if its memories carried the real session dates. This single setting accounts for
the entire temporal deficit.

## 4. The multi-session gap is counting/aggregation (−3), not retrieval

Multi-session failures have the evidence in context (recall@200 = 0.47–1.0) but the model
under-counts or fails to aggregate across sessions:

| question | gold | our answer | note |
|---|---|---|---|
| `2ce6a0f2` | 4 | "0" (both runs) | evidence retrieved (Luna R@200=1.0), model scanned to 0 |
| `0a995998` | 3 | "2 …" (both runs) | missed one item; all 7 evidence memories in top-200 |
| `81507db6` | 3 | "0" (both runs) | under-count |
| `gpt4_d12ceb0e` | 59.6 | 56.6 (Luna) / "missing your age" (OSS) | one family member's age dropped |

Evidence recall also **degrades sharply at tight cutoffs**, so at top_10/20 the counting
items aren't even all present — micro-averaged evidence recall:

| type | run | @10 | @20 | @50 | @200 |
|---|---|---|---|---|---|
| multi-session | Luna | 38.6 | 52.1 | 62.9 | 86.8 |
| multi-session | GPT-OSS | 16.2 | 33.6 | 54.5 | 73.3 |
| temporal-reasoning | Luna | 50.5 | 60.0 | 75.9 | 88.3 |
| temporal-reasoning | GPT-OSS | 30.3 | 41.5 | 49.4 | 66.3 |
| single-session-user | GPT-OSS | 45.9 | 62.5 | 65.6 | 78.1 |

GPT-OSS extracts ~4.4 memories/add vs Luna's ~2.0, diluting the collection and pushing
evidence to lower ranks — its recall@k is uniformly below Luna's, which is why GPT-OSS
loses more at the tight cutoffs even though both tie at top_200.

## 5. Not causes (ruled out with evidence)

- **Silent memory loss is not a cause.** The 511 (Luna) / 99 (GPT-OSS) "lost" memories are
  timed-out inserts that *did* land in Qdrant (verified: all present with payload+vector),
  so they were retrievable at search time. None of the wrong questions is a retrieval or
  extraction miss. (See `*_lost_memories.csv`.)
- **Judge disagreement: none found.** Every wrong@200 answer is substantively wrong
  (wrong number, wrong date, or an abstention when the answer existed); no case looks
  equivalent-but-failed.
- **Latency/throttling does not affect accuracy** — it changed wall-time, not verdicts.

## 6. Next-run options, ranked by expected effect (suggestions only — nothing changed)

1. **Set `MEM0_FORWARD_TIMESTAMP=1` and re-run the same 60.** Forwards the session date
   into each memory's `created_at` so the answerer can date events. Targets **date_problem
   (6 temporal failures/run)**; expected temporal ≈ 4/10 → ~10/10, i.e. overall ~48 → ~54,
   closing almost the whole gap to Mem0's 56. Highest expected effect, lowest effort.
2. **Raise evidence recall for counting questions.** The multi-session items are present at
   top_200 but thin at tight cutoffs. Options: answer at top_200 only (already the best
   cutoff), add a reranker, or an enumerate-then-count answerer pass. Targets
   **multi-session answer/reasoning_miss (−3)**. Medium effect.
3. **`--max-workers 1` + longer Qdrant client timeout (e.g. 60 s).** Eliminates the insert/
   search timeouts, the Qdrant orphans, and the 429 serialization. Accuracy effect ≈ 0
   (orphans were searchable) but removes the contention/latency confound and makes the run
   reproducible and clean. High hygiene value, low accuracy value.
4. **Give Luna a gateway with real concurrency (or run it at `--max-workers 1`).** The
   Sub2API single-slot gateway serialized extraction under 5 workers (429 storms). Fixes
   wall-time only; no expected accuracy change.

Expected post-fix (options 1+2) overall: ~54–56/60, matching Mem0's published GPT-OSS-120B.
