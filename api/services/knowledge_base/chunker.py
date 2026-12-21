"""Overlapping paragraph-aware text chunking for knowledge base documents."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class TextChunk:
    chunk_index: int
    chunk_text: str
    token_count: int
    chunk_metadata: Dict[str, Any] = field(default_factory=dict)


def estimate_token_count(text: str) -> int:
    """Approximate token count (~4 chars/token) without external tokenizer deps."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


def _split_long_block(block: str, max_chars: int, overlap_chars: int) -> List[str]:
    if len(block) <= max_chars:
        return [block]

    parts: list[str] = []
    start = 0
    length = len(block)
    step = max(1, max_chars - overlap_chars)

    while start < length:
        end = min(length, start + max_chars)
        if end < length:
            split_at = max(
                block.rfind(". ", start + max_chars // 2, end),
                block.rfind("\n", start + max_chars // 2, end),
                block.rfind(" ", start + max_chars // 2, end),
            )
            if split_at > start:
                end = split_at + 1
        snippet = block[start:end].strip()
        if snippet:
            parts.append(snippet)
        if end >= length:
            break
        start = max(start + 1, end - overlap_chars)
        if end - start > step and len(parts) > 0:
            start = max(start, end - overlap_chars)

    return parts


def chunk_text(
    text: str,
    *,
    max_chars: int = 900,
    overlap_chars: int = 150,
) -> List[TextChunk]:
    """Split text into overlapping chunks preserving paragraph boundaries."""
    normalized = (text or "").strip()
    if not normalized:
        return []

    paragraphs = [p.strip() for p in normalized.split("\n\n") if p.strip()]
    units: list[str] = []
    for para in paragraphs:
        units.extend(_split_long_block(para, max_chars, overlap_chars))

    raw_chunks: list[str] = []
    current = ""

    for unit in units:
        candidate = f"{current}\n\n{unit}".strip() if current else unit
        if len(candidate) <= max_chars:
            current = candidate
            continue

        if current:
            raw_chunks.append(current)
            tail = current[-overlap_chars:].strip() if overlap_chars > 0 else ""
            current = f"{tail}\n\n{unit}".strip() if tail and len(tail) + len(unit) + 2 <= max_chars else unit
        else:
            raw_chunks.append(unit)
            current = ""

    if current:
        raw_chunks.append(current)

    return [
        TextChunk(
            chunk_index=idx,
            chunk_text=chunk,
            token_count=estimate_token_count(chunk),
            chunk_metadata={"char_count": len(chunk)},
        )
        for idx, chunk in enumerate(raw_chunks)
    ]
