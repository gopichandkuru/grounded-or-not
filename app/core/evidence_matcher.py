import re
from dataclasses import dataclass
from datetime import date
from typing import List, Optional, Tuple

from .text_utils import normalize, tokens


STOP_WORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "to", "of", "in", "on", "for", "and", "or", "with", "by", "from",
    "that", "this", "it", "can", "could", "may", "might", "will", "would",
    "each", "within", "per",
}
NEGATION_RE = re.compile(r"\b(?:not|never|no|cannot|can't|without|neither|\w+n['’]t)\b", re.I)
ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
SLASH_DATE_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
MONTH_DATE_RE = re.compile(
    r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|"
    r"Dec(?:ember)?)\.?\s+\d{1,2}(?:st|nd|rd|th)?[,]?\s+\d{4}\b|"
    r"\b\d{1,2}(?:st|nd|rd|th)?\s+(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|"
    r"Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|"
    r"Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?[,]?\s+\d{4}\b", re.I
)
NUMBER_RE = re.compile(r"(?<![\w.])\d+(?:\.\d+)?%?(?![\w.])")
MONTHS = {
    name.lower(): index
    for index, names in enumerate((
        ("jan", "january"), ("feb", "february"), ("mar", "march"),
        ("apr", "april"), ("may",), ("jun", "june"), ("jul", "july"),
        ("aug", "august"), ("sep", "sept", "september"),
        ("oct", "october"), ("nov", "november"), ("dec", "december"),
    ), start=1)
    for name in names
}


@dataclass(frozen=True)
class EvidenceAnalysis:
    evidence: List[str]
    score: float
    conflict: Optional[str] = None


def _canonical_date(year: int, month: int, day: int) -> Optional[str]:
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def _dates(text: str) -> Tuple[set, str]:
    """Return normalized full dates and text with those dates masked."""
    found = set()
    masked = text
    for match in ISO_DATE_RE.finditer(text):
        canonical = _canonical_date(*(int(part) for part in match.groups()))
        if canonical:
            found.add(canonical)
    for match in SLASH_DATE_RE.finditer(text):
        month, day, year = (int(part) for part in match.groups())
        canonical = _canonical_date(year, month, day)
        if canonical:
            found.add(canonical)
    for match in MONTH_DATE_RE.finditer(text):
        raw = re.sub(r"(\d)(?:st|nd|rd|th)\b", r"\1", match.group(0), flags=re.I)
        raw = raw.replace(",", "").replace(".", "")
        parts = raw.split()
        if parts[0].isdigit():
            day, month_name, year = int(parts[0]), parts[1].lower(), int(parts[2])
        else:
            month_name, day, year = parts[0].lower(), int(parts[1]), int(parts[2])
        canonical = _canonical_date(year, MONTHS.get(month_name[:4], MONTHS.get(month_name[:3], 0)), day)
        if canonical:
            found.add(canonical)
    masked = ISO_DATE_RE.sub(" ", masked)
    masked = SLASH_DATE_RE.sub(" ", masked)
    masked = MONTH_DATE_RE.sub(" ", masked)
    return found, masked


def _numbers(text: str) -> set:
    dates, without_dates = _dates(text)
    del dates
    return {match.group(0).rstrip("%") for match in NUMBER_RE.finditer(without_dates)}


def _has_negation(text: str) -> bool:
    return bool(NEGATION_RE.search(text.lower().replace("’", "'")))


def _content_tokens(text: str) -> set:
    dates, without_dates = _dates(text)
    content = tokens(without_dates) - STOP_WORDS
    # Treat equivalent full-date formats (for example, "March 5, 2025" and
    # "2025-03-05") as the same fact during lexical relevance scoring.
    content.update(f"date:{value}" for value in dates)
    return content


def sentence_similarity(claim: str, sentence: str) -> float:
    """Score lexical relevance, balancing claim coverage and evidence precision."""
    claim_tokens = _content_tokens(claim)
    evidence_tokens = _content_tokens(sentence)
    if not claim_tokens or not evidence_tokens:
        return 0.0
    overlap = len(claim_tokens & evidence_tokens)
    coverage = overlap / len(claim_tokens)
    precision = overlap / len(evidence_tokens)
    return 0.75 * coverage + 0.25 * precision


def analyze_evidence(claim: str, reference_sentences: List[str], threshold: float = 0.55) -> EvidenceAnalysis:
    """Rank evidence and expose explicit number, date, and polarity conflicts."""
    claim_numbers = _numbers(claim)
    claim_dates, _ = _dates(claim)
    claim_negative = _has_negation(claim)
    ranked = []

    for sentence in reference_sentences:
        score = sentence_similarity(claim, sentence)
        sentence_numbers = _numbers(sentence)
        sentence_dates, _ = _dates(sentence)
        conflicts = []
        if claim_numbers and not claim_numbers.issubset(sentence_numbers):
            conflicts.append("numeric detail")
        if claim_dates and not claim_dates.issubset(sentence_dates):
            conflicts.append("date")
        if claim_negative != _has_negation(sentence):
            conflicts.append("negation")
        ranked.append((score, sentence, conflicts))

    ranked.sort(key=lambda item: item[0], reverse=True)
    if not ranked:
        return EvidenceAnalysis([], 0.0)

    best_score, best_sentence, conflicts = ranked[0]
    conflict = ", ".join(conflicts) if conflicts else None
    if best_score >= threshold:
        evidence = [sentence for score, sentence, other_conflicts in ranked[:3]
                    if score >= threshold and not other_conflicts]
        # A contrary sentence is valuable evidence for explaining why the claim
        # was not supported, even though it must not count as supporting evidence.
        if conflict and not evidence:
            evidence = [best_sentence]
        return EvidenceAnalysis(evidence, best_score, conflict)

    # Keep the closest candidate visible when it plausibly concerns the claim.
    if conflict and best_score >= threshold * 0.65:
        return EvidenceAnalysis([best_sentence], best_score, conflict)
    if best_score >= threshold * 0.65:
        return EvidenceAnalysis([best_sentence], best_score)
    return EvidenceAnalysis([], best_score)


def find_evidence(claim: str, reference_sentences: List[str], threshold: float = 0.55) -> Tuple[List[str], float]:
    """Backward-compatible evidence lookup used by existing callers."""
    result = analyze_evidence(claim, reference_sentences, threshold)
    return result.evidence, result.score
