"""Page-preserving text extraction and overlapping chunking (no RAG dependencies)."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

from .._common import PathLike, require_file
from ..exceptions import RAGError
from .models import Chunk

DEFAULT_CHUNK_SIZE = 800     # characters
DEFAULT_CHUNK_OVERLAP = 150  # characters


def validate_chunk_params(chunk_size: int, overlap: int) -> None:
    """Raise RAGError unless ``chunk_size > 0`` and ``0 <= overlap < chunk_size``."""
    if not isinstance(chunk_size, int) or chunk_size < 50:
        raise RAGError(f"chunk_size must be an integer of at least 50 characters (got {chunk_size!r}).")
    if not isinstance(overlap, int) or overlap < 0 or overlap >= chunk_size:
        raise RAGError(f"overlap must be an integer from 0 to chunk_size-1 (got {overlap!r} "
                       f"with chunk_size {chunk_size}).")


def chunk_page_text(text: str, chunk_size: int = DEFAULT_CHUNK_SIZE,
                    overlap: int = DEFAULT_CHUNK_OVERLAP) -> list[tuple[int, int, str]]:
    """Split one page's text into overlapping windows.

    Returns ``(start, end, text)`` tuples. Whitespace is normalised first, so offsets
    refer to the normalised text. Cuts prefer a whitespace boundary within the last
    20% of a window; consecutive windows share about ``overlap`` characters.
    """
    validate_chunk_params(chunk_size, overlap)
    norm = re.sub(r"\s+", " ", text).strip()
    if not norm:
        return []
    out: list[tuple[int, int, str]] = []
    start = 0
    n = len(norm)
    while start < n:
        end = min(start + chunk_size, n)
        if end < n:
            cut = norm.rfind(" ", start + int(chunk_size * 0.8), end)
            if cut > start:
                end = cut
        piece = norm[start:end].strip()
        if piece:
            out.append((start, end, piece))
        if end >= n:
            break
        nxt = end - overlap
        if nxt <= start:          # guarantee progress
            nxt = end
        # start the next window on a word boundary
        if nxt > 0 and norm[nxt - 1] != " ":
            sp = norm.find(" ", nxt)
            nxt = sp + 1 if 0 <= sp < end else nxt
        start = nxt
    return out


def file_sha256(path: PathLike) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


@dataclass
class ExtractionResult:
    """Chunks from one PDF plus the pages that produced no text."""

    source: str
    sha256: str
    page_count: int
    chunks: list[Chunk] = field(default_factory=list)
    empty_pages: list[int] = field(default_factory=list)


def chunk_pdf(path: PathLike, chunk_size: int = DEFAULT_CHUNK_SIZE,
              overlap: int = DEFAULT_CHUNK_OVERLAP, password: str | None = None) -> ExtractionResult:
    """Extract a PDF page by page (reusing ``extraction.extract_text_per_page``) and chunk it.

    Pages without a text layer (scans) are reported in ``empty_pages``; OCR them first
    (``pdf-toolkit ocr searchable``) if they matter.
    """
    from ..extraction import extract_text_per_page

    validate_chunk_params(chunk_size, overlap)
    p = require_file(path)
    pages = extract_text_per_page(p, None, password)
    result = ExtractionResult(source=Path(p).name, sha256=file_sha256(p), page_count=len(pages))
    for page_no, text in pages.items():
        pieces = chunk_page_text(text, chunk_size, overlap)
        if not pieces:
            result.empty_pages.append(page_no)
        for i, (s, e, piece) in enumerate(pieces):
            result.chunks.append(Chunk(source=result.source, page=page_no, chunk_index=i,
                                       start=s, end=e, text=piece, source_sha256=result.sha256))
    return result
