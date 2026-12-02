"""BGE-M3 wrapper.

Loads the model once on first use, then encodes batches on GPU (fp16).
Used by both indexing (docs) and retrieval (queries). Same weights.
"""

import os
import sys
from typing import Iterable

import numpy as np

from config import BATCH_SIZE, MAX_LENGTH, MODEL_NAME, USE_FP16

# Allow override via EMBED_MODEL env var (used by CI to swap BGE-M3 -> BGE-small).
MODEL_NAME = os.environ.get("EMBED_MODEL", MODEL_NAME)


class Embedder:
    def __init__(self, batch_size: int = BATCH_SIZE, max_length: int = MAX_LENGTH):
        self.batch_size = batch_size
        self.max_length = max_length
        self._model = None

    def _load(self):
        if self._model is not None:
            return
        from FlagEmbedding import BGEM3FlagModel

        print(f"[embedder] loading {MODEL_NAME} (fp16={USE_FP16})...", file=sys.stderr)
        self._model = BGEM3FlagModel(MODEL_NAME, use_fp16=USE_FP16)
        print("[embedder] model ready", file=sys.stderr)

    def encode(self, texts: Iterable[str], is_query: bool = False) -> np.ndarray:
        """Encode texts to dense vectors.

        For BGE-M3, is_query only affects instruction prefix (none by default,
        BGE-M3 does not require it). Kept as a parameter for future models.
        """
        self._load()
        texts = list(texts)
        if not texts:
            return np.zeros((0, 1024), dtype=np.float16)

        out = self._model.encode(
            texts,
            batch_size=self.batch_size,
            max_length=self.max_length,
            return_dense=True,
            return_sparse=False,
            return_colbert_vecs=False,
        )
        dense = out["dense_vecs"]  # already float32 np.ndarray
        return dense.astype(np.float16)

    def close(self):
        self._model = None
        try:
            import torch

            torch.cuda.empty_cache()
            torch.cuda.synchronize()
        except Exception:
            pass
