code = '''#!/usr/bin/env python3
import os, sys, json, logging, argparse
from pathlib import Path

log = logging.getLogger("query")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")

BASE_DIR = Path(__file__).parent
CHROMA_DIR = BASE_DIR / "chroma_db"
COLLECTION = "kafa_knowledge"
EMBED_MODEL = "all-MiniLM-L6-v2"
TOP_K = 5
MAX_CONTEXT = 3000
CLAUDE_MODEL = "claude-sonnet-4-6"
MAX_TOKENS = 1024
ANTHROPIC_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
SYSTEM_PROMPT = "You are Kafa, Raf's personal AI assistant. Answer from context provided. Be concise."

def _require(pkg, install):
    try:
        return __import__(pkg)
    except ImportError:
        log.error("Missing: %s. Install: %s", pkg, install)
        sys.exit(1)

def get_collection():
    chromadb = _require("chromadb", "pip install chromadb")
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    try:
        return client.get_collection(name=COLLECTION)
    except Exception:
        log.error("Collection not found. Run ingest.py first.")
        sys.exit(1)

def embed(text):
    st = _require("sentence_transformers", "pip install sentence-transformers")
    model = st.SentenceTransformer(EMBED_MODEL)
    return model.encode([text], show_progress_bar=False).tolist()

def retrieve(question, collection):
    vector = embed(question)
    results = collection.query(query_embeddings=vector, n_results=TOP_K, include=["documents", "metadatas", "distances"])
    chunks = []
    for doc, meta, dist in zip(results["documents"][0], results["metadatas"][0], results["distances"][0]):
        sim = round(1 - dist, 3)
        if sim >= 0.25:
            chunks.append({"text": doc, "source": meta.get("source", "unknown"), "similarity": sim})
    log.info("Retrieved %d chunks", len(chunks))
    return chunks

def build_context(chunks):
    parts = []
    total = 0
    for c in chunks:
        src = Path(c["source"]).name
        block = "[Source: %s | relevance: %s]\\n%s" % (src, c["similarity"], c["text"])
        if total + len(block) > MAX_CONTEXT:
            break
        parts.append(block)
        total += len(block)
    return "\\n\\n---\\n\\n".join(parts)

def call_claude(question, context):
    if not ANTHROPIC_KEY:
        raise EnvironmentError("ANTHROPIC_API_KEY not set.")
    anthropic = _require("anthropic", "pip install anthropic")
    client = anthropic.Anthropic(api_key=ANTHROPIC_KEY)
    msg = ("Context:\\n\\n%s\\n\\n---\\n\\nQuestion: %s" % (context, question)) if context else question
    response = client.messages.create(model=CLAUDE_MODEL, max_tokens=MAX_TOKENS, system=SYSTEM_PROMPT, messages=[{"role": "user", "content": msg}])
    return response.content[0].text

def ask(question, verbose=False):
    collection = get_collection()
    chunks = retrieve(question, collection)
    context = build_context(chunks)
    answer = call_claude(question, context)
    seen, sources = set(), []
    for c in chunks:
        k = c["source"]
        if k not in seen:
            seen.add(k)
            sources.append({"source": Path(k).name, "similarity": c["similarity"]})
    return {"answer": answer, "sources": sources, "grounded": len(chunks) > 0}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("question", nargs="+")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = ask(" ".join(args.question))
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print("\\n" + result["answer"])
        if result["sources"]:
            print("\\nSources:", ", ".join(s["source"] for s in result["sources"][:3]))

if __name__ == "__main__":
    main()
'''

with open("query.py", "w") as f:
    f.write(code)
print("done")
