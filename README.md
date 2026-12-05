# Grounded or Not

**Evidence-Based AI Answer Verification**

Grounded or Not is a local-first application that checks sentence-level claims in an AI-generated answer against a trusted reference document. It returns a verdict, a transparent heuristic score, an explanation, and the closest available evidence. PDF evidence retains its original page number.

## Problem and solution

Generated answers can include details that are absent from their sources. This project provides a deterministic, inspectable baseline for reviewing those claims. It does not call an external LLM or claim to establish truth; it helps a person find supporting or conflicting passages.

## Features

- Professional Streamlit verification workspace for TXT and PDF references
- FastAPI JSON text-verification endpoint and multipart PDF upload endpoint
- Sentence-level candidate claim extraction
- Supported, unsupported, partially supported, and uncertain verdicts
- Evidence sentences with original PDF page references when available
- Local PyMuPDF PDF text extraction, input validation, and scanned-document messaging
- Claim summary metrics and downloadable JSON and PDF verification reports
- Deterministic unit, API, PDF extraction, reporting, and Streamlit workflow tests

## Technology

- Python 3.10 or later
- Streamlit for the interactive interface
- FastAPI, Pydantic, and Uvicorn for the HTTP API
- PyMuPDF for local PDF extraction and PDF report generation
- pytest and httpx for automated tests

No paid API key or external LLM is needed.

## Architecture

```mermaid
flowchart LR
    UI[Streamlit UI] --> Extract[TXT/PDF input handling]
    API[FastAPI endpoints] --> Extract
    Extract --> Verify[Core claim verifier]
    Verify --> Models[Report and evidence models]
    Verify --> UI
    Verify --> API
    UI --> Export[JSON and PDF report export]
```

The UI and API call the same verifier. PDF extraction produces page-numbered text; the verifier carries page provenance only for evidence that maps to an extracted source page. The report renderer formats completed results and does not perform verification.

## Project structure

```text
app/
  api/              FastAPI routes, including PDF upload
  core/             Claim extraction, matching, verification, PDF extraction, models
  schemas/          Request validation and shared input limits
  reporting.py      PDF verification report generation
frontend/
  streamlit_app.py  Streamlit application
tests/              Unit, API, PDF, report, and UI workflow tests
examples/            Self-written verification examples
docs/                Engineering and submission notes
requirements.txt     Runtime and test dependencies
```

## Installation

From the repository root:

```bash
python -m venv .venv
```

Activate the environment, then install the declared dependencies:

```powershell
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

```bash
# macOS/Linux
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Run the Streamlit application

```bash
streamlit run frontend/streamlit_app.py
```

Upload a `.txt` or `.pdf` reference, or paste reference text; enter the AI answer; then select **Verify answer**. The workspace displays extraction status and preview, claim-level results, evidence, page citations, summary metrics, and JSON/PDF download actions. Sample cases can be loaded from the example selector, and **Clear workspace** resets the current inputs and results.

The answer is limited to 20,000 characters, extracted reference text to 100,000 characters, and PDF files to 10 MiB.

## Run the FastAPI service

```bash
uvicorn app.main:app --reload
```

Interactive API documentation is available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

### Text verification

`POST /api/v1/verify` accepts a JSON payload:

```json
{
  "reference": "Refunds are available within 7 days.",
  "answer": "Refunds are available within 30 days."
}
```

### PDF verification

`POST /api/v1/verify/upload` accepts multipart fields named `file`, `answer`, and optional `threshold`:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/verify/upload \
  -F "file=@reference.pdf;type=application/pdf" \
  -F "answer=Refunds are available within 30 days."
```

The PDF response includes source-document metadata and adds `evidence_pages` for citations with known page provenance. The existing text endpoint and its response format remain available.

## Report exports

The Streamlit workspace offers a JSON report and a formatted PDF report. The PDF includes the generation date and time, reference name, claim summary, individual claims and verdicts, explanations, heuristic scores, evidence and page citations, plus method limitations. Unicode text is supported by an embedded fallback font when needed.

## Testing and checks

Activate `.venv`, then run:

```bash
python -m pytest -q
python -m compileall -q app frontend tests
python -m pip check
```

Tests cover the four verdicts, input validation, date/number/negation mismatches, evidence attribution, the original example cases, PDF extraction and failures, API uploads, PDF report generation, and Streamlit TXT/PDF flows.

## Method and limitations

The checker uses sentence-level splitting and deterministic token-overlap scoring with explicit checks for numbers, full dates, and polarity conflicts. It is a heuristic, not a semantic entailment model or calibrated probability. It may miss paraphrases, confuse related wording, overlook multi-claim sentences, mishandle complex negation, and fail to reason about tables, units, or wider context.

PDF extraction reads selectable text page by page. OCR is not implemented. Blank or image-only scanned PDFs without a text layer receive a clear message; a PDF with some textless pages produces a warning. PDF layout and table reading may not preserve all relationships from the original page.

## Security and privacy

- Documents are processed locally by this application; no external AI service is called.
- Submitted content is not persisted by the demo application.
- PDF uploads are limited to 10 MiB; extracted reference text and answers have explicit character limits.
- Password-protected PDFs must be unlocked before upload.
- Do not submit confidential, personal, or employer-restricted material unless your environment permits it.

## Future improvements

- Curated labelled evaluation data and precision/recall reporting
- Better atomic claim decomposition and semantic retrieval
- More robust table-aware extraction and source-span attribution
- Deployment hardening, rate limits, and structured operational logging

## License

MIT. See [LICENSE](LICENSE).
