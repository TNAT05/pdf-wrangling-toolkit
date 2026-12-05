"""Optional retrieval-augmented question answering over PDFs (Stage 6).

Nothing in the core toolkit imports this package, so the rest of ``pdf_toolkit`` works
without the RAG dependencies. Install them with ``pip install -r requirements-rag.txt``
and read docs/rag-guide.md first (privacy, limitations).
"""
from .chunking import (DEFAULT_CHUNK_OVERLAP, DEFAULT_CHUNK_SIZE, chunk_page_text, chunk_pdf)
from .embeddings import Embedder, HashingEmbedder
from .llm import LLM, OllamaLLM, build_prompt, extractive_answer
from .models import Answer, Chunk, Citation, RetrievedChunk
from .pipeline import (DEFAULT_MIN_SCORE, DEFAULT_TOP_K, IndexReport, RAGIndex, build_index)
from .store import VectorStore

__all__ = [
    "Answer", "Chunk", "Citation", "RetrievedChunk", "Embedder", "HashingEmbedder", "LLM", "OllamaLLM",
    "VectorStore", "RAGIndex", "IndexReport", "build_index", "chunk_pdf", "chunk_page_text",
    "build_prompt", "extractive_answer", "DEFAULT_CHUNK_SIZE", "DEFAULT_CHUNK_OVERLAP",
    "DEFAULT_TOP_K", "DEFAULT_MIN_SCORE",
]
