kafa-rag
RAG (Retrieval-Augmented Generation) pipeline for Kafa, running on Raspberry Pi 5.

Feeds your personal knowledge base into Claude so Kafa answers questions grounded in
your actual docs — not hallucinations.




What it does

 You ask Kafa a question on Discord
      → query.py embeds your question
      → searches ChromaDB (vector + keyword) for relevant chunks from your docs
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
 python3 query.py --json "what job roles am I targeting?"


From Python / OpenClaw hook:


 from query import ask


 result = ask("what are my notes on RAG pipelines?")
 print(result["answer"])
 print(result["sources"])      # which docs it pulled from
 print(result["grounded"])     # False = answered from general knowledge





Hybrid search and evaluation
Retrieval combines vector similarity with BM25 keyword ranking (hybrid.py), merged with
reciprocal rank fusion, so exact names like KolScan or WHALE_SOL_ALERT rank well even when
embeddings blur them. Set KAFA_HYBRID=0 to fall back to vector-only.

Measure it with the evaluation script. It scores hit rate and MRR on eval_questions.json,
using the public-safe sample notes in eval/sample_docs/ (copy them into docs/ and run
ingest.py first):

 python3 eval_retrieval.py -k 4 --out reports/vector.json
 python3 eval_retrieval.py -k 4 --mode hybrid --out reports/hybrid.json
 python3 eval_retrieval.py --compare reports/vector.json reports/hybrid.json




Discord bot
discord_bot.py is a standalone bot that answers questions with query.py. Note: it has not
been tested live against Discord yet. In the Discord developer portal, enable "Message Content Intent" for your bot, then:

 pip install discord.py
 export DISCORD_TOKEN=your-bot-token      # never commit the token
 export ANTHROPIC_API_KEY=your-key
 python3 discord_bot.py

Ask in any channel the bot can read:  !ask what does the whale alert look like?
or mention the bot at the start of a message. Replies include source file names and are
split to fit Discord's 2000-character limit.




Connecting to OpenClaw / Discord
In your OpenClaw config, add a command trigger (e.g. !ask or @kafa ) that calls:
 from query import ask


 def handle_message(content: str) -> str:
       result = ask(content)
       return result["answer"]


The exact hook depends on your OpenClaw plugin/tool setup — see OpenClaw docs for the
message handler API.




File structure

 kafa-rag/
 ├── ingest.py         # Load, chunk, embed, store docs
 ├── query.py          # Hybrid retrieval + generate answers
 ├── discord_bot.py    # Standalone Discord bot (!ask or @mention)
 ├── hybrid.py         # BM25 keyword index and rank fusion
 ├── eval_retrieval.py # Retrieval evaluation (hit rate, MRR)
 ├── eval_questions.json
 ├── eval/sample_docs/ # Public-safe notes the eval questions run against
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
