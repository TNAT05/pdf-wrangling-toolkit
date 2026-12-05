"""Merge PDFs and combine selected pages from several PDFs (pypdf)."""
from __future__ import annotations

from pathlib import Path
from typing import Sequence

from pypdf import PdfWriter

from .._common import PageSpec, PathLike, open_reader, parse_pages, prepare_output
from ..exceptions import PageRangeError


def merge_pdfs(inputs: Sequence[PathLike], output: PathLike,
               passwords: dict[str, str] | None = None, overwrite: bool = False) -> Path:
    """Concatenate whole PDFs in order. ``passwords`` maps ``str(path)`` to password."""
    return combine_pages([(p, None) for p in inputs], output, passwords, overwrite)


def combine_pages(selections: Sequence[tuple[PathLike, PageSpec]], output: PathLike,
                  passwords: dict[str, str] | None = None, overwrite: bool = False) -> Path:
    """Build one PDF from selected pages of several PDFs.

    ``selections`` is ``[(path, "1-3,7"), (other_path, None), ...]``; ``None`` means
    all pages. Page order follows the selections. Inputs are validated before the
    output is written.
    """
    if not selections:
        raise PageRangeError("No input PDFs given.")
    for p, _ in selections:  # the output must not clobber any input
        prepare_output(output, overwrite, p)
    out = Path(output)
    pw = passwords or {}
    w = PdfWriter()
    for path, spec in selections:
        reader = open_reader(path, pw.get(str(path)))
        for i in parse_pages(spec, len(reader.pages)):
            w.add_page(reader.pages[i])
    with open(out, "wb") as fh:
        w.write(fh)
    return out
