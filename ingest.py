#!/usr/bin/env python3
"""
kafa-rag/ingest.py
Load, chunk, embed, and store documents into ChromaDB.
Supports: .txt, .md, .pdf, .html, and URLs.


Usage:
      python3 ingest.py
      python3 ingest.py --source /path/to/file.pdf
      python3 ingest.py --url https://example.com/page
      python3 ingest.py --stats
"""


import os
import sys
import hashlib
import argparse
import logging
from pathlib import Path
from typing import List


logging.basicConfig(
      level=logging.INFO,
      format="%(asctime)s [%(levelname)s] %(message)s",
      datefmt="%H:%M:%S"
)
log = logging.getLogger("ingest")


BASE_DIR           = Path(__file__).parent
DOCS_DIR           = BASE_DIR / "docs"
CHROMA_DIR         = BASE_DIR / "chroma_db"
COLLECTION         = "kafa_knowledge"
CHUNK_SIZE         = 500
CHUNK_OVERLAP = 50
EMBED_MODEL        = "all-MiniLM-L6-v2"



def _require(pkg, install):
      try:
             return __import__(pkg)
      except ImportError:
             log.error("Missing package: %s. Install with: %s", pkg, install)
             sys.exit(1)
def get_chroma():
    return _require("chromadb", "pip install chromadb")



def get_sentence_transformer():
    st = _require("sentence_transformers", "pip install sentence-transformers")
    return st.SentenceTransformer



def get_langchain_loaders():
    _require("langchain_community", "pip install langchain-community")
    from langchain_community.document_loaders import (
           TextLoader,
           PyPDFLoader,
           WebBaseLoader,
    )
    return {
           "txt":   TextLoader,
           "md":    TextLoader,
           "pdf":   PyPDFLoader,
           "html": TextLoader,
           "url":   WebBaseLoader,
    }



def get_splitter():
    _require("langchain_text_splitters", "pip install langchain-text-splitters")
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    return RecursiveCharacterTextSplitter



def doc_id(source, chunk_index):
    h = hashlib.md5(("%s:%d" % (source, chunk_index)).encode()).hexdigest()[:12]
    return "%s_%d_%s" % (Path(source).stem, chunk_index, h)



def load_file(path, loaders):
    ext = path.suffix.lstrip(".").lower()
    loader_cls = loaders.get(ext)
    if not loader_cls:
           log.warning("Skipping unsupported file type: %s", path.name)
           return []
    try:
           docs = loader_cls(str(path)).load()
           log.info("Loaded %d page(s) from %s", len(docs), path.name)
           return docs
    except Exception as e:
           log.error("Failed to load %s: %s", path.name, e)
           return []



def load_url(url, loaders):
    try:
           docs = loaders["url"]([url]).load()
           log.info("Loaded %d page(s) from %s", len(docs), url)
           return docs
    except Exception as e:
           log.error("Failed to load URL %s: %s", url, e)
           return []



def chunk_docs(docs, chunk_size, overlap):
    Splitter = get_splitter()
    splitter = Splitter(
           chunk_size=chunk_size * 4,
           chunk_overlap=overlap * 4,
           separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = splitter.split_documents(docs)
    log.info("Split into %d chunks", len(chunks))
    return chunks



class LocalEmbedder:
    def __init__(self, model_name):
           log.info("Loading embedding model: %s", model_name)
           SentenceTransformer = get_sentence_transformer()
           self.model = SentenceTransformer(model_name)
           self.name = "local-embedder"


    def __call__(self, input):
           return self.model.encode(input, show_progress_bar=False).tolist()



def get_collection(chroma_dir, collection_name, embedder):
    chromadb = get_chroma()
    client = chromadb.PersistentClient(path=str(chroma_dir))
    collection = client.get_or_create_collection(
           name=collection_name,
           metadata={"hnsw:space": "cosine"},
    )
    return collection



def upsert_chunks(collection, chunks, source_label):
    ids, texts, metadatas = [], [], []
    for i, chunk in enumerate(chunks):
        cid = doc_id(source_label, i)
        ids.append(cid)
        texts.append(chunk.page_content)
        metadatas.append({
              "source": source_label,
              "chunk":   i,
              "chars":   len(chunk.page_content),
        })
    existing = set(collection.get(ids=ids)["ids"])
    new_ids      = [i for i in ids      if i not in existing]
    new_texts = [t for i, t in zip(ids, texts)       if i not in existing]
    new_metas = [m for i, m in zip(ids, metadatas) if i not in existing]
    if not new_ids:
        log.info("All %d chunks already indexed, skipping", len(ids))
        return 0
    collection.upsert(ids=new_ids, documents=new_texts, metadatas=new_metas)
    log.info("Indexed %d new chunks (%d already existed)", len(new_ids),
len(existing))
    return len(new_ids)



def ingest_directory(docs_dir, collection, loaders):
    supported = {".txt", ".md", ".pdf", ".html"}
    files = [f for f in docs_dir.rglob("*") if f.suffix.lower() in supported]
    if not files:
        log.warning("No supported files found in %s", docs_dir)
        return
    log.info("Found %d file(s) in %s", len(files), docs_dir)
    total = 0
    for path in sorted(files):
        log.info("Processing: %s", path.relative_to(docs_dir))
        docs = load_file(path, loaders)
        if not docs:
              continue
        chunks = chunk_docs(docs, CHUNK_SIZE, CHUNK_OVERLAP)
        total += upsert_chunks(collection, chunks, str(path))
    log.info("Done. Total new chunks indexed: %d", total)



def ingest_single(source, collection, loaders):
    path = Path(source)
    if path.exists():
        docs = load_file(path, loaders)
    elif source.startswith("http"):
        docs = load_url(source, loaders)
    else:
        log.error("Not a valid file path or URL: %s", source)
        return
    if not docs:
        return
    chunks = chunk_docs(docs, CHUNK_SIZE, CHUNK_OVERLAP)
    upsert_chunks(collection, chunks, source)
    log.info("Done.")



def show_stats(collection):
    count = collection.count()
    log.info("Collection '%s' contains %d total chunks", COLLECTION, count)



def main():
    parser = argparse.ArgumentParser(description="Kafa RAG - Document Ingestion")
    group     = parser.add_mutually_exclusive_group()
    group.add_argument("--source", help="Ingest a single file path or URL")
    group.add_argument("--url",       help="Ingest a web page by URL")
    parser.add_argument("--docs-dir", default=str(DOCS_DIR))
    parser.add_argument("--stats", action="store_true")
    args = parser.parse_args()


    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    docs_dir = Path(args.docs_dir)
    docs_dir.mkdir(parents=True, exist_ok=True)


    embedder      = LocalEmbedder(EMBED_MODEL)
    collection = get_collection(CHROMA_DIR, COLLECTION, embedder)
    loaders       = get_langchain_loaders()


    if args.stats:
        show_stats(collection)
        return
    if args.source:
        ingest_single(args.source, collection, loaders)
    elif args.url:
        ingest_single(args.url, collection, loaders)
    else:
        ingest_directory(docs_dir, collection, loaders)
    show_stats(collection)



if __name__ == "__main__":
    main()
