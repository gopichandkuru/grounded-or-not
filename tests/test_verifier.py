import json
from pathlib import Path

import pytest

from app.core.claim_extractor import extract_claims
from app.core.verifier import VerificationInputError, verify_answer


REFERENCE = (
    "Customers can request a refund within 7 days of purchase. "
    "Approved refunds are processed within 5 business days."
)


def _first_result(reference: str, answer: str):
    report = verify_answer(reference, answer)
    assert report.total_claims == 1
    return report.results[0]


def test_supported_claim_has_exact_reference_evidence():
    result = _first_result(
        REFERENCE,
        "Customers can request a refund within 7 days of purchase.",
    )
    assert result.verdict == "supported"
    assert result.evidence == ["Customers can request a refund within 7 days of purchase."]


def test_unsupported_claim_has_no_fabricated_evidence():
    result = _first_result(
        "The library allows each student to borrow 3 books.",
        "Rainfall patterns control magnetic resonance.",
    )
    assert result.verdict == "unsupported"
    assert result.evidence == []
    assert "No sufficiently relevant" in result.explanation


def test_partially_supported_claim_cites_relevant_sentence():
    reference = "The library allows each student to borrow 3 books."
    result = _first_result(
        reference,
        "The library allows each student to borrow 3 rare books during summer.",
    )
    assert result.verdict == "partially_supported"
    assert result.evidence == [reference]


def test_uncertain_claim_cites_weak_candidate():
    reference = "Refunds are available."
    result = _first_result(
        reference,
        "Refunds are available for pets Tuesday for international card holders and members.",
    )
    assert result.verdict == "uncertain"
    assert result.evidence == [reference]


@pytest.mark.parametrize("reference,answer", [("", "A claim."), ("   ", "A claim.")])
def test_empty_reference_rejected(reference, answer):
    with pytest.raises(VerificationInputError, match="Reference document"):
        verify_answer(reference, answer)


@pytest.mark.parametrize("answer", ["", "   ", "\n\t"])
def test_empty_answer_rejected(answer):
    with pytest.raises(VerificationInputError, match="AI answer"):
        verify_answer(REFERENCE, answer)


@pytest.mark.parametrize("reference,answer,threshold", [
    (None, "A claim.", 0.55),
    (REFERENCE, None, 0.55),
    (REFERENCE, "A claim.", -0.1),
    (REFERENCE, "A claim.", 1.5),
    (REFERENCE, "A claim.", "0.5"),
    (REFERENCE, "A claim.", True),
    (REFERENCE, "A claim.", None),
])
def test_invalid_inputs_rejected(reference, answer, threshold):
    with pytest.raises(VerificationInputError):
        verify_answer(reference, answer, threshold)


def test_wrong_number_is_unsupported_and_cites_conflicting_evidence():
    reference = "Customers can request a refund within 7 days of purchase."
    result = _first_result(reference, "Customers can request a refund within 30 days.")
    assert result.verdict == "unsupported"
    assert result.evidence == [reference]
    assert "numeric detail" in result.explanation


def test_equivalent_full_date_formats_are_supported():
    reference = "The policy starts on March 5, 2025."
    result = _first_result(reference, "The policy starts on 2025-03-05.")
    assert result.verdict == "supported"
    assert result.evidence == [reference]


def test_date_mismatch_is_unsupported_and_cites_conflicting_evidence():
    reference = "The policy starts on March 5, 2025."
    result = _first_result(reference, "The policy starts on March 6, 2025.")
    assert result.verdict == "unsupported"
    assert result.evidence == [reference]
    assert "date" in result.explanation


def test_negation_conflict_is_unsupported_and_cites_reference():
    reference = "Refunds are available within 7 days."
    result = _first_result(reference, "Refunds are not available within 7 days.")
    assert result.verdict == "unsupported"
    assert result.evidence == [reference]
    assert "negation" in result.explanation


def test_leading_year_and_numbered_numeric_claim_are_preserved():
    assert extract_claims("2024 was the launch year.\n1. Revenue grew by 12%.") == [
        "2024 was the launch year.",
        "Revenue grew by 12%.",
    ]


def test_pdf_evidence_retains_its_original_source_page():
    reference = "Customers can request a refund within 7 days of purchase."
    report = verify_answer(
        reference,
        "Customers can request a refund within 7 days of purchase.",
        reference_pages=[(4, reference)],
    )
    assert report.results[0].evidence == [reference]
    assert report.results[0].evidence_pages == [4]
    assert report.to_dict()["results"][0]["evidence_pages"] == [4]


def test_text_report_does_not_invent_page_references():
    result = _first_result(
        "Customers can request a refund within 7 days of purchase.",
        "Customers can request a refund within 7 days of purchase.",
    )
    assert result.evidence_pages == []
    assert "evidence_pages" not in result.to_dict()


@pytest.mark.parametrize("case", json.loads(
    (Path(__file__).resolve().parents[1] / "examples" / "demo_cases.json").read_text(encoding="utf-8")
), ids=lambda case: case["name"])
def test_original_demo_cases(case):
    expected = {
        "Supported": ["supported"],
        "Unsupported": ["unsupported"],
        "Mixed": ["supported", "unsupported"],
    }
    report = verify_answer(case["reference"], case["answer"])
    assert [result.verdict for result in report.results] == expected[case["name"]]
    assert report.total_claims == len(expected[case["name"]])
    if case["name"] == "Supported":
        assert report.results[0].evidence == [case["reference"]]
    if case["name"] == "Unsupported":
        assert report.results[0].evidence == [case["reference"]]
    if case["name"] == "Mixed":
        assert report.results[0].evidence == [case["reference"]]
        assert report.results[1].evidence == []
