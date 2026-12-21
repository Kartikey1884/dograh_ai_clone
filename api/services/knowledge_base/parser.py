"""Text extraction for uploaded knowledge base documents (PDF, DOCX, TXT, MD, CSV, JSON)."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict


@dataclass
class ParsedDocument:
    text: str
    metadata: Dict[str, Any] = field(default_factory=dict)


def _decode_bytes(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _parse_pdf(file_path: Path) -> ParsedDocument:
    from pypdf import PdfReader

    reader = PdfReader(str(file_path))
    pages_text: list[str] = []
    for idx, page in enumerate(reader.pages, start=1):
        extracted = (page.extract_text() or "").strip()
        if extracted:
            pages_text.append(f"[Page {idx}]\n{extracted}")

    full_text = "\n\n".join(pages_text).strip()
    return ParsedDocument(
        text=full_text,
        metadata={
            "parser": "pypdf",
            "page_count": len(reader.pages),
            "char_count": len(full_text),
        },
    )


def _parse_docx(file_path: Path) -> ParsedDocument:
    from docx import Document

    doc = Document(str(file_path))
    parts: list[str] = []

    for para in doc.paragraphs:
        text = para.text.strip()
        if text:
            parts.append(text)

    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))

    full_text = "\n\n".join(parts).strip()
    return ParsedDocument(
        text=full_text,
        metadata={
            "parser": "python-docx",
            "paragraph_count": len(doc.paragraphs),
            "table_count": len(doc.tables),
            "char_count": len(full_text),
        },
    )


def _parse_csv(raw_text: str) -> ParsedDocument:
    reader = csv.reader(io.StringIO(raw_text))
    rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not rows:
        return ParsedDocument(text="", metadata={"parser": "csv", "row_count": 0})

    headers = rows[0]
    lines: list[str] = []
    if len(rows) > 1:
        for idx, row in enumerate(rows[1:], start=1):
            pairs = [
                f"{headers[i].strip() if i < len(headers) else f'col_{i + 1}'}: {val.strip()}"
                for i, val in enumerate(row)
                if val.strip()
            ]
            if pairs:
                lines.append(f"Row {idx}: " + ", ".join(pairs))
    else:
        lines.append(", ".join(h.strip() for h in headers if h.strip()))

    full_text = "\n".join(lines).strip()
    return ParsedDocument(
        text=full_text,
        metadata={
            "parser": "csv",
            "row_count": max(0, len(rows) - 1),
            "char_count": len(full_text),
        },
    )


def _parse_json(raw_text: str) -> ParsedDocument:
    try:
        parsed = json.loads(raw_text)
        formatted = json.dumps(parsed, indent=2, ensure_ascii=False)
    except json.JSONDecodeError:
        formatted = raw_text.strip()
    return ParsedDocument(
        text=formatted,
        metadata={"parser": "json", "char_count": len(formatted)},
    )


def parse_document_file(file_path: str | Path, filename: str) -> ParsedDocument:
    """Extract normalized plain text and metadata from an uploaded document."""
    path = Path(file_path)
    ext = Path(filename).suffix.lower()

    if ext == ".pdf":
        return _parse_pdf(path)
    if ext == ".docx":
        return _parse_docx(path)

    raw_text = _decode_bytes(path.read_bytes())
    if ext == ".csv":
        return _parse_csv(raw_text)
    if ext == ".json":
        return _parse_json(raw_text)

    normalized = raw_text.strip()
    return ParsedDocument(
        text=normalized,
        metadata={"parser": ext.lstrip(".") or "text", "char_count": len(normalized)},
    )
