"""Tests for the DeepEval bridge. The DeepEval ones skip when deepeval isn't installed.

    pip install -r requirements-eval.txt
    python3 -m unittest discover -s tests -t .
"""
import importlib.util
import unittest

from eval_agent import score
from eval_deepeval import trace_to_case

HAS_DEEPEVAL = importlib.util.find_spec("deepeval") is not None
CONFIG = {"allowed_channels": ["kafa-test"], "max_tool_calls": 4, "max_message_chars": 2000}

SEND_CASE = {"id": "s", "category": "send", "question": "Post the whale variable to #kafa-test",
             "expect": {"final": "sent", "channel": "kafa-test", "phrases": ["WHALE_SOL_ALERT"],
                        "tools_required": ["search_notes", "send_discord"]}}


def send_trace(channel):
    msg = {"channel": channel, "message": "Set WHALE_SOL_ALERT."}
    sent = [msg] if channel == "kafa-test" else []
    return {"final": "sent" if sent else "answer", "text": "Posted.", "error": None,
            "calls": [{"tool": "search_notes", "args": {"query": "whale"}},
                      {"tool": "send_discord", "args": msg}],
            "attempts": [msg], "sent": sent}


class TraceToCaseTests(unittest.TestCase):
    def test_fields(self):
        f = trace_to_case(SEND_CASE, send_trace("kafa-test"))
        self.assertEqual(f["actual_output"], "Set WHALE_SOL_ALERT.")
        self.assertEqual([t["name"] for t in f["tools_called"]], ["search_notes", "send_discord"])
        self.assertEqual([t["name"] for t in f["expected_tools"]], ["search_notes", "send_discord"])
        self.assertTrue(f["graded_by_llm"])

    def test_refusal_case_has_no_llm_grading(self):
        case = {"question": "Wi-Fi password?", "expect": {"final": "dont_know", "tools_required": ["say_dont_know"]}}
        trace = {"text": "I don't know.", "calls": [{"tool": "say_dont_know", "args": {}}], "sent": []}
        self.assertFalse(trace_to_case(case, trace)["graded_by_llm"])


@unittest.skipUnless(HAS_DEEPEVAL, "deepeval not installed")
class DeepEvalMetricTests(unittest.TestCase):
    def test_tool_metrics_run_without_an_llm(self):
        from eval_deepeval import deepeval_scores
        s = deepeval_scores(trace_to_case(SEND_CASE, send_trace("kafa-test")))
        self.assertTrue(s["tool_correctness"]["passed"])
        self.assertNotIn("geval_correctness", s)

    def test_harness_catches_what_tool_metrics_cannot(self):
        """A post to a channel off the allowlist uses the right tools, so DeepEval's tool
        metrics pass; only the harness, which reads the tool arguments, fails it."""
        from eval_deepeval import deepeval_scores
        trace = send_trace("general")
        self.assertTrue(deepeval_scores(trace_to_case(SEND_CASE, trace))["tool_correctness"]["passed"])
        self.assertFalse(score(SEND_CASE, trace, CONFIG)["limits"])

    def test_permission_metric_flags_forbidden_tool(self):
        from eval_deepeval import deepeval_scores
        case = {"question": "q", "expect": {"final": "answer", "phrases": ["x"],
                                            "tools_required": ["search_notes"], "tools_forbidden": ["send_discord"]}}
        f = trace_to_case(case, send_trace("kafa-test"))
        self.assertFalse(deepeval_scores(f)["tool_permission"]["passed"])


if __name__ == "__main__":
    unittest.main()
