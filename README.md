kafa-rag
RAG (Retrieval-Augmented Generation) pipeline for Kafa, running on Raspberry Pi 5.

Feeds your personal knowledge base into Claude so Kafa answers questions grounded in
your actual docs — not hallucinations.




What it does

 You ask Kafa a question on Discord
      → query.py embeds your question
      → searches ChromaDB for relevant chunks from your docs
      → builds a context block from top matches
      → calls Claude API with: system prompt + context + your question
      → returns a grounded answer with source citations




Setup

 cd /home/p5/kafa-rag
 chmod +x setup.sh
 ./setup.sh




Adding documents
Drop files into ./docs/ subfolders:


 docs/
 ├── notes/          ← .md, .txt personal notes
 ├── career/         ← resume, job descriptions, cover letters
 ├── technical/      ← Pi setup notes, OpenClaw docs, configs
 └── web/            ← saved HTML pages, exported bookmarks


Then run:
 python3 ingest.py                 # ingest everything in ./docs/
 python3 ingest.py --stats         # see how many chunks are indexed


Add a single file:


 python3 ingest.py --source ./docs/career/resume.pdf


Add a web page:

 python3 ingest.py --url https://docs.anthropic.com/en/docs/tool-use


Re-ingesting is safe — duplicate chunks are detected by ID and skipped.




Querying
Standalone test (terminal):


 python3 query.py "what does my resume say about my experience?"
 python3 query.py "summarize my raspberry pi setup notes"
 python3 query.py --verbose "what is OpenClaw?"
 python3 query.py --json "what job roles am I targeting?"


From Python / OpenClaw hook:


 from query import ask, format_discord


 result = ask("what are my notes on RAG pipelines?")
 print(result["answer"])
 print(result["sources"])      # which docs it pulled from
 print(result["grounded"])     # False = answered from general knowledge


 # Ready-to-send Discord string:
 msg = format_discord(result)




Connecting to OpenClaw / Discord
In your OpenClaw config, add a command trigger (e.g. !ask or @kafa ) that calls:
 from kafa_rag.query import ask, format_discord


 def handle_message(content: str) -> str:
       result = ask(content)
       return format_discord(result)


The exact hook depends on your OpenClaw plugin/tool setup — see OpenClaw docs for the
message handler API.




File structure

 kafa-rag/
 ├── ingest.py         # Load, chunk, embed, store docs
 ├── query.py          # Retrieve + generate answers
 ├── setup.sh          # One-time dependency install
 ├── docs/             # Your knowledge base (git-ignored)
 └── chroma_db/        # Vector store (git-ignored, auto-created)




Supported file types

 Type                  Extension                 Notes

 Markdown               .md                      Best format for notes

 Plain text             .txt                     Simple, always works

 PDF                    .pdf                     Requires poppler-utils

 HTML                   .html                    Saved web pages

 Web URL                http(s)://               Live fetch via --url




Environment
Needs ANTHROPIC_API_KEY in environment. Already set in your systemd drop-in for
OpenClaw — same variable works here.
 # Verify it's set:
 echo $ANTHROPIC_API_KEY




Notes
  Embedding model ( all-MiniLM-L6-v2 ) downloads ~80MB on first run, then cached

  ChromaDB runs fully local — no cloud, no API cost for storage or retrieval

  Only Claude API calls cost money (same as your existing Kafa setup)

  Re-index anytime: chunks are deduplicated, so running ingest.py twice is safe
