"""Compress PDFs (PyMuPDF)."""
from __future__ import annotations

from pathlib import Path

from .._common import PathLike, pdf_doc, prepare_output


def compress_pdf(src: PathLike, output: PathLike, image_dpi: int | None = 120,
                 image_quality: int = 70, password: str | None = None,
                 overwrite: bool = False) -> dict:
    """Write a smaller copy; returns ``{output, original_bytes, new_bytes, ratio}``.

    Always removes unused objects and deflates streams (lossless). If ``image_dpi``
    is set, images above that resolution are downsampled and recompressed as JPEG at
    ``image_quality`` (lossy; text and vector content are untouched). Pass
    ``image_dpi=None`` for lossless-only. Savings vary: a PDF that is already
    optimised, or mostly text, may barely shrink (``new_bytes`` can even equal the
    original; the file is still written).
    """
    out = prepare_output(output, overwrite, src)
    original = Path(src).stat().st_size
    with pdf_doc(src, password) as doc:
        if image_dpi:
            doc.rewrite_images(dpi_threshold=int(image_dpi * 1.25) + 1, dpi_target=image_dpi,
                               quality=image_quality)
        doc.save(str(out), garbage=4, deflate=True, clean=True)
    new = out.stat().st_size
    return {"output": out, "original_bytes": original, "new_bytes": new,
            "ratio": round(new / original, 3) if original else None}
