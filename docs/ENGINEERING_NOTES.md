# Engineering notes

## Problem framing
Input: trusted reference text and a generated answer.
Output: candidate claims, verdict per claim, matched evidence, and a reason.

## Design choices
1. Keep the verification function independent of UI and HTTP layers.
2. Use a deterministic baseline so reviewers can reproduce results without API keys.
3. Return `uncertain` where evidence is weak rather than forcing a confident verdict.
4. Preserve evidence sentences so a reviewer can inspect why a match occurred.
5. Validate empty inputs and threshold boundaries.

## Evaluation cases to add
- Exact support with paraphrasing
- Numeric mismatch (7 days vs 30 days)
- Negation mismatch (allowed vs not allowed)
- Contradiction
- Multi-claim answer
- Irrelevant answer
- Dates, units, currency, and percentages
- Table-derived facts

## Known risks
Sentence-level extraction is not full atomic claim decomposition. Token overlap is not semantic entailment. A related sentence can appear similar while failing to support the claim. The UI labels the score as heuristic and encourages manual review.

## Next improvements
- Add a curated benchmark with expected labels and precision/recall reporting.
- Add semantic retrieval followed by a separate entailment/contradiction model, with model/version disclosure.
- Add character offsets and exact evidence spans.
- Add table-aware PDF ingestion with page citations.
- Add rate limits, request size limits, structured logging, and deployment hardening.
