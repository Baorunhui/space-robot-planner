#!/usr/bin/env python3
"""Download the complete public NASA standards and LLIS corpus used by the demo.

It stores only the manifest fields required by the parsing pipeline and can
resume an interrupted production-corpus download.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from tqdm.auto import tqdm
from urllib3.util.retry import Retry


AGENCY_INDEXES = (
    "https://standards.nasa.gov/all-standards",
    "https://standards.nasa.gov/all-standards?page=1",
)
CENTER_INDEX = (
    "https://standards.nasa.gov/center-specific-standards"
    "?field_nasa_organization_value=All"
)
LLIS_SEARCH = "https://llis.nasa.gov/llis/lesson/_search"
USER_AGENT = "space-operations-rag-demo/1.0 (public research corpus)"


def build_session() -> requests.Session:
    retry = Retry(
        total=6,
        connect=6,
        read=6,
        status=6,
        backoff_factor=1.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=None,
    )
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session


def request_with_outer_retries(
    session: requests.Session,
    method: str,
    url: str,
    **kwargs: Any,
) -> requests.Response:
    """Retry TLS/proxy failures that urllib3 occasionally does not retry."""
    last_error: Exception | None = None
    for attempt in range(1, 4):
        try:
            response = session.request(method, url, **kwargs)
            response.raise_for_status()
            return response
        except Exception as exc:
            last_error = exc
            if attempt < 3:
                time.sleep(2**attempt)
    assert last_error is not None
    raise last_error


def safe_filename(document_number: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", document_number).strip("._-")
    return f"{stem.lower()}.pdf"


def discover_index(url: str, kind: str) -> list[dict[str, Any]]:
    response = request_with_outer_retries(build_session(), "GET", url, timeout=60)
    soup = BeautifulSoup(response.text, "html.parser")
    records: list[dict[str, Any]] = []
    for row in soup.select("table tbody tr"):
        cells = row.find_all("td")
        link = row.find("a", href=True)
        if len(cells) < 4 or link is None:
            continue
        number = cells[0].get_text(" ", strip=True)
        records.append(
            {
                "kind": kind,
                "number": number,
                "title": cells[3].get_text(" ", strip=True),
                "page_url": urljoin(url, link["href"]),
                "filename": safe_filename(number),
            }
        )
    return records


def resolve_standard(record: dict[str, Any]) -> dict[str, Any]:
    session = build_session()
    try:
        response = request_with_outer_retries(
            session, "GET", record["page_url"], timeout=60
        )
        soup = BeautifulSoup(response.text, "html.parser")
        candidates: list[str] = []
        for link in soup.find_all("a", href=True):
            url = urljoin(record["page_url"], link["href"])
            lower = url.lower()
            if ".pdf" in lower and "/historical/" not in lower and url not in candidates:
                candidates.append(url)
        if not candidates:
            raise RuntimeError("summary page has no current public PDF")

        pdf_url = candidates[0]
        size = None
        try:
            head = request_with_outer_retries(
                session,
                "HEAD",
                pdf_url,
                timeout=60,
                allow_redirects=True,
            )
            size = int(head.headers.get("content-length", "0") or 0) or None
        except Exception:
            # Some NASA partner hosts reject HEAD but still allow GET.
            pass
        return {**record, "url": pdf_url, "bytes": size, "error": None}
    except Exception as exc:
        return {
            **record,
            "url": "",
            "bytes": None,
            "error": f"{type(exc).__name__}: {exc}",
        }


def discover_standards(
    scope: str, workers: int, limit: int | None = None
) -> list[dict[str, Any]]:
    indexed: list[dict[str, Any]] = []
    for url in AGENCY_INDEXES:
        indexed.extend(discover_index(url, "agency"))
    if scope == "all":
        indexed.extend(discover_index(CENTER_INDEX, "center"))

    unique = {row["page_url"]: row for row in indexed}
    unique_rows = list(unique.values())
    if limit is not None:
        unique_rows = unique_rows[:limit]
    records: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(resolve_standard, row) for row in unique_rows]
        for future in tqdm(
            as_completed(futures),
            total=len(futures),
            desc="解析标准清单",
            unit="doc",
            dynamic_ncols=True,
        ):
            records.append(future.result())
    return sorted(records, key=lambda row: (row["kind"], row["number"]))


def download_standard(
    record: dict[str, Any],
    target_dir: Path,
    force: bool,
) -> dict[str, Any]:
    if not record.get("url"):
        return {**record, "status": "failed"}

    target = target_dir / record["filename"]
    expected = record.get("bytes")
    if target.exists() and target.stat().st_size > 0 and not force:
        if expected is None or target.stat().st_size == expected:
            return {
                **record,
                "status": "cached",
                "bytes": target.stat().st_size,
            }

    part = target.with_suffix(target.suffix + ".part")
    session = build_session()
    try:
        response = request_with_outer_retries(
            session,
            "GET",
            record["url"],
            timeout=(30, 180),
            stream=True,
            allow_redirects=True,
        )
        size = 0
        with part.open("wb") as output:
            for chunk in response.iter_content(1024 * 1024):
                if chunk:
                    output.write(chunk)
                    size += len(chunk)
        if not size:
            raise RuntimeError("downloaded an empty file")
        os.replace(part, target)
        return {**record, "status": "downloaded", "bytes": size, "error": None}
    except Exception as exc:
        return {
            **record,
            "status": "failed",
            "error": f"{type(exc).__name__}: {exc}",
        }


def download_standards(
    records: list[dict[str, Any]],
    output_root: Path,
    workers: int,
    force: bool,
) -> list[dict[str, Any]]:
    target_dir = output_root / "02_nasa_standards"
    target_dir.mkdir(parents=True, exist_ok=True)
    completed: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(download_standard, row, target_dir, force) for row in records
        ]
        for future in tqdm(
            as_completed(futures),
            total=len(futures),
            desc="下载 NASA 标准",
            unit="doc",
            dynamic_ncols=True,
        ):
            completed.append(future.result())
    return sorted(completed, key=lambda row: (row["kind"], row["number"]))


def fetch_llis(
    output_root: Path,
    force: bool,
    limit: int | None,
    inventory_only: bool,
) -> list[dict[str, Any]]:
    payload = {
        "query": {"match_all": {}},
        "from": 0,
        "size": 3000,
        "sort": [{"_id": "asc"}],
    }
    with tqdm(total=1, desc="获取 LLIS 全量索引", unit="request") as progress:
        response = request_with_outer_retries(
            build_session(), "POST", LLIS_SEARCH, json=payload, timeout=180
        )
        data = response.json()
        progress.update(1)

    hits = data.get("hits", {}).get("hits", [])
    if limit is not None:
        hits = hits[:limit]
    target_dir = output_root / "10_nasa_llis"
    if not inventory_only:
        target_dir.mkdir(parents=True, exist_ok=True)

    records: list[dict[str, Any]] = []
    for hit in tqdm(hits, desc="保存 LLIS 条目", unit="item", dynamic_ncols=True):
        lesson_id = str(hit.get("_id", "unknown"))
        filename = f"{int(lesson_id):05d}.json" if lesson_id.isdigit() else f"{lesson_id}.json"
        source = hit.get("_source", {})
        title = source.get("title") or source.get("lessonTitle") or f"LLIS lesson {lesson_id}"
        target = target_dir / filename
        status = "inventory"
        if not inventory_only:
            if target.exists() and target.stat().st_size > 0 and not force:
                status = "cached"
            else:
                target.write_text(
                    json.dumps(hit, ensure_ascii=False, separators=(",", ":")) + "\n",
                    encoding="utf-8",
                )
                status = "downloaded"
        records.append(
            {
                "source": "10_nasa_llis",
                "filename": filename,
                "title": title,
                "url": f"https://llis.nasa.gov/llis/lesson/{lesson_id}",
                "bytes": target.stat().st_size if target.exists() else None,
                "status": status,
                "error": None,
            }
        )
    return records


def standard_manifest_record(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "source": "02_nasa_standards",
        "filename": record["filename"],
        "title": f"{record['number']}: {record['title']}",
        "url": record.get("url", ""),
        "page_url": record["page_url"],
        "bytes": record.get("bytes"),
        "status": record.get("status", "inventory"),
        "error": record.get("error"),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download the full public NASA standards and LLIS corpus."
    )
    parser.add_argument("--output", type=Path, default=Path("data/RAG_data/raw"))
    parser.add_argument(
        "--standards-scope",
        choices=("agency", "all"),
        default="all",
        help="agency=84 NASA-level documents; all=agency plus 231 center documents",
    )
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--inventory-only", action="store_true")
    parser.add_argument("--skip-standards", action="store_true")
    parser.add_argument("--skip-llis", action="store_true")
    parser.add_argument("--standard-limit", type=int)
    parser.add_argument("--llis-limit", type=int)
    parser.add_argument("--strict", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.workers < 1 or args.workers > 8:
        raise SystemExit("--workers must be between 1 and 8")
    args.output.mkdir(parents=True, exist_ok=True)

    records: list[dict[str, Any]] = []
    if not args.skip_standards:
        standards = discover_standards(
            args.standards_scope, args.workers, args.standard_limit
        )
        if not args.inventory_only:
            standards = download_standards(
                standards, args.output, args.workers, args.force
            )
        records.extend(standard_manifest_record(row) for row in standards)

    if not args.skip_llis:
        records.extend(
            fetch_llis(
                args.output,
                args.force,
                args.llis_limit,
                args.inventory_only,
            )
        )

    manifest = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "standards_scope": args.standards_scope,
        "records": sorted(records, key=lambda row: (row["source"], row["filename"])),
    }
    (args.output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    failed = [row for row in records if row.get("status") == "failed"]
    successful = [
        row for row in records if row.get("status") in {"cached", "downloaded"}
    ]
    total_bytes = sum(row.get("bytes") or 0 for row in successful)
    print(
        f"完成：成功 {len(successful)}，失败 {len(failed)}，"
        f"本地原始数据 {total_bytes / 1024 / 1024:.1f} MiB"
    )
    if failed:
        print(f"失败详情见：{args.output / 'manifest.json'}；再次运行会自动跳过成功文件。")
    return 1 if args.strict and failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
