#!/usr/bin/env python3
"""How far can a grader be trusted? Compares a judge's verdicts with human labels.

Reports raw agreement, Cohen's kappa (agreement corrected for chance), a confusion matrix,
the judge's false passes and false fails, and every disagreement.

Usage:
    python3 judge_agreement.py                         # phrase judge, no setup
    python3 judge_agreement.py --judge claude          # LLM judge (ANTHROPIC_API_KEY or `ant auth login`)
    python3 judge_agreement.py --judge claude --out reports/judge_claude.json
"""
import argparse
import json
from pathlib import Path

from judges import make_judge


def cohens_kappa(pairs):
    """pairs: list of (human: bool, judge: bool). Returns kappa, or None if undefined."""
    n = len(pairs)
    if n == 0:
        return None
    observed = sum(h == j for h, j in pairs) / n
    p_h = sum(h for h, _ in pairs) / n
    p_j = sum(j for _, j in pairs) / n
    expected = p_h * p_j + (1 - p_h) * (1 - p_j)
    if expected == 1:
        return None
    return (observed - expected) / (1 - expected)


def agreement(items, judge):
    rows = []
    for it in items:
        v = judge.grade(it["question"], it["key_facts"], it["answer"])
        rows.append({"id": it["id"], "human": it["human_correct"], "judge": v["correct"],
                     "reason": v["reason"], "answer": it["answer"]})
    pairs = [(r["human"], r["judge"]) for r in rows]
    tp = sum(h and j for h, j in pairs)
    tn = sum((not h) and (not j) for h, j in pairs)
    fp = sum((not h) and j for h, j in pairs)
    fn = sum(h and (not j) for h, j in pairs)
    kappa = cohens_kappa(pairs)
    return {
        "judge": judge.name,
        "n": len(rows),
        "agreement": round((tp + tn) / len(rows), 3),
        "cohens_kappa": None if kappa is None else round(kappa, 3),
        "confusion": {"both_correct": tp, "both_wrong": tn,
                      "judge_passed_wrong_answer": fp, "judge_failed_right_answer": fn},
        "disagreements": [r for r in rows if r["human"] != r["judge"]],
        "results": rows,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--labels", default="judge_labels.json")
    p.add_argument("--judge", choices=["phrase", "claude"], default="phrase")
    p.add_argument("--out", default=None)
    args = p.parse_args()

    data = json.loads(Path(args.labels).read_text())
    if not data.get("label_status", "").lower().startswith("reviewed"):
        print("Note: labels are not marked reviewed yet (%s)\n" % data.get("label_status", "no status"))
    rep = agreement(data["items"], make_judge(args.judge))
    c = rep["confusion"]
    print("Judge: %s   items: %d" % (rep["judge"], rep["n"]))
    print("agreement with human labels: %.1f%%   Cohen's kappa: %s" % (100 * rep["agreement"], rep["cohens_kappa"]))
    print("false passes (judge said correct, human said wrong): %d" % c["judge_passed_wrong_answer"])
    print("false fails  (judge said wrong, human said correct): %d" % c["judge_failed_right_answer"])
    if rep["disagreements"]:
        print("\nDisagreements:")
        for r in rep["disagreements"]:
            print("  - [%s] human=%s judge=%s  %s" % (r["id"], r["human"], r["judge"], r["answer"][:80]))
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(rep, indent=2))
        print("\nSaved report to %s" % args.out)


if __name__ == "__main__":
    main()
