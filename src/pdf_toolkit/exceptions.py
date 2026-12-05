"""Project-specific exceptions so callers never see raw library errors."""


class PDFToolkitError(Exception):
    """Base class for all toolkit errors."""


class PDFFileError(PDFToolkitError):
    """The input file is missing, not a file, or not a readable PDF."""


class PDFEncryptedError(PDFToolkitError):
    """The PDF is encrypted and no (or a wrong) password was supplied."""


class PageRangeError(PDFToolkitError):
    """A page selection is malformed or outside the document."""


class OutputExistsError(PDFToolkitError):
    """The output path exists and overwrite was not requested."""


class OCRUnavailableError(PDFToolkitError):
    """The Tesseract executable (or a language pack) is not available."""


class UnsupportedFeatureError(PDFToolkitError):
    """The PDF lacks the feature needed (e.g. no form fields) or it is unsupported."""


class RAGError(PDFToolkitError):
    """Base class for errors in the optional ``pdf_toolkit.rag`` package."""


class RAGDependencyError(RAGError):
    """An optional RAG dependency (or provider) is not installed or not configured."""


class RAGIndexError(RAGError):
    """The RAG index is missing, corrupt, incompatible or would be overwritten."""
