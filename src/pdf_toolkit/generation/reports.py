"""Generate PDF reports (ReportLab Platypus)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (Image, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

from .._common import PathLike, prepare_output, require_file
from ..exceptions import PDFToolkitError

PAGE_SIZES = {"A4": A4, "letter": letter}


def make_table(rows: Sequence[Sequence[Any]], col_widths: Sequence[float] | None = None) -> Table:
    """Build a styled ReportLab table; the first row is treated as the header."""
    t = Table([[str(c) for c in r] for r in rows], colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2f4f6f")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f5f8")]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return t


def generate_report(output: PathLike, title: str, sections: Sequence[dict],
                    author: str | None = None, subtitle: str | None = None,
                    page_size: str = "A4", overwrite: bool = False) -> Path:
    """Create a multi-page report.

    Each section is a dict with a ``heading`` and any of: ``paragraphs`` (list of
    str), ``table`` (list of rows, first row = header), ``image`` (path) and
    ``image_width`` (inches). Text is XML-escaped, so it is shown literally.
    """
    if page_size not in PAGE_SIZES:
        raise PDFToolkitError(f"Unknown page_size {page_size!r}; use one of {sorted(PAGE_SIZES)}.")
    out = prepare_output(output, overwrite)
    styles = getSampleStyleSheet()
    story: list = [Paragraph(escape(title), styles["Title"])]
    if subtitle:
        story.append(Paragraph(escape(subtitle), styles["Heading3"]))
    story.append(Spacer(1, 0.2 * inch))
    for sec in sections:
        if sec.get("heading"):
            story.append(Paragraph(escape(sec["heading"]), styles["Heading2"]))
        for para in sec.get("paragraphs", []):
            story += [Paragraph(escape(para), styles["BodyText"]), Spacer(1, 6)]
        if sec.get("table"):
            story += [make_table(sec["table"]), Spacer(1, 10)]
        if sec.get("image"):
            img_path = require_file(sec["image"])
            img = Image(str(img_path))
            width = float(sec.get("image_width", 4)) * inch
            img.drawHeight = img.drawHeight * width / img.drawWidth
            img.drawWidth = width
            story += [img, Spacer(1, 10)]
    doc = SimpleDocTemplate(str(out), pagesize=PAGE_SIZES[page_size], title=title,
                            author=author or "")
    doc.build(story)
    return out
