"""Qdrant indexer (embedded on-disk mode).

No Docker required — Qdrant client stores data under QDRANT_PATH.
When Project 5 wraps this later, swap QdrantClient(path=...) for
QdrantClient(url=...) with no other code changes.
"""

import sys

import numpy as np
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from config import (
    COLLECTION_NAME,
    EMBED_DIM,
    PAYLOAD_TEXT_PREVIEW,
    QDRANT_PATH,
    UPSERT_BATCH,
)

_DISTANCE_MAP = {"cosine": Distance.COSINE}


class Indexer:
    def __init__(self, path=QDRANT_PATH, collection: str = COLLECTION_NAME):
        # If QDRANT_URL is set (Docker), use remote mode. Otherwise embedded on-disk.
        import os

        url = os.environ.get("QDRANT_URL")
        if url:
            self.client = QdrantClient(url=url)
        else:
            path.mkdir(parents=True, exist_ok=True)
            self.client = QdrantClient(path=str(path))
        self.collection = collection

    # ---- Lifecycle ----

    def exists(self) -> bool:
        return self.client.collection_exists(self.collection)

    def reset(self) -> None:
        if self.exists():
            self.client.delete_collection(self.collection)
        self.client.create_collection(
            collection_name=self.collection,
            vectors_config=VectorParams(
                size=EMBED_DIM,
                distance=_DISTANCE_MAP["cosine"],
            ),
        )

    # ---- Write ----

    def upsert(
        self,
        chunk_ids: list[str],
        vectors: np.ndarray,
        chunks_by_id: dict[str, dict],
    ) -> None:
        assert len(chunk_ids) == len(vectors), "id/vector length mismatch"
        total = len(chunk_ids)
        for start in range(0, total, UPSERT_BATCH):
            end = min(start + UPSERT_BATCH, total)
            points = []
            for i in range(start, end):
                cid = chunk_ids[i]
                c = chunks_by_id[cid]
                points.append(
                    PointStruct(
                        id=i,  # row index as Qdrant id
                        vector=vectors[i].tolist(),
                        payload={
                            "chunk_id": cid,
                            "heading": c.get("heading", ""),
                            "version": c.get("version", ""),
                            "source_type": c.get("source_type", ""),
                            "source_path": c.get("source_path", ""),
                            "text_preview": (c.get("text", "")[:PAYLOAD_TEXT_PREVIEW]),
                        },
                    )
                )
            self.client.upsert(collection_name=self.collection, points=points)
            print(
                f"[indexer] upserted {end}/{total}",
                file=sys.stderr,
            )

    # ---- Read ----

    def count(self) -> int:
        return self.client.count(self.collection, exact=True).count

    def search(self, vector: np.ndarray, k: int = 20) -> list[dict]:
        """Return list of {chunk_id, score, payload} ordered best-first."""
        res = self.client.query_points(
            collection_name=self.collection,
            query=vector.tolist(),
            limit=k,
            with_payload=True,
        )
        return [
            {
                "chunk_id": p.payload["chunk_id"],
                "score": p.score,
                "payload": p.payload,
            }
            for p in res.points
        ]

    def close(self) -> None:
        self.client.close()
