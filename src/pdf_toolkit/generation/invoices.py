"""Generate invoices (ReportLab Platypus)."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from .._common import PathLike, prepare_output
from ..exceptions import PDFToolkitError
from .reports import make_table


@dataclass
class LineItem:
    description: str
    quantity: Decimal | int | float | str
    unit_price: Decimal | int | float | str

    @property
    def total(self) -> Decimal:
        return _money(Decimal(str(self.quantity)) * Decimal(str(self.unit_price)))


@dataclass
class Invoice:
    number: str
    date: str
    seller: str
    buyer: str
    items: list[LineItem] = field(default_factory=list)
    tax_rate: Decimal | float | str = 0       # percent, e.g. 10 for 10 %
    currency: str = "USD"
    notes: str = ""

    @property
    def subtotal(self) -> Decimal:
        return sum((i.total for i in self.items), Decimal("0"))

    @property
    def tax(self) -> Decimal:
        return _money(self.subtotal * Decimal(str(self.tax_rate)) / 100)

    @property
    def total(self) -> Decimal:
        return self.subtotal + self.tax


def _money(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def generate_invoice(output: PathLike, invoice: Invoice, overwrite: bool = False) -> Path:
    """Render ``invoice`` to a PDF. Amounts use Decimal arithmetic (2 d.p.)."""
    if not invoice.items:
        raise PDFToolkitError("An invoice needs at least one line item.")
    out = prepare_output(output, overwrite)
    st = getSampleStyleSheet()
    cur = invoice.currency
    story = [
        Paragraph("INVOICE", st["Title"]),
        Paragraph(f"<b>Invoice No:</b> {escape(invoice.number)}", st["BodyText"]),
        Paragraph(f"<b>Date:</b> {escape(invoice.date)}", st["BodyText"]),
        Spacer(1, 10),
        Paragraph(f"<b>From:</b><br/>{escape(invoice.seller).replace(chr(10), '<br/>')}", st["BodyText"]),
        Spacer(1, 6),
        Paragraph(f"<b>Bill to:</b><br/>{escape(invoice.buyer).replace(chr(10), '<br/>')}", st["BodyText"]),
        Spacer(1, 14),
    ]
    rows = [["Description", "Qty", f"Unit price ({cur})", f"Total ({cur})"]]
    rows += [[i.description, str(i.quantity), f"{_money(Decimal(str(i.unit_price)))}", f"{i.total}"]
             for i in invoice.items]
    story += [make_table(rows, col_widths=[3.2 * inch, 0.7 * inch, 1.3 * inch, 1.3 * inch]),
              Spacer(1, 10)]
    totals = [["Subtotal", f"{invoice.subtotal}"],
              [f"Tax ({invoice.tax_rate}%)", f"{invoice.tax}"],
              [f"TOTAL ({cur})", f"{invoice.total}"]]
    story.append(make_table([["", ""]] + totals, col_widths=[5.2 * inch, 1.3 * inch]))
    if invoice.notes:
        story += [Spacer(1, 12), Paragraph(escape(invoice.notes), st["Italic"])]
    SimpleDocTemplate(str(out), pagesize=A4, title=f"Invoice {invoice.number}").build(story)
    return out
