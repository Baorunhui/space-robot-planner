#!/usr/bin/env python3
"""Resumable dense-vector indexing of the cleaned NASA/LLIS chunks."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from qdrant_client import models
from tqdm.auto import tqdm

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from model_layer.rag_models import LocalEncoder
from rag.indexing.store import COLLECTION, client, ensure_collection, point_id


def indexable(row: dict) -> bool:
    if not row.get("chunk_id") or not row.get("text", "").strip():
        return False
    if row.get("document_id", "").startswith("10_nasa_llis/_search?"):
        return False  # LLIS search endpoint accidentally returned CSS URLs as lessons.
    if row.get("document_id") == "02_nasa_standards/nasa-hdbk-2203":
        return False  # The PDF contains only a link to an external handbook site.
    return True


def chunk_batches(path: Path, size: int, limit: int | None):
    batch = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if not indexable(row):
                continue
            batch.append(row)
            if len(batch) >= size:
                yield batch
                batch = []
            if limit is not None:
                limit -= 1
                if limit <= 0:
                    break
    if batch:
        yield batch


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("data/RAG_data/processed/chunks.jsonl"))
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--limit", type=int, default=None, help="Small-test limit")
    parser.add_argument(
        "--recreate", action="store_true", help="Delete and rebuild only the RAG collection"
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.batch_size < 1 or args.batch_size > 64:
        raise SystemExit("--batch-size must be 1..64")
    if args.limit is not None and args.limit < 1:
        raise SystemExit("--limit must be positive")
    if not args.input.is_file():
        raise SystemExit(f"Missing chunks file: {args.input}")

    db = client()
    if args.recreate and db.collection_exists(COLLECTION):
        print(f"Recreating collection: {COLLECTION}", flush=True)
        db.delete_collection(COLLECTION)
    ensure_collection(db)
    encoder = None
    added = skipped = 0
    total = args.limit or sum(
        indexable(json.loads(line)) for line in args.input.open(encoding="utf-8")
    )
    excluded = sum(1 for _ in args.input.open(encoding="utf-8")) - total if args.limit is None else None
    progress = tqdm(total=total, desc="BGE-M3 向量化/写入 Qdrant", unit="chunk", dynamic_ncols=True)
    for batch in chunk_batches(args.input, args.batch_size, args.limit):
        ids = [point_id(row["chunk_id"]) for row in batch]
        existing = {str(point.id) for point in db.retrieve(COLLECTION, ids=ids, with_payload=False)}
        missing = [(row, identifier) for row, identifier in zip(batch, ids) if identifier not in existing]
        if missing:
            if encoder is None:
                encoder = LocalEncoder()
            vectors = encoder.encode([row["text"] for row, _ in missing])
            points = [
                models.PointStruct(id=identifier, vector=vector, payload=row)
                for (row, identifier), vector in zip(missing, vectors)
            ]
            db.upsert(COLLECTION, points=points, wait=True)
        added += len(missing)
        skipped += len(batch) - len(missing)
        progress.update(len(batch))
        progress.set_postfix(added=added, cached=skipped, refresh=False)
    progress.close()
    indexed = db.count(COLLECTION, exact=True).count
    print(json.dumps({
        "collection": COLLECTION, "added": added, "cached": skipped,
        "excluded": excluded, "indexed": indexed
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
