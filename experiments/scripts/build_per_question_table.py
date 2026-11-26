#!/usr/bin/env python3
"""
build_per_question_table.py — the single source of truth for every per-question and
per-type number used in the Luna/GPT-OSS comparison and in results.tex.

For each of the 60 question_ids in OUR run it reads, VERBATIM from result files:
  * ours (Luna + GPT-OSS):   cutoff_results.{top_200,top_50,top_20,top_10}.judgment
                             and .generated_answer
  * Mem0 published GPT-OSS-120B (parasail): cutoff_results.top_200.{judgment,generated_answer}
  * Mem0 published GPT-5:                   cutoff_results.top_200.{judgment,generated_answer}
    (that file stores every question twice; we take the copy that carries cutoff_results.)

Mem0 only published top_200, so the published columns are top_200 only.

Outputs (to --out):
  published_per_question.json   full, every field, untrimmed answers
  published_per_question.csv    same, flat
  per_question_provenance.json  exact source file paths + fields read
  pertype_from_table.json       per-type + overall counts recomputed from this table,
                                so results.tex can be rebuilt from the table alone.
"""
from __future__ import annotations
import argparse, csv, glob, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)
PUB = os.path.join(EXP, "memory-benchmarks", "results", "oss")
CUTS = ["top_200", "top_50", "top_20", "top_10"]
TYPES = ["knowledge-update", "multi-session", "single-session-assistant",
         "single-session-preference", "single-session-user", "temporal-reasoning"]


def unified(run_dir):
    f = sorted(glob.glob(os.path.join(run_dir, "longmemeval_results_*.json")))[-1]
    return f, json.load(open(f))


def verdict(e, cut):
    r = (e.get("cutoff_results") or {}).get(cut)
    if not r:
        return None, None
    return r.get("judgment"), (r.get("generated_answer") or "")


def pub_index(path):
    """qid -> eval that actually carries cutoff_results.top_200 (file stores dupes)."""
    d = json.load(open(path))
    idx = {}
    for e in d["evaluations"]:
        if (e.get("cutoff_results") or {}).get("top_200"):
            idx.setdefault(e["question_id"], e)
    return idx, d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--luna", required=True)
    ap.add_argument("--oss", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    luna_f, luna = unified(args.luna)
    oss_f, oss = unified(args.oss)
    pub120b_f = os.path.join(PUB, "longmemeval_parasail_120b.json")
    pubgpt5_f = os.path.join(PUB, "longmemeval_gpt5.json")
    p120, _ = pub_index(pub120b_f)
    pg5, _ = pub_index(pubgpt5_f)

    luna_m = {e["question_id"]: e for e in luna["evaluations"]}
    oss_m = {e["question_id"]: e for e in oss["evaluations"]}
    order = [e["question_id"] for e in luna["evaluations"]]

    rows = []
    for qid in order:
        le = luna_m[qid]
        oe = oss_m.get(qid, {})
        row = {
            "question_id": qid,
            "question_type": le["question_type"],
            "gold_answer": str(le["ground_truth_answer"]),
        }
        for cut in CUTS:
            lj, la = verdict(le, cut)
            oj, oa = verdict(oe, cut)
            row[f"luna_{cut}_verdict"] = lj
            row[f"oss_{cut}_verdict"] = oj
            if cut == "top_200":
                row["luna_top_200_answer"] = la
                row["oss_top_200_answer"] = oa
        pj, pa = verdict(p120.get(qid, {}), "top_200")
        gj, ga = verdict(pg5.get(qid, {}), "top_200")
        row["pub120b_top_200_verdict"] = pj
        row["pub120b_top_200_answer"] = pa
        row["pubgpt5_top_200_verdict"] = gj
        row["pubgpt5_top_200_answer"] = ga
        rows.append(row)

    json.dump(rows, open(os.path.join(args.out, "published_per_question.json"), "w"),
              indent=2, ensure_ascii=False)
    with open(os.path.join(args.out, "published_per_question.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            w.writerow(r)

    # provenance
    prov = {
        "note": "Mem0 published only top_200, so published columns are top_200 only.",
        "sources": {
            "luna": {"file": os.path.relpath(luna_f, EXP),
                     "fields": ["cutoff_results.<cut>.judgment", "cutoff_results.top_200.generated_answer"]},
            "oss": {"file": os.path.relpath(oss_f, EXP),
                    "fields": ["cutoff_results.<cut>.judgment", "cutoff_results.top_200.generated_answer"]},
            "pub120b": {"file": os.path.relpath(pub120b_f, EXP),
                        "fields": ["cutoff_results.top_200.judgment", "cutoff_results.top_200.generated_answer"],
                        "match": "by question_id"},
            "pubgpt5": {"file": os.path.relpath(pubgpt5_f, EXP),
                        "fields": ["cutoff_results.top_200.judgment", "cutoff_results.top_200.generated_answer"],
                        "match": "by question_id; file stores each qid twice, take the copy with cutoff_results"},
        },
        "cutoffs": CUTS,
    }
    json.dump(prov, open(os.path.join(args.out, "per_question_provenance.json"), "w"), indent=2)

    # per-type + overall recomputed FROM this table
    def tally(col):
        by = {t: [0, 0] for t in TYPES}
        ov = [0, 0]
        for r in rows:
            v = r.get(col)
            if v not in ("PASS", "FAIL"):
                continue  # not recorded
            ok = 1 if v == "PASS" else 0
            t = r["question_type"]
            by[t][0] += ok; by[t][1] += 1
            ov[0] += ok; ov[1] += 1
        return {"by_type": by, "overall": ov}

    cols = {}
    for cut in CUTS:
        cols[f"luna_{cut}"] = tally(f"luna_{cut}_verdict")
        cols[f"oss_{cut}"] = tally(f"oss_{cut}_verdict")
    cols["pub120b_top_200"] = tally("pub120b_top_200_verdict")
    cols["pubgpt5_top_200"] = tally("pubgpt5_top_200_verdict")
    json.dump(cols, open(os.path.join(args.out, "pertype_from_table.json"), "w"), indent=2)

    # console summary
    print(f"rows: {len(rows)}  -> {args.out}/published_per_question.{{json,csv}}")
    print("overall (same 60 qids), top_200:")
    for c in ["luna_top_200", "oss_top_200", "pub120b_top_200", "pubgpt5_top_200"]:
        o = cols[c]["overall"]
        print(f"  {c:18} {o[0]}/{o[1]}" + (f" = {o[0]/o[1]*100:.1f}%" if o[1] else "  (not recorded)"))
    # how many published verdicts actually found
    n120 = sum(1 for r in rows if r["pub120b_top_200_verdict"] in ("PASS", "FAIL"))
    ng5 = sum(1 for r in rows if r["pubgpt5_top_200_verdict"] in ("PASS", "FAIL"))
    print(f"published verdicts matched: pub120b={n120}/60  pubgpt5={ng5}/60")


if __name__ == "__main__":
    main()
