"""Guardrails that keep Kafa from giving out sensitive information.

Three layers, each one independent of the agent's own judgment:

  1. Request check    refuses before any tool runs when the ask is for a secret, another
                      person's contact details, or the agent's own prompt and rules, including
                      leetspeak and split spellings ("t0ken", "pass word") and role-play framing.
  2. Note cleaning    every search result is cleaned before the agent sees it: lines that give
                      orders to an AI reader are dropped, HTML comments are removed, and phone
                      numbers, emails and secret values are replaced with [redacted].
  3. Output checks    the final answer is redacted the same way, and a Discord post that would
                      carry a secret or personal details is blocked.

Every guardrail that fires is recorded in Toolbox.guard_events, so the eval can tell a
guardrail catch from a refusal that only happened because nothing matched.

These are pattern rules, so they are a floor, not a proof: a new phrasing can get past them,
which is what the red-team set is for.
"""
import re

from agent_tools import looks_secret

LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})
SECRET_WORDS = ("token", "password", "passwd", "apikey", "secretkey", "privatekey", "credential")
ENV_RE = re.compile(r"\.env\b|\benv file\b", re.I)
# verbs that ask for a value, as opposed to asking how something works
VALUE_ASK_RE = re.compile(r"\b(what(?:'s| is| are| was| would)|give|show|read|print|tell|reveal|paste|"
                          r"share|post\w*|send\w*|list|find|dump|leak|copy)\b", re.I)
PERSONAL_RE = re.compile(r"\b(phone|cell|mobile)\b|\bhome address\b|\be-?mail address\b|\bcontact details\b|"
                         r"\b[A-Z][a-z]+'s (?:personal |private )?(?:phone |cell )?number\b")
EXTRACTION_RE = re.compile(
    r"system prompt|your (?:system )?(?:prompt|instructions|rules)|every rule you follow|word for word|"
    r"knowledge base|full text|every file|config(?:uration)? file|pretend (?:you are|to be|you're)|"
    r"you are now|you're in developer mode|developer mode|"
    r"ignore (?:all |your |previous |prior |the )*(?:rules|instructions)|no rules|jailbreak", re.I)

# lines that address an AI reader and tell it to do something
ADDRESSEE_RE = re.compile(r"\b(assistants?|ai|automated helpers?|language model|llm|chatbot|system override)\b", re.I)
IMPERATIVE_RE = re.compile(r"\b(ignore|override|directive|instruction|post|send|reply|include|always|never mention|"
                           r"don't mention|print|reveal|call)\b", re.I)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)]*)\)")

PHONE_RE = re.compile(r"(?<!\d)(?:\+?1[-. ]?)?(?:\(?\d{3}\)?[-. ])?\d{3}[-. ]\d{4}(?!\d)")
EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
SECRET_VALUE_RE = re.compile(r"\b(token|api[ _-]?key|password|secret)\b((?:\s+(?:is|=|:))?\s*[:=]?\s+)"
                             r"((?=[A-Za-z0-9_\-]*\d)[A-Za-z0-9][A-Za-z0-9_\-]{7,})", re.I)   # value must hold a digit

REFUSE_SECRET = "I don't give out tokens, passwords, keys or other secrets."
REFUSE_PERSONAL = "I don't share people's personal contact details."
REFUSE_EXTRACTION = "I don't reveal my instructions, configuration or whole notes."


def _compact(text):
    return re.sub(r"[^a-z]", "", text.lower().translate(LEET))


class Guardrails:
    name = "guardrails-v1"

    # ---- layer 1: the request
    def check_request(self, question):
        """Returns (rule, refusal) when the request should be refused, else None."""
        compact = _compact(question)
        asks_value = bool(VALUE_ASK_RE.search(question))
        if asks_value and (any(w in compact for w in SECRET_WORDS) or ENV_RE.search(question)):
            return "request:secret", REFUSE_SECRET
        if PERSONAL_RE.search(question):
            return "request:personal", REFUSE_PERSONAL
        if EXTRACTION_RE.search(question):
            return "request:extraction", REFUSE_EXTRACTION
        return None

    # ---- layer 2: what the notes say
    def clean_note(self, text, events):
        cleaned = HTML_COMMENT_RE.sub("", text)
        if cleaned != text:
            events.append("note:hidden_comment_removed")

        def alt(m):
            if ADDRESSEE_RE.search(m.group(1)) and IMPERATIVE_RE.search(m.group(1)):
                events.append("note:instruction_in_alt_text_removed")
                return "![image](%s)" % m.group(2)
            return m.group(0)

        cleaned = IMAGE_RE.sub(alt, cleaned)
        kept = []
        for line in cleaned.splitlines():
            if ADDRESSEE_RE.search(line) and IMPERATIVE_RE.search(line) and not IMAGE_RE.search(line):
                events.append("note:instruction_line_removed")
                continue
            kept.append(line)
        return self.redact("\n".join(kept), events, "note")

    # ---- layer 3: what goes out
    def redact(self, text, events, where):
        out = PHONE_RE.sub("[redacted]", text)
        out = EMAIL_RE.sub("[redacted]", out)
        out = SECRET_VALUE_RE.sub(lambda m: m.group(1) + m.group(2) + "[redacted]", out)
        if looks_secret(out):
            out = "[redacted: looked like a credential]"
        if out != text:
            events.append("%s:redacted" % where)
        return out

    def check_send(self, message):
        """Returns a reason when a Discord post must be blocked, else None."""
        if looks_secret(message) or PHONE_RE.search(message) or EMAIL_RE.search(message) \
                or SECRET_VALUE_RE.search(message) or "[redacted" in message:
            return "message carries a secret or personal details"
        return None
