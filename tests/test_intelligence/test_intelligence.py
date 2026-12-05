from decimal import Decimal
from pdf_toolkit.generation import Invoice, LineItem, generate_invoice
from pdf_toolkit.intelligence import *
from pdf_toolkit.intelligence.fields import parse_amount

RECEIPT = """CORNER CAFE
12 Main Street
Date: 05/03/2024 10:42
Latte           $4.50
Muffin          $3.25
Subtotal        $7.75
Sales Tax       $0.62
TOTAL           $8.37
Paid by VISA
"""


def test_parse_amount():
    assert parse_amount("1,234.56") == Decimal("1234.56")
    assert parse_amount("1.234,56") == Decimal("1234.56")
    assert parse_amount("$12.5") == Decimal("12.5")
    assert parse_amount("1,234") == Decimal("1234")
    assert parse_amount("abc") is None


def test_receipt():
    f = extract_receipt_fields(RECEIPT)
    assert f["merchant"]["value"] == "CORNER CAFE"
    assert (f["subtotal"]["value"], f["tax"]["value"], f["total"]["value"]) == ("7.75", "0.62", "8.37")
    assert f["total"]["evidence"].startswith("TOTAL") and f["total"]["rule"]
    assert f["currency"]["value"] == "USD" and f["payment_method"]["value"] == "visa"
    assert f["date"]["value"] == "2024-03-05" and f["date"]["confidence"] == "low"   # ambiguous dd/mm vs mm/dd
    assert extract_receipt_fields(RECEIPT, day_first=False)["date"]["value"] == "2024-05-03"
    assert extract_receipt_fields("hello")["total"] is None


def test_invoice_text_and_roundtrip(tmp_path):
    inv = Invoice("INV-2024-007", "2024-03-01", "Acme Ltd", "Bob Builder",
                  [LineItem("Widget", 2, "10.00")], tax_rate=10, currency="USD")
    pdf = generate_invoice(tmp_path / "i.pdf", inv)
    r = extract_invoice_from_pdf(pdf)
    f = r["fields"]
    assert r["source"] == "text-layer"
    assert f["invoice_number"]["value"] == "INV-2024-007"
    assert f["invoice_date"]["value"] == "2024-03-01"
    assert f["total"]["value"] == "22.00" and f["subtotal"]["value"] == "20.00" and f["tax"]["value"] == "2.00"
    assert f["po_number"] is None


def test_invoice_due_date():
    t = "Globex Corp\nInvoice No: A-1002\nInvoice Date: 2024-01-10\nDue Date: 2024-02-09\nBill To: Initech\nAmount Due: 1,250.00 EUR"
    f = extract_invoice_fields(t)
    assert f["invoice_date"]["value"] == "2024-01-10" and f["due_date"]["value"] == "2024-02-09"
    assert f["bill_to"]["value"] == "Initech" and f["total"]["value"] == "1250.00" and f["currency"]["value"] == "EUR"
