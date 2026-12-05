from typing import List, Optional, Sequence, Tuple

from .claim_extractor import extract_claims
from .evidence_matcher import analyze_evidence
from .models import ClaimResult, VerificationReport
from .text_utils import split_sentences


class VerificationInputError(ValueError):
    pass


def verify_answer(
    reference: str,
    answer: str,
    threshold: float = 0.55,
    reference_pages: Optional[Sequence[Tuple[int, str]]] = None,
) -> VerificationReport:
    if not isinstance(reference, str) or not reference.strip():
        raise VerificationInputError("Reference document must not be empty.")
    if not isinstance(answer, str) or not answer.strip():
        raise VerificationInputError("AI answer must not be empty.")
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not 0.0 <= threshold <= 1.0:
        raise VerificationInputError("Threshold must be a number between 0 and 1.")

    claims = extract_claims(answer)
    page_by_sentence = {}
    if reference_pages is None:
        reference_sentences = split_sentences(reference)
    else:
        reference_sentences = []
        for page_number, page_text in reference_pages:
            for sentence in split_sentences(page_text):
                reference_sentences.append(sentence)
                # If the same sentence appears more than once, cite the first
                # actual page where it occurs; never synthesize a page number.
                page_by_sentence.setdefault(sentence, page_number)
    results: List[ClaimResult] = []

    for claim in claims:
        match = analyze_evidence(claim, reference_sentences, float(threshold))
        score = match.score
        if match.conflict:
            verdict = "unsupported"
            explanation = (
                f"The closest reference evidence conflicts with the claim's {match.conflict}. "
                "Review the cited sentence; the conflict is a heuristic and may need human judgment."
            )
        elif match.evidence and score >= 0.80:
            verdict = "supported"
            explanation = "The cited reference sentence strongly overlaps with this claim and has no detected key-detail conflict."
        elif match.evidence and score >= threshold:
            verdict = "partially_supported"
            explanation = "The cited reference sentence is relevant, but its overlap does not establish every detail of this claim."
        elif match.evidence:
            verdict = "uncertain"
            explanation = "The cited sentence is a weak possible match. Human review is recommended."
        else:
            verdict = "unsupported"
            explanation = "No sufficiently relevant reference evidence was found for this claim."

        results.append(ClaimResult(
            claim=claim,
            verdict=verdict,
            evidence=match.evidence,
            explanation=explanation,
            confidence=round(min(score, 1.0), 3),
            evidence_pages=[page_by_sentence[sentence] for sentence in match.evidence
                            if sentence in page_by_sentence],
        ))

    counts = {
        verdict: sum(result.verdict == verdict for result in results)
        for verdict in ("supported", "unsupported", "partially_supported", "uncertain")
    }
    return VerificationReport(
        results=results,
        total_claims=len(results),
        supported=counts["supported"],
        unsupported=counts["unsupported"],
        partially_supported=counts["partially_supported"],
        uncertain=counts["uncertain"],
    )
