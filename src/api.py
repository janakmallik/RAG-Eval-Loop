"""FastAPI service: POST /query, GET /health.

Wraps the existing Retriever + Generator in a minimal HTTP interface.
All heavy lifting stays in the existing modules — this is packaging.

Run locally:
    uvicorn src.api:app --host 0.0.0.0 --port 8000

Run in Docker:
    docker compose up
"""

import sys
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from generate import Generator
from indexer import Indexer
from retrieve import Retriever

app = FastAPI(title="RAG-Eval-Loop", version="0.1.0")

# Lazy globals — models load once on first request
_retriever: Retriever | None = None
_generator: Generator | None = None


class QueryRequest(BaseModel):
    q: str = Field(..., min_length=1, max_length=2000)
    k_final: int = Field(default=5, ge=1, le=20)
    rerank: bool = True


class QueryResponse(BaseModel):
    answer: str
    citations: list[str]
    retrieved_chunk_ids: list[str]
    abstained: bool
    timings_ms: dict


class HealthResponse(BaseModel):
    status: str
    qdrant: str
    qdrant_points: int | None
    generator: str


def _ensure_loaded() -> tuple[Retriever, Generator]:
    global _retriever, _generator
    if _retriever is None:
        _retriever = Retriever(use_reranker=True)
    if _generator is None:
        _generator = Generator(retriever=_retriever, k_chunks=5)
    return _retriever, _generator


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Check that Qdrant is reachable and the model stack is ready."""
    qdrant_status = "ok"
    qdrant_points = None
    try:
        idx = Indexer()
        try:
            qdrant_points = idx.count()
        finally:
            idx.close()
    except Exception as e:
        qdrant_status = f"error: {type(e).__name__}"

    gen_status = "loaded" if _generator is not None else "not loaded (lazy)"
    return HealthResponse(
        status="ok" if qdrant_status == "ok" else "degraded",
        qdrant=qdrant_status,
        qdrant_points=qdrant_points,
        generator=gen_status,
    )


@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest) -> QueryResponse:
    """Answer a question with citations. Refuses if retrieval fails."""
    try:
        retriever, generator = _ensure_loaded()

        t0 = time.perf_counter()
        chunks = retriever.retrieve(req.q, k_final=req.k_final, rerank=req.rerank)
        t_retrieve = time.perf_counter()

        out = generator.generate(req.q)
        t_generate = time.perf_counter()

        return QueryResponse(
            answer=out["answer"],
            citations=out["citations"],
            retrieved_chunk_ids=out["retrieved_chunk_ids"],
            abstained=out["abstained"],
            timings_ms={
                "retrieve": round((t_retrieve - t0) * 1000, 1),
                "generate": round((t_generate - t_retrieve) * 1000, 1),
                "total": round((t_generate - t0) * 1000, 1),
            },
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {e}")
