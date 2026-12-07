# Kafa and the RAG Pipeline

Kafa is a personal Discord agent that answers questions about notes and project docs. It runs on a Raspberry Pi and talks to Discord through the OpenClaw gateway.

## How retrieval works
Documents are split into chunks and embedded with the all-MiniLM-L6-v2 model, which is small enough to run CPU-only on the Pi. The vectors are stored in ChromaDB. At question time the question is embedded the same way and the closest chunks are retrieved and handed to the language model as context.

## Files
- ingest.py loads the documents, chunks them and builds the ChromaDB store.
- query.py retrieves chunks for a question and builds the answer with source citations.
- build_query.py builds the prompt that is sent to the model.
- setup.sh installs the dependencies on the Pi.

## Evaluation
eval_retrieval.py measures hit rate and MRR on a fixed question set, so changes such as hybrid search can be compared before and after.
