#!/bin/bash
# kafa-rag/setup.sh
# Run once on your Pi 5 to install all dependencies


set -e


echo "=== Kafa RAG Setup ==="
echo ""


# Check Python
python3 --version || { echo "Python 3 required"; exit 1; }


# Install system deps needed for some loaders
echo "[1/3] System dependencies..."
sudo apt-get install -y --no-install-recommends \
    libmagic1 \
    poppler-utils \
    2>/dev/null || echo "     (apt packages skipped — install manually if PDF loading fails)"


# Install Python packages
echo "[2/3] Python packages..."
pip3 install --break-system-packages \
    chromadb \
    sentence-transformers \
    anthropic \
    discord.py \
    langchain-community \
    langchain-text-splitters \
    pypdf \
    unstructured \
    requests \
    beautifulsoup4 \
    lxml


# Create dirs
echo "[3/3] Creating directories..."
mkdir -p docs chroma_db
mkdir -p docs/notes docs/career docs/technical docs/web


echo ""
echo "=== Setup complete ==="
echo ""
echo "Next steps:"
echo "     1. Drop your files into ./docs/ subfolders"
echo "     2. Run: python3 ingest.py"
 echo "    3. Test: python3 query.py 'what are my notes on X?'"
echo ""
echo "To add a URL:"
echo "    python3 ingest.py --url https://example.com/page"
 