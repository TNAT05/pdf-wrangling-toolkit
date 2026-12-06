# Test plan (Stage 5)

This plan explains what the pytest suite covers, how to run it, and what it deliberately does **not** claim. It tests the features that exist today (Stages 3, 4 and 6): the modules in `src/pdf_toolkit/` the command-line interface in `cli.py`, and the optional local RAG module (`tests/test_rag`, 65 tests, 5 of which need a real Ollama; behaviour and limits are in [rag-guide.md](rag-guide.md)). There is no Streamlit UI, so it is not tested.

## 1. How to run

```bash
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt     # adds pytest
python -m pytest                                  # whole suite
python -m pytest tests/test_pages                 # one feature group
python -m pytest -k encrypted                     # tests whose name matches a word
python -m pytest -rs                              # also list why tests were skipped
```

`pytest.ini` sets `testpaths = tests`, puts `src/` on the import path (so no install step or `PYTHONPATH` is needed) and prints a summary of skipped/xfailed tests (`-ra`).

Last full run after the RAG upgrade (Linux, Python 3.13, ChromaDB installed, **no Tesseract and no Ollama**): **302 passed, 14 skipped, 1 xfailed, about 24 s**; the skips are 9 Tesseract tests and 5 real-Ollama tests. Without ChromaDB as well: 284 passed, 32 skipped (the Chroma-backed RAG cases skip). The earlier Stage 7 run with Tesseract installed was 291 passed, 1 xfailed, 0 skipped before this change. Both the Tesseract and the real-Ollama tests still need a run on a machine that has them. Versions are unpinned, so results can shift slightly when libraries update.

### Running the OCR integration tests

Nine tests call the real Tesseract engine and are **skipped automatically** when the `tesseract` executable or its `eng` language data is missing (the skip reason says so). To run them, install Tesseract as described in [environment-setup.md](environment-setup.md) (`sudo apt install tesseract-ocr`, `brew install tesseract`, or the UB Mannheim installer on Windows), confirm with `python -m pdf_toolkit ocr check`, then run `python -m pytest tests/test_ocr tests/test_cli tests/test_intelligence -rs` and check that nothing is skipped. All other OCR tests (preprocessing, error handling, option passing with a faked engine) run without Tesseract.

## 2. Test data: generated, never committed

No binary PDFs are stored in the repository. Fixtures in `tests/conftest.py` build small synthetic files (invented text, license-safe) inside pytest's `tmp_path`, so tests are reproducible, never touch repository files and use no machine-specific paths.

| Fixture | Built with | Contents |
|---|---|---|
| `text_pdf` | PyMuPDF | 3 pages, URL link, highlight + comment, bookmarks, metadata, a filled rectangle |
| `multipage_pdf` | ReportLab | 5 pages, each with a unique `MARKERn` word so edits can be verified by content |
| `mixed_size_pdf` | ReportLab | two pages of different sizes (200x300 and 400x200 pt) |
| `table_pdf` | ReportLab | one ruled table (header + 2 rows) |
| `links_pdf` | ReportLab | an external URL link and an internal go-to link |
| `image_pdf` | ReportLab | text plus two embedded PNGs (80x60 and 8x8 px) |
| `form_pdf` | PyMuPDF | AcroForm text field and checkbox |
| `scanned_pdf` | PyMuPDF + Pillow | image-only page of printed text, slightly skewed (for OCR) |
| `blank_pdf`, `no_metadata_pdf` | PyMuPDF | no text at all; empty metadata |
| `encrypted_pdf` | PyMuPDF | AES-256, user password `open-sesame`, owner password `owner-secret` |
| `corrupt_pdf`, `not_a_pdf`, `empty_file` | raw bytes | truncated PDF header, plain text with `.pdf` name, 0-byte file |

Tests that need other files (reports, invoices, watermarks, split outputs) generate them with the toolkit itself or with Pillow.

## 3. Coverage by feature group

Status: **Full** = implemented and tested including error paths; **Partial** = works within documented limits, tests cover those limits; **Unsupported** = deliberately absent, tested only as "fails clearly" or not at all.

| Group | Test file | Status | What is checked |
|---|---|---|---|
| Extraction | `test_extraction` | Full (tables: Partial) | Text per page/whole doc and all page-selection forms; first/last page; links (URI and go-to), plain-text URLs, de-duplication; metadata with missing values as `None`; bookmarks and levels; annotations with page filter; word boxes inside the page; drawings; embedded images (names, `min_size`, no overwrite); encrypted, corrupt, empty and non-PDF inputs |
| Tables | `test_extraction`, `test_conversion` | Partial | Ruled tables, header on/off, no-table result; `--borderless` word-position engine and `--merge-continued` covered in `test_borderless_tables.py` on generated PDFs (heuristic; real-document behaviour checked manually) |
| Page editing | `test_pages` | Full | Page counts **and** page content (`MARKERn`) after extract, remove, blank, insert, split, rotate, merge, combine, crop; first/last/out-of-range positions; per-page sizes preserved; rotation accumulates; crop hides content but does not remove it; invalid ranges write no output; encrypted inputs with and without passwords |
| Generation | `test_generation` | Full | Report (title, metadata, page sizes, multi-page flow, escaping); invoice Decimal arithmetic and rounding, content, currencies; text and image watermarks (positions, page subsets, source unchanged); output safety |
| Conversion | `test_conversion` | Full (DOCX: Partial) | TXT, HTML, PNG/JPEG, XLSX, CSV: file exists and content or structure is valid (section count, page numbering, valid image size, sheet names, row values); DOCX is checked as a valid container containing the expected text only; invalid options and safety checks |
| Security | `test_security` | Full | AES-256 encryption, right/wrong/empty/case-changed passwords, owner vs user rights, each permission flag stored in the file, same-password caveat, decrypt round trip, re-protecting, source untouched |
| Forms | `test_security` | Partial | AcroForm text/checkbox fields: list, fill (including non-ASCII), re-fill, flatten, unknown field names, non-form PDFs, encrypted forms. XFA and flat "print and fill" forms are **Unsupported** (checked to fail with a clear error) |
| Compression | `test_security` | Full | Result keys, sizes match files, text preserved, images still present, errors. No assertion on compression ratio for text-only PDFs (it may not shrink) |
| OCR | `test_ocr` | Partial | Preprocessing (binarize, deskew limits, upscaling, options); engine availability errors with install help; page mapping and option passing with a faked engine; real-Tesseract tests when installed. **Handwriting is Unsupported**: only checked that docs say so, there is no handwriting API, and that a scribble input does not crash. No accuracy is asserted for handwriting |
| Document intelligence | `test_intelligence` | Partial (rule-based) | Amount parsing in several locales, date formats and ambiguity flags, currency, receipt and invoice fields with evidence/confidence, `None` for unmatched fields, scanned fallback (OCR if available), error handling |
| CLI | `test_cli` | Full | Help for every command and caveat text; page-range, crop, secure, JSON validation (exit 2); missing/corrupt/encrypted inputs (exit 2 or 1); representative commands for every group (exit 0); dispatch with parsed arguments; passwords never echoed; `python -m pdf_toolkit` entry point |
| Optional RAG | `test_rag` | Partial | Chunking, page/source metadata through embed, store, retrieve and cite, index persistence (NumPy and Chroma stores), explicit re-index rules, paraphrased-question retrieval with a fake concept embedder, abstention and citation checking with a fake LLM, and the Ollama client and CLI against a fake local HTTP server. `test_ollama_integration.py` (5 tests) uses a real Ollama and installed models and is skipped otherwise; it has **not been run yet** in the environment that produced these notes; details in [rag-guide.md](rag-guide.md) |

## 4. What the tests deliberately avoid

- Exact PDF bytes, timestamps, creator strings, file sizes, compression ratios or library error wording. Error tests match the toolkit's own messages (for example "not found", "multiple of 90"), which are part of its interface.
- Pixel-perfect conversion output; only existence, structure and expected text.
- Claims that every PDF reader enforces copy/print/modify limits. Tests inspect the permission flags **stored in the file** and the toolkit's own password handling. `PERMISSION_NOTE` and the CLI help repeat this caveat.
- Handwriting OCR accuracy, and exact OCR text beyond a few clearly printed words.

## 5. Known limitations and gaps

| Item | Type | Detail |
|---|---|---|
| Invoice date and due date on the same line | Heuristic limitation (xfail) | `extract_invoice_fields("Invoice Date: 2024-01-10   Due Date: 2024-02-09")` returns `invoice_date = None` and `due_date = 2024-01-10`. The test `test_invoice_and_due_date_on_one_line` is marked `xfail(strict=True)`, so it will start failing loudly once the heuristic is improved and the marker can be removed |
| Invoice number without a digit | Design choice | An id like `ABCDEF` is not detected (a digit is required); tested as current behaviour |
| `convert csv/excel` with `header=False` | Quirk | The written file begins with a `0,1,...` column-label line before the data rows; tests only check that the data rows are present |
| Scanned receipts/invoices | Partial | OCR results depend on scan quality; tests use one clean synthetic scan |
| XFA forms, digital signatures, redaction, handwriting OCR, Streamlit UI | Not implemented | Not tested; nothing is claimed |
| Cross-platform runs | Not covered | Run on Linux only in this stage; Windows/macOS runs are the user's to confirm |
| Code-coverage percentage | Not measured | `pytest-cov` is not a dependency yet |
| Real-world PDFs | Not covered | Only small synthetic files; scanned pages, odd fonts and huge files are untested |

## 6. Defect fixed while writing the tests

`pdf_to_docx(encrypted.pdf, ..., password="correct")` was meant to raise `UnsupportedFeatureError` ("Decrypt the PDF first"), but the check used `doc.is_encrypted`, which turns `False` after PyMuPDF authenticates. Users therefore got a raw "Require password" error from pdf2docx. `src/pdf_toolkit/conversion/docx.py` now checks `doc.is_encrypted or doc.needs_pass`; `test_docx_structure_and_errors` covers it.
