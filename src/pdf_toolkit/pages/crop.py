"""Crop pages / adjust the visible area (pypdf)."""
from __future__ import annotations

from pathlib import Path

from pypdf import PdfWriter
from pypdf.generic import RectangleObject

from .._common import PageSpec, PathLike, open_reader, parse_pages, prepare_output
from ..exceptions import PageRangeError


def crop_pages(src: PathLike, output: PathLike, margins: tuple[float, float, float, float] | None = None,
               box: tuple[float, float, float, float] | None = None, pages: PageSpec = None,
               password: str | None = None, overwrite: bool = False) -> Path:
    """Crop the visible area of the selected pages.

    Give either ``margins=(left, bottom, right, top)`` in PDF points (72 pt = 1 inch)
    to trim from each edge, or ``box=(x0, y0, x1, y1)`` in PDF user space (origin
    bottom-left). Cropping sets the CropBox (and MediaBox) so the content outside
    is hidden, **not removed**: it is still in the file and can be recovered.
    Negative margins enlarge the visible area up to the original media box.
    """
    if (margins is None) == (box is None):
        raise PageRangeError("Provide exactly one of margins or box.")
    out = prepare_output(output, overwrite, src)
    reader = open_reader(src, password)
    sel = set(parse_pages(pages, len(reader.pages)))
    w = PdfWriter()
    for i, pg in enumerate(reader.pages):
        new = w.add_page(pg)
        if i not in sel:
            continue
        cb = new.cropbox
        l, b, r, t = (float(cb.left), float(cb.bottom), float(cb.right), float(cb.top))
        if margins is not None:
            ml, mb, mr, mt = margins
            x0, y0, x1, y1 = l + ml, b + mb, r - mr, t - mt
        else:
            x0, y0, x1, y1 = box  # type: ignore[misc]
        if x1 - x0 <= 0 or y1 - y0 <= 0:
            raise PageRangeError(f"Crop on page {i + 1} leaves no visible area "
                                 f"({x1 - x0:.0f} x {y1 - y0:.0f} pt).")
        rect = RectangleObject((x0, y0, x1, y1))
        new.cropbox = rect
        new.mediabox = rect
    with open(out, "wb") as fh:
        w.write(fh)
    return out
