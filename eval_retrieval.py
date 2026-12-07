#!/usr/bin/env python3
"""Retrieval evaluation for the Kafa RAG pipeline.

Scores how often the right source shows up in the top-k retrieved chunks.
Metrics: hit@k, MRR, per-question misses. Writes a JSON report so runs can be compared.

Usage:
    python eval_retrieval.py --questions eval_questions.json --persist-dir ./chroma_db -k 4
    python eval_retrieval.py --compare reports/before.json reports/after.json
"""
import argparse
import json
import sys
import time
from pathlib import Path


class Doc:
    """Tiny stand-in so the scoring code works with raw Chroma results."""
    def __init__(self, text, metadata):
        self.page_content = text
        self.metadata = metadata or {}


def load_retriever(persist_dir, collection, model_name, mode="vector"):
    """Adapter: open the same Chroma store ingest.py builds, using chromadb directly.

    ingest.py writes to ./chroma_db, collection "kafa_knowledge". If query.py
    embeds differently, change ONLY this function.
    """
    import chromadb

    client = chromadb.PersistentClient(path=persist_dir)
    col = client.get_collection(collection)
    count = col.count()
    print(f"Opened collection '{collection}' in {persist_dir}: {count} chunk(s)")
    if count == 0:
        sys.exit("Collection is empty. Run ingest.py first, or check --persist-dir / --collection.")

    if mode == "hybrid":
        from hybrid import HybridRetriever
        return HybridRetriever(col).search

    def retrieve(q, k):
        res = col.query(query_texts=[q], n_results=k)
        return [Doc(t, m) for t, m in zip(res["documents"][0], res["metadatas"][0])]

    return retrieve


def is_match(doc, case):
    """A retrieved chunk counts if its source file or its text matches the expectation."""
    source = str(doc.metadata.get("source", "")).lower()
    text = doc.page_content.lower()
    for s in case.get("expected_sources", []):
        if s.lower() in source:
            return True
    for phrase in case.get("expected_phrases", []):
        if phrase.lower() in text:
            return True
    return False


def evaluate(cases, retrieve, k):
    rows, hits, rr_sum = [], 0, 0.0
    for case in cases:
        t0 = time.perf_counter()
        docs = retrieve(case["question"], k)
        ms = (time.perf_counter() - t0) * 1000
        rank = next((i + 1 for i, d in enumerate(docs) if is_match(d, case)), None)
        hits += rank is not None
        rr_sum += 1.0 / rank if rank else 0.0
        rows.append({
            "question": case["question"],
            "rank": rank,
            "latency_ms": round(ms, 1),
            "retrieved_sources": [str(d.metadata.get("source", "?")) for d in docs],
        })
    n = len(cases)
    return {
        "k": k,
        "n": n,
        "hit_at_k": round(hits / n, 3),
        "mrr": round(rr_sum / n, 3),
        "avg_latency_ms": round(sum(r["latency_ms"] for r in rows) / n, 1),
        "results": rows,
    }


def print_report(rep):
    print(f"\nQuestions: {rep['n']}   k={rep['k']}")
    print(f"hit@{rep['k']}: {rep['hit_at_k']:.1%}   MRR: {rep['mrr']:.3f}   avg latency: {rep['avg_latency_ms']} ms")
    misses = [r for r in rep["results"] if r["rank"] is None]
    if misses:
        print(f"\nMissed ({len(misses)}):")
        for r in misses:
            print(f"  - {r['question']}")
            print(f"      got: {', '.join(r['retrieved_sources'])}")


def compare(a_path, b_path):
    a, b = (json.loads(Path(p).read_text()) for p in (a_path, b_path))
    print(f"{'metric':<16}{'before':>10}{'after':>10}{'change':>10}")
    for key in ("hit_at_k", "mrr", "avg_latency_ms"):
        print(f"{key:<16}{a[key]:>10}{b[key]:>10}{round(b[key] - a[key], 3):>10}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--questions", default="eval_questions.json")
    p.add_argument("--persist-dir", default="./chroma_db")
    p.add_argument("--collection", default="kafa_knowledge")
    p.add_argument("--model", default="sentence-transformers/all-MiniLM-L6-v2")
    p.add_argument("-k", type=int, default=4)
    p.add_argument("--mode", choices=["vector", "hybrid"], default="vector")
    p.add_argument("--out", default=None, help="save JSON report here (e.g. reports/before.json)")
    p.add_argument("--compare", nargs=2, metavar=("BEFORE", "AFTER"))
    args = p.parse_args()

    if args.compare:
        compare(*args.compare)
        return

    cases = json.loads(Path(args.questions).read_text())
    retrieve = load_retriever(args.persist_dir, args.collection, args.model, args.mode)
    rep = evaluate(cases, retrieve, args.k)
    print_report(rep)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(rep, indent=2))
        print(f"\nSaved report to {args.out}")
    sys.exit(0)


if __name__ == "__main__":
    main()
