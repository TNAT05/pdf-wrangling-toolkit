# Stage 3: Feature Modules

Code lives in `src/pdf_toolkit/`. Every function takes a path (`str` or `pathlib.Path`), validates it, and raises a `PDFToolkitError` subclass (see `exceptions.py`) with an actionable message instead of a raw library error. A runnable tour of every feature is in [`examples/stage3_feature_tour.py`](../examples/stage3_feature_tour.py); focused checks are in `tests/` (`python -m pytest`; pytest is not yet in `requirements.txt`, `requirements-dev.txt` is a later stage).

Until packaging (`pyproject.toml`) exists, use `PYTHONPATH=src` or `pip install` after Stage 4+; the example and tests add `src/` to `sys.path` themselves.

## Conventions

- **Pages** are 1-based and given as `"1-3,5"`, `"7-"` (to the end), an int, a list, or `None` (all). Order is kept, so `"3,1"` reorders.
- **Outputs are never silent overwrites.** An existing output raises `OutputExistsError` unless `overwrite=True`, and the *source file itself is never overwritten*, even with `overwrite=True`.
- **Encrypted inputs:** pass `password=...`; otherwise `PDFEncryptedError`.
- Importing: `from pdf_toolkit import extraction, pages, generation, conversion, security, ocr, intelligence`.

## Feature map

| Feature | Function(s) | Library | Module |
|---|---|---|---|
| Text per page / whole doc | `extract_text_per_page`, `extract_text` | PyMuPDF | `extraction/text.py` |
| Embedded images | `extract_images` | PyMuPDF | `extraction/images.py` |
| Links and URLs | `extract_links`, `extract_urls` | PyMuPDF | `extraction/links.py` |
| Tables | `extract_tables` | pdfplumber, pandas | `extraction/tables.py` |
| Metadata | `extract_metadata` | PyMuPDF | `extraction/metadata.py` |
| Bookmarks / TOC | `extract_toc` | PyMuPDF | `extraction/navigation.py` |
| Coordinates / bounding boxes | `extract_word_boxes`, `extract_text_blocks` | PyMuPDF | `extraction/layout.py` |
| Vector drawings | `extract_drawings` | PyMuPDF | `extraction/layout.py` |
| Annotations / highlights | `extract_annotations` | PyMuPDF | `extraction/annotations.py` |
| Add / remove / extract / split pages | `add_blank_page`, `insert_pages`, `remove_pages`, `extract_pages`, `split_pdf` | pypdf | `pages/edit.py` |
| Rotate | `rotate_pages` | pypdf | `pages/edit.py` |
| Merge / combine selected pages | `merge_pdfs`, `combine_pages` | pypdf | `pages/combine.py` |
| Crop | `crop_pages` | pypdf | `pages/crop.py` |
| Reports, invoices | `generate_report`, `generate_invoice` | ReportLab | `generation/` |
| Watermarks | `add_text_watermark`, `add_image_watermark` | ReportLab + pypdf | `generation/watermarks.py` |
| PDF to TXT / HTML / images | `pdf_to_txt`, `pdf_to_html`, `pdf_to_images` | PyMuPDF | `conversion/` |
| PDF to DOCX | `pdf_to_docx` | pdf2docx | `conversion/docx.py` |
| PDF to Excel / CSV | `pdf_tables_to_excel`, `pdf_tables_to_csv` | pdfplumber, pandas, openpyxl | `conversion/spreadsheets.py` |
| Passwords, permissions | `protect_pdf`, `decrypt_pdf`, `get_permissions` | PyMuPDF (AES-256) | `security/encryption.py` |
| Forms | `list_form_fields`, `fill_form` | PyMuPDF | `security/forms.py` |
| Compression | `compress_pdf` | PyMuPDF | `security/compression.py` |
| OCR (printed text) | `ocr_pdf`, `ocr_to_searchable_pdf`, `preprocess_for_ocr` | Tesseract via pytesseract, OpenCV, Pillow | `ocr/` |
| Receipt / invoice fields | `extract_receipt_fields`, `extract_invoice_fields` (+ `_from_pdf`) | rule-based, no ML | `intelligence/` |
| Tables to Excel | `pdf_tables_to_excel` | see above | `conversion/spreadsheets.py` (re-exported by `intelligence`) |

`fpdf2` is installed (in `requirements.txt`) but unused: ReportLab covers reports, invoices and watermarks, and using one generator keeps the code simpler.

## Short examples

```python
from pdf_toolkit import extraction, pages, generation, conversion, security, ocr, intelligence

# Extraction
extraction.extract_text("in.pdf")                       # whole document
extraction.extract_text_per_page("in.pdf", pages="2-3")  # {2: "...", 3: "..."}
extraction.extract_images("in.pdf", "out/images")
extraction.extract_urls("in.pdf")
dfs = extraction.extract_tables("in.pdf")                # [(page, DataFrame), ...]
extraction.extract_metadata("in.pdf")                    # title, author, subject, ...
extraction.extract_toc("in.pdf")                         # [{level, title, page}]
extraction.extract_word_boxes("in.pdf", pages=1)         # words with x0,y0,x1,y1
extraction.extract_drawings("in.pdf")                    # vector shapes
extraction.extract_annotations("in.pdf")                 # comments + highlighted text

# Page editing
pages.extract_pages("in.pdf", "out.pdf", "1,3-4")
pages.remove_pages("in.pdf", "out.pdf", "2")
pages.add_blank_page("in.pdf", "out.pdf", position=1)
pages.insert_pages("in.pdf", "other.pdf", "out.pdf", position=2, other_pages="1")
pages.split_pdf("in.pdf", "out/parts", every=5)          # or ranges=["1-3", "4-9"]
pages.rotate_pages("in.pdf", "out.pdf", 90, pages="2")
pages.merge_pdfs(["a.pdf", "b.pdf"], "merged.pdf")
pages.combine_pages([("a.pdf", "1-2"), ("b.pdf", "5")], "mix.pdf")
pages.crop_pages("in.pdf", "out.pdf", margins=(36, 36, 36, 36))   # left, bottom, right, top (pt)

# Generation and marking
generation.generate_report("report.pdf", "Title", [{"heading": "A", "paragraphs": ["text"], "table": [["h1", "h2"], [1, 2]]}])
generation.generate_invoice("inv.pdf", generation.Invoice("INV-1", "2024-03-01", "Seller", "Buyer",
                            [generation.LineItem("Widget", 2, "9.99")], tax_rate=10))
generation.add_text_watermark("in.pdf", "out.pdf", "DRAFT")
generation.add_image_watermark("in.pdf", "out.pdf", "logo.png", position="bottom-right")

# Conversion
conversion.pdf_to_txt("in.pdf", "out.txt")
conversion.pdf_to_docx("in.pdf", "out.docx")
conversion.pdf_tables_to_excel("in.pdf", "tables.xlsx")   # one sheet per table
conversion.pdf_tables_to_csv("in.pdf", "out/csv")
conversion.pdf_to_html("in.pdf", "out.html")
conversion.pdf_to_images("in.pdf", "out/pages", dpi=150, fmt="png")

# Security and utilities
security.protect_pdf("in.pdf", "locked.pdf", user_password="open", owner_password="owner", allow_copy=False)
security.fill_form("form.pdf", "filled.pdf", {"full_name": "Ada", "agree": True})
security.compress_pdf("in.pdf", "small.pdf", image_dpi=120)

# OCR (needs the Tesseract program)
ocr.ocr_pdf("scan.pdf", lang="eng")                       # {page: text}
ocr.ocr_to_searchable_pdf("scan.pdf", "searchable.pdf")

# Document intelligence
intelligence.extract_receipt_fields(text)                 # each field: value, rule, evidence, confidence
intelligence.extract_invoice_from_pdf("invoice.pdf")      # falls back to OCR for scans
```

## Limitations and honest notes

- **PDF to DOCX** (pdf2docx) rebuilds structure from page positions. Simple text pages convert well; multi-column layouts, complex or borderless tables, unusual fonts, vector art and scanned pages may not. Review every result. pdf2docx prints progress logs and still imports the legacy `fitz` name from PyMuPDF.
- **Table extraction** (pdfplumber) is best on tables with drawn borders. Borderless tables need `table_settings={"vertical_strategy": "text", "horizontal_strategy": "text"}` and manual checking. Cells come back as text. Tables spanning pages arrive as separate tables.
- **Passwords and permissions:** the user password encrypts the content (AES-256). Print/copy/modify permissions are advisory flags: PDF readers are *supposed* to honour them but some ignore or strip them, so do not rely on them for security. A permissions-only file (no user password) can be opened by anyone.
- **Cropping** hides content (CropBox/MediaBox); the removed area stays in the file. Do not use it to redact.
- **Watermarks** are drawn over the page and can be removed by someone with PDF editing tools. Text watermarks are Latin-1 only (built-in Helvetica). Pages with a non-zero `/Rotate` entry may position the stamp unexpectedly.
- **Forms:** only AcroForm fields are supported. XFA forms and flat "print and fill" PDFs raise `UnsupportedFeatureError`.
- **Compression:** lossless clean-up always; image downsampling is lossy and only helps image-heavy PDFs. Text-only PDFs may barely shrink.
- **OCR:** printed text only, via Tesseract (must be installed separately; missing install raises `OCRUnavailableError` with instructions). **Handwriting is not supported**: Tesseract is not reliable on handwriting even with preprocessing, so no handwriting mode is offered. Accuracy depends on scan quality, DPI and language data.
- **Receipt/invoice extraction** is keyword and regex based, with every value returning the rule that fired and the source line (`evidence`) and a coarse `confidence` label. Expect per-document adjustments to: label wording (`Amt Payable`, other languages), date order (`day_first`), merchant/vendor (taken from the top lines; logos are images), invoice-number formats, and amount formats. Line items are not parsed (use `extract_tables`). Receipts that were OCR'd carry OCR errors into the fields.
- **Metadata** extraction returns what the PDF declares; many files leave title/author/subject empty.
