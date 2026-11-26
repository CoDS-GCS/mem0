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

---

## Caveats (read before comparing latencies or absolute accuracy)

- **Extraction gateway was single-slot.** Luna's extraction went through a Sub2API subscription gateway limited to **1 concurrent request**, while the run drove it with **5 workers**. The 4 surplus workers were constantly bounced with HTTP 429 (concurrency-limit) and retried, so extraction was effectively serialized and every add paid repeated retry/back-off latency.
- **A second project shared the VM.** **MemClaw** ran its own ingest on the same machine on **2026-11-25 09:00–12:00 UTC**, competing for the 6 host CPUs, disk, and the shared Qdrant/TEI; Luna's Qdrant insert/search timeouts spike in that window.
- **Latencies are therefore NOT comparable to the GPT-OSS run.** Luna's add/search wall-times reflect gateway throttling and CPU/disk contention, not the model. Only accuracy (which is independent of timing) should be compared across the two runs.
- **14 questions were re-answered in step 0a.** Their GPT-5 answer+judge failed mid-run when the OpenAI key ran out of credits (empty answers). They were repaired by regenerating answer+judge from the retrieval already captured for them during the run (no re-ingest, no re-search; other questions untouched). Repaired question_ids: `71a3fd6b`, `71017277`, `7405e8b1`, `726462e0`, `75499fd8`, `778164c6`, `77eafa52`, `94f70d80`, `81507db6`, `982b5123`, `gpt4_59149c77`, `gpt4_7ddcf75f`, `gpt4_85da3956`, `gpt4_d12ceb0e`.

## Per-question comparison vs Mem0 published (top_200)

Columns: **Lu**=our Luna, **OS**=our GPT-OSS-120B, **P120**=Mem0 published GPT-OSS-120B (parasail), **PG5**=Mem0 published GPT-5. ✓=PASS ✗=FAIL —=not recorded. Answers trimmed; full answers (ours and Mem0's) in the bundle `published_per_question.csv` / `.json`.

| question_id | type | gold | Lu | OS | P120 | PG5 | our Luna answer | Mem0 P120 answer |
|---|---|---|:--:|:--:|:--:|:--:|---|---|
| `06db6396` | know-upd | 5 | ✓ | ✓ | ✓ | ✓ | 5 projects. | 5 projects. |
| `0a995998` | multi | 3 | ✗ | ✗ | ✓ | ✗ | 2 — the replacement Zara boots and yo… | 3 items: pick up the navy blazer (dry… |
| `0a34ad58` | ss-preference | The user would prefer… | ✓ | ✗ | ✓ | ✓ | Here are simple ways to make Tokyo tr… | Here are simple, low‑stress ways to g… |
| `09d032c9` | ss-preference | The user would prefer… | ✓ | ✓ | ✓ | ✓ | Here are quick wins that usually help… | Here are quick wins to extend your ph… |
| `07b6f563` | ss-preference | The user would prefer… | ✓ | ✓ | ✓ | ✓ | - Screen protection: Tempered-glass p… | Here are useful add-ons for your iPho… |
| `0e5e2d1a` | ss-assistant | 38 subjects | ✓ | ✓ | ✓ | ✓ | 38 subjects. | 38 subjects. |
| `0ea62687` | multi | 2 | ✓ | ✓ | ✓ | ✓ | 2 MPG more. | About 2 MPG more. |
| `10d9b85a` | multi | 3 days | ✓ | ✓ | ✓ | ✓ | 3 days (lecture on Apr 10 and a two-d… | 3 days. (Apr 10 lecture; Apr 17–18 wo… |
| `0f05491a` | know-upd | 120 | ✓ | ✓ | ✓ | ✓ | 120 Stars. | 120 stars within 12 months. |
| `15745da0_abs` | ss-user | You did not mention t… | ✓ | ✓ | ✓ | ✓ | The information provided is not enoug… | The information provided is not enoug… |
| `184da446` | know-upd | 220 | ✗ | ✓ | ✓ | ✓ | 200 pages. | 220 pages. |
| `18bc8abd` | know-upd | Kansas City Masterpie… | ✓ | ✓ | ✓ | ✓ | Kansas City Masterpiece. | Kansas City Masterpiece BBQ sauce. |
| `195a1a1b` | ss-preference | The user would prefer… | ✓ | ✓ | ✗ | ✓ | Here are calm, screen-light ideas tha… | Here are some easy, wind‑down‑friendl… |
| `1c0ddc50` | ss-preference | The user would prefer… | ✓ | ✓ | ✓ | ✗ | Here are focused options you can rota… | Here are a few commute‑friendly optio… |
| `1da05512` | ss-preference | The user would prefer… | ✓ | ✓ | ✓ | ✓ | If you’re already tight on space and … | If you’re hitting your storage limit … |
| `2133c1b5_abs` | know-upd | The information provi… | ✓ | ✓ | ✓ | ✓ | The information provided is not enoug… | I don’t have any record of a Shinjuku… |
| `21436231` | ss-user | 12 | ✓ | ✓ | ✓ | ✓ | 12 | Twelve. |
| `2ce6a0f2` | multi | 4 | ✗ | ✗ | ✓ | ✓ | 0 | 4 (Women in Art exhibition; Children’… |
| `3249768e` | ss-assistant | Absinthe | ✓ | ✓ | ✓ | ✓ | Absinthe. | Absinthe. |
| `32260d93` | ss-preference | The user would prefer… | ✓ | ✓ | ✓ | ✓ | Here are a few tailored picks for ton… | Pick a vibe: - True‑crime: Mindhunter… |
| `35a27287` | ss-preference | The user would prefer… | ✓ | ✓ | ✓ | ✓ | The information provided is not enoug… | A few likely-to-run picks for this Sa… |
| `36580ce8` | ss-user | bronchitis | ✓ | ✓ | ✓ | ✓ | Bronchitis. | Bronchitis. |
| `3d86fd0a` | ss-user | a coffee shop in the … | ✓ | ✓ | ✓ | ✓ | At a coffee shop in the city. | At a coffee shop in the city. |
| `4c36ccef` | ss-assistant | Roscioli | ✓ | ✓ | ✓ | ✓ | Roscioli. | Roscioli. |
| `4dfccbf8` | temporal | I started taking ukul… | ✗ | ✗ | ✓ | ✓ | The information provided is not enoug… | You started ukulele lessons with Rach… |
| `50635ada` | know-upd | Premier Silver | ✓ | ✓ | ✓ | ✓ | Premier Silver. | Premier Silver. |
| `58470ed2` | ss-assistant | According to Borges, … | ✓ | ✓ | ✓ | ✓ | “The Library is a sphere whose exact … | Borges said the Library is a sphere w… |
| `6cb6f249` | multi | 17 days | ✓ | ✓ | ✓ | ✓ | 17 days. | 17 days total (7 in mid‑January + 10 … |
| `5a4f22c0` | know-upd | TechCorp | ✓ | ✓ | ✓ | ✓ | TechCorp. | TechCorp. |
| `618f13b2` | know-upd | six | ✓ | ✓ | ✓ | ✓ | Six times. | 6 times. |
| `71a3fd6b` | ss-assistant | +49 (0) 62 32 / 14 23… | ✓ | ✓ | ✓ | ✓ | +49 (0) 62 32 / 14 23 - 0 | +49 (0) 62 32 / 14 23 - 0 |
| `71017277` | temporal | my aunt | ✓ | ✓ | ✓ | ✓ | Your aunt. | Your aunt. |
| `7405e8b1` | multi | Yes. | ✗ | ✗ | ✗ | ✗ | The information provided is not enoug… | The information provided is not enoug… |
| `726462e0` | ss-user | 10% | ✓ | ✓ | ✓ | ✓ | 10% | 10% |
| `75499fd8` | ss-user | Golden Retriever | ✓ | ✓ | ✓ | ✓ | Golden Retriever. | Golden Retriever. |
| `778164c6` | ss-assistant | Grilled Snapper with … | ✓ | ✓ | ✓ | ✓ | Jamaican escovitch fish. Note: the fr… | Grilled Snapper with Mango Salsa. |
| `77eafa52` | multi | $300 | ✓ | ✓ | ✓ | ✓ | $300 more. | $300 more. |
| `94f70d80` | ss-user | 4 hours | ✓ | ✓ | ✓ | ✓ | 4 hours. | 4 hours. |
| `81507db6` | multi | 3 | ✗ | ✗ | ✓ | ✓ | 0 | 3 |
| `982b5123` | temporal | Five months ago | ✗ | ✗ | ✓ | ✓ | You haven’t booked it yet as of May 2… | About 5 months ago. |
| `a1eacc2a` | know-upd | seven | ✓ | ✓ | ✓ | ✓ | 7 | 7 |
| `ad7109d1` | ss-user | 500 Mbps | ✓ | ✓ | ✓ | ✓ | 500 Mbps. | 500 Mbps. |
| `a40e080f` | ss-assistant | Patagonia and Southwe… | ✓ | ✓ | ✓ | ✓ | Patagonia and Southwest Airlines. | Patagonia and Southwest Airlines. |
| `a3045048` | temporal | 7 days. 8 days (inclu… | ✓ | ✓ | ✓ | ✓ | 7 days. | 7 days. |
| `b0479f84` | ss-preference | The user would prefer… | ✓ | ✓ | ✓ | ✓ | Here are quick, tonight-friendly pick… | Here are a few great picks for tonigh… |
| `bc8a6e93_abs` | ss-user | You did not mention t… | ✓ | ✓ | ✓ | ✓ | The information provided is not enoug… | The information provided is not enoug… |
| `c960da58` | ss-user | 20 | ✓ | ✓ | ✓ | ✓ | 20 | 20 |
| `caf03d32` | ss-preference | The user would prefer… | ✓ | ✓ | ✗ | ✗ | Here are quick wins that make a big d… | Here are quick wins that reliably imp… |
| `ceb54acb` | ss-assistant | I suggested 'sexual f… | ✓ | ✓ | ✓ | ✓ | The other four were: - Sexual fixatio… | The other four were: - Sexual fixatio… |
| `dfde3500` | know-upd | Wednesday | ✓ | ✓ | ✓ | ✓ | Wednesdays (in the evening). | Wednesday. |
| `e48988bc` | ss-assistant | Patagonia | ✓ | ✓ | ✓ | ✓ | Patagonia — noted for organic and rec… | Patagonia. They were noted for sustai… |
| `edced276_abs` | multi | The information provi… | ✓ | ✓ | ✓ | ✓ | I have 10 days for Hawaii. I don’t ha… | The information provided is not enoug… |
| `gpt4_1d4ab0c9` | temporal | 24 days. 25 days (inc… | ✗ | ✗ | ✓ | ✓ | 0 days. Both happened on November 25,… | 24 days. |
| `e982271f` | ss-assistant | Revolution Hall | ✓ | ✓ | ✓ | ✓ | Revolution Hall. | Revolution Hall. |
| `gpt4_2c50253f` | temporal | 6:45 AM | ✓ | ✓ | ✓ | ✓ | 6:45 AM.  Is 6:45 AM still working fo… | 6:45 AM. |
| `gpt4_2d58bcd6` | temporal | 'The Hate U Give' | ✓ | ✓ | ✓ | ✓ | The Hate U Give. | The Hate U Give. |
| `gpt4_59149c77` | temporal | 7 days. 8 days (inclu… | ✗ | ✗ | ✓ | ✓ | 1 day. | 8 days. |
| `gpt4_7ddcf75f` | temporal | 3 days ago. 4 days (i… | ✗ | ✗ | ✓ | ✓ | You haven’t gone yet—as of today (Tue… | 3 days ago (on Saturday, June 17, 202… |
| `gpt4_85da3956` | temporal | 3 weeks ago | ✗ | ✗ | ✓ | ✓ | Yousa question tricky! Mesa no know d… | About 3 weeks ago (22 days). |
| `gpt4_d12ceb0e` | multi | 59.6 | ✗ | ✗ | ✗ | ✓ | 56.6 years (you 29, mom 52, dad 55, g… | I have your parents’ and grandparents… |

Overall on these 60 (computed from the table above): Luna 48/60 = 80.0%, GPT-OSS 48/60 = 80.0%, Mem0-120B 56/60 = 93.3%, Mem0-GPT5 56/60 = 93.3%.

## Provenance

_Mem0 published only top_200, so published columns are top_200 only._

| column | source file | fields |
|---|---|---|
| luna | `runs/lme_A_default_gpt6luna_60q/longmemeval_results_20261126_023541.json` | cutoff_results.<cut>.judgment, cutoff_results.top_200.generated_answer |
| oss | `runs/lme_A_default_oss120b_60q/longmemeval_results_20261118_190008.json` | cutoff_results.<cut>.judgment, cutoff_results.top_200.generated_answer |
| pub120b | `memory-benchmarks/results/oss/longmemeval_parasail_120b.json` | cutoff_results.top_200.judgment, cutoff_results.top_200.generated_answer (by question_id) |
| pubgpt5 | `memory-benchmarks/results/oss/longmemeval_gpt5.json` | cutoff_results.top_200.judgment, cutoff_results.top_200.generated_answer (by question_id; file stores each qid twice, take the copy with cutoff_results) |

Every per-type and overall accuracy number in `results.tex` and in the tables above is computed from `published_per_question.{csv,json}`, so it can be recomputed independently from those files.
