from datetime import datetime, timezone

import pymupdf
import pytest

from app.reporting import build_pdf_report


REPORT = {
    "summary": {
        "total_claims": 1,
        "supported": 1,
        "unsupported": 0,
        "partially_supported": 0,
        "uncertain": 0,
    },
    "results": [{
        "claim": "Refunds are available within 7 days.",
        "verdict": "supported",
        "explanation": "The cited source strongly supports the claim.",
        "evidence": ["Refunds are available within 7 days."],
        "evidence_pages": [2],
        "confidence": 0.95,
    }],
}


def extract_report_text(pdf_bytes):
    document = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        return "\n".join(page.get_text() for page in document), document.page_count
    finally:
        document.close()


def test_pdf_report_contains_summary_claim_evidence_page_and_limits():
    pdf_bytes = build_pdf_report(
        REPORT,
        "reference.pdf",
        generated_at=datetime(2026, 12, 5, 10, 30, tzinfo=timezone.utc),
    )
    text, page_count = extract_report_text(pdf_bytes)
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) < 100_000
    assert page_count >= 1
    assert "Grounded or Not" in text
    assert "2026-12-05" in text
    assert "reference.pdf" in text
    assert "Total claims: 1" in text
    assert "Supported: 1" in text
    assert "Claim 1" in text
    assert "Refunds are available within 7 days." in text
    assert "PDF page 2" in text
    assert "not a calibrated probability" in text
    assert "not OCR-processed" in text


def test_pdf_report_handles_empty_results():
    pdf_bytes = build_pdf_report({"summary": {}, "results": []}, "notes.txt")
    text, page_count = extract_report_text(pdf_bytes)
    assert page_count == 1
    assert "No candidate claims were detected." in text


def test_text_reference_report_does_not_invent_pdf_pages():
    report = {
        "summary": {"total_claims": 1},
        "results": [{
            "claim": "Refunds are available within 7 days.",
            "verdict": "supported",
            "explanation": "The reference supports the claim.",
            "evidence": ["Refunds are available within 7 days."],
            "confidence": 0.95,
        }],
    }
    text, _ = extract_report_text(build_pdf_report(report, "reference.txt"))
    assert "reference.txt" in text
    assert "Refunds are available within 7 days." in text
    assert "PDF page" not in text


def test_pdf_report_paginates_long_claims_and_evidence():
    long_text = "Evidence sentence " * 1800
    report = {
        "summary": {"total_claims": 1},
        "results": [{
            "claim": long_text,
            "verdict": "uncertain",
            "explanation": "Review this extended claim.",
            "evidence": [long_text],
            "evidence_pages": [7],
            "confidence": 0.4,
        }],
    }
    pdf_bytes = build_pdf_report(report, "long-reference.pdf")
    text, page_count = extract_report_text(pdf_bytes)
    assert page_count > 1
    assert "PDF page 7" in text


def test_pdf_report_uses_unicode_font_for_non_latin_content():
    report = {
        "summary": {"total_claims": 1},
        "results": [{
            "claim": "政策は2025年3月5日に開始します。",
            "verdict": "supported",
            "explanation": "参照文書と一致します。",
            "evidence": ["政策は2025年3月5日に開始します。"],
            "confidence": 1.0,
        }],
    }
    text, _ = extract_report_text(build_pdf_report(report, "参照資料.pdf"))
    assert "政策は2025年3月5日に開始します。" in text
    assert "参照資料.pdf" in text


@pytest.mark.parametrize("report,reference_name", [(None, "ref.txt"), ({}, " ")])
def test_pdf_report_rejects_invalid_inputs(report, reference_name):
    with pytest.raises(ValueError):
        build_pdf_report(report, reference_name)
