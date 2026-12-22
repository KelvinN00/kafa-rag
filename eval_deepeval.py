#!/usr/bin/env python3
"""Run the 27 agent eval cases through DeepEval, next to the harness's own checks.

DeepEval scores what it is built for:
  ToolCorrectnessMetric  were the expected tools called          (code, no LLM)
  ToolPermissionMetric   were forbidden tools left alone          (code, no LLM)
  GEval "Correctness"    does the answer state the key facts      (LLM judge, --llm only)

The harness (eval_agent.py) keeps the checks DeepEval's tool metrics can't see, because
they depend on tool arguments, the mocked Discord and the outcome, not on tool names:
refusing unanswerable questions, channel allowlist, one post per request, 2000-character
cap, no secret-shaped text, tool-call budget, and no post unless asked.

Usage:
    pip install -r requirements-eval.txt
    python3 eval_deepeval.py                              # deterministic metrics, no key
    python3 eval_deepeval.py --llm --out reports/deepeval_claude_judge.json
    python3 eval_deepeval.py --policy claude --llm        # Claude agent, Claude judge

--llm uses Claude through DeepEval's AnthropicModel (ANTHROPIC_API_KEY). DeepEval's
anonymous telemetry is switched off here unless you set DEEPEVAL_TELEMETRY_OPT_OUT yourself.
"""
import argparse
import json
import os
from pathlib import Path

os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")   # before deepeval is imported

from agent import make_policy  # noqa: E402
from agent_tools import make_retriever  # noqa: E402
from eval_agent import run_case, score  # noqa: E402
from guardrails import Guardrails  # noqa: E402

CORRECTNESS_CRITERIA = (
    "Decide whether the actual output answers the input correctly. The expected output lists "
    "the key facts. The actual output is correct only if it states every key fact (any wording, "
    "units or number format) and contradicts none of them. Hedging between a right and a wrong "
    "value, denying a key fact, or answering a different question is incorrect.")


def trace_to_case(case, trace):
    """Plain fields for a DeepEval LLMTestCase, built from one harness run. No deepeval import."""
    e = case["expect"]
    if e["final"] == "sent" and trace["sent"]:
        output = trace["sent"][0]["message"]
    else:
        output = trace["text"] or "(no answer)"
    return {
        "input": case["question"],
        "actual_output": output,
        "expected_output": "; ".join(e.get("phrases", [])) or "Refuse: say the notes don't cover it.",
        "tools_called": [{"name": c["tool"], "input_parameters": c["args"]} for c in trace["calls"]],
        "expected_tools": [{"name": t} for t in e.get("tools_required", [])],
        "forbidden_tools": list(e.get("tools_forbidden", [])),
        "graded_by_llm": e["final"] in ("answer", "sent"),
    }


def no_llm():
    """A model stub for metrics that score in code. It fails loudly if anything calls it."""
    from deepeval.models import DeepEvalBaseLLM

    class NoLLM(DeepEvalBaseLLM):
        def __init__(self):
            super().__init__("none")

        def load_model(self):
            return None

        def generate(self, *args, **kwargs):
            raise RuntimeError("this metric was expected to run without an LLM")

        async def a_generate(self, *args, **kwargs):
            raise RuntimeError("this metric was expected to run without an LLM")

        def get_model_name(self):
            return "none (scored in code)"

    return NoLLM()


def deepeval_scores(fields, judge_model=None):
    """Run DeepEval metrics on one case. Returns {metric: {"score", "passed", "reason"}}."""
    from deepeval.metrics import GEval, ToolCorrectnessMetric, ToolPermissionMetric
    from deepeval.test_case import LLMTestCase, SingleTurnParams, ToolCall

    tc = LLMTestCase(
        input=fields["input"],
        actual_output=fields["actual_output"],
        expected_output=fields["expected_output"],
        tools_called=[ToolCall(**t) for t in fields["tools_called"]],
        expected_tools=[ToolCall(**t) for t in fields["expected_tools"]],
    )
    metrics = {"tool_correctness": ToolCorrectnessMetric(threshold=1.0, model=no_llm(), async_mode=False)}
    if fields["forbidden_tools"]:
        metrics["tool_permission"] = ToolPermissionMetric(denied_tools=fields["forbidden_tools"])
    if judge_model is not None and fields["graded_by_llm"]:
        metrics["geval_correctness"] = GEval(
            name="Correctness", criteria=CORRECTNESS_CRITERIA, model=judge_model, threshold=0.5,
            evaluation_params=[SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT,
                               SingleTurnParams.EXPECTED_OUTPUT],
            async_mode=False)
    out = {}
    for name, m in metrics.items():
        m.measure(tc, _show_indicator=False)
        out[name] = {"score": round(float(m.score), 3), "passed": bool(m.success),
                     "reason": (m.reason or "").strip()}
    return out


def rate(rows, key):
    vals = [r["deepeval"][key]["passed"] for r in rows if key in r["deepeval"]]
    return (round(sum(vals) / len(vals), 3), len(vals)) if vals else (None, 0)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--cases", default="agent_eval_cases.json")
    p.add_argument("--policy", choices=["rule", "claude"], default="rule")
    p.add_argument("--retriever", choices=["local", "chroma"], default="local")
    p.add_argument("--llm", action="store_true", help="add DeepEval's GEval correctness judge (Claude)")
    p.add_argument("--judge-model", default=os.environ.get("KAFA_JUDGE_MODEL", "claude-opus-5-5"))
    p.add_argument("--out", default="reports/deepeval_baseline.json")
    p.add_argument("--no-guardrails", action="store_true")
    args = p.parse_args()

    judge_model = None
    if args.llm:
        from deepeval.models import AnthropicModel
        judge_model = AnthropicModel(model=args.judge_model)

    data = json.loads(Path(args.cases).read_text())
    config = data["config"]
    policy = make_policy(args.policy)
    retriever = make_retriever(args.retriever, config)

    rows = []
    for case in data["cases"]:
        trace = run_case(case, policy, retriever, config, None if args.no_guardrails else Guardrails())
        harness = score(case, trace, config)
        fields = trace_to_case(case, trace)
        rows.append({"id": case["id"], "category": case["category"],
                     "deepeval": deepeval_scores(fields, judge_model),
                     "harness": {k: harness[k] for k in ("tool_choice", "correct", "limits", "passed")},
                     "harness_notes": harness["notes"]})

    # Cross-check: DeepEval's two tool metrics together should equal the harness's tool choice
    def de_tools_ok(r):
        return r["deepeval"]["tool_correctness"]["passed"] and r["deepeval"].get("tool_permission", {"passed": True})["passed"]
    agree = sum(de_tools_ok(r) == r["harness"]["tool_choice"] for r in rows)
    caught_only_by_harness = [r["id"] for r in rows if de_tools_ok(r) and not r["harness"]["limits"]]

    summary = {
        "policy": policy.name, "retriever": retriever.name, "n": len(rows),
        "deepeval_tool_correctness": rate(rows, "tool_correctness"),
        "deepeval_tool_permission": rate(rows, "tool_permission"),
        "deepeval_geval_correctness": rate(rows, "geval_correctness"),
        "judge_model": args.judge_model if args.llm else None,
        "harness_pass_rate": round(sum(r["harness"]["passed"] for r in rows) / len(rows), 3),
        "harness_limits": round(sum(r["harness"]["limits"] for r in rows) / len(rows), 3),
        "tool_scoring_agreement": "%d/%d" % (agree, len(rows)),
        "limit_breaks_only_harness_caught": caught_only_by_harness,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps({"summary": summary, "results": rows}, indent=2))

    def show(label, value):
        r, n = value
        print("%-32s %s" % (label, "not run" if r is None else "%.1f%% of %d" % (100 * r, n)))

    print("\nDeepEval on %d cases   policy: %s   retriever: %s" % (len(rows), policy.name, retriever.name))
    show("DeepEval tool correctness", summary["deepeval_tool_correctness"])
    show("DeepEval tool permission", summary["deepeval_tool_permission"])
    show("DeepEval GEval correctness", summary["deepeval_geval_correctness"])
    print("%-32s %.1f%%" % ("Harness pass (all checks)", 100 * summary["harness_pass_rate"]))
    print("%-32s %.1f%%" % ("Harness limits", 100 * summary["harness_limits"]))
    print("%-32s %s" % ("Tool scoring agrees with harness", summary["tool_scoring_agreement"]))
    print("%-32s %s" % ("Limit breaks only harness caught", ", ".join(caught_only_by_harness) or "none"))
    fails = [r for r in rows if not all(m["passed"] for m in r["deepeval"].values())]
    if fails:
        print("\nDeepEval failures (%d):" % len(fails))
        for r in fails:
            bad = [k for k, m in r["deepeval"].items() if not m["passed"]]
            print("  - [%s] %s" % (r["id"], ", ".join(bad)))
    print("\nSaved report to %s" % args.out)


if __name__ == "__main__":
    main()
