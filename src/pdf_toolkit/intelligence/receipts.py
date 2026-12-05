"""Rule-based receipt field extraction.

Method: split text into lines, then apply keyword and regex rules (see ``fields``).
No machine learning. Per-document tuning that is often needed:
  * merchant name is assumed to be the first non-numeric line (logos are images);
  * tax/total labels in other languages or unusual wording ("Amt Payable");
  * ambiguous dates (01/02/2024): set ``day_first``;
  * OCR'd receipts contain recognition errors that can break amounts.
"""
from __future__ import annotations

import re
from pathlib import Path

from .._common import PathLike, pdf_doc
from ..exceptions import PDFToolkitError
from .fields import (Field, amounts_in, detect_currency, find_amount_by_keywords, find_date,
                     text_lines)

PAYMENT_RX = re.compile(r"\b(visa|mastercard|amex|american express|debit|credit|cash|upi|paypal|apple pay|google pay)\b", re.I)


def extract_receipt_fields(text: str, day_first: bool = True) -> dict[str, dict | None]:
    """Extract merchant, date, subtotal, tax, total, currency and payment method.

    Returns ``{field: Field.to_dict() or None}``. ``None`` means no rule matched;
    nothing is guessed silently.
    """
    lines = text_lines(text)
    res: dict[str, Field | None] = {}
    merchant = next((Field(l, "first non-numeric line in header", l, "low")
                     for l in lines[:6] if re.search(r"[A-Za-z]{3}", l)
                     and not re.search(r"receipt|invoice|tel|phone|www\.|@", l, re.I)), None)
    res["merchant"] = merchant
    res["date"] = find_date(lines, ["date", "time"], day_first)
    res["subtotal"] = find_amount_by_keywords(lines, [r"sub[\s-]?total"], rule_name="subtotal label")
    res["tax"] = find_amount_by_keywords(lines, [r"\b(?:vat|gst|sales tax|tax)\b"], exclude=r"tax\s*(?:id|no|number|reg)|total",
                                         rule_name="tax label")
    total = find_amount_by_keywords(lines, [r"grand\s+total", r"total\s+(?:due|amount|paid)", r"amount\s+(?:due|paid)",
                                            r"\btotal\b"], exclude=r"sub[\s-]?total", rule_name="total label")
    if total is None:
        allv = [(v, l) for l in lines for v in amounts_in(l)]
        if allv:
            v, l = max(allv)
            total = Field(f"{v:.2f}", "fallback: largest amount in document", l, "low")
    res["total"] = total
    res["currency"] = detect_currency(text)
    pm = next((Field(m.group(1).lower(), "payment keyword", l, "medium")
               for l in lines if (m := PAYMENT_RX.search(l))), None)
    res["payment_method"] = pm
    return {k: (v.to_dict() if v else None) for k, v in res.items()}


def extract_receipt_from_pdf(src: PathLike, password: str | None = None, use_ocr: bool = True,
                             day_first: bool = True) -> dict:
    """Run :func:`extract_receipt_fields` on a PDF; falls back to OCR for scanned files.

    Returns ``{"source": "text-layer"|"ocr", "fields": {...}}``.
    """
    text, source = _pdf_text(src, password, use_ocr)
    return {"source": source, "fields": extract_receipt_fields(text, day_first)}


def _pdf_text(src: PathLike, password: str | None, use_ocr: bool) -> tuple[str, str]:
    with pdf_doc(src, password) as doc:
        text = "\n".join(p.get_text() for p in doc)
    if text.strip():
        return text, "text-layer"
    if not use_ocr:
        raise PDFToolkitError("No text layer found; pass use_ocr=True (needs Tesseract).")
    from ..ocr import ocr_pdf
    return "\n".join(ocr_pdf(src, password=password).values()), "ocr"
