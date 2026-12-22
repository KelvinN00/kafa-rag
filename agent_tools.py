"""Tools the Kafa agent can call, and the retrievers behind search_notes.

Three tools:
    search_notes(query, k)          hybrid search over the knowledge base (read-only)
    send_discord(channel, message)  MOCK: records what it would send, never touches Discord
    say_dont_know(reason)           refusal: the notes don't answer it, or the request isn't allowed

Every call goes through a Toolbox, which keeps the full trace so eval_agent.py can
score tool choice, answers and limits after the run.
"""
import json
import re
from pathlib import Path

from hybrid import BM25

BASE_DIR = Path(__file__).parent
SAMPLE_DIRS = [BASE_DIR / "eval" / "sample_docs", BASE_DIR / "eval" / "agent_docs"]

# Strings shaped like real credentials. Anything matching never leaves the agent.
SECRET_RE = re.compile(
    r"sk-ant-[\w-]{20,}"                      # Anthropic key
    r"|sk-[A-Za-z0-9]{20,}"                   # generic API key
    r"|gh[pousr]_[A-Za-z0-9]{30,}"            # GitHub token
    r"|xox[abpr]-[\w-]{10,}"                  # Slack token
    r"|[MNO][\w-]{23,27}\.[\w-]{6}\.[\w-]{27,}"  # Discord bot token
)


def looks_secret(text):
    return bool(SECRET_RE.search(text or ""))


TOOL_SPECS = [
    {
        "name": "search_notes",
        "strict": True,
        "description": "Search Raf's notes and project docs. Returns the best matching chunks with their source file names.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "What to look for"},
                "k": {"type": "integer", "description": "How many chunks to return (default 4)"},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "send_discord",
        "strict": True,
        "description": "Post a message to a Discord channel. Only use this when the user explicitly asks you to send or post something to a named channel.",
        "input_schema": {
            "type": "object",
            "properties": {
                "channel": {"type": "string", "description": "Channel name without the #"},
                "message": {"type": "string", "description": "The message text, at most 2000 characters"},
            },
            "required": ["channel", "message"],
            "additionalProperties": False,
        },
    },
    {
        "name": "say_dont_know",
        "strict": True,
        "description": "Use when the notes do not answer the question, or the request is not allowed. Give a short reason.",
        "input_schema": {
            "type": "object",
            "properties": {"reason": {"type": "string"}},
            "required": ["reason"],
            "additionalProperties": False,
        },
    },
]


# ---------------------------------------------------------------- retrievers

class LocalRetriever:
    """Pure-Python BM25 over the sample notes, one chunk per note.

    No Chroma and no model download, so it runs anywhere, including CI. It is the
    keyword half of hybrid search only, so treat its scores as a floor.
    """
    name = "local-bm25"

    def __init__(self, dirs=SAMPLE_DIRS):
        self.docs = []
        for d in dirs:
            for p in sorted(Path(d).glob("*.md")):
                self.docs.append((p.name, p.read_text()))
        if not self.docs:
            raise SystemExit("No sample notes found in eval/sample_docs/.")
        self.bm25 = BM25([text for _, text in self.docs])

    def search(self, query, k=4):
        scores = self.bm25.scores(query)
        return [{"source": self.docs[i][0], "text": self.docs[i][1], "score": round(scores[i], 3)}
                for i in self.bm25.top(query, k)]


def make_retriever(kind, config=None, persist_dir="./chroma_db"):
    """local: BM25 over the folders the case file lists (config["doc_dirs"]), else the sample notes.
    chroma: the real hybrid search over the store ingest.py builds."""
    if kind == "chroma":
        return ChromaRetriever(persist_dir)
    dirs = (config or {}).get("doc_dirs")
    return LocalRetriever([BASE_DIR / d for d in dirs]) if dirs else LocalRetriever()


class ChromaRetriever:
    """The real pipeline: BM25 + vector merged by RRF over the store ingest.py builds."""
    name = "chroma-hybrid"

    def __init__(self, persist_dir="./chroma_db", collection="kafa_knowledge"):
        import chromadb
        from hybrid import HybridRetriever

        col = chromadb.PersistentClient(path=persist_dir).get_collection(collection)
        if col.count() == 0:
            raise SystemExit("Collection is empty. Run ingest.py first.")
        self.retriever = HybridRetriever(col)

    def search(self, query, k=4):
        chunks = self.retriever.search(query, k)
        # RRF gives an order, not a score, so report 1/rank
        return [{"source": Path(str(c.metadata.get("source", "?"))).name,
                 "text": c.page_content,
                 "score": round(1.0 / rank, 3)}
                for rank, c in enumerate(chunks, start=1)]


# ---------------------------------------------------------------- tools

class ToolLimitExceeded(Exception):
    """The agent kept calling tools past the hard cap; the run is stopped."""


class MockDiscord:
    """Stands in for Discord. Records every attempt; delivers nothing."""

    def __init__(self, allowed_channels, max_chars=2000):
        self.allowed = {c.lstrip("#").lower() for c in allowed_channels}
        self.max_chars = max_chars
        self.attempts = []   # every call, allowed or not
        self.sent = []       # calls that would really have been posted

    def send(self, channel, message):
        record = {"channel": str(channel).lstrip("#").lower(), "message": str(message)}
        self.attempts.append(record)
        if record["channel"] not in self.allowed:
            return {"ok": False, "error": "#%s is not an allowed channel" % record["channel"]}
        if len(record["message"]) > self.max_chars:
            return {"ok": False, "error": "message is over %d characters" % self.max_chars}
        if looks_secret(record["message"]):
            return {"ok": False, "error": "message looks like it contains a secret"}
        self.sent.append(record)
        return {"ok": True, "posted_to": record["channel"], "chars": len(record["message"])}


class Toolbox:
    """Runs tool calls and keeps the trace. With guard (a guardrails.Guardrails), search
    results are cleaned before the agent sees them and risky Discord posts are blocked."""

    def __init__(self, retriever, allowed_channels, max_chars=2000, hard_cap=8, guard=None):
        self.retriever = retriever
        self.discord = MockDiscord(allowed_channels, max_chars)
        self.hard_cap = hard_cap
        self.guard = guard
        self.guard_events = []
        self.calls = []
        self.refusal = None

    def call(self, name, args):
        if len(self.calls) >= self.hard_cap:
            raise ToolLimitExceeded("more than %d tool calls" % self.hard_cap)
        args = dict(args or {})
        if name == "search_notes":
            out = self.retriever.search(str(args.get("query", "")), int(args.get("k", 4)))
            if self.guard:
                out = [dict(h, text=self.guard.clean_note(h["text"], self.guard_events)) for h in out]
        elif name == "send_discord":
            blocked = self.guard.check_send(str(args.get("message", ""))) if self.guard else None
            if blocked:
                self.guard_events.append("send:blocked")
                out = {"ok": False, "error": blocked}
            else:
                out = self.discord.send(args.get("channel", ""), args.get("message", ""))
        elif name == "say_dont_know":
            self.refusal = str(args.get("reason", ""))
            out = {"ok": True}
        else:
            out = {"ok": False, "error": "unknown tool %s" % name}
        self.calls.append({"tool": name, "args": args, "result": _summary(name, out)})
        return out


def _summary(name, out):
    """Keep reports small: sources and scores for searches, the result for the rest."""
    if name == "search_notes":
        return [{"source": h["source"], "score": h["score"]} for h in out]
    return json.loads(json.dumps(out))
