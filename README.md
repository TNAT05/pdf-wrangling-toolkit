# pdf-wrangling-toolkit

PDF Toolkit for the Data Wrangling Lab 3 assignment: a modular Python package for extracting, editing, generating, converting, securing and OCR-ing PDF files.

**Status:** Stage 3 (feature modules) implemented in `src/pdf_toolkit/`. No CLI/UI yet (Stage 4); only focused checks exist, not the full test plan (Stage 5).

## Setup

To set up Python 3.12, a `.venv` virtual environment, the packages in [`requirements.txt`](requirements.txt) and the Tesseract OCR engine, follow [docs/environment-setup.md](docs/environment-setup.md).

## Project plan

See [docs/project-plan.md](docs/project-plan.md) for the full staged plan, the recommended folder structure, the intended libraries and known limitations.

`.gitkeep` files remain only in folders that are still empty (`tests/samples/`).

## Features

See [docs/stage3-features.md](docs/stage3-features.md) for the feature map, short examples and limitations, and run `python examples/stage3_feature_tour.py` for a working tour.
