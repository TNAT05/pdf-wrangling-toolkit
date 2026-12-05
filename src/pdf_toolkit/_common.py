"""Shared validation helpers: opening PDFs, page ranges and output paths."""
from __future__ import annotations

import warnings
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Sequence, Union

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    import pymupdf

from .exceptions import (OutputExistsError, PageRangeError, PDFEncryptedError,
                         PDFFileError)

PathLike = Union[str, Path]
PageSpec = Union[str, int, Sequence[int], None]


def require_file(path: PathLike) -> Path:
    """Return ``path`` as a Path, raising PDFFileError if it is not a file."""
    p = Path(path)
    if not p.is_file():
        raise PDFFileError(f"File not found: {p}. Check the path and try again.")
    return p


def open_pdf(path: PathLike, password: str | None = None) -> "pymupdf.Document":
    """Open a PDF with PyMuPDF, authenticating if it is encrypted.

    Raises:
        PDFFileError: missing file or not a valid PDF.
        PDFEncryptedError: password required or wrong.
    """
    p = require_file(path)
    try:
        doc = pymupdf.open(p)
    except Exception as exc:  # pymupdf raises several types
        raise PDFFileError(f"Could not open {p} as a PDF: {exc}") from exc
    if not doc.is_pdf:
        doc.close()
        raise PDFFileError(f"{p} is not a PDF document.")
    if doc.needs_pass:
        if not password or not doc.authenticate(password):
            doc.close()
            raise PDFEncryptedError(
                f"{p} is encrypted. Supply the correct password"
                + (" (the one given was wrong)." if password else "."))
    return doc


@contextmanager
def pdf_doc(path: PathLike, password: str | None = None) -> Iterator["pymupdf.Document"]:
    """Context manager around :func:`open_pdf` that always closes the document."""
    doc = open_pdf(path, password)
    try:
        yield doc
    finally:
        doc.close()


def parse_pages(spec: PageSpec, page_count: int) -> list[int]:
    """Convert a page selection into a list of 0-based indices.

    ``spec`` uses 1-based human numbering: ``"1-3,5"``, ``"7-"`` (to the end),
    an int, a list of ints, or ``None`` / ``"all"`` for every page. Order and
    repeats are preserved so callers can reorder pages.
    """
    if spec is None or (isinstance(spec, str) and spec.strip().lower() == "all"):
        return list(range(page_count))
    nums: list[int] = []
    if isinstance(spec, int):
        nums = [spec]
    elif isinstance(spec, str):
        for part in spec.split(","):
            part = part.strip()
            if not part:
                raise PageRangeError(f"Empty item in page range {spec!r}.")
            try:
                if "-" in part:
                    a, b = part.split("-", 1)
                    start = int(a)
                    end = int(b) if b.strip() else page_count
                    if start > end:
                        raise PageRangeError(f"Reversed range {part!r} in {spec!r}.")
                    nums.extend(range(start, end + 1))
                else:
                    nums.append(int(part))
            except ValueError:
                raise PageRangeError(
                    f"Invalid page range {spec!r}. Use forms like '1-3,5'.") from None
    else:
        nums = list(spec)
    bad = [n for n in nums if not isinstance(n, int) or n < 1 or n > page_count]
    if bad:
        raise PageRangeError(
            f"Page(s) {bad} out of range; document has {page_count} page(s) "
            f"(pages are numbered from 1).")
    if not nums:
        raise PageRangeError("No pages selected.")
    return [n - 1 for n in nums]


def prepare_output(output: PathLike, overwrite: bool = False,
                   source: PathLike | None = None) -> Path:
    """Validate an output path.

    Never overwrites the source file, even with ``overwrite=True``. Refuses to
    replace an existing file unless ``overwrite`` is set. Creates parent folders.
    """
    out = Path(output)
    if source is not None and out.exists() and Path(source).exists() \
            and out.resolve() == Path(source).resolve():
        raise OutputExistsError(
            f"Output {out} is the same file as the input; choose a different output path.")
    if out.exists() and not overwrite:
        raise OutputExistsError(
            f"Output {out} already exists. Pass overwrite=True or choose another path.")
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def open_reader(path: PathLike, password: str | None = None):
    """Open a PDF with pypdf's PdfReader, decrypting if needed (same errors as open_pdf)."""
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    p = require_file(path)
    try:
        reader = PdfReader(str(p))
    except (PyPdfError, OSError, ValueError) as exc:
        raise PDFFileError(f"Could not read {p} as a PDF: {exc}") from exc
    if reader.is_encrypted:
        # decrypt() returns 0 on failure; an empty user password is tried first
        if not reader.decrypt(password or ""):
            raise PDFEncryptedError(
                f"{p} is encrypted. Supply the correct password"
                + (" (the one given was wrong)." if password else "."))
    return reader
