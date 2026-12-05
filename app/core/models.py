from dataclasses import dataclass, asdict, field
from typing import List, Optional, Literal

Verdict = Literal["supported", "unsupported", "partially_supported", "uncertain"]

@dataclass
class ClaimResult:
    claim: str
    verdict: Verdict
    evidence: List[str]
    explanation: str
    confidence: float
    evidence_pages: List[Optional[int]] = field(default_factory=list)

    def to_dict(self):
        result = asdict(self)
        # Keep the legacy text-verification report unchanged. PDF reports add
        # page numbers only when a real source page is available.
        if not any(self.evidence_pages):
            result.pop("evidence_pages")
        return result

@dataclass
class VerificationReport:
    results: List[ClaimResult]
    total_claims: int
    supported: int
    unsupported: int
    partially_supported: int
    uncertain: int

    def to_dict(self):
        return {
            "results": [r.to_dict() for r in self.results],
            "summary": {
                "total_claims": self.total_claims,
                "supported": self.supported,
                "unsupported": self.unsupported,
                "partially_supported": self.partially_supported,
                "uncertain": self.uncertain,
            },
        }
