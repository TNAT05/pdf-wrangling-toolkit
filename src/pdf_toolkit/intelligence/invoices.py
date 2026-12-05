"""Rule-based invoice field extraction (keywords + regex, no ML).

Per-document adjustments often needed: invoice-number formats (the rule accepts
alphanumerics with dashes/slashes after a label such as "Invoice No"), vendor name
(taken from the top lines, may be wrong when a logo carries the name), tax labels
(VAT/GST/Tax), and non-English labels. Line-item tables are not parsed here; use
``extraction.tables`` for those.
"""
from __future__ import annotations

import re

from .._common import PathLike
from .fields import Field, detect_currency, find_amount_by_keywords, find_date, text_lines
from .receipts import _pdf_text

_NUM_RX = re.compile(r"(?:invoice|inv)\s*(?:no\.?|number|#|num)?\s*[:#-]?\s*([A-Z0-9][A-Z0-9\-/]{2,})", re.I)
_PO_RX = re.compile(r"(?:p\.?o\.?|purchase order)\s*(?:no\.?|number|#)?\s*[:#-]?\s*([A-Z0-9][A-Z0-9\-/]{2,})", re.I)


def extract_invoice_fields(text: str, day_first: bool = True) -> dict[str, dict | None]:
    """Extract invoice number, PO number, dates, vendor, bill-to, amounts, currency."""
    lines = text_lines(text)
    res: dict[str, Field | None] = {}

    def by_rx(rx: re.Pattern, name: str) -> Field | None:
        for l in lines:
            m = rx.search(l)
            if m and re.search(r"\d", m.group(1)):
                return Field(m.group(1), f"{name} label + id pattern", l, "high")
        return None

    res["invoice_number"] = by_rx(_NUM_RX, "invoice number")
    res["po_number"] = by_rx(_PO_RX, "PO number")
    res["invoice_date"] = find_date(lines, [r"invoice date", r"date of issue", r"issued", r"\bdate\b"], day_first)
    res["due_date"] = find_date(lines, [r"due date", r"payment due", r"due by", r"\bdue\b"], day_first,
                            fallback_any=False)
    if res["invoice_date"] and res["due_date"] and res["invoice_date"].evidence == res["due_date"].evidence:
        # same line matched both: re-search the invoice date excluding due lines
        res["invoice_date"] = find_date([l for l in lines if not re.search(r"due", l, re.I)],
                                        [r"invoice date", r"\bdate\b"], day_first)
    top = [l for l in lines[:8] if not re.fullmatch(r"(from|seller|vendor)\s*:?", l, re.I)]
    top = [re.sub(r"^(from|seller|vendor)\s*:\s*", "", l, flags=re.I) for l in top]
    res["vendor"] = next((Field(l, "first non-label line at top", l, "low") for l in top
                          if re.search(r"[A-Za-z]{3}", l) and not re.search(r"invoice|bill|date|^to\b", l, re.I)), None)
    bt = next((i for i, l in enumerate(lines) if re.match(r"(bill(ed)?\s+to|customer|sold to)\b", l, re.I)), None)
    if bt is not None:
        inline = re.sub(r"^(bill(ed)?\s+to|customer|sold to)\s*:?\s*", "", lines[bt], flags=re.I)
        name = inline or (lines[bt + 1] if bt + 1 < len(lines) else None)
        res["bill_to"] = Field(name, "line after 'Bill to' label", lines[bt], "medium") if name else None
    else:
        res["bill_to"] = None
    res["subtotal"] = find_amount_by_keywords(lines, [r"sub[\s-]?total"], rule_name="subtotal label")
    res["tax"] = find_amount_by_keywords(lines, [r"\b(?:vat|gst|sales tax|tax)\b"], exclude=r"tax\s*(?:id|no|number|reg)|total",
                                         rule_name="tax label")
    res["total"] = find_amount_by_keywords(lines, [r"total\s+due", r"amount\s+due", r"balance\s+due", r"grand\s+total",
                                                   r"\btotal\b"], exclude=r"sub[\s-]?total", rule_name="total label")
    res["currency"] = detect_currency(text)
    return {k: (v.to_dict() if v else None) for k, v in res.items()}


def extract_invoice_from_pdf(src: PathLike, password: str | None = None, use_ocr: bool = True,
                             day_first: bool = True) -> dict:
    """Run :func:`extract_invoice_fields` on a PDF (OCR fallback for scanned files)."""
    text, source = _pdf_text(src, password, use_ocr)
    return {"source": source, "fields": extract_invoice_fields(text, day_first)}
