from __future__ import annotations

import os
import uuid

from qdrant_client import QdrantClient, models

COLLECTION = os.getenv("RAG_COLLECTION", "flight_knowledge")
DIMENSION = 1024


def client() -> QdrantClient:
    return QdrantClient(url=os.getenv("QDRANT_URL", "http://127.0.0.1:6333"), timeout=60)


def point_id(chunk_id: str) -> str:
    # Qdrant requires an integer or UUID point ID; the chunk ID remains in payload.
    return str(uuid.uuid5(uuid.NAMESPACE_URL, chunk_id))


def ensure_collection(db: QdrantClient) -> None:
    if not db.collection_exists(COLLECTION):
        db.create_collection(
            COLLECTION,
            vectors_config=models.VectorParams(
                size=DIMENSION, distance=models.Distance.COSINE, on_disk=True
            ),
        )
        db.create_payload_index(COLLECTION, "source", models.PayloadSchemaType.KEYWORD)
        db.create_payload_index(COLLECTION, "document_id", models.PayloadSchemaType.KEYWORD)
    else:
        config = db.get_collection(COLLECTION).config.params.vectors
        if config.size != DIMENSION or config.distance != models.Distance.COSINE:
            raise RuntimeError(f"Collection {COLLECTION} is not a {DIMENSION}-D cosine index")


def source_filter(source: str | None) -> models.Filter | None:
    if not source:
        return None
    return models.Filter(
        must=[models.FieldCondition(key="source", match=models.MatchValue(value=source))]
    )
