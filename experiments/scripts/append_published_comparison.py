#!/usr/bin/env python3
"""
append_published_comparison.py — append to a run's README.md:
  * Caveats (gateway concurrency, MemClaw window, latency non-comparability, 0a repairs)
  * Per-question comparison table vs Mem0's published GPT-OSS-120B and GPT-5 (top_200),
    answers trimmed (full answers live in the bundle's published_per_question.{csv,json})
  * Provenance (exact files + fields read)

Reads the canonical table produced by build_per_question_table.py.
"""
from __future__ import annotations
import argparse, glob, json, os


def trim(s, n):
    s = (s or "").replace("\n", " ").strip()
    return (s[: n - 1] + "…") if len(s) > n else s


def v(x):
    return {"PASS": "✓", "FAIL": "✗"}.get(x, "—")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--table-dir", required=True)
    args = ap.parse_args()

    run_dir = os.path.abspath(args.run)
    rows = json.load(open(os.path.join(args.table_dir, "published_per_question.json")))
    prov = json.load(open(os.path.join(args.table_dir, "per_question_provenance.json")))
    manifest = json.load(open(os.path.join(run_dir, "manifest.json")))
    unified = json.load(open(sorted(glob.glob(os.path.join(run_dir, "longmemeval_results_*.json")))[-1]))
    note = unified.get("metadata", {}).get("repair_note", "")
    repaired = []
    if "repaired_question_ids=" in note:
        import ast
        repaired = ast.literal_eval(note.split("repaired_question_ids=", 1)[1].strip())

    L = []
    L.append("\n---\n")
    L.append("## Caveats (read before comparing latencies or absolute accuracy)\n")
    L.append("- **Extraction gateway was single-slot.** Luna's extraction went through a "
             "Sub2API subscription gateway limited to **1 concurrent request**, while the run "
             "drove it with **5 workers**. The 4 surplus workers were constantly bounced with "
             "HTTP 429 (concurrency-limit) and retried, so extraction was effectively serialized "
             "and every add paid repeated retry/back-off latency.")
    L.append("- **A second project shared the VM.** **MemClaw** ran its own ingest on the same "
             "machine on **2026-11-25 09:00–12:00 UTC**, competing for the 6 host CPUs, disk, and "
             "the shared Qdrant/TEI; Luna's Qdrant insert/search timeouts spike in that window.")
    L.append("- **Latencies are therefore NOT comparable to the GPT-OSS run.** Luna's add/search "
             "wall-times reflect gateway throttling and CPU/disk contention, not the model. Only "
             "accuracy (which is independent of timing) should be compared across the two runs.")
    if repaired:
        L.append(f"- **{len(repaired)} questions were re-answered in step 0a.** Their GPT-5 "
                 f"answer+judge failed mid-run when the OpenAI key ran out of credits (empty "
                 f"answers). They were repaired by regenerating answer+judge from the retrieval "
                 f"already captured for them during the run (no re-ingest, no re-search; other "
                 f"questions untouched). Repaired question_ids: "
                 + ", ".join(f"`{q}`" for q in repaired) + ".")
    L.append("")

    # per-question table
    L.append("## Per-question comparison vs Mem0 published (top_200)\n")
    L.append("Columns: **Lu**=our Luna, **OS**=our GPT-OSS-120B, **P120**=Mem0 published "
             "GPT-OSS-120B (parasail), **PG5**=Mem0 published GPT-5. ✓=PASS ✗=FAIL —=not recorded. "
             "Answers trimmed; full answers (ours and Mem0's) in the bundle "
             "`published_per_question.csv` / `.json`.\n")
    L.append("| question_id | type | gold | Lu | OS | P120 | PG5 | our Luna answer | Mem0 P120 answer |")
    L.append("|---|---|---|:--:|:--:|:--:|:--:|---|---|")
    for r in rows:
        L.append("| `{qid}` | {ty} | {gold} | {lu} | {os} | {p120} | {pg5} | {la} | {pa} |".format(
            qid=r["question_id"],
            ty=r["question_type"].replace("single-session-", "ss-").replace("knowledge-update", "know-upd")
               .replace("multi-session", "multi").replace("temporal-reasoning", "temporal"),
            gold=trim(r["gold_answer"], 22),
            lu=v(r["luna_top_200_verdict"]), os=v(r["oss_top_200_verdict"]),
            p120=v(r["pub120b_top_200_verdict"]), pg5=v(r["pubgpt5_top_200_verdict"]),
            la=trim(r["luna_top_200_answer"], 38), pa=trim(r["pub120b_top_200_answer"], 38),
        ))
    L.append("")

    # overall from this table
    def acc(col):
        ok = sum(1 for r in rows if r[col] == "PASS")
        n = sum(1 for r in rows if r[col] in ("PASS", "FAIL"))
        return f"{ok}/{n} = {ok/n*100:.1f}%" if n else "not recorded"
    L.append("Overall on these 60 (computed from the table above): "
             f"Luna {acc('luna_top_200_verdict')}, GPT-OSS {acc('oss_top_200_verdict')}, "
             f"Mem0-120B {acc('pub120b_top_200_verdict')}, Mem0-GPT5 {acc('pubgpt5_top_200_verdict')}.")
    L.append("")

    # provenance
    L.append("## Provenance\n")
    L.append(f"_{prov['note']}_\n")
    L.append("| column | source file | fields |")
    L.append("|---|---|---|")
    for k, s in prov["sources"].items():
        L.append(f"| {k} | `{s['file']}` | {', '.join(s['fields'])}"
                 + (f" ({s['match']})" if s.get('match') else "") + " |")
    L.append("")
    L.append("Every per-type and overall accuracy number in `results.tex` and in the tables above "
             "is computed from `published_per_question.{csv,json}`, so it can be recomputed "
             "independently from those files.")
    L.append("")

    readme = os.path.join(run_dir, "README.md")
    with open(readme, "a", encoding="utf-8") as fh:
        fh.write("\n".join(L))
    print(f"appended caveats + per-question table + provenance to {readme}")


if __name__ == "__main__":
    main()
