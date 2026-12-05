import re
from typing import List

from .text_utils import split_sentences


# Remove only recognizable list markers. A bare leading number is claim content:
# for example, "2024 was the launch year" must retain its year.
LIST_MARKER_RE = re.compile(r"^(?:[-*•]\s+|\d{1,3}[.)]\s+)")


def extract_claims(answer: str) -> List[str]:
    """Return sentence-level candidate claims from an answer.

    This is intentionally transparent and does not claim full semantic or atomic
    claim decomposition. Bullets, numbered lists, and semicolon-separated
    statements are handled while preserving numbers in the statement itself.
    """
    if not answer or not answer.strip():
        return []

    claims: List[str] = []
    for raw_line in answer.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw_line.strip()
        if not line:
            continue
        line = LIST_MARKER_RE.sub("", line, count=1).strip()
        # Semicolons commonly separate independent claims and are safer
        # boundaries than splitting on conjunctions, which can change meaning.
        for segment in re.split(r"\s*;\s*", line):
            claims.extend(split_sentences(segment))

    return [claim for claim in claims if claim]
