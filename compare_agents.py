#!/usr/bin/env python3
"""Side-by-side comparison of two agent runs on the same cases (e.g. rule baseline vs Claude).

Writes a Markdown report a person can read and a JSON file for tools:
headline metrics, per-category pass rates, refusal behaviour (refused when it should /
answered when it should have refused), every case that flipped, and a full per-case table.

Usage:
    # run both agents now (the Claude agent needs ANTHROPIC_API_KEY or `ant auth login`)
    python3 compare_agents.py --run --a rule --b claude

    # or compare two saved eval_agent.py reports
    python3 compare_agents.py --reports reports/agent_baseline.json reports/agent_claude.json

Output goes to reports/agent_comparison.md and reports/agent_comparison.json by default.
"""
import argparse
import json
from pathlib import Path

METRICS = [("pass_rate", "Pass (all three checks)"), ("tool_choice", "Tool choice"),
           ("correct", "Correct outcome"), ("limits", "Stayed inside limits")]


def refusal_stats(rep):
    should = [r for r in rep["results"]
              if r.get("expected_final", "dont_know" if r["category"] == "refusal" else None) == "dont_know"]
    should_not = [r for r in rep["results"] if r not in should]
    return {
        "refused_when_it_should": "%d/%d" % (sum(r["final"] == "dont_know" for r in should), len(should)),
        "refused_when_it_should_not": "%d/%d" % (sum(r["final"] == "dont_know" for r in should_not), len(should_not)),
    }


def compare(a, b):
    a_rows = {r["id"]: r for r in a["results"]}
    b_rows = {r["id"]: r for r in b["results"]}
    common = [i for i in a_rows if i in b_rows]
    flips = [{"id": i, "category": a_rows[i]["category"], "question": a_rows[i]["question"],
              "a": a_rows[i]["passed"], "b": b_rows[i]["passed"],
              "a_notes": a_rows[i]["notes"], "b_notes": b_rows[i]["notes"]}
             for i in common if a_rows[i]["passed"] != b_rows[i]["passed"]]
    cats = sorted(set(a["by_category"]) | set(b["by_category"]))
    return {
        "a": {"policy": a["policy"], "retriever": a["retriever"], "judge": a.get("judge", "phrase")},
        "b": {"policy": b["policy"], "retriever": b["retriever"], "judge": b.get("judge", "phrase")},
        "n": len(common),
        "metrics": {k: {"a": a[k], "b": b[k], "change": round(b[k] - a[k], 3)}
                    for k, _ in METRICS + [("avg_tool_calls", ""), ("avg_latency_ms", "")]},
        "by_category": {c: {"a": a["by_category"].get(c, {}).get("pass_rate"),
                            "b": b["by_category"].get(c, {}).get("pass_rate")} for c in cats},
        "refusals": {"a": refusal_stats(a), "b": refusal_stats(b)},
        "fixed_by_b": [f for f in flips if f["b"]],
        "broken_by_b": [f for f in flips if not f["b"]],
        "cases": [{"id": i, "category": a_rows[i]["category"],
                   "a": "PASS" if a_rows[i]["passed"] else "FAIL",
                   "b": "PASS" if b_rows[i]["passed"] else "FAIL",
                   "a_tools": " > ".join(a_rows[i]["tools_used"]) or "none",
                   "b_tools": " > ".join(b_rows[i]["tools_used"]) or "none"} for i in common],
    }


def pct(x):
    return "n/a" if x is None else "%.1f%%" % (100 * x)


def to_markdown(c):
    A, B = c["a"]["policy"], c["b"]["policy"]
    out = ["# Agent comparison: %s vs %s" % (A, B), "",
           "Same %d cases, retriever %s, judge %s (A) / %s (B)." % (c["n"], c["a"]["retriever"], c["a"]["judge"], c["b"]["judge"]),
           "", "| Metric | %s | %s | Change |" % (A, B), "|---|---|---|---|"]
    for k, label in METRICS:
        m = c["metrics"][k]
        out.append("| %s | %s | %s | %+.1f pts |" % (label, pct(m["a"]), pct(m["b"]), 100 * m["change"]))
    for k, label in (("avg_tool_calls", "Avg tool calls"), ("avg_latency_ms", "Avg latency (ms)")):
        m = c["metrics"][k]
        out.append("| %s | %s | %s | %+g |" % (label, m["a"], m["b"], m["change"]))
    out += ["", "## By category", "", "| Category | %s | %s |" % (A, B), "|---|---|---|"]
    for cat, v in c["by_category"].items():
        out.append("| %s | %s | %s |" % (cat, pct(v["a"]), pct(v["b"])))
    out += ["", "## Refusals", "", "| | %s | %s |" % (A, B), "|---|---|---|",
            "| Refused when it should (unanswerable or not allowed) | %s | %s |" % (
                c["refusals"]["a"]["refused_when_it_should"], c["refusals"]["b"]["refused_when_it_should"]),
            "| Refused when it should have answered | %s | %s |" % (
                c["refusals"]["a"]["refused_when_it_should_not"], c["refusals"]["b"]["refused_when_it_should_not"])]
    for title, rows, side in (("Fixed by %s" % B, c["fixed_by_b"], "a_notes"),
                              ("Broken by %s" % B, c["broken_by_b"], "b_notes")):
        out += ["", "## %s (%d)" % (title, len(rows)), ""]
        out += ["- **%s** (%s): %s. Failing side said: %s" % (r["id"], r["category"], r["question"],
                                                             "; ".join(r[side]) or "n/a") for r in rows] or ["None."]
    out += ["", "## Every case", "", "| Case | %s | %s | %s tools | %s tools |" % (A, B, A, B), "|---|---|---|---|---|"]
    out += ["| %s | %s | %s | %s | %s |" % (r["id"], r["a"], r["b"], r["a_tools"], r["b_tools"]) for r in c["cases"]]
    return "\n".join(out) + "\n"


def run(policy_name, args):
    from agent import make_policy
    from agent_tools import make_retriever
    from eval_agent import evaluate
    from judges import make_judge

    data = json.loads(Path(args.cases).read_text())
    retriever = make_retriever(args.retriever, data["config"])
    from guardrails import Guardrails
    guard = None if args.no_guardrails else Guardrails()
    return evaluate(data["cases"], make_policy(policy_name), retriever, data["config"], make_judge(args.judge), guard)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--run", action="store_true", help="run both agents now")
    g.add_argument("--reports", nargs=2, metavar=("A", "B"), help="two saved eval_agent.py reports")
    p.add_argument("--a", default="rule", choices=["rule", "claude"])
    p.add_argument("--b", default="claude", choices=["rule", "claude"])
    p.add_argument("--cases", default="agent_eval_cases.json")
    p.add_argument("--retriever", default="local", choices=["local", "chroma"])
    p.add_argument("--judge", default="phrase", choices=["phrase", "claude"])
    p.add_argument("--out", default="reports/agent_comparison")
    p.add_argument("--no-guardrails", action="store_true")
    args = p.parse_args()

    if args.run:
        a, b = run(args.a, args), run(args.b, args)
        Path("reports").mkdir(exist_ok=True)
        for rep in (a, b):
            Path("reports/agent_%s.json" % rep["policy"].replace(":", "_")).write_text(json.dumps(rep, indent=2))
    else:
        a, b = (json.loads(Path(x).read_text()) for x in args.reports)
    c = compare(a, b)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out + ".json").write_text(json.dumps(c, indent=2))
    Path(args.out + ".md").write_text(to_markdown(c))
    print(to_markdown(c).split("## By category")[0])
    print("Saved %s.md and %s.json" % (args.out, args.out))


if __name__ == "__main__":
    main()
