"""Runnable tour of every Stage 3 feature.

Run from the repository root (after installing requirements):

    python examples/stage3_feature_tour.py [output_dir]

It builds a small sample PDF, writes all results into ``output_dir`` (default
``examples/output``, created fresh files only; an existing run must be deleted or
pointed elsewhere) and prints a one-line result per feature. No source file is modified.
OCR steps are skipped with a message if Tesseract is not installed.
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
warnings.simplefilter("ignore")

import pymupdf  # noqa: E402

from pdf_toolkit import conversion, extraction, generation, intelligence, ocr, pages, security  # noqa: E402
from pdf_toolkit.exceptions import OCRUnavailableError  # noqa: E402

out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "output"
out.mkdir(parents=True, exist_ok=True)


def step(name: str, result) -> None:
    print(f"[ok] {name}: {result}")


# --- build a sample input -------------------------------------------------------------
invoice = generation.Invoice("INV-001", "2024-03-01", "Acme Ltd", "Bob Builder",
                             [generation.LineItem("Widget", 2, "10.00"), generation.LineItem("Gadget", 1, "5.50")],
                             tax_rate=10)
sample = generation.generate_invoice(out / "sample_invoice.pdf", invoice)
step("generate_invoice", sample.name)
report = generation.generate_report(
    out / "sample_report.pdf", "Demo report",
    [{"heading": "Numbers", "paragraphs": ["Some text."], "table": [["Item", "Qty"], ["A", 1], ["B", 2]]}])
step("generate_report", report.name)

# --- extraction -----------------------------------------------------------------------
step("extract_text", extraction.extract_text(sample)[:30].replace("\n", " | "))
step("extract_text_per_page", list(extraction.extract_text_per_page(sample)))
step("extract_metadata", {k: v for k, v in extraction.extract_metadata(sample).items() if k in ("title", "page_count")})
step("extract_links / urls", (len(extraction.extract_links(sample)), extraction.extract_urls(sample)))
step("extract_tables", [(p, df.shape) for p, df in extraction.extract_tables(report)])
step("extract_toc", extraction.extract_toc(sample))
step("extract_word_boxes", extraction.extract_word_boxes(sample, pages=1)[0])
step("extract_drawings", len(extraction.extract_drawings(sample)))
step("extract_annotations", extraction.extract_annotations(sample))
step("extract_images", extraction.extract_images(sample, out / "images"))

# --- page editing ---------------------------------------------------------------------
merged = pages.merge_pdfs([sample, report], out / "merged.pdf")
step("merge_pdfs", merged.name)
step("combine_pages", pages.combine_pages([(merged, "2"), (sample, "1")], out / "combined.pdf").name)
step("extract_pages", pages.extract_pages(merged, out / "page1.pdf", "1").name)
step("remove_pages", pages.remove_pages(merged, out / "no_page1.pdf", "1").name)
step("add_blank_page", pages.add_blank_page(sample, out / "with_blank.pdf", 1).name)
step("insert_pages", pages.insert_pages(sample, report, out / "inserted.pdf", 2).name)
step("split_pdf", [p.name for p in pages.split_pdf(merged, out / "split")])
step("rotate_pages", pages.rotate_pages(sample, out / "rotated.pdf", 90).name)
step("crop_pages", pages.crop_pages(sample, out / "cropped.pdf", margins=(50, 100, 50, 50)).name)

# --- generation / marking -------------------------------------------------------------
step("add_text_watermark", generation.add_text_watermark(sample, out / "wm_text.pdf", "DRAFT").name)
logo = out / "logo.png"
pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 80, 40), False).save(str(logo))
step("add_image_watermark", generation.add_image_watermark(sample, out / "wm_img.pdf", logo).name)

# --- conversion -----------------------------------------------------------------------
step("pdf_to_txt", conversion.pdf_to_txt(sample, out / "sample.txt").name)
step("pdf_to_html", conversion.pdf_to_html(sample, out / "sample.html").name)
step("pdf_to_images", [p.name for p in conversion.pdf_to_images(sample, out / "pages", dpi=100)])
step("pdf_to_docx", conversion.pdf_to_docx(sample, out / "sample.docx").name)
step("pdf_tables_to_excel", conversion.pdf_tables_to_excel(report, out / "tables.xlsx").name)
step("pdf_tables_to_csv", [p.name for p in conversion.pdf_tables_to_csv(report, out / "csv")])

# --- security / utilities ---------------------------------------------------------------
locked = security.protect_pdf(sample, out / "locked.pdf", user_password="open", owner_password="owner",
                              allow_print=False, allow_copy=False)
step("protect_pdf", security.get_permissions(locked, "open"))
step("decrypt_pdf", security.decrypt_pdf(locked, out / "unlocked.pdf", "open").name)
form_doc = pymupdf.open()
w = pymupdf.Widget(); w.field_name, w.field_type = "name", pymupdf.PDF_WIDGET_TYPE_TEXT
w.rect = pymupdf.Rect(72, 72, 300, 92)
form_doc.new_page().add_widget(w)
form_doc.save(out / "form.pdf")
step("fill_form", [f["value"] for f in security.list_form_fields(
    security.fill_form(out / "form.pdf", out / "form_filled.pdf", {"name": "Ada"}))])
step("compress_pdf", {k: v for k, v in security.compress_pdf(report, out / "small.pdf").items() if k != "output"})

# --- OCR (needs Tesseract) -------------------------------------------------------------
scan_src = pymupdf.open(); pg = scan_src.new_page()
pg.insert_textbox(pymupdf.Rect(60, 80, 540, 300), "Scanned TOTAL 42.00", fontsize=26)
scan = pymupdf.open(); sp = scan.new_page()
sp.insert_image(sp.rect, pixmap=pg.get_pixmap(dpi=200)); scan.save(out / "scanned.pdf")
try:
    step("ocr_pdf", ocr.ocr_pdf(out / "scanned.pdf"))
    step("ocr_to_searchable_pdf", ocr.ocr_to_searchable_pdf(out / "scanned.pdf", out / "searchable.pdf").name)
except OCRUnavailableError as exc:
    print(f"[skipped] OCR: {exc}")

# --- document intelligence -------------------------------------------------------------
step("extract_invoice_from_pdf", {k: (v or {}).get("value") for k, v in
                                  intelligence.extract_invoice_from_pdf(sample)["fields"].items()})
step("extract_receipt_fields", {k: (v or {}).get("value") for k, v in intelligence.extract_receipt_fields(
    "CAFE\nDate: 2024-05-01\nSubtotal $7.75\nTax $0.62\nTotal $8.37").items()})
step("pdf_tables_to_excel (intelligence)", intelligence.pdf_tables_to_excel(report, out / "tables2.xlsx").name)
