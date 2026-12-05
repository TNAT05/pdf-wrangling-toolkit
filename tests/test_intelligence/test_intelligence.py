"""Document intelligence: rule-based receipt/invoice fields (heuristics, not ML) and amount/date parsing.

Each field carries ``rule``/``evidence``/``confidence``; ``None`` means "nothing matched", never a guess.
"""
from decimal import Decimal

import pymupdf
import pytest
from conftest import USER_PW
from pdf_toolkit.exceptions import PageRangeError, PDFEncryptedError, PDFFileError, PDFToolkitError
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


# ---------------------------------------------------------------- Stage 5 additions
from pdf_toolkit.intelligence.fields import amounts_in, detect_currency, find_date  # noqa: E402


@pytest.mark.parametrize("token,expected", [
    ("12", "12"), ("0.99", "0.99"), ("1,000", "1000"), ("1,000,000.50", "1000000.50"),
    ("1 234,56", "1234.56"), ("-5.00", "-5.00"), ("(5.00)", "-5.00"), ("EUR 3,5", "3.5"),
    ("€9.99", "9.99"), ("£1,234.50", "1234.50"), ("₹100", "100"),
])
def test_parse_amount_formats(token, expected):
    assert parse_amount(token) == Decimal(expected)


@pytest.mark.parametrize("token", ["", "   ", "abc", "$", "..", "N/A"])
def test_parse_amount_rejects_non_numbers(token):
    assert parse_amount(token) is None


def test_amounts_in_ignores_percentages():
    assert amounts_in("Tax (10%)   $3.01") == [Decimal("3.01")]
    assert amounts_in("no numbers here") == []


def test_detect_currency_symbols_and_codes():
    assert detect_currency("Total £5").value == "GBP"
    assert detect_currency("Total 5 EUR").value == "EUR" and detect_currency("Total 5 EUR").confidence == "high"
    assert detect_currency("Total 5") is None


@pytest.mark.parametrize("line,iso,confidence", [
    ("Date: 2024-03-05", "2024-03-05", "high"),
    ("Date: 25/12/2024", "2024-12-25", "high"),           # day > 12: unambiguous
    ("Date: 12/25/2024", "2024-12-25", "high"),           # second number > 12: unambiguous
    ("Date: 03/04/2024", "2024-04-03", "low"),            # ambiguous, day-first default
    ("Date: 5 March 2024", "2024-03-05", "high"),
    ("Date: Mar 5th, 2024", "2024-03-05", "high"),
    ("Date: 01.02.24", "2024-02-01", "low"),              # two-digit year
])
def test_find_date_formats(line, iso, confidence):
    f = find_date([line], ["date"])
    assert f.value == iso and f.confidence == confidence


def test_find_date_month_first_option_and_invalid():
    assert find_date(["Date: 03/04/2024"], ["date"], prefer_day_first=False).value == "2024-03-04"
    bad = find_date(["Date: 2024-13-45"], ["date"])
    assert bad.confidence == "low" and "unparseable" in bad.rule      # reported raw, not silently fixed
    assert find_date(["nothing to see"], ["date"]) is None


def test_find_date_prefers_keyword_line_over_first_date():
    lines = ["Printed 2020-01-01", "Due Date: 2024-06-30"]
    assert find_date(lines, ["due date"]).value == "2024-06-30"
    assert find_date(lines, ["due date"], fallback_any=False).value == "2024-06-30"
    assert find_date(["Printed 2020-01-01"], ["due date"], fallback_any=False) is None


def test_receipt_missing_fields_are_none_not_guessed():
    f = extract_receipt_fields("Just some words\nand more words")
    assert f["total"] is None and f["date"] is None and f["tax"] is None and f["currency"] is None
    assert f["payment_method"] is None and f["merchant"]["confidence"] == "low"
    empty = extract_receipt_fields("")
    assert all(v is None for v in empty.values())


def test_receipt_total_fallback_is_flagged_low_confidence():
    f = extract_receipt_fields("Shop\nTea 2.00\nCake 8.50\nThanks")
    assert f["total"]["value"] == "8.50" and f["total"]["confidence"] == "low" and "fallback" in f["total"]["rule"]


def test_receipt_total_not_confused_with_subtotal():
    f = extract_receipt_fields("Cafe\nSubtotal 10.00\nTax 1.00\nTotal 11.00")
    assert f["total"]["value"] == "11.00" and f["subtotal"]["value"] == "10.00" and f["tax"]["value"] == "1.00"
    f2 = extract_receipt_fields("Cafe\nTOTAL\n$42.00")
    assert f2["total"]["value"] == "42.00"                              # amount on the next line


@pytest.mark.parametrize("word", ["Mastercard", "AMEX", "cash", "PayPal"])
def test_receipt_payment_methods(word):
    assert extract_receipt_fields(f"Shop\nTotal 1.00\nPaid with {word}")["payment_method"]["value"] == word.lower()


def test_receipt_from_text_pdf_and_scanned_without_ocr(tmp_path, blank_pdf):
    d = pymupdf.open()
    d.new_page().insert_text((72, 80), "Corner Cafe\nTotal 11.00", fontsize=12)
    src = tmp_path / "r.pdf"
    d.save(src)
    r = extract_receipt_from_pdf(src)
    assert r["source"] == "text-layer" and r["fields"]["total"]["value"] == "11.00"
    with pytest.raises(PDFToolkitError, match="No text layer"):
        extract_receipt_from_pdf(blank_pdf, use_ocr=False)
    with pytest.raises(PDFToolkitError, match="No text layer"):
        extract_invoice_from_pdf(blank_pdf, use_ocr=False)


def test_receipt_and_invoice_pdf_errors(tmp_path, encrypted_pdf, corrupt_pdf):
    for fn in (extract_receipt_from_pdf, extract_invoice_from_pdf):
        with pytest.raises(PDFEncryptedError):
            fn(encrypted_pdf)
        with pytest.raises(PDFFileError):
            fn(corrupt_pdf)
        with pytest.raises(PDFFileError, match="not found"):
            fn(tmp_path / "ghost.pdf")
    assert extract_invoice_from_pdf(encrypted_pdf, password=USER_PW, use_ocr=False)["source"] == "text-layer"


def test_invoice_number_without_digits_is_not_detected():
    """Heuristic: an id must contain a digit, so a purely alphabetic invoice number is left as None."""
    assert extract_invoice_fields("Acme\nInvoice No: ABCDEF")["invoice_number"] is None


def test_invoice_missing_fields_and_labels():
    f = extract_invoice_fields("Hello\nnothing useful")
    assert f["invoice_number"] is None and f["total"] is None and f["due_date"] is None
    assert f["vendor"]["value"] == "Hello" and f["vendor"]["confidence"] == "low"
    f = extract_invoice_fields("Acme\nInvoice #: INV-77\nPO Number: PO-9\nBalance Due: $1,000.00\nBilled To: Bob")
    assert f["invoice_number"]["value"] == "INV-77" and f["po_number"]["value"] == "PO-9"
    assert f["total"]["value"] == "1000.00" and f["bill_to"]["value"] == "Bob" and f["currency"]["value"] == "USD"


@pytest.mark.xfail(strict=True, reason="Known limitation: find_date takes the FIRST date on a line, so when the "
                   "invoice date and due date share one line the due date is reported as the invoice date "
                   "and invoice_date is None. Documented in docs/test-plan.md; fix is out of Stage 5 scope.")
def test_invoice_and_due_date_on_one_line():
    f = extract_invoice_fields("Acme\nInvoice Date: 2024-01-10   Due Date: 2024-02-09")
    assert f["invoice_date"]["value"] == "2024-01-10" and f["due_date"]["value"] == "2024-02-09"


def test_invoice_month_first_option():
    t = "Acme\nInvoice Date: 03/04/2024"
    assert extract_invoice_fields(t)["invoice_date"]["value"] == "2024-04-03"
    assert extract_invoice_fields(t, day_first=False)["invoice_date"]["value"] == "2024-03-04"


def test_generated_invoice_roundtrips_for_several_currencies(tmp_path):
    for n, cur in enumerate(("USD", "EUR", "GBP"), start=1):
        inv = Invoice(f"RT-2024-{n}", "2024-05-06", "Seller Ltd", "Buyer Inc", [LineItem("Item", 3, "4.50")], tax_rate=20, currency=cur)
        f = extract_invoice_from_pdf(generate_invoice(tmp_path / f"{cur}.pdf", inv))["fields"]
        assert f["invoice_number"]["value"] == f"RT-2024-{n}" and f["currency"]["value"] == cur
        assert f["total"]["value"] == f"{inv.total:.2f}" and f["subtotal"]["value"] == "13.50"


def test_table_export_reexported_from_intelligence(tmp_path, table_pdf):
    out = pdf_tables_to_excel(table_pdf, tmp_path / "t.xlsx")
    assert out.exists() and out.suffix == ".xlsx"


def test_scanned_invoice_uses_ocr_when_available(tmp_path):
    import shutil
    from pdf_toolkit.ocr import check_tesseract
    from pdf_toolkit.exceptions import OCRUnavailableError
    try:
        check_tesseract("eng")
    except OCRUnavailableError:
        pytest.skip("Tesseract and/or 'eng' language data not installed (see tests/test_ocr)")
    src = pymupdf.open()
    pg = src.new_page()
    pg.insert_textbox(pymupdf.Rect(50, 60, 540, 300), "INVOICE\nInvoice No: INV-2024-9\nTotal Due: 125.00", fontsize=22)
    pix = pg.get_pixmap(dpi=200)
    scan = pymupdf.open()
    new = scan.new_page(width=pg.rect.width, height=pg.rect.height)
    new.insert_image(new.rect, stream=pix.tobytes("png"))
    p = tmp_path / "scan.pdf"
    scan.save(p)
    r = extract_invoice_from_pdf(p)
    assert r["source"] == "ocr" and r["fields"]["total"]["value"] == "125.00"
