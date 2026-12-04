#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from rag.processing.pipeline import DEFAULT_SOURCES, run_pipeline


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Parse, clean and chunk the selected aerospace RAG corpus locally."
    )
    parser.add_argument("--input", type=Path, default=Path("data/RAG_data/raw"))
    parser.add_argument("--output", type=Path, default=Path("data/RAG_data/processed"))
    parser.add_argument("--sources", nargs="+", default=list(DEFAULT_SOURCES))
    parser.add_argument("--limit", type=int, default=None)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    report = run_pipeline(
        input_root=args.input,
        output_root=args.output,
        sources=args.sources,
        limit=args.limit,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
