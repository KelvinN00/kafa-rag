# RAG Concepts

Retrieval-augmented generation answers a question by first fetching relevant text and then handing it to a language model as context.

Chunking: documents are cut into pieces so that each piece covers one idea. Chunks that are too large blur several topics together, and chunks that are too small lose context. A small overlap between neighboring chunks keeps sentences from being cut in half.

Top-k: the search returns the k closest chunks. A larger k raises the chance the right chunk is included but adds noise to the prompt.

Hybrid search: combining keyword matching with vector similarity helps when a question contains an exact name that embeddings handle poorly.

Evaluation: a fixed question set with known answers lets you measure hit rate and rank before and after any change.
