# Grounded or Not

**A transparent baseline for checking whether claims in an AI-generated answer are supported by a trusted reference text.**

## Why this exists
AI assistants can produce confident statements that are absent from their source material. Grounded or Not compares sentence-level candidate claims with reference sentences and returns evidence, a verdict, and an explanation.

## Features
- Sentence-level candidate claim extraction
- Supported, unsupported, partially supported, and uncertain outcomes
- Evidence snippets for matched claims
- Numeric-detail and negation mismatch penalties
- Streamlit user interface
- FastAPI verification endpoint
- Local, page-by-page PDF text extraction (PyMuPDF)
- Original PDF page numbers attached to evidence
- JSON report export
- Automated tests

## Quick start
Python 3.10+ is recommended.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run frontend/streamlit_app.py
```

Open the local URL printed by Streamlit.

The reference uploader accepts `.txt` and `.pdf` files. PDF text is extracted locally; evidence from a PDF includes its original 1-based page number. For text files and the text API, no page number is reported.

## Run the API
```bash
uvicorn app.main:app --reload
```
API docs: http://127.0.0.1:8000/docs

The existing JSON endpoint remains available at `POST /api/v1/verify`. PDF documents can be submitted to `POST /api/v1/verify/upload` as multipart form data:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/verify/upload \
  -F "file=@reference.pdf;type=application/pdf" \
  -F "answer=Refunds are available within 30 days."
```

The PDF upload endpoint accepts `.pdf` files up to 10 MiB. Extracted reference text is limited to 100,000 characters, matching the text endpoint; the answer is limited to 20,000 characters. The response includes `source_document` metadata and `evidence_pages` alongside the existing evidence strings when PDF page provenance is available. Invalid, corrupted, empty, or password-protected PDFs return a validation error with a readable detail message.

## Run tests
```bash
pytest -q
```

## API example
```bash
curl -X POST http://127.0.0.1:8000/api/v1/verify \
  -H "Content-Type: application/json" \
  -d '{"reference":"Refunds are available within 7 days.","answer":"Refunds are available within 30 days."}'
```

## Verdict definitions
- **Supported:** strong textual overlap with a reference sentence.
- **Partially supported:** some relevant overlap exists, but the complete claim is not established.
- **Unsupported:** no sufficiently similar evidence sentence was found.
- **Uncertain:** a weak possible match exists and needs human review.

## Method and limitations
This is an intentionally deterministic baseline, not a factually complete natural-language inference model. It uses sentence segmentation, token overlap, and explicit handling of mismatched numbers, full dates, and negation. It can miss paraphrases, confuse related terms, mishandle complex multi-clause claims, and fail to reason about units, tables, or context. Its score is a heuristic similarity score, **not** a calibrated probability or truth score. A missing match means “not supported by this checker,” not necessarily “false.”

PDF extraction uses PyMuPDF locally and reads selectable text page by page. It does not run OCR. Blank or image-only scanned PDFs with no text layer are rejected with a message that OCR is unavailable; when only some pages contain text, the app warns that other pages may be blank or scanned. Page references identify the PDF page containing the extracted evidence sentence and are not generated for pasted or TXT references.

For production use, add stronger claim decomposition, semantic retrieval, contradiction detection, source span attribution, domain-specific rules, adversarial evaluation, and human review for high-impact decisions.

## Security and privacy
- No external AI API is called.
- Inputs are processed locally by this application.
- Do not submit confidential, personal, or employer-restricted material.
- The demo does not persist submitted text.

## Assessment notes
The core deliverable is the verifier function and its tests. The UI and API are supporting interfaces. Keep the implementation explainable and be ready to discuss false positives, false negatives, and improvements.

## License
MIT
