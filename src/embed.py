"""Entrypoint: embed all chunks with BGE-M3 and index them into Qdrant.

Usage:
    python3 src/embed.py           # idempotent, skips if already embedded
    python3 src/embed.py --force   # re-embed and re-index from scratch
"""

import argparse
import sys
import time

import numpy as np

from config import EMBEDDING_IDS_PATH, EMBEDDINGS_PATH
from embedder import Embedder
from indexer import Indexer
from io_utils import load_chunks, load_embeddings, load_ids, save_embeddings, save_ids


def _is_up_to_date(chunks: list[dict]) -> bool:
    """Skip the run if embeddings + Qdrant already match the chunk count."""
    if not EMBEDDINGS_PATH.exists() or not EMBEDDING_IDS_PATH.exists():
        return False
    try:
        ids = load_ids()
        vecs = load_embeddings()
        if len(ids) != len(chunks) or len(vecs) != len(chunks):
            return False
        idx = Indexer()
        try:
            if idx.count() != len(chunks):
                return False
        finally:
            idx.close()
        return True
    except Exception as e:
        print(f"[embed] idempotency check failed: {e}", file=sys.stderr)
        return False


def main(force: bool = False) -> int:
    t0 = time.time()

    print(f"[embed] loading chunks...", file=sys.stderr)
    chunks = load_chunks()
    print(f"[embed] {len(chunks)} chunks", file=sys.stderr)

    if not force and _is_up_to_date(chunks):
        print("[embed] already up to date (use --force to rebuild)", file=sys.stderr)
        return 0

    # ---- Embed ----
    print(f"[embed] encoding chunks (this takes ~3 min on GPU)...", file=sys.stderr)
    embedder = Embedder()
    texts = [c["text"] for c in chunks]
    vectors = embedder.encode(texts)
    print(
        f"[embed] encoded {vectors.shape[0]} chunks, dim={vectors.shape[1]}, "
        f"dtype={vectors.dtype}",
        file=sys.stderr,
    )

    # ---- Save ----
    save_embeddings(vectors)
    chunk_ids = [c["chunk_id"] for c in chunks]
    save_ids(chunk_ids)
    print(
        f"[embed] saved {EMBEDDINGS_PATH.name} and {EMBEDDING_IDS_PATH.name}",
        file=sys.stderr,
    )

    # ---- Index ----
    print("[embed] building Qdrant collection...", file=sys.stderr)
    idx = Indexer()
    try:
        idx.reset()
        chunks_by_id = {c["chunk_id"]: c for c in chunks}
        idx.upsert(chunk_ids, vectors, chunks_by_id)
        print(
            f"[embed] Qdrant collection '{idx.collection}' now has {idx.count()} points",
            file=sys.stderr,
        )
    finally:
        idx.close()

    elapsed = time.time() - t0
    print(f"[embed] done in {elapsed:.1f}s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "--force", action="store_true", help="re-embed and re-index from scratch"
    )
    args = p.parse_args()
    sys.exit(main(force=args.force))
