import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st

from app.core.pdf_extractor import MAX_PDF_BYTES, PdfExtractionError, extract_pdf_pages
from app.core.verifier import VerificationInputError, verify_answer
from app.reporting import build_pdf_report
from app.schemas.requests import MAX_ANSWER_LENGTH, MAX_REFERENCE_LENGTH


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = json.loads((ROOT / "examples" / "demo_cases.json").read_text(encoding="utf-8"))
EXAMPLES_BY_NAME = {case["name"]: case for case in EXAMPLES}
st.set_page_config(page_title="Grounded or Not", layout="wide")
st.session_state.setdefault("upload_generation", 0)


st.markdown(
    """
    <style>
    .block-container { max-width: 1320px; padding: 2rem 2.2rem 3rem; }
    [data-testid="stMetric"] { border-radius: 12px; padding: 14px 16px; }
    [data-testid="stVerticalBlockBorderWrapper"] { border-radius: 14px; }
    div.stButton > button[kind="primary"], div.stFormSubmitButton > button[kind="primary"] { min-height: 2.8rem; }
    div.stButton > button, div.stDownloadButton > button { border-radius: 9px; }
    .eyebrow { font-size: .78rem; font-weight: 650; letter-spacing: .1em; text-transform: uppercase; }
    @media (max-width: 760px) {
        .block-container { padding: 1rem .8rem 2rem; }
        h1 { font-size: 2rem !important; }
        [data-testid="stHorizontalBlock"] {
            display: flex !important;
            flex-direction: column !important;
            gap: .75rem;
        }
        [data-testid="stHorizontalBlock"] > [data-testid="column"] {
            flex: 1 1 auto !important;
            min-width: 0 !important;
            width: 100%;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def _clear_workspace():
    st.session_state["manual_reference"] = ""
    st.session_state["answer_input"] = ""
    st.session_state["upload_generation"] += 1
    st.session_state["example_choice"] = EXAMPLES[0]["name"]
    st.session_state["_loaded_upload"] = None
    st.session_state["latest_verification"] = None


def _load_example():
    case = EXAMPLES_BY_NAME[st.session_state["example_choice"]]
    st.session_state["manual_reference"] = case["reference"]
    st.session_state["answer_input"] = case["answer"]
    st.session_state["upload_generation"] += 1
    st.session_state["_loaded_upload"] = None
    st.session_state["latest_verification"] = None


def _input_signature(reference: str, answer: str, threshold: float, source_name: str) -> str:
    values = json.dumps(
        {"reference": reference, "answer": answer, "threshold": threshold, "source": source_name},
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(values.encode("utf-8")).hexdigest()


def _read_uploaded_reference(uploaded):
    """Extract the selected reference once per session and file content."""
    if uploaded is None:
        st.session_state["_loaded_upload"] = None
        return None

    extension = Path(uploaded.name).suffix.lower()
    if extension == ".pdf" and uploaded.size > MAX_PDF_BYTES:
        digest = f"oversized:{uploaded.name}:{uploaded.size}"
        cached = st.session_state.get("_loaded_upload")
        if cached and cached["digest"] == digest:
            return cached["document"]
        source = {
            "filename": uploaded.name,
            "size_bytes": uploaded.size,
            "file_type": uploaded.type or "application/pdf",
            "pages": None,
            "pages_with_text": None,
            "warning": None,
            "text": "",
            "reference_pages": None,
            "error": f"The PDF exceeds the maximum allowed size of {MAX_PDF_BYTES // (1024 * 1024)} MiB.",
        }
        st.session_state["_loaded_upload"] = {"digest": digest, "document": source}
        return source

    raw = uploaded.getvalue()
    digest = hashlib.sha256(raw).hexdigest()
    cached = st.session_state.get("_loaded_upload")
    if cached and cached["digest"] == digest:
        return cached["document"]

    source = {
        "filename": uploaded.name,
        "size_bytes": uploaded.size,
        "file_type": uploaded.type or ("application/pdf" if extension == ".pdf" else "text/plain"),
        "pages": None,
        "pages_with_text": None,
        "warning": None,
        "text": "",
        "error": None,
    }
    try:
        if extension == ".pdf":
            with st.status("Extracting selectable text from PDF pages...", expanded=False) as status:
                try:
                    extracted = extract_pdf_pages(raw, max_bytes=MAX_PDF_BYTES)
                except PdfExtractionError:
                    status.update(label="PDF extraction failed", state="error")
                    raise
                source.update({
                    "text": "\n".join(page.text for page in extracted.pages if page.text),
                    "pages": extracted.total_pages,
                    "pages_with_text": extracted.pages_with_text,
                    "warning": extracted.warning,
                    "reference_pages": [(page.page_number, page.text) for page in extracted.pages],
                })
                status.update(label="PDF text extraction complete", state="complete")
        elif extension == ".txt":
            source["text"] = raw.decode("utf-8")
            if len(source["text"]) > MAX_REFERENCE_LENGTH:
                raise ValueError(f"Extracted reference text exceeds {MAX_REFERENCE_LENGTH:,} characters.")
            source["reference_pages"] = None
        else:
            raise ValueError("Choose a PDF or UTF-8 TXT reference document.")
    except (PdfExtractionError, UnicodeDecodeError, ValueError) as exc:
        source["error"] = str(exc)
        source["text"] = ""
        source["reference_pages"] = None

    st.session_state["_loaded_upload"] = {"digest": digest, "document": source}
    return source


def _render_results(saved_result):
    report = saved_result["report"]
    summary = report.get("summary", {})
    st.markdown("## Verification overview")
    metrics = [
        ("Claims", summary.get("total_claims", 0)),
        ("Supported", summary.get("supported", 0)),
        ("Unsupported", summary.get("unsupported", 0)),
        ("Partially supported", summary.get("partially_supported", 0)),
        ("Uncertain", summary.get("uncertain", 0)),
    ]
    for start in range(0, len(metrics), 3):
        row_metrics = metrics[start : start + 3]
        columns = st.columns(len(row_metrics))
        for column, (label, value) in zip(columns, row_metrics):
            column.metric(label, value)

    results = report.get("results", [])
    if not results:
        st.info("No candidate claims were detected in the answer.")
    for index, result in enumerate(results, start=1):
        verdict = result.get("verdict", "uncertain")
        label = verdict.replace("_", " ").title()
        with st.container(border=True):
            if verdict == "supported":
                st.success(f"{index:02d} · {label}")
            elif verdict == "unsupported":
                st.error(f"{index:02d} · {label}")
            elif verdict == "partially_supported":
                st.warning(f"{index:02d} · {label}")
            else:
                st.info(f"{index:02d} · {label}")
            st.caption(
                f"Heuristic similarity score: {result.get('confidence', 0):.3f} · not a calibrated probability"
            )
            st.markdown("**Claim**")
            st.write(result.get("claim", ""))
            st.write(result.get("explanation", ""))
            if result.get("evidence"):
                st.markdown("**Reference evidence**")
                evidence_pages = result.get("evidence_pages", [])
                for evidence_index, evidence in enumerate(result["evidence"]):
                    page_number = evidence_pages[evidence_index] if evidence_index < len(evidence_pages) else None
                    citation = f"PDF page {page_number} · " if isinstance(page_number, int) and page_number > 0 else ""
                    st.info(f"{citation}{evidence}")
            else:
                st.caption("No relevant reference sentence was identified.")

    st.markdown("### Export this verification")
    download_columns = st.columns([1, 1, 3])
    with download_columns[0]:
        st.download_button(
            "Download JSON",
            data=json.dumps(report, indent=2, ensure_ascii=False),
            file_name="grounded-or-not-report.json",
            mime="application/json",
            use_container_width=True,
        )
    with download_columns[1]:
        st.download_button(
            "Download PDF",
            data=saved_result["pdf_bytes"],
            file_name="grounded-or-not-report.pdf",
            mime="application/pdf",
            use_container_width=True,
        )


st.title("Grounded or Not")
st.markdown('<p class="eyebrow">Evidence-Based AI Answer Verification</p>', unsafe_allow_html=True)
st.caption("Check each statement in an AI-generated answer against a trusted reference document.")
top_actions = st.columns([5, 1])
with top_actions[1]:
    st.button("Clear workspace", on_click=_clear_workspace, use_container_width=True)

verify_tab, method_tab = st.tabs(["Verification workspace", "Method and limits"])
with verify_tab:
    st.markdown("### Start with a reference")
    st.caption("Upload a text or PDF document, or paste reference text directly. Files are processed locally.")

    sample_cols = st.columns([2, 1, 5])
    with sample_cols[0]:
        st.selectbox("Example case", list(EXAMPLES_BY_NAME), key="example_choice")
    with sample_cols[1]:
        st.button("Load example", on_click=_load_example, use_container_width=True)

    uploaded = st.file_uploader(
        "Reference document",
        type=["txt", "pdf"],
        help="PDF limit: 10 MiB. Extracted reference text limit: 100,000 characters.",
        key=f"reference_upload_{st.session_state['upload_generation']}",
    )
    document = _read_uploaded_reference(uploaded)
    if document:
        if document["error"]:
            st.error(document["error"])
        else:
            type_label = "PDF" if Path(document["filename"]).suffix.lower() == ".pdf" else "TXT"
            details = f"{document['filename']} · {type_label} · {document['size_bytes']:,} bytes"
            if document["pages"] is not None:
                details += f" · {document['pages']} pages"
            st.success(f"Document ready: {details}")
            if document["warning"]:
                st.warning(document["warning"])
            with st.expander("Preview extracted reference text", expanded=False):
                preview = document["text"]
                st.text(preview[:4000] + ("\n… preview truncated …" if len(preview) > 4000 else ""))

    with st.form("verification_form", border=False):
        reference_column, answer_column = st.columns(2, gap="large")
        with reference_column:
            manual_reference = st.text_area(
                "Reference text",
                height=250,
                placeholder="Paste the trusted source text here…",
                disabled=bool(document and not document["error"]),
                key="manual_reference",
                help="A selected TXT/PDF upload takes priority over pasted text.",
            )
        with answer_column:
            answer = st.text_area(
                "AI-generated answer",
                height=250,
                placeholder="Paste the answer you want to verify…",
                key="answer_input",
                help=f"Maximum {MAX_ANSWER_LENGTH:,} characters.",
            )
            st.caption(f"{len(answer):,} / {MAX_ANSWER_LENGTH:,} characters")
        threshold = st.slider(
            "Evidence match threshold",
            min_value=0.30,
            max_value=0.90,
            value=0.55,
            step=0.05,
            help="Higher values require stronger lexical matches. This is not a probability.",
        )
        submitted = st.form_submit_button("Verify answer", type="primary", use_container_width=True)

    reference = document["text"] if document and not document["error"] else manual_reference
    reference_pages = document.get("reference_pages") if document and not document["error"] else None
    source_name = document["filename"] if document and not document["error"] else "Pasted reference text"
    current_signature = _input_signature(reference, answer, threshold, source_name)

    if submitted:
        existing = st.session_state.get("latest_verification")
        if existing and existing["signature"] == current_signature:
            st.info("These inputs match the latest verification; showing the existing report.")
        elif document and document["error"]:
            st.error(f"Reference document could not be used: {document['error']}")
        elif len(reference) > MAX_REFERENCE_LENGTH:
            st.error(f"Reference text exceeds the {MAX_REFERENCE_LENGTH:,}-character limit.")
        elif len(answer) > MAX_ANSWER_LENGTH:
            st.error(f"Answer exceeds the {MAX_ANSWER_LENGTH:,}-character limit.")
        else:
            try:
                with st.status("Verifying answer claims against the reference…", expanded=False) as status:
                    result = verify_answer(reference, answer, threshold, reference_pages=reference_pages)
                    report = result.to_dict()
                    generated_at = datetime.now().astimezone()
                    source = {
                        "filename": source_name,
                        "file_type": document["file_type"] if document and not document["error"] else "text/plain",
                        "size_bytes": document["size_bytes"] if document and not document["error"] else None,
                        "total_pages": document["pages"] if document and not document["error"] else None,
                        "pages_with_text": document["pages_with_text"] if document and not document["error"] else None,
                        "warning": document["warning"] if document and not document["error"] else None,
                    }
                    report["source_document"] = source
                    report["generated_at"] = generated_at.isoformat()
                    pdf_bytes = build_pdf_report(report, source_name, generated_at)
                    status.update(label="Verification complete; reports are ready", state="complete")
                st.session_state["latest_verification"] = {
                    "signature": current_signature,
                    "report": report,
                    "pdf_bytes": pdf_bytes,
                }
            except VerificationInputError as exc:
                st.error(str(exc))
            except Exception as exc:
                st.error(f"The verification report could not be created: {exc}")

    latest = st.session_state.get("latest_verification")
    if document and document["error"]:
        st.info("Choose a valid reference document or remove the upload to use pasted text.")
    elif latest and latest["signature"] == current_signature:
        st.divider()
        _render_results(latest)
    elif latest:
        st.info("Inputs changed since the last run. Submit the form to refresh the results.")
    elif not reference and not answer:
        st.info("Your results will appear here after you add a reference, enter an answer, and verify it.")

with method_tab:
    st.markdown("### How verification works")
    st.write(
        "The application splits an answer into sentence-level candidate claims, compares each claim with reference sentences, "
        "and reports a deterministic lexical match with a verdict and reviewable evidence. It does not call an external AI service."
    )
    st.markdown("### Verdicts")
    st.write("**Supported** — strong overlap with no detected key-detail conflict.")
    st.write("**Partially supported** — relevant overlap exists, but not every claim detail is established.")
    st.write("**Unsupported** — no relevant evidence was found, or the closest evidence conflicts with a key detail.")
    st.write("**Uncertain** — a weak possible match needs human review.")
    st.markdown("### Document and score limits")
    st.write("PDFs are limited to 10 MiB and extracted reference text to 100,000 characters. The answer limit is 20,000 characters.")
    st.write(
        "PDF evidence keeps its original page number. PyMuPDF extracts selectable text locally; OCR is not available, "
        "so scanned or blank pages without a text layer cannot be verified. Similarity scores are heuristics, not calibrated probabilities."
    )
