"""BM25 sparse index over chunk texts.

Standalone module: given a list of chunk dicts, build a BM25Okapi index.
Search returns (chunk_id, score) pairs sorted by score descending.

Tokenization is deliberately simple: lowercase + split on non-alphanumeric.
For FastAPI docs this is enough — BM25's strength is exact term matching
(API names, config keys, error codes), which survives naive tokenization.
"""

import re
from typing import Iterable

from rank_bm25 import BM25Okapi

from io_utils import load_chunks

_TOKEN_RE = re.compile(r"[a-z0-9_]+")


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


class BM25Index:
    def __init__(self, chunks: list[dict]):
        if not chunks:
            raise ValueError("Cannot build BM25Index from empty chunk list")
        self.chunk_ids = [c["chunk_id"] for c in chunks]
        self.tokenized = [_tokenize(c.get("text", "")) for c in chunks]
        self.index = BM25Okapi(self.tokenized)

    def search(self, query: str, k: int = 20) -> list[tuple[str, float]]:
        tokens = _tokenize(query)
        if not tokens:
            return []
        scores = self.index.get_scores(tokens)
        # Sort by score desc, take top k
        ranked = sorted(
            zip(self.chunk_ids, scores),
            key=lambda x: x[1],
            reverse=True,
        )
        return ranked[:k]


def build_default_index() -> BM25Index:
    """Load chunks.jsonl and build the BM25 index."""
    return BM25Index(load_chunks())
