"""Local, page-aware text extraction for PDF reference documents."""

from dataclasses import dataclass
from typing import List, Optional

import fitz


MAX_PDF_BYTES = 10 * 1024 * 1024


class PdfExtractionError(ValueError):
    """A user-correctable PDF input or extraction failure."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class PDFPageText:
    page_number: int
    text: str


@dataclass(frozen=True)
class PDFExtractionResult:
    pages: List[PDFPageText]
    total_pages: int
    pages_with_text: int
    warning: Optional[str] = None


def extract_pdf_pages(data: bytes, max_bytes: int = MAX_PDF_BYTES) -> PDFExtractionResult:
    """Extract text from each PDF page while retaining its 1-based page number.

    PyMuPDF is used locally. OCR is intentionally not attempted. When no page
    contains extractable text, the error explains that the file may be scanned
    and that OCR is unavailable.
    """
    if not isinstance(data, bytes) or not data:
        raise PdfExtractionError("empty_file", "The uploaded PDF file is empty.")
    if len(data) > max_bytes:
        raise PdfExtractionError(
            "file_too_large",
            f"The PDF exceeds the maximum allowed size of {max_bytes // (1024 * 1024)} MiB.",
        )
    if b"%PDF-" not in data[:1024]:
        raise PdfExtractionError("invalid_pdf", "The uploaded file is not a valid PDF.")

    try:
        document = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise PdfExtractionError("corrupted_pdf", "The PDF is corrupted or could not be opened.") from exc

    try:
        if document.needs_pass:
            raise PdfExtractionError(
                "password_protected_pdf",
                "The PDF is password-protected. Remove the password before uploading it.",
            )
        if document.page_count == 0:
            raise PdfExtractionError("no_pages", "The PDF contains no pages.")

        pages = [
            PDFPageText(page_number=index + 1, text=document.load_page(index).get_text("text").strip())
            for index in range(document.page_count)
        ]
    except PdfExtractionError:
        raise
    except Exception as exc:
        raise PdfExtractionError("corrupted_pdf", "The PDF could not be read completely.") from exc
    finally:
        document.close()

    pages_with_text = sum(bool(page.text) for page in pages)
    if pages_with_text == 0:
        raise PdfExtractionError(
            "no_extractable_text",
            "No selectable text was found. The PDF may be blank or scanned; OCR is not available.",
        )

    warning = None
    if pages_with_text < len(pages):
        warning = (
            f"Text was extracted from {pages_with_text} of {len(pages)} pages. "
            "Other pages may be blank or scanned; OCR is not available."
        )
    return PDFExtractionResult(
        pages=pages,
        total_pages=len(pages),
        pages_with_text=pages_with_text,
        warning=warning,
    )
