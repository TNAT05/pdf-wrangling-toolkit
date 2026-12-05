"""Text coordinates / bounding boxes and vector drawings (PyMuPDF)."""
from __future__ import annotations

from .._common import PageSpec, PathLike, parse_pages, pdf_doc


def extract_word_boxes(path: PathLike, pages: PageSpec = None,
                       password: str | None = None) -> list[dict]:
    """Return words with coordinates: ``{page, text, x0, y0, x1, y1, block, line}``.

    Coordinates are PDF points with the origin at the top-left of the page.
    """
    out = []
    with pdf_doc(path, password) as doc:
        for pi in parse_pages(pages, len(doc)):
            for x0, y0, x1, y1, w, b, ln, _n in doc[pi].get_text("words"):
                out.append({"page": pi + 1, "text": w, "x0": x0, "y0": y0,
                            "x1": x1, "y1": y1, "block": b, "line": ln})
    return out


def extract_text_blocks(path: PathLike, pages: PageSpec = None,
                        password: str | None = None) -> list[dict]:
    """Return text blocks ``{page, bbox, text}`` (images blocks are skipped)."""
    out = []
    with pdf_doc(path, password) as doc:
        for pi in parse_pages(pages, len(doc)):
            for x0, y0, x1, y1, text, _b, btype in doc[pi].get_text("blocks"):
                if btype == 0:
                    out.append({"page": pi + 1, "bbox": (x0, y0, x1, y1),
                                "text": text.strip()})
    return out


def extract_drawings(path: PathLike, pages: PageSpec = None,
                     password: str | None = None) -> list[dict]:
    """Return vector graphics: ``{page, rect, type, fill, stroke, width, items}``.

    ``type`` is ``f`` (fill), ``s`` (stroke) or ``fs``; ``items`` lists path
    segments like ``("l", p1, p2)`` (line), ``("re", rect)``, ``("c", ...)`` (curve).
    Text is not included (it is not a drawing in PDF terms).
    """
    out = []
    with pdf_doc(path, password) as doc:
        for pi in parse_pages(pages, len(doc)):
            for d in doc[pi].get_drawings():
                out.append({"page": pi + 1, "rect": tuple(d["rect"]),
                            "type": d.get("type"), "fill": d.get("fill"),
                            "stroke": d.get("color"), "width": d.get("width"),
                            "items": d.get("items", [])})
    return out
