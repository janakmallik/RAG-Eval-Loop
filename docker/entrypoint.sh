#!/usr/bin/env bash
# First-boot bootstrap: chunk, embed, index, then start API.
# Idempotent — if embeddings.npy already exists, skips re-embedding.

set -e

echo "[entrypoint] waiting for Qdrant at ${QDRANT_URL}..."
until curl -sf "${QDRANT_URL}/healthz" > /dev/null; do
    sleep 2
done
echo "[entrypoint] Qdrant is up"

# Chunk (fast — a few seconds)
if [ ! -f "corpus/chunks.jsonl" ]; then
    echo "[entrypoint] chunking corpus..."
    python3 src/chunk.py
fi

# Embed + index (slow on CPU — ~2 min for 1,423 chunks)
if [ ! -f "corpus/embeddings.npy" ]; then
    echo "[entrypoint] embedding + indexing (this takes ~2 min on CPU)..."
    python3 src/embed.py
fi

echo "[entrypoint] starting API..."
exec uvicorn src.api:app --host 0.0.0.0 --port 8000