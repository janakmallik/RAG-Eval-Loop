"""I/O helpers for chunks, embeddings, and embedding IDs.

Kept separate from embedder/indexer so retrieval code can reuse them
without importing model or DB clients.
"""

import json
from pathlib import Path

import numpy as np

from config import (
    CHUNKS_PATH,
    EMBEDDING_IDS_PATH,
    EMBEDDINGS_PATH,
)


def load_chunks(path: Path = CHUNKS_PATH) -> list[dict]:
    """Load corpus/chunks.jsonl into a list of dicts (order preserved)."""
    if not path.exists():
        raise FileNotFoundError(f"Missing chunks file: {path}")
    records = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def save_embeddings(vectors: np.ndarray, path: Path = EMBEDDINGS_PATH) -> None:
    """Save embedding matrix as float16 .npy, atomic rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # np.save appends .npy if not present, so pass a plain temp path with .npy suffix
    tmp = path.with_suffix(".tmp.npy")
    np.save(tmp, vectors.astype(np.float16))
    tmp.replace(path)


def load_embeddings(path: Path = EMBEDDINGS_PATH) -> np.ndarray:
    if not path.exists():
        raise FileNotFoundError(f"Missing embeddings file: {path}")
    return np.load(path)


def save_ids(chunk_ids: list[str], path: Path = EMBEDDING_IDS_PATH) -> None:
    """Save chunk_id list in embedding row order, atomic write."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(chunk_ids, f)
    tmp.replace(path)


def load_ids(path: Path = EMBEDDING_IDS_PATH) -> list[str]:
    if not path.exists():
        raise FileNotFoundError(f"Missing embedding ids file: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)
