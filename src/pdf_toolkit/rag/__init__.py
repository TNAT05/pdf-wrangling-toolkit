"""Optional retrieval-augmented question answering over PDFs.

Pipeline: PDF text per page -> overlapping chunks -> semantic embeddings (local Ollama model)
-> persistent vector database (Chroma) -> retrieval -> grounded answer from a local Ollama
chat model, with PDF + page citations.

Nothing in the core toolkit imports this package, so the rest of ``pdf_toolkit`` works
without the RAG dependencies. Install them with ``pip install -r requirements-rag.txt`` and
read docs/rag-guide.md first (Ollama setup, privacy, limitations).
"""
from .chunking import (DEFAULT_CHUNK_OVERLAP, DEFAULT_CHUNK_SIZE, chunk_page_text, chunk_pdf)
from .embeddings import Embedder, embedder_from_spec
from .llm import INSUFFICIENT, LLM, build_prompt
from .models import Answer, Chunk, Citation, RetrievedChunk
from .ollama import (DEFAULT_CHAT_MODEL, DEFAULT_EMBED_MODEL, DEFAULT_OLLAMA_URL, OllamaClient,
                     OllamaEmbedder, OllamaLLM)
from .pipeline import (DEFAULT_MIN_SCORE, DEFAULT_TOP_K, IndexReport, RAGIndex, build_index)
from .store import BACKENDS, DEFAULT_BACKEND, VectorStore, create_store, open_store

__all__ = [
    "Answer", "Chunk", "Citation", "RetrievedChunk", "Embedder", "LLM", "OllamaClient",
    "OllamaEmbedder", "OllamaLLM", "VectorStore", "RAGIndex", "IndexReport", "build_index",
    "chunk_pdf", "chunk_page_text", "build_prompt", "embedder_from_spec", "create_store",
    "open_store", "INSUFFICIENT", "BACKENDS", "DEFAULT_BACKEND", "DEFAULT_CHUNK_SIZE",
    "DEFAULT_CHUNK_OVERLAP", "DEFAULT_TOP_K", "DEFAULT_MIN_SCORE", "DEFAULT_OLLAMA_URL",
    "DEFAULT_EMBED_MODEL", "DEFAULT_CHAT_MODEL",
]
