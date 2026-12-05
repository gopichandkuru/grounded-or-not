import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st
from app.core.verifier import verify_answer, VerificationInputError
from app.core.pdf_extractor import MAX_PDF_BYTES, PdfExtractionError, extract_pdf_pages

st.set_page_config(page_title="Grounded or Not", page_icon="🧭", layout="wide")
st.markdown("""
<style>
.stApp {background: linear-gradient(135deg,#0b1220 0%,#111827 55%,#172033 100%); color:#eef2ff;}
.block-container {max-width: 1180px; padding-top: 2rem;}
.hero {padding: 1.5rem 1.7rem; border:1px solid #334155; border-radius:18px;
background:linear-gradient(120deg,rgba(30,64,175,.25),rgba(15,23,42,.75));}
.hero h1 {margin:0;color:#f8fafc;font-size:2.3rem;}
.hero p {color:#cbd5e1;margin:.45rem 0 0;}
div[data-testid="stMetric"] {background:#172033;border:1px solid #334155;padding:14px;border-radius:14px;}
</style>
""", unsafe_allow_html=True)
st.markdown('<div class="hero"><h1>🧭 Grounded or Not</h1><p>Evidence-aware claim checking for AI-generated answers. Verify each statement against a trusted reference.</p></div>', unsafe_allow_html=True)
st.write("")
left, right = st.columns(2, gap="large")
with left:
    st.subheader("01 · Reference source")
    reference = st.text_area("Paste trusted reference text", height=260, placeholder="Example: Customers may request a refund within 7 days...")
    uploaded = st.file_uploader("Or upload a reference document (.txt or .pdf)", type=["txt", "pdf"])
    reference_pages = None
    reference_error = None
    if uploaded:
        extension = uploaded.name.rsplit(".", 1)[-1].lower() if "." in uploaded.name else ""
        if extension == "pdf" and uploaded.size > MAX_PDF_BYTES:
            reference = ""
            reference_error = f"The PDF exceeds the maximum allowed size of {MAX_PDF_BYTES // (1024 * 1024)} MiB."
            st.error(reference_error)
        elif extension == "pdf":
            try:
                pdf_data = uploaded.getvalue()
                extraction = extract_pdf_pages(pdf_data, max_bytes=MAX_PDF_BYTES)
                reference_pages = [(page.page_number, page.text) for page in extraction.pages]
                reference = "\n".join(page.text for page in extraction.pages if page.text)
                st.success(f"Loaded {uploaded.name}")
                st.info(
                    f"PDF text extracted from {extraction.pages_with_text} of "
                    f"{extraction.total_pages} pages."
                )
                if extraction.warning:
                    st.warning(extraction.warning)
            except PdfExtractionError as exc:
                reference = ""
                reference_error = str(exc)
                st.error(f"PDF extraction failed: {exc}")
        else:
            try:
                reference = uploaded.getvalue().decode("utf-8")
                st.success(f"Loaded {uploaded.name}")
            except UnicodeDecodeError:
                reference = ""
                reference_error = "This text file is not UTF-8 encoded."
                st.error(reference_error)
with right:
    st.subheader("02 · AI-generated answer")
    answer = st.text_area("Paste the answer to verify", height=260, placeholder="Example: Customers can request a refund within 30 days...")
    threshold = st.slider("Evidence match threshold", 0.30, 0.90, 0.55, 0.05,
                          help="Higher values are stricter. This is a heuristic threshold, not a probability.")
run = st.button("Verify answer", type="primary", use_container_width=True)
if run:
    if reference_error:
        st.error(reference_error)
    else:
        try:
            report = verify_answer(reference, answer, threshold, reference_pages=reference_pages)
            st.divider()
            st.subheader("Verification overview")
            cols = st.columns(5)
            metrics = [
                ("Claims", report.total_claims),
                ("Supported", report.supported),
                ("Unsupported", report.unsupported),
                ("Partial", report.partially_supported),
                ("Uncertain", report.uncertain),
            ]
            for col, (label, value) in zip(cols, metrics):
                col.metric(label, value)
            if report.total_claims == 0:
                st.info("No candidate claims were detected in the answer.")
            for i, result in enumerate(report.results, 1):
                label = result.verdict.replace("_", " ").title()
                with st.expander(f"{i:02d} · {label} · {result.claim}", expanded=True):
                    st.write(result.explanation)
                    st.caption(f"Heuristic match score: {result.confidence:.3f} (not a calibrated probability)")
                    if result.evidence:
                        st.markdown("**Matched reference evidence**")
                        for evidence_index, item in enumerate(result.evidence):
                            page_number = (
                                result.evidence_pages[evidence_index]
                                if evidence_index < len(result.evidence_pages) else None
                            )
                            st.success(f"Page {page_number}: {item}" if page_number else item)
                    else:
                        st.warning("No matching evidence sentence was identified.")
            export = report.to_dict()
            st.download_button("Download JSON report", data=__import__("json").dumps(export, indent=2),
                               file_name="grounded-or-not-report.json", mime="application/json")
            st.caption("Decision support only. Review uncertain or high-impact claims manually.")
        except VerificationInputError as exc:
            st.error(str(exc))
