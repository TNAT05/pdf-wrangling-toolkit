# Usage guide

Practical, task-by-task workflows for PDF Toolkit. Each workflow shows the command line first and, where it helps, the same task in Python. For installation see the [README](../README.md) and [environment-setup.md](environment-setup.md). For the full list of functions see [stage3-features.md](stage3-features.md).

## 0. Before you start

Run everything from the repository root with `src` on the path, because the package is not installed (there is no `pyproject.toml` yet):

```bash
# macOS / Linux
export PYTHONPATH=src
# Windows PowerShell
$env:PYTHONPATH = "src"
```

`python -m pdf_toolkit --help` lists the groups, and `--help` after any group or command lists its options.

The examples below use sample files you can create yourself, so you can follow along without downloading anything. Work in a scratch folder so you do not mix them with your own PDFs:

```bash
mkdir -p scratch
python -m pdf_toolkit generate report  examples/report.json  scratch/report.pdf
python -m pdf_toolkit generate invoice examples/invoice.json scratch/invoice.pdf
```

`report.pdf` has a title, an "Overview" section and a small table. `invoice.pdf` is a one-page invoice.

### Rules that apply to every command

- **Pages** are counted from 1: `--pages 1-3,5`, `--pages 7-` (to the end) or `--pages all`. Order is kept, so `3,1` puts page 3 first.
- **Nothing is overwritten by accident.** If the output exists the command stops; add `--overwrite` to replace it. The input file is never overwritten.
- **Exit codes:** `0` success, `1` the operation failed (bad PDF, wrong password, nothing to save from `convert excel`/`convert csv`, Tesseract missing), `2` the command line was invalid.
- **Errors are plain messages** such as `error: locked.pdf is encrypted. Supply the correct password.` Add `--debug` before the group name to see a traceback when you are debugging.
- **Encrypted inputs:** give `--password-env VAR`, `--ask-password` or `--password TEXT`. Prefer the first two; `--password` is visible in your shell history. The exception is `convert docx`, which has no password options: remove the password first with `secure decrypt`.

---

## 1. Read what is inside a PDF

```bash
python -m pdf_toolkit extract metadata scratch/report.pdf
python -m pdf_toolkit extract text     scratch/report.pdf --page-headers
python -m pdf_toolkit extract text     scratch/report.pdf --pages 1
python -m pdf_toolkit extract links    scratch/report.pdf --urls
python -m pdf_toolkit extract toc      scratch/report.pdf
python -m pdf_toolkit extract annotations scratch/report.pdf
python -m pdf_toolkit extract words    scratch/report.pdf --json     # words with coordinates
python -m pdf_toolkit extract images   scratch/report.pdf --output-dir scratch/images
```

Many PDFs have no title, author, bookmarks or links; the commands then say so (for example `No bookmarks (outline) in this PDF.`). This is not an error.

**If `extract text` prints little or nothing**, the PDF is probably a scan (page images with no text layer). Use [OCR](#7-ocr-scanned-pages) instead.

Python:

```python
from pdf_toolkit import extraction

text = extraction.extract_text("scratch/report.pdf")
per_page = extraction.extract_text_per_page("scratch/report.pdf", pages="1")      # {1: "..."}
meta = extraction.extract_metadata("scratch/report.pdf")
boxes = extraction.extract_word_boxes("scratch/report.pdf", pages=1)            # list of dicts with x0, y0, x1, y1
```

## 2. Pull tables out of a PDF

Preview the tables the toolkit detects, then save them:

```bash
python -m pdf_toolkit extract tables scratch/report.pdf
python -m pdf_toolkit extract tables scratch/report.pdf --json
python -m pdf_toolkit convert excel  scratch/report.pdf scratch/tables.xlsx     # one sheet per table
python -m pdf_toolkit convert csv    scratch/report.pdf --output-dir scratch/csv
```

Things to know:

- **Detection depends on layout.** It works best on tables with drawn borders. For tables without borders add `--borderless`: it works from word positions, drops one-column text, keeps spaces between words, merges wrapped lines into one cell per row and removes empty columns. It assumes one table per page and wide-enough gaps between columns, so check the result. Tables that continue over several pages come back as separate tables unless you add `--merge-continued`, which joins them only when the header row repeats and any caption above says "(Continued)".
- **Cells are text.** Numbers such as `1.50` are kept as the text in the PDF, not converted to numbers. Convert them yourself in pandas if you need maths.
- If no table is found, `extract tables` prints a "No tables detected" message (exit status `0`), while `convert excel` and `convert csv` stop with that message and exit status `1` because there is nothing to save.
- `--no-header` stops the first row being used as column names. With `--no-header` the saved files begin with a `0,1,...` label line before the data rows (a known quirk, see [test-plan.md](test-plan.md)).

Python:

```python
from pdf_toolkit import extraction, conversion

for page_number, df in extraction.extract_tables("scratch/report.pdf"):
    print(page_number, df.shape)
    print(df)

# Borderless tables: use pdfplumber's text strategy, then check the result by eye
extraction.extract_tables("some.pdf", table_settings={"vertical_strategy": "text", "horizontal_strategy": "text"})

conversion.pdf_tables_to_excel("scratch/report.pdf", "scratch/tables.xlsx")
```

## 3. Rearrange pages

```bash
python -m pdf_toolkit pages extract scratch/invoice.pdf scratch/first.pdf --pages 1
python -m pdf_toolkit pages merge   scratch/report.pdf scratch/invoice.pdf -o scratch/both.pdf
python -m pdf_toolkit pages combine scratch/report.pdf:1 scratch/invoice.pdf:1 -o scratch/mix.pdf
python -m pdf_toolkit pages split   scratch/both.pdf --output-dir scratch/parts --every 1
python -m pdf_toolkit pages rotate  scratch/both.pdf scratch/rotated.pdf --angle 90 --pages 2
python -m pdf_toolkit pages remove  scratch/both.pdf scratch/no-first.pdf --pages 1
python -m pdf_toolkit pages blank   scratch/both.pdf scratch/with-blank.pdf --position 1
python -m pdf_toolkit pages insert  scratch/report.pdf scratch/invoice.pdf scratch/inserted.pdf --position 1
python -m pdf_toolkit pages crop    scratch/both.pdf scratch/cropped.pdf --margins 36 36 36 36
```

- `split` writes `<name>_part01.pdf`, `<name>_part02.pdf`, ... into the output folder. Use `--every N` or `--ranges 1-3 4-9` (not both).
- `rotate` turns pages clockwise by a multiple of 90 degrees, and rotations accumulate.
- `crop --margins` is `left bottom right top` in points (72 points = 1 inch). **Cropping only hides content outside the box; the content stays in the file.** Do not use it to redact sensitive information.

Python:

```python
from pdf_toolkit import pages

pages.merge_pdfs(["scratch/report.pdf", "scratch/invoice.pdf"], "scratch/both.pdf")
pages.combine_pages([("scratch/report.pdf", "1"), ("scratch/invoice.pdf", "1")], "scratch/mix.pdf")
pages.split_pdf("scratch/both.pdf", "scratch/parts", every=1)        # or ranges=["1", "2"]
pages.rotate_pages("scratch/both.pdf", "scratch/rotated.pdf", 90, pages="2")
pages.crop_pages("scratch/both.pdf", "scratch/cropped.pdf", margins=(36, 36, 36, 36))
```

## 4. Create PDFs and add watermarks

Reports and invoices are built from JSON files. Copy [`examples/report.json`](../examples/report.json) or [`examples/invoice.json`](../examples/invoice.json) and edit them:

```bash
python -m pdf_toolkit generate report  my-report.json  scratch/my-report.pdf
python -m pdf_toolkit generate invoice my-invoice.json scratch/my-invoice.pdf
python -m pdf_toolkit generate watermark-text  scratch/both.pdf scratch/draft.pdf --text DRAFT
python -m pdf_toolkit generate watermark-image scratch/both.pdf scratch/logo.pdf --image logo.png --position bottom-right
```

- A report has `title`, optional `subtitle` and `author`, and `sections`, each with a `heading`, optional `paragraphs` and an optional `table` (a list of rows, first row = header).
- An invoice has `number`, `date`, `seller`, `buyer`, `items` (`description`, `quantity`, `unit_price`), and optionally `currency`, `tax_rate` and `notes`. Prices are handled as exact decimals, so write them as strings such as `"9.99"`.
- A JSON file that is missing required fields or has the wrong types is rejected with exit code `2` before anything is written.
- Text watermarks support Latin-1 characters only. Watermarks sit on top of the page and can be removed by someone with PDF editing tools.

Python:

```python
from pdf_toolkit import generation

generation.generate_report("scratch/r.pdf", "Title",
    [{"heading": "A", "paragraphs": ["text"], "table": [["h1", "h2"], [1, 2]]}])
generation.generate_invoice("scratch/i.pdf", generation.Invoice(
    "INV-1", "2026-01-31", "Seller", "Buyer", [generation.LineItem("Widget", 2, "9.99")], tax_rate=10))
generation.add_text_watermark("scratch/both.pdf", "scratch/draft.pdf", "DRAFT")
```

## 5. Convert a PDF to another format

```bash
python -m pdf_toolkit convert txt    scratch/report.pdf scratch/report.txt
python -m pdf_toolkit convert html   scratch/report.pdf scratch/report.html
python -m pdf_toolkit convert images scratch/both.pdf --output-dir scratch/pages --dpi 150 --format png
python -m pdf_toolkit convert docx   scratch/report.pdf scratch/report.docx
```

- `convert docx` uses pdf2docx and is **best-effort**. Simple text pages convert reasonably; multi-column layouts, complex or borderless tables, unusual fonts, vector art and scanned pages may not. **Do not assume the layout is preserved; open the Word file and review it.** pdf2docx also prints its own progress lines.
- `convert html` is a readable copy, not a pixel-perfect one.
- `convert images` writes `<name>_pageN.png` (or `.jpg`) files; a higher `--dpi` gives larger, sharper images.
- Tables go to Excel or CSV with `convert excel` / `convert csv` (see [section 2](#2-pull-tables-out-of-a-pdf)).

## 6. Passwords, permissions, forms and file size

Add a password, then check it works:

```bash
export PDF_PW='choose-a-password'        # Windows PowerShell: $env:PDF_PW = 'choose-a-password'
python -m pdf_toolkit secure protect scratch/invoice.pdf scratch/locked.pdf \
    --user-password-env PDF_PW --owner-password 'a-different-owner-password' --no-copy --no-print
python -m pdf_toolkit extract text scratch/locked.pdf                       # fails: exit code 1
python -m pdf_toolkit extract text scratch/locked.pdf --password-env PDF_PW # works
python -m pdf_toolkit secure permissions scratch/locked.pdf --password-env PDF_PW
python -m pdf_toolkit secure decrypt scratch/locked.pdf scratch/unlocked.pdf --password-env PDF_PW
```

(In a real project use `--ask-user-password` and `--ask-owner-password` so the passwords never appear in the command.)

- The user (open) password encrypts the file with AES-256. **The copy, print and modify flags are advisory: some PDF readers ignore them, so they may not be honoured everywhere.** Choose an owner password that is different from the user password; if they are the same, whoever opens the file has full rights and the restrictions mean nothing. The command prints a warning in that case.
- A file with restrictions but no user password can be opened by anyone.
- `secure decrypt` needs the password; the toolkit does not crack passwords.

Fill an AcroForm (a PDF with real fillable fields):

```bash
python -m pdf_toolkit secure fields form.pdf
python -m pdf_toolkit secure fill   form.pdf filled.pdf --set full_name=Ada --set agree=true
python -m pdf_toolkit secure fill   form.pdf final.pdf --values-json values.json --flatten
```

Field names come from `secure fields`. Check boxes take `true` or `false`. `--flatten` makes the values permanent. XFA forms and flat "print and fill" PDFs are not supported and fail with a clear message.

Shrink a file:

```bash
python -m pdf_toolkit secure compress scratch/both.pdf scratch/small.pdf
python -m pdf_toolkit secure compress scratch/both.pdf scratch/small-lossless.pdf --lossless
```

The command prints the before and after size. Only image-heavy PDFs shrink much; text-only files may barely change, and image downsampling is lossy.

Python:

```python
from pdf_toolkit import security

security.protect_pdf("scratch/invoice.pdf", "scratch/locked.pdf",
                     user_password="open-me", owner_password="different-owner", allow_copy=False)
security.get_permissions("scratch/locked.pdf", password="open-me")
security.compress_pdf("scratch/both.pdf", "scratch/small.pdf", image_dpi=120)   # returns a dict of sizes
```

## 7. OCR scanned pages

OCR turns page images into text. It needs the **Tesseract program and language data installed separately** from `pip` (see [environment-setup.md](environment-setup.md)). Check first:

```bash
python -m pdf_toolkit ocr check
```

If it reports that Tesseract is missing, the other commands in this section will fail with install instructions; everything else in the toolkit still works.

```bash
python -m pdf_toolkit ocr text       scan.pdf -o scan.txt
python -m pdf_toolkit ocr text       scan.pdf --pages 1 --lang eng --dpi 300
python -m pdf_toolkit ocr searchable scan.pdf scan-searchable.pdf
```

- `ocr searchable` writes a PDF that looks the same but has a hidden text layer, so `extract text` and search in a PDF reader work on it.
- `--lang` takes Tesseract language codes such as `eng` or `eng+deu`; each needs its language data installed.
- Clean-up (deskew, noise reduction, thresholding) runs by default; `--no-preprocess` skips it. If a result is poor, try a higher `--dpi`, a cleaner scan, or a different `--psm` (Tesseract page segmentation mode).
- **Printed text only.** Handwriting may be recognised badly or not at all, and there is no handwriting mode. Always read the output and correct it before relying on it.

Python:

```python
from pdf_toolkit import ocr

ocr.ocr_pdf("scan.pdf", lang="eng")                           # {1: "text of page 1", ...}
ocr.ocr_to_searchable_pdf("scan.pdf", "scan-searchable.pdf")
```

## 8. Extract fields from an invoice or receipt

```bash
python -m pdf_toolkit intelligence invoice scratch/invoice.pdf
python -m pdf_toolkit intelligence receipt receipt.pdf -o receipt.json
```

The output is JSON. Each field gives its `value`, the `rule` that matched, the `evidence` line it came from and a coarse `confidence`; fields that were not found are `null`. This is simple keyword-and-pattern matching, not an AI model, so:

- Check every value against the PDF. Unusual label wording, other languages, logos (which are images) and unusual number formats can all cause misses or errors.
- Dates such as `03/04/2026` are ambiguous; they are read as day/month by default, and `--month-first` switches that.
- Scanned PDFs fall back to OCR automatically (so they need Tesseract and inherit OCR mistakes); `--no-ocr` makes the command fail instead.
- Invoice line items are not parsed; use [table extraction](#2-pull-tables-out-of-a-pdf) for those.

Python:

```python
from pdf_toolkit import intelligence

result = intelligence.extract_invoice_from_pdf("scratch/invoice.pdf")
print(result["fields"]["total"])        # {"value": ..., "rule": ..., "evidence": ..., "confidence": ...}

fields = intelligence.extract_receipt_fields("CAFE\n2024-05-01\nTOTAL 8.37")
```

## 9. Handle errors in your own scripts

All toolkit errors derive from `PDFToolkitError`, so one `except` can catch them:

```python
from pdf_toolkit import extraction
from pdf_toolkit.exceptions import PDFEncryptedError, PDFToolkitError

try:
    text = extraction.extract_text("locked.pdf")
except PDFEncryptedError:
    text = extraction.extract_text("locked.pdf", password="the-password")
except PDFToolkitError as problem:        # corrupt file, bad page range, output exists, Tesseract missing...
    print("Could not read the PDF:", problem)
```

The other classes are `PDFFileError`, `PageRangeError`, `OutputExistsError`, `UnsupportedFeatureError` and `OCRUnavailableError`.

## 10. Optional: ask questions about PDFs

The optional `rag` command group is documented in [rag-guide.md](rag-guide.md). Nothing in the sections above needs it.

## Troubleshooting quick list

| Symptom | Likely cause and fix |
|---|---|
| `ModuleNotFoundError: No module named 'pdf_toolkit'` | `src` is not on the path. Set `PYTHONPATH=src` and run from the repository root |
| `error: ... is encrypted. Supply the correct password.` | Add `--password-env VAR` or `--ask-password` |
| `... already exists` | Choose a new output name or add `--overwrite` |
| Text extraction is empty | The PDF is a scan; use `ocr text` or `ocr searchable` |
| OCR commands report Tesseract missing | Install Tesseract and language data; run `ocr check` ([setup guide](environment-setup.md)) |
| `extract tables` finds nothing | The table has no drawn borders (try `--borderless`) or the PDF is a scan |
| DOCX looks wrong | Expected for complex layouts; see [section 5](#5-convert-a-pdf-to-another-format) |
