"""Hybrid retrieval: dense + BM25 + RRF + reranker.

Public API:
    retriever = Retriever()
    results = retriever.retrieve("your question", k_final=5, rerank=True)

Each result dict contains:
    chunk_id, heading, version, source_type, source_path, text,
    dense_score (or None), sparse_score (or None), rrf_score, rerank_score (or None)
"""

import sys

from bm25 import BM25Index, build_default_index
from embedder import Embedder
from indexer import Indexer
from io_utils import load_chunks
from reranker import Reranker
from rrf import reciprocal_rank_fusion
from tracing import init_tracing, span


class Retriever:
    def __init__(
        self,
        use_reranker: bool = True,
        chunks: list[dict] | None = None,
    ):
        init_tracing()
        print("[retriever] initializing...", file=sys.stderr)
        self.chunks = chunks if chunks is not None else load_chunks()
        self.chunks_by_id = {c["chunk_id"]: c for c in self.chunks}

        print("[retriever] building BM25 index...", file=sys.stderr)
        self.bm25 = BM25Index(self.chunks)

        print("[retriever] connecting to Qdrant...", file=sys.stderr)
        self.indexer = Indexer()

        self.embedder = Embedder()
        self.reranker = Reranker() if use_reranker else None
        self.use_reranker = use_reranker
        print("[retriever] ready", file=sys.stderr)

    # ---- individual stages ----

    def dense_search(self, query: str, k: int = 20) -> list[tuple[str, float]]:
        qvec = self.embedder.encode([query])[0]
        hits = self.indexer.search(qvec, k=k)
        return [(h["chunk_id"], h["score"]) for h in hits]

    def sparse_search(self, query: str, k: int = 20) -> list[tuple[str, float]]:
        return self.bm25.search(query, k=k)

    def hybrid_search(
        self,
        query: str,
        k_dense: int = 20,
        k_sparse: int = 20,
        k_fused: int = 20,
    ) -> list[tuple[str, float]]:
        dense = self.dense_search(query, k=k_dense)
        sparse = self.sparse_search(query, k=k_sparse)

        dense_ids = [cid for cid, _ in dense]
        sparse_ids = [cid for cid, _ in sparse]

        fused = reciprocal_rank_fusion([dense_ids, sparse_ids], k=60)
        return fused[:k_fused]

    # ---- full pipeline ----

    def retrieve(
        self,
        query: str,
        k_final: int = 5,
        rerank: bool = True,
        k_dense: int = 20,
        k_sparse: int = 20,
        k_fused: int = 20,
    ) -> list[dict]:
        with span("retrieve", query=query[:200], k_final=k_final, rerank=rerank) as s:
            return self._retrieve_inner(
                query, k_final, rerank, k_dense, k_sparse, k_fused, s
            )

    def _retrieve_inner(
        self,
        query,
        k_final,
        rerank,
        k_dense,
        k_sparse,
        k_fused,
        s,
    ) -> list[dict]:
        dense = self.dense_search(query, k=k_dense)
        sparse = self.sparse_search(query, k=k_sparse)

        dense_map = dict(dense)
        sparse_map = dict(sparse)

        fused = self.hybrid_search(
            query, k_dense=k_dense, k_sparse=k_sparse, k_fused=k_fused
        )

        candidates = []
        for chunk_id, rrf_score in fused:
            c = self.chunks_by_id.get(chunk_id)
            if c is None:
                continue
            candidates.append(
                {
                    "chunk_id": chunk_id,
                    "text": c.get("text", ""),
                    "heading": c.get("heading", ""),
                    "version": c.get("version", ""),
                    "source_type": c.get("source_type", ""),
                    "source_path": c.get("source_path", ""),
                    "dense_score": dense_map.get(chunk_id),
                    "sparse_score": sparse_map.get(chunk_id),
                    "rrf_score": rrf_score,
                    "rerank_score": None,
                }
            )

        if rerank and self.use_reranker:
            final = self.reranker.rerank(query, candidates, k=k_final)
        else:
            final = candidates[:k_final]

        if s is not None:
            s.set_attribute("chunks.dense", len(dense))
            s.set_attribute("chunks.sparse", len(sparse))
            s.set_attribute("chunks.fused", len(fused))
            s.set_attribute("chunks.final", len(final))
            s.set_attribute("chunk_ids.final", ",".join(r["chunk_id"] for r in final))
        return final

    def close(self):
        self.indexer.close()
        # Release CUDA memory so the next process can use the GPU
        try:
            import torch

            torch.cuda.empty_cache()
            torch.cuda.synchronize()
        except Exception:
            pass
