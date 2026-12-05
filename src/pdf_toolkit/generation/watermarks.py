"""Text and image watermarks (ReportLab overlay merged with pypdf)."""
from __future__ import annotations

import io
from pathlib import Path

from pypdf import PdfReader, PdfWriter, Transformation
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from .._common import PageSpec, PathLike, open_reader, parse_pages, prepare_output, require_file


def _stamp(reader, output, overlay_fn, pages, overwrite, src) -> Path:
    out = prepare_output(output, overwrite, src)
    sel = set(parse_pages(pages, len(reader.pages)))
    w = PdfWriter()
    for i, pg in enumerate(reader.pages):
        if i in sel:
            mb = pg.mediabox
            width, height = float(mb.width), float(mb.height)
            buf = io.BytesIO()
            c = canvas.Canvas(buf, pagesize=(width, height))
            c.translate(0, 0)
            overlay_fn(c, width, height)
            c.save()
            buf.seek(0)
            ov = PdfReader(buf).pages[0]
            new = w.add_page(pg)
            # overlay is drawn from (0, 0); shift if the media box origin is elsewhere
            new.merge_transformed_page(ov, Transformation().translate(float(mb.left), float(mb.bottom)))
        else:
            w.add_page(pg)
    with open(out, "wb") as fh:
        w.write(fh)
    return out


def add_text_watermark(src: PathLike, output: PathLike, text: str, pages: PageSpec = None,
                       font_size: int = 60, opacity: float = 0.25, angle: float = 45,
                       color: tuple[float, float, float] = (0.5, 0.5, 0.5),
                       password: str | None = None, overwrite: bool = False) -> Path:
    """Stamp ``text`` diagonally across the centre of the selected pages.

    Uses a Helvetica base font, so only Latin-1 characters are supported.
    The watermark is drawn on top of the page content.
    """
    reader = open_reader(src, password)

    def draw(c, w, h):
        c.setFillColorRGB(*color)
        c.setFillAlpha(opacity)
        c.setFont("Helvetica-Bold", font_size)
        c.translate(w / 2, h / 2)
        c.rotate(angle)
        c.drawCentredString(0, 0, text)

    return _stamp(reader, output, draw, pages, overwrite, src)


def add_image_watermark(src: PathLike, output: PathLike, image: PathLike, pages: PageSpec = None,
                        scale: float = 0.4, opacity: float = 0.3, position: str = "center",
                        password: str | None = None, overwrite: bool = False) -> Path:
    """Stamp an image (PNG/JPEG; PNG transparency respected) on the selected pages.

    ``scale`` is the image width as a fraction of the page width; ``position`` is
    ``center``, ``top-left``, ``top-right``, ``bottom-left`` or ``bottom-right``.
    """
    img_path = require_file(image)
    positions = {"center", "top-left", "top-right", "bottom-left", "bottom-right"}
    if position not in positions:
        from ..exceptions import PDFToolkitError
        raise PDFToolkitError(f"position must be one of {sorted(positions)}.")
    reader = open_reader(src, password)
    ir = ImageReader(str(img_path))
    iw, ih = ir.getSize()

    def draw(c, w, h):
        dw = w * scale
        dh = dw * ih / iw
        margin = 20
        x = {"center": (w - dw) / 2}.get(position, margin if "left" in position else w - dw - margin)
        y = {"center": (h - dh) / 2}.get(position, margin if "bottom" in position else h - dh - margin)
        c.setFillAlpha(opacity)
        c.drawImage(ir, x, y, dw, dh, mask="auto")

    return _stamp(reader, output, draw, pages, overwrite, src)
