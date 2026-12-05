from pathlib import Path

import pymupdf
from streamlit.testing.v1 import AppTest


APP_PATH = Path(__file__).resolve().parents[1] / "frontend" / "streamlit_app.py"
SUBMIT_KEY = "FormSubmitter:verification_form-Verify answer"


def _make_pdf(*page_texts):
    document = pymupdf.open()
    for text in page_texts:
        page = document.new_page()
        if text:
            page.insert_text((72, 72), text)
    data = document.tobytes()
    document.close()
    return data


def test_streamlit_text_workflow_exports_and_resets():
    app = AppTest.from_file(APP_PATH).run()
    assert not app.exception
    assert any("Your results will appear here" in element.value for element in app.info)

    reference = "Customers can request a refund within 7 days of purchase."
    app.text_area(key="manual_reference").set_value(reference)
    app.text_area(key="answer_input").set_value(reference)
    app.button(key=SUBMIT_KEY).click().run()

    assert not app.exception
    assert [(metric.label, metric.value) for metric in app.metric[:2]] == [
        ("Claims", "1"),
        ("Supported", "1"),
    ]
    assert {button.label for button in app.get("download_button")} == {"Download JSON", "Download PDF"}
    generated_at = app.session_state["latest_verification"]["report"]["generated_at"]
    app.button(key=SUBMIT_KEY).click().run()
    assert not app.exception
    assert app.session_state["latest_verification"]["report"]["generated_at"] == generated_at

    next(button for button in app.button if button.label == "Clear workspace").click().run()
    assert not app.exception
    assert app.text_area(key="manual_reference").value == ""
    assert app.text_area(key="answer_input").value == ""
    assert not app.metric


def test_streamlit_pdf_workflow_shows_page_citation():
    app = AppTest.from_file(APP_PATH).run()
    evidence = "Customers can request a refund within 7 days of purchase."
    app.file_uploader[0].set_value(
        ("reference.pdf", _make_pdf("An unrelated first page.", evidence), "application/pdf")
    ).run()
    assert not app.exception
    assert any("reference.pdf" in element.value for element in app.success)

    app.text_area(key="answer_input").set_value(evidence)
    app.button(key=SUBMIT_KEY).click().run()
    assert not app.exception
    assert any("PDF page 2" in element.value for element in app.info)
    assert [(metric.label, metric.value) for metric in app.metric[:2]] == [
        ("Claims", "1"),
        ("Supported", "1"),
    ]


def test_invalid_uploaded_pdf_hides_stale_results():
    app = AppTest.from_file(APP_PATH).run()
    reference = "Customers can request a refund within 7 days of purchase."
    app.text_area(key="manual_reference").set_value(reference)
    app.text_area(key="answer_input").set_value(reference)
    app.button(key=SUBMIT_KEY).click().run()
    assert app.metric

    app.file_uploader[0].set_value(("broken.pdf", b"not a PDF", "application/pdf")).run()
    assert not app.exception
    assert any("valid PDF" in element.value for element in app.error)
    assert not app.metric
