import fitz
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def make_pdf(*page_texts):
    document = fitz.open()
    for text in page_texts:
        page = document.new_page()
        if text:
            page.insert_text((72, 72), text)
    data = document.tobytes()
    document.close()
    return data

def test_health_endpoint():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

def test_verify_endpoint():
    response = client.post("/api/v1/verify", json={
        "reference": "The library allows each student to borrow 3 books.",
        "answer": "Each student can borrow 3 books."
    })
    assert response.status_code == 200
    assert response.json()["summary"]["total_claims"] == 1


def test_verify_endpoint_rejects_empty_fields():
    for payload in (
        {"reference": "", "answer": "A claim."},
        {"reference": "A reference.", "answer": ""},
    ):
        response = client.post("/api/v1/verify", json=payload)
        assert response.status_code == 422


def test_verify_endpoint_rejects_invalid_threshold():
    response = client.post("/api/v1/verify", json={
        "reference": "A reference.",
        "answer": "A claim.",
        "threshold": 1.1,
    })
    assert response.status_code == 422


def test_verify_endpoint_rejects_oversized_reference():
    response = client.post("/api/v1/verify", json={
        "reference": "r" * 100_001,
        "answer": "A claim.",
    })
    assert response.status_code == 422


def test_verify_endpoint_rejects_oversized_answer():
    response = client.post("/api/v1/verify", json={
        "reference": "A reference.",
        "answer": "a" * 20_001,
    })
    assert response.status_code == 422


def test_pdf_upload_endpoint_returns_page_attributed_evidence():
    evidence = "Customers can request a refund within 7 days of purchase."
    response = client.post(
        "/api/v1/verify/upload",
        files={"file": ("reference.pdf", make_pdf("An unrelated first page.", evidence), "application/pdf")},
        data={"answer": evidence},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["results"][0]["verdict"] == "supported"
    assert body["results"][0]["evidence"] == [evidence]
    assert body["results"][0]["evidence_pages"] == [2]
    assert body["source_document"] == {
        "filename": "reference.pdf",
        "total_pages": 2,
        "pages_with_text": 2,
        "warning": None,
    }


def test_pdf_upload_endpoint_rejects_non_pdf_extension():
    response = client.post(
        "/api/v1/verify/upload",
        files={"file": ("reference.txt", make_pdf("Reference text."), "application/pdf")},
        data={"answer": "A claim."},
    )
    assert response.status_code == 415
    assert ".pdf" in response.json()["detail"]


def test_pdf_upload_endpoint_rejects_non_pdf_content_type():
    response = client.post(
        "/api/v1/verify/upload",
        files={"file": ("reference.pdf", b"not a PDF", "text/plain")},
        data={"answer": "A claim."},
    )
    assert response.status_code == 415
    assert "PDF content type" in response.json()["detail"]


def test_pdf_upload_endpoint_rejects_corrupted_pdf():
    response = client.post(
        "/api/v1/verify/upload",
        files={"file": ("broken.pdf", b"%PDF-1.7\ninvalid structure", "application/pdf")},
        data={"answer": "A claim."},
    )
    assert response.status_code == 422
    assert "corrupted" in response.json()["detail"]


def test_pdf_upload_endpoint_rejects_empty_pdf_file():
    response = client.post(
        "/api/v1/verify/upload",
        files={"file": ("empty.pdf", b"", "application/pdf")},
        data={"answer": "A claim."},
    )
    assert response.status_code == 422
    assert "empty" in response.json()["detail"]


def test_pdf_upload_endpoint_enforces_file_size_limit(monkeypatch):
    import app.api.routes as routes

    monkeypatch.setattr(routes, "MAX_PDF_BYTES", 16)
    response = client.post(
        "/api/v1/verify/upload",
        files={"file": ("large.pdf", make_pdf("Reference text."), "application/pdf")},
        data={"answer": "A claim."},
    )
    assert response.status_code == 413
    assert "maximum allowed size" in response.json()["detail"]
