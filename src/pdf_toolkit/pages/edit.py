"""Add, remove, split, extract and rotate pages (pypdf)."""
from __future__ import annotations

from pathlib import Path

from pypdf import PageObject, PdfWriter

from .._common import (PageSpec, PathLike, open_reader, parse_pages,
                       prepare_output)
from ..exceptions import PageRangeError


def _save(writer: PdfWriter, out: Path) -> Path:
    with open(out, "wb") as fh:
        writer.write(fh)
    return out


def extract_pages(src: PathLike, output: PathLike, pages: PageSpec,
                  password: str | None = None, overwrite: bool = False) -> Path:
    """Write the selected pages (in the order given) to a new PDF."""
    out = prepare_output(output, overwrite, src)
    reader = open_reader(src, password)
    idx = parse_pages(pages, len(reader.pages))
    w = PdfWriter()
    for i in idx:
        w.add_page(reader.pages[i])
    return _save(w, out)


def remove_pages(src: PathLike, output: PathLike, pages: PageSpec,
                 password: str | None = None, overwrite: bool = False) -> Path:
    """Write a copy of ``src`` without the given pages."""
    out = prepare_output(output, overwrite, src)
    reader = open_reader(src, password)
    n = len(reader.pages)
    drop = set(parse_pages(pages, n))
    keep = [i for i in range(n) if i not in drop]
    if not keep:
        raise PageRangeError("Cannot remove every page; the result would be empty.")
    w = PdfWriter()
    for i in keep:
        w.add_page(reader.pages[i])
    return _save(w, out)


def add_blank_page(src: PathLike, output: PathLike, position: int | None = None,
                   password: str | None = None, overwrite: bool = False) -> Path:
    """Insert a blank page (size of the neighbouring page) at 1-based ``position``.

    ``position=None`` appends at the end; ``1`` inserts before the first page.
    """
    out = prepare_output(output, overwrite, src)
    reader = open_reader(src, password)
    n = len(reader.pages)
    pos = n + 1 if position is None else position
    if not 1 <= pos <= n + 1:
        raise PageRangeError(f"position must be between 1 and {n + 1}, got {position}.")
    w = PdfWriter()
    for i, pg in enumerate(reader.pages, start=1):
        if i == pos:
            w.add_blank_page(pg.mediabox.width, pg.mediabox.height)
        w.add_page(pg)
    if pos == n + 1:
        ref = reader.pages[-1].mediabox
        w.add_blank_page(ref.width, ref.height)
    return _save(w, out)


def insert_pages(src: PathLike, other: PathLike, output: PathLike, position: int | None = None,
                 other_pages: PageSpec = None, password: str | None = None,
                 other_password: str | None = None, overwrite: bool = False) -> Path:
    """Insert pages of ``other`` into ``src`` before 1-based ``position`` (None = end)."""
    out = prepare_output(output, overwrite, src)
    base, extra = open_reader(src, password), open_reader(other, other_password)
    n = len(base.pages)
    pos = n + 1 if position is None else position
    if not 1 <= pos <= n + 1:
        raise PageRangeError(f"position must be between 1 and {n + 1}, got {position}.")
    new = [extra.pages[i] for i in parse_pages(other_pages, len(extra.pages))]
    w = PdfWriter()
    for i, pg in enumerate(base.pages, start=1):
        if i == pos:
            for e in new:
                w.add_page(e)
        w.add_page(pg)
    if pos == n + 1:
        for e in new:
            w.add_page(e)
    return _save(w, out)


def split_pdf(src: PathLike, output_dir: PathLike, every: int | None = None,
              ranges: list[str] | None = None, password: str | None = None,
              overwrite: bool = False) -> list[Path]:
    """Split into several PDFs, either every ``every`` pages or by explicit ``ranges``.

    ``ranges`` e.g. ``["1-3", "4-10"]``. With neither argument, one file per page.
    Files are named ``<stem>_part01.pdf`` etc. inside ``output_dir``.
    """
    src_p = Path(src)
    reader = open_reader(src, password)
    n = len(reader.pages)
    if ranges is None:
        step = every or 1
        if step < 1:
            raise PageRangeError("every must be >= 1.")
        ranges = [f"{s}-{min(s + step - 1, n)}" for s in range(1, n + 1, step)]
    out_dir = Path(output_dir)
    targets = [out_dir / f"{src_p.stem}_part{k:02d}.pdf" for k in range(1, len(ranges) + 1)]
    parsed = [parse_pages(r, n) for r in ranges]  # validate everything before writing
    out_dir.mkdir(parents=True, exist_ok=True)
    for t in targets:
        prepare_output(t, overwrite)
    for t, idx in zip(targets, parsed):
        w = PdfWriter()
        for i in idx:
            w.add_page(reader.pages[i])
        _save(w, t)
    return targets


def rotate_pages(src: PathLike, output: PathLike, angle: int, pages: PageSpec = None,
                 password: str | None = None, overwrite: bool = False) -> Path:
    """Rotate the selected pages clockwise by ``angle`` (a multiple of 90)."""
    if angle % 90 != 0:
        raise PageRangeError(f"Rotation angle must be a multiple of 90, got {angle}.")
    out = prepare_output(output, overwrite, src)
    reader = open_reader(src, password)
    sel = set(parse_pages(pages, len(reader.pages)))
    w = PdfWriter()
    for i, pg in enumerate(reader.pages):
        p2: PageObject = w.add_page(pg)
        if i in sel:
            p2.rotate(angle)
    return _save(w, out)
