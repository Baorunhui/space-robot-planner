#!/usr/bin/env python3
"""Turn the human-readable simulated task records into RAG chunks."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


HEADING = re.compile(r"^## (CASE-\d{2})｜(.+)$", re.MULTILINE)


def records(text: str) -> list[dict]:
    headings = list(HEADING.finditer(text))
    if not headings:
        raise ValueError("No CASE-xx headings found")
    rows = []
    for index, match in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        body = text[match.end():end].strip()
        if not body or "场景与任务：" not in body or "采用编排：" not in body or "约束处理与结果：" not in body:
            raise ValueError(f"Incomplete case: {match.group(1)}")
        case_id, title = match.groups()
        rows.append({
            "chunk_id": f"11_project_cases/{case_id}:0001",
            "document_id": f"11_project_cases/{case_id}",
            "source": "11_project_cases",
            "title": f"{case_id}｜{title}（模拟）",
            "section": "任务条件—编排—约束处理",
            "page": None,
            "url": None,
            "text": f"{title}。模拟任务案例，非真实飞行记录。\n{body}",
        })
    if len({row["document_id"] for row in rows}) != len(rows):
        raise ValueError("Duplicate case ID")
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("docs/synthetic_task_history.md"))
    parser.add_argument("--output", type=Path, default=Path("data/RAG_data/task_memory/chunks.jsonl"))
    args = parser.parse_args()
    rows = records(args.input.read_text(encoding="utf-8"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    print(f"Prepared {len(rows)} simulated task cases: {args.output}")


if __name__ == "__main__":
    main()
