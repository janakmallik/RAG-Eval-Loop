"""BGE-reranker-v2-m3 wrapper.

Lazy-loads the model on first `.rerank()` call. Same lazy pattern as
Embedder so callers don't pay the 2-second model load unless they need it.

Takes candidate passages (list of dicts with a 'text' key) and a query,
returns them sorted by reranker score descending.
"""

import sys
from typing import Iterable

RERANKER_MODEL = "BAAI/bge-reranker-v2-m3"
USE_FP16 = True


class Reranker:
    def __init__(self, model_name: str = RERANKER_MODEL):
        self.model_name = model_name
        self._model = None

    def _load(self):
        if self._model is not None:
            return
        from FlagEmbedding import FlagReranker

        print(
            f"[reranker] loading {self.model_name} (fp16={USE_FP16})...",
            file=sys.stderr,
        )
        self._model = FlagReranker(self.model_name, use_fp16=USE_FP16)
        print("[reranker] ready", file=sys.stderr)

    def rerank(
        self,
        query: str,
        candidates: list[dict],
        k: int = 5,
    ) -> list[dict]:
        """Return top-k candidates sorted by reranker score descending.

        Each candidate must have a 'text' key. All other keys are preserved
        in the returned dicts. Adds 'rerank_score' to each.
        """
        if not candidates:
            return []
        self._load()
        pairs = [[query, c.get("text", "")] for c in candidates]
        scores = self._model.compute_score(pairs, normalize=True)

        # compute_score returns a single float when input is 1 pair,
        # otherwise a list. Normalize to list.
        if not isinstance(scores, list):
            scores = [scores]

        scored = []
        for c, s in zip(candidates, scores):
            out = dict(c)
            out["rerank_score"] = float(s)
            scored.append(out)

        scored.sort(key=lambda x: x["rerank_score"], reverse=True)
        return scored[:k]

    def close(self):
        self._model = None
        try:
            import torch

            torch.cuda.empty_cache()
            torch.cuda.synchronize()
        except Exception:
            pass
