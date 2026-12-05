import fitz
import pytest

from app.core.pdf_extractor import PdfExtractionError, extract_pdf_pages


def make_pdf(*page_texts: str, **save_options) -> bytes:
    document = fitz.open()
    for text in page_texts:
        page = document.new_page()
        if text:
            page.insert_text((72, 72), text)
    data = document.tobytes(**save_options)
    document.close()
    return data


def test_extracts_text_from_normal_pdf():
    result = extract_pdf_pages(make_pdf("Refunds are available within 7 days."))
    assert result.total_pages == 1
    assert result.pages_with_text == 1
    assert result.pages[0].page_number == 1
    assert "Refunds are available within 7 days." in result.pages[0].text
    assert result.warning is None


def test_extracts_multi_page_pdf_with_original_page_numbers():
    result = extract_pdf_pages(make_pdf("First page text.", "Second page text."))
    assert [(page.page_number, page.text) for page in result.pages] == [
        (1, "First page text."),
        (2, "Second page text."),
    ]
    assert result.total_pages == 2
    assert result.pages_with_text == 2


def test_blank_pdf_returns_clear_no_text_error():
    with pytest.raises(PdfExtractionError, match="may be blank or scanned; OCR is not available") as exc_info:
        extract_pdf_pages(make_pdf(""))
    assert exc_info.value.code == "no_extractable_text"


def test_blank_or_scanned_pdf_reports_ocr_unavailable():
    document = fitz.open()
    page = document.new_page()
    # An image-only page simulates a scan: PyMuPDF finds no text layer and OCR
    # must not be implied or attempted by this local extractor.
    samples = bytes([255]) * (32 * 32 * 3)
    image = fitz.Pixmap(fitz.csRGB, 32, 32, samples, False)
    page.insert_image(page.rect, pixmap=image)
    scanned_pdf = document.tobytes()
    document.close()
    with pytest.raises(PdfExtractionError, match="may be blank or scanned; OCR is not available") as exc_info:
        extract_pdf_pages(scanned_pdf)
    assert exc_info.value.code == "no_extractable_text"


def test_invalid_file_is_rejected():
    with pytest.raises(PdfExtractionError, match="not a valid PDF") as exc_info:
        extract_pdf_pages(b"this is not a PDF")
    assert exc_info.value.code == "invalid_pdf"


def test_corrupted_pdf_is_rejected():
    with pytest.raises(PdfExtractionError, match="corrupted or could not be opened") as exc_info:
        extract_pdf_pages(b"%PDF-1.7\nnot a valid PDF structure")
    assert exc_info.value.code == "corrupted_pdf"


def test_empty_file_is_rejected():
    with pytest.raises(PdfExtractionError, match="file is empty") as exc_info:
        extract_pdf_pages(b"")
    assert exc_info.value.code == "empty_file"


def test_password_protected_pdf_is_rejected():
    protected = make_pdf(
        "Secret content.",
        encryption=fitz.PDF_ENCRYPT_AES_256,
        user_pw="reader-password",
        owner_pw="owner-password",
    )
    with pytest.raises(PdfExtractionError, match="password-protected") as exc_info:
        extract_pdf_pages(protected)
    assert exc_info.value.code == "password_protected_pdf"


def test_pdf_size_limit_is_enforced():
    pdf_data = make_pdf("Text")
    with pytest.raises(PdfExtractionError, match="maximum allowed size") as exc_info:
        extract_pdf_pages(pdf_data, max_bytes=len(pdf_data) - 1)
    assert exc_info.value.code == "file_too_large"


def test_mixed_text_and_blank_pages_warns_without_losing_page_numbers():
    result = extract_pdf_pages(make_pdf("Page one text.", ""))
    assert result.pages_with_text == 1
    assert [page.page_number for page in result.pages] == [1, 2]
    assert "1 of 2 pages" in result.warning
