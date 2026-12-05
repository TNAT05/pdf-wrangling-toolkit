"""Read content out of PDFs."""
from .annotations import extract_annotations
from .images import extract_images
from .layout import extract_drawings, extract_text_blocks, extract_word_boxes
from .links import extract_links, extract_urls
from .metadata import extract_metadata
from .navigation import extract_toc
from .tables import extract_tables
from .text import extract_text, extract_text_per_page

__all__ = [
    "extract_annotations", "extract_images", "extract_drawings", "extract_text_blocks",
    "extract_word_boxes", "extract_links", "extract_urls", "extract_metadata",
    "extract_toc", "extract_tables", "extract_text", "extract_text_per_page",
]
