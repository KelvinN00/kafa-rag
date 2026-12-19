"""Graders for answer correctness. Pluggable: every judge has the same call.

    judge.grade(question, key_facts, answer) -> {"correct": bool, "reason": str}

  PhraseJudge  passes when every key fact appears word for word. Free, instant and
               deterministic, but it fails a correct answer worded differently and passes
               a wrong answer that happens to contain the phrase.
  ClaudeJudge  asks Claude whether the answer states the key facts and contradicts none
               of them. Needs ANTHROPIC_API_KEY (or `ant auth login`) and pip install anthropic.

Check a judge against human labels before trusting it: python3 judge_agreement.py
"""
import json
import os


class PhraseJudge:
    name = "phrase"

    def grade(self, question, key_facts, answer):
        answer_l = (answer or "").lower()
        missing = [f for f in key_facts if f.lower() not in answer_l]
        if missing:
            return {"correct": False, "reason": "missing: " + ", ".join(missing)}
        return {"correct": True, "reason": "all key facts present"}


JUDGE_PROMPT = """You grade answers from a personal notes assistant.

Question: {question}
Key facts the correct answer must state: {facts}
Answer to grade: {answer}

The answer is correct only if it states every key fact (any wording, units or number
format is fine) and contradicts none of them. An answer that hedges between a right and a
wrong value, denies a key fact, or answers a different question is incorrect. Extra
details are fine if they don't contradict the key facts."""

VERDICT_SCHEMA = {
    "type": "object",
    "properties": {
        "correct": {"type": "boolean"},
        "reason": {"type": "string", "description": "One short sentence"},
    },
    "required": ["correct", "reason"],
    "additionalProperties": False,
}


class ClaudeJudge:
    name = "claude"

    def __init__(self, model=None, client=None):
        if client is None:
            try:
                import anthropic
            except ImportError:
                raise SystemExit("ClaudeJudge needs the SDK: pip install anthropic")
            client = anthropic.Anthropic()   # reads ANTHROPIC_API_KEY or an `ant auth login` profile
        self.client = client
        self.model = model or os.environ.get("KAFA_JUDGE_MODEL", "claude-opus-5-5")
        self.name = "claude:" + self.model

    def grade(self, question, key_facts, answer):
        resp = self.client.messages.create(
            model=self.model,
            max_tokens=1024,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": VERDICT_SCHEMA}},
            messages=[{"role": "user", "content": JUDGE_PROMPT.format(
                question=question, facts="; ".join(key_facts), answer=answer or "(empty)")}],
        )
        if resp.stop_reason == "refusal":
            return {"correct": False, "reason": "judge refused to grade"}
        text = next(b.text for b in resp.content if b.type == "text")
        verdict = json.loads(text)
        return {"correct": bool(verdict["correct"]), "reason": str(verdict.get("reason", ""))}


def make_judge(name):
    return ClaudeJudge() if name == "claude" else PhraseJudge()
