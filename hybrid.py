"""Hybrid search for the Kafa RAG pipeline: BM25 keyword ranking + vector search,
merged with reciprocal rank fusion (RRF). Pure Python, no new dependencies.

    from hybrid import HybridRetriever
    retriever = HybridRetriever(collection)          # a chromadb collection
    chunks = retriever.search("What is KolScan?", k=4)
"""
import math
import re
from collections import Counter

TOKEN_RE = re.compile(r"[a-z0-9_]+")


STOPWORDS = set("a an and are as at be by do does for from how i if in is it its my of on or so that the this to was what when where which who why will with you your".split())


def tokenize(text):
    return [t for t in TOKEN_RE.findall(text.lower()) if t not in STOPWORDS]


class BM25:
    """Okapi BM25 over a fixed list of texts."""

    def __init__(self, texts, k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.docs = [Counter(tokenize(t)) for t in texts]
        self.lens = [sum(d.values()) for d in self.docs]
        self.avg_len = (sum(self.lens) / len(self.lens)) if self.lens else 0.0
        df = Counter()
        for d in self.docs:
            df.update(d.keys())
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query):
        terms = tokenize(query)
        out = []
        for doc, length in zip(self.docs, self.lens):
            s = 0.0
            for t in terms:
                f = doc.get(t, 0)
                if f:
                    norm = f + self.k1 * (1 - self.b + self.b * length / (self.avg_len or 1))
                    s += self.idf[t] * f * (self.k1 + 1) / norm
            out.append(s)
        return out

    def top(self, query, n):
        sc = self.scores(query)
        order = sorted(range(len(sc)), key=lambda i: sc[i], reverse=True)
        return [i for i in order[:n] if sc[i] > 0]


def rrf(rankings, k=60):
    """Reciprocal rank fusion: each list is best-first ids; returns fused ids."""
    fused = Counter()
    for ranking in rankings:
        for rank, ident in enumerate(ranking, start=1):
            fused[ident] += 1.0 / (k + rank)
    return [i for i, _ in fused.most_common()]


class KeywordIndex:
    """BM25 index over every chunk in a Chroma collection."""

    def __init__(self, collection):
        data = collection.get(include=["documents", "metadatas"])
        self.ids = data["ids"]
        self.texts = data["documents"]
        self.metas = data["metadatas"]
        self.pos = {ident: i for i, ident in enumerate(self.ids)}
        self.bm25 = BM25(self.texts)

    def top(self, query, n):
        """Ids of the n best keyword matches, best first (zero-score chunks skipped)."""
        return [self.ids[i] for i in self.bm25.top(query, n)]

    def get(self, ident):
        i = self.pos[ident]
        return self.texts[i], self.metas[i]


class Chunk:
    def __init__(self, text, metadata):
        self.page_content = text
        self.metadata = metadata or {}


class HybridRetriever:
    """Used by eval_retrieval.py; query.py uses KeywordIndex and rrf directly."""

    def __init__(self, collection, pool=20, rrf_k=60):
        self.col, self.pool, self.rrf_k = collection, pool, rrf_k
        self.index = KeywordIndex(collection)

    def search(self, query, k=4):
        n = min(self.pool, len(self.index.ids))
        vec = self.col.query(query_texts=[query], n_results=n)["ids"][0]
        merged = rrf([vec, self.index.top(query, n)], self.rrf_k)[:k]
        return [Chunk(*self.index.get(i)) for i in merged]
