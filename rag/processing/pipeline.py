from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from markdownify import markdownify as html_to_markdown
from tqdm.auto import tqdm


DEFAULT_SOURCES = ("02_nasa_standards", "10_nasa_llis")
MAX_CHARS = 2200
OVERLAP_CHARS = 0


@dataclass
class SourceDocument:
    document_id: str
    source: str
    title: str
    url: str
    path: Path


def clean_text(text: str) -> str:
    """Apply conservative cleanup without rewriting technical content."""
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\u00a0", " ").replace("\u200b", "")
    text = re.sub(r"<!--\s*(?:image|pagebreak)\s*-->", "", text, flags=re.I)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n[ \t]+", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def clean_html(value: Any) -> str:
    if value is None or str(value).strip().lower() in {"", "none", "null"}:
        return ""
    return clean_text(
        html_to_markdown(
            str(value),
            heading_style="ATX",
            bullets="-",
            strip=["script", "style"],
        )
    )


def load_manifest(input_root: Path) -> dict[tuple[str, str], dict[str, Any]]:
    manifest_path = input_root / "manifest.json"
    if not manifest_path.exists():
        return {}
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    return {
        (row["source"], row["filename"]): row
        for row in data.get("records", [])
    }


def discover_documents(input_root: Path, sources: Iterable[str]) -> list[SourceDocument]:
    manifest = load_manifest(input_root)
    documents: list[SourceDocument] = []
    for source in sources:
        source_dir = input_root / source
        if not source_dir.is_dir():
            continue
        for path in sorted(source_dir.iterdir()):
            if not path.is_file() or path.name == "README.md":
                continue
            row = manifest.get((source, path.name), {})
            documents.append(
                SourceDocument(
                    document_id=f"{source}/{path.stem}",
                    source=source,
                    title=row.get("title") or path.stem.replace("_", " "),
                    url=row.get("url", ""),
                    path=path,
                )
            )
    return documents


def parse_llis(document: SourceDocument) -> tuple[str, list[dict[str, Any]]]:
    raw = json.loads(document.path.read_text(encoding="utf-8"))
    source = raw.get("_source", raw)
    title = clean_html(source.get("title")) or document.title
    document.title = title

    event = clean_html(source.get("drivingEvent") or source.get("description_event"))
    lesson = clean_html(source.get("lesson") or source.get("lesson_learned"))
    recommendation = clean_html(source.get("recommendation"))
    evidence = clean_html(source.get("evidence"))
    phase = clean_html(source.get("programPhase"))

    sections = [
        ("Event", event),
        ("Lesson", lesson),
        ("Recommendation", recommendation),
        ("Evidence", evidence),
        ("Program phase", phase),
    ]
    sections = [(name, text) for name, text in sections if text]
    markdown = clean_text(
        "\n\n".join([f"# {title}"] + [f"## {name}\n\n{text}" for name, text in sections])
    )

    chunks: list[dict[str, Any]] = []
    for section, text in sections:
        for part in split_long_text(text):
            chunks.append({"section": section, "page": None, "text": part})
    return markdown, chunks


def build_docling_converter():
    # Imported lazily so LLIS JSON cleaning can run without loading OCR/layout models.
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import (
        HeadingHierarchyOptions,
        PdfPipelineOptions,
        RapidOcrOptions,
    )
    from docling.document_converter import DocumentConverter, PdfFormatOption

    pipeline_options = PdfPipelineOptions(
        do_ocr=True,
        do_table_structure=True,
        ocr_options=RapidOcrOptions(backend="onnxruntime", lang=["ch"]),
        heading_hierarchy_options=HeadingHierarchyOptions(enabled=True),
    )
    return DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options),
        }
    )


def page_from_docling_chunk(chunk: Any) -> int | None:
    pages = sorted(
        {
            prov.page_no
            for item in chunk.meta.doc_items
            for prov in getattr(item, "prov", [])
        }
    )
    return pages[0] if pages else None


def normalize_docling_tables_for_source(document: Any, source: str) -> int:
    """Prevent merged cells from being repeated in NASA standards text output.

    Docling represents a merged cell once in ``table_cells``, but expands that
    same object over every covered position in ``grid``.  Its Markdown and
    chunk serializers consequently repeat the text once per covered position.
    For RAG text we only need the content once, at the merged cell's top-left
    position.  Distinct cells with equal text are deliberately left untouched.
    """
    if source != "02_nasa_standards":
        return 0

    collapsed = 0
    for table in getattr(document, "tables", []):
        for cell in getattr(table.data, "table_cells", []):
            row_start = cell.start_row_offset_idx
            col_start = cell.start_col_offset_idx
            spans_rows = cell.end_row_offset_idx > row_start + 1
            spans_cols = cell.end_col_offset_idx > col_start + 1
            if not spans_rows and not spans_cols:
                continue

            # Restrict the serialized grid coverage to the top-left position.
            # The text and bounding box stay unchanged, so no content is lost.
            cell.end_row_offset_idx = row_start + 1
            cell.end_col_offset_idx = col_start + 1
            cell.row_span = 1
            cell.col_span = 1
            collapsed += 1
    return collapsed


def parse_pdf(document: SourceDocument, converter: Any) -> tuple[str, list[dict[str, Any]]]:
    from docling_core.transforms.chunker import HierarchicalChunker

    result = converter.convert(document.path)
    normalize_docling_tables_for_source(result.document, document.source)
    markdown = clean_text(result.document.export_to_markdown())
    elements: list[dict[str, Any]] = []
    for chunk in HierarchicalChunker(merge_list_items=True).chunk(result.document):
        text = clean_text(chunk.text)
        if not text:
            continue
        section = " / ".join(chunk.meta.headings or [])
        page = page_from_docling_chunk(chunk)
        elements.append({"section": section, "page": page, "text": text})

    # HierarchicalChunker intentionally emits document elements, which can be
    # as small as one label or table cell. Merge adjacent elements on the same
    # page and under the same heading before enforcing the chunk size limit.
    chunks: list[dict[str, Any]] = []
    pending: dict[str, Any] | None = None
    for element in elements:
        if (
            pending is not None
            and pending["section"] == element["section"]
            and pending["page"] == element["page"]
            and len(pending["text"]) + len(element["text"]) + 2 <= MAX_CHARS
        ):
            pending["text"] += "\n\n" + element["text"]
            continue
        if pending is not None:
            for part in split_long_text(pending["text"]):
                chunks.append({**pending, "text": part})
        pending = element.copy()
    if pending is not None:
        for part in split_long_text(pending["text"]):
            chunks.append({**pending, "text": part})
    return markdown, chunks


def sentence_parts(text: str) -> list[str]:
    parts = re.split(r"(?<=[。！？.!?;；])\s+|\n+", text)
    return [part.strip() for part in parts if part.strip()]


def split_long_text(
    text: str,
    max_chars: int = MAX_CHARS,
    overlap_chars: int = OVERLAP_CHARS,
) -> list[str]:
    text = clean_text(text)
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    units = [part.strip() for part in re.split(r"\n\n+", text) if part.strip()]
    expanded: list[str] = []
    for unit in units:
        if len(unit) <= max_chars:
            expanded.append(unit)
        else:
            expanded.extend(sentence_parts(unit))

    chunks: list[str] = []
    current = ""
    for unit in expanded:
        if len(unit) > max_chars:
            pieces = [unit[i : i + max_chars] for i in range(0, len(unit), max_chars)]
        else:
            pieces = [unit]
        for piece in pieces:
            candidate = f"{current}\n\n{piece}".strip() if current else piece
            if current and len(candidate) > max_chars:
                chunks.append(current)
                overlap = current[-overlap_chars:].lstrip() if overlap_chars else ""
                current = f"{overlap}\n\n{piece}".strip()
            else:
                current = candidate
    if current:
        chunks.append(current)
    return [chunk for chunk in chunks if chunk.strip()]


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as output:
        for row in rows:
            output.write(json.dumps(row, ensure_ascii=False) + "\n")


def run_pipeline(
    input_root: Path,
    output_root: Path,
    sources: Iterable[str] = DEFAULT_SOURCES,
    limit: int | None = None,
) -> dict[str, Any]:
    documents = discover_documents(input_root, sources)
    if limit is not None:
        documents = documents[:limit]

    output_root.mkdir(parents=True, exist_ok=True)
    markdown_root = output_root / "markdown"
    markdown_root.mkdir(parents=True, exist_ok=True)

    converter = None
    document_rows: list[dict[str, Any]] = []
    chunk_rows: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []

    progress = tqdm(
        documents,
        desc="解析/清洗/切片",
        unit="doc",
        dynamic_ncols=True,
    )
    for document in progress:
        progress.set_postfix_str(document.document_id[-48:])
        tqdm.write(f"[parse] {document.document_id}")
        try:
            if document.path.suffix.lower() == ".pdf":
                if converter is None:
                    converter = build_docling_converter()
                markdown, raw_chunks = parse_pdf(document, converter)
            elif document.source == "10_nasa_llis" and document.path.suffix.lower() == ".json":
                markdown, raw_chunks = parse_llis(document)
            else:
                raise ValueError(f"unsupported file type: {document.path.suffix}")

            markdown_path = markdown_root / document.source / f"{document.path.stem}.md"
            markdown_path.parent.mkdir(parents=True, exist_ok=True)
            markdown_path.write_text(markdown + "\n", encoding="utf-8")

            first_chunk = len(chunk_rows)
            for index, raw_chunk in enumerate(raw_chunks, start=1):
                text = clean_text(raw_chunk["text"])
                if len(text) < 10:
                    continue
                chunk_rows.append(
                    {
                        "chunk_id": f"{document.document_id}:{index:04d}",
                        "document_id": document.document_id,
                        "source": document.source,
                        "title": document.title,
                        "section": raw_chunk.get("section", ""),
                        "page": raw_chunk.get("page"),
                        "url": document.url,
                        "text": text,
                    }
                )
            chunk_count = len(chunk_rows) - first_chunk
            document_rows.append(
                {
                    "document_id": document.document_id,
                    "source": document.source,
                    "title": document.title,
                    "url": document.url,
                    "markdown": markdown_path.relative_to(output_root).as_posix(),
                    "characters": len(markdown),
                    "chunks": chunk_count,
                }
            )
            tqdm.write(
                f"[ok]    {document.document_id}: "
                f"{len(markdown)} chars, {chunk_count} chunks"
            )
        except Exception as exc:  # Keep the batch running and make failures visible.
            failure = {
                "document_id": document.document_id,
                "error": f"{type(exc).__name__}: {exc}",
            }
            failures.append(failure)
            tqdm.write(f"[error] {failure['document_id']}: {failure['error']}")

    write_jsonl(output_root / "documents.jsonl", document_rows)
    write_jsonl(output_root / "chunks.jsonl", chunk_rows)
    report = {
        "requested": len(documents),
        "succeeded": len(document_rows),
        "failed": len(failures),
        "characters": sum(row["characters"] for row in document_rows),
        "chunks": len(chunk_rows),
        "failures": failures,
    }
    (output_root / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report
