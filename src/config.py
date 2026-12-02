"""Central configuration for embedding + retrieval pipeline.

All magic numbers live here so modules stay clean.
"""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# ---- Paths ----
CHUNKS_PATH = ROOT / "corpus" / "chunks.jsonl"
EMBEDDINGS_PATH = ROOT / "corpus" / "embeddings.npy"
EMBEDDING_IDS_PATH = ROOT / "corpus" / "embedding_ids.json"
QDRANT_PATH = ROOT / "docker" / "qdrant_data"

# ---- BGE-M3 model ----
MODEL_NAME = "BAAI/bge-m3"
EMBED_DIM = int(os.environ.get("EMBED_DIM", "1024"))
USE_FP16 = True
MAX_LENGTH = 512
BATCH_SIZE = 16

# ---- Qdrant ----
COLLECTION_NAME = "fastapi_chunks"
DISTANCE = "cosine"  # must match VectorParams distance in indexer.py
UPSERT_BATCH = 100

# ---- Payload truncation ----
# We store only the first N chars of chunk text in Qdrant payload.
# Full text stays in chunks.jsonl; retrieve by chunk_id.
PAYLOAD_TEXT_PREVIEW = 500
