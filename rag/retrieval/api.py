from __future__ import annotations

from functools import lru_cache

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from qdrant_client import models

from model_layer.rag_models import LocalEncoder, LocalReranker
from rag.indexing.store import COLLECTION, client, source_filter

app = FastAPI(title="Flight Knowledge Search", version="0.1.0")


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
    candidates: int = Field(default=30, ge=1, le=100)
    source: str | None = Field(
        default=None, pattern=r"^(02_nasa_standards|10_nasa_llis|11_project_cases)$"
    )
    rerank: bool = True


@lru_cache(maxsize=1)
def encoder() -> LocalEncoder:
    return LocalEncoder()


@lru_cache(maxsize=1)
def reranker() -> LocalReranker:
    return LocalReranker()


@app.get("/health")
def health() -> dict:
    try:
        db = client()
        if not db.collection_exists(COLLECTION):
            raise HTTPException(status_code=503, detail="Collection not indexed")
        points = db.count(COLLECTION, exact=True).count
        if points == 0:
            raise HTTPException(status_code=503, detail="Collection is empty")
        return {"status": "ok", "collection": COLLECTION, "points": points}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Qdrant unavailable: {exc}") from exc


@app.get("/live")
def live() -> dict:
    """Container readiness before the first one-shot indexing run."""
    try:
        client().get_collections()
        return {"status": "ok"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Qdrant unavailable: {exc}") from exc


@app.post("/search")
def search(request: SearchRequest) -> dict:
    db = client()
    if not db.collection_exists(COLLECTION):
        raise HTTPException(status_code=503, detail="Collection not indexed")
    vector = encoder().encode([request.query])[0]
    matches = db.query_points(
        collection_name=COLLECTION,
        query=vector,
        query_filter=source_filter(request.source),
        with_payload=True,
        limit=max(request.top_k, request.candidates),
    ).points
    if not matches:
        return {"query": request.query, "results": []}
    if request.rerank:
        scores = reranker().score(request.query, [match.payload["text"] for match in matches])
        ranked = sorted(zip(matches, scores), key=lambda item: item[1], reverse=True)
    else:
        ranked = [(match, None) for match in matches]
    results = [
        {
            **{key: match.payload.get(key) for key in (
                "chunk_id", "document_id", "source", "title", "section", "page", "url", "text"
            )},
            "retrieval_score": match.score,
            "rerank_score": rerank_score,
        }
        for match, rerank_score in ranked[: request.top_k]
    ]
    return {"query": request.query, "results": results}


@app.get("/documents/{document_id:path}")
def document(document_id: str) -> dict:
    if not document_id.startswith(("02_nasa_standards/", "10_nasa_llis/")):
        raise HTTPException(status_code=400, detail="Invalid document ID")
    db = client()
    condition = models.Filter(
        must=[models.FieldCondition(key="document_id", match=models.MatchValue(value=document_id))]
    )
    chunks = []
    offset = None
    while True:
        page, offset = db.scroll(
            COLLECTION, scroll_filter=condition, limit=256, offset=offset, with_payload=True
        )
        chunks.extend(point.payload for point in page)
        if offset is None:
            break
    if not chunks:
        raise HTTPException(status_code=404, detail="Document not found")
    chunks.sort(key=lambda row: row["chunk_id"])
    return {"document_id": document_id, "title": chunks[0]["title"], "chunks": chunks}
