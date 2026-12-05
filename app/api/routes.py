from pathlib import PurePath

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.core.pdf_extractor import MAX_PDF_BYTES, PdfExtractionError, extract_pdf_pages
from app.core.verifier import verify_answer, VerificationInputError
from app.schemas.requests import MAX_ANSWER_LENGTH, MAX_REFERENCE_LENGTH, VerifyRequest

router = APIRouter()

@router.get("/health")
def health():
    return {"status": "ok", "service": "grounded-or-not"}

@router.post("/verify")
def verify(payload: VerifyRequest):
    try:
        return verify_answer(payload.reference, payload.answer, payload.threshold).to_dict()
    except VerificationInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/verify/upload")
async def verify_pdf_upload(
    file: UploadFile = File(..., description="Reference PDF document"),
    answer: str = Form(..., min_length=1, max_length=MAX_ANSWER_LENGTH),
    threshold: float = Form(default=0.55, ge=0.0, le=1.0),
):
    """Verify an answer against a locally extracted, page-aware PDF reference."""
    filename = file.filename or ""
    if PurePath(filename).suffix.lower() != ".pdf":
        await file.close()
        raise HTTPException(status_code=415, detail="Upload a file with a .pdf extension.")
    if file.content_type not in {"application/pdf", "application/x-pdf", "application/octet-stream"}:
        await file.close()
        raise HTTPException(status_code=415, detail="The uploaded file must have a PDF content type.")

    content = bytearray()
    try:
        while True:
            chunk = await file.read(64 * 1024)
            if not chunk:
                break
            content.extend(chunk)
            if len(content) > MAX_PDF_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail=f"The PDF exceeds the maximum allowed size of {MAX_PDF_BYTES // (1024 * 1024)} MiB.",
                )
    finally:
        await file.close()

    try:
        extraction = extract_pdf_pages(bytes(content))
    except PdfExtractionError as exc:
        status_code = 413 if exc.code == "file_too_large" else 422
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc

    reference = "\n".join(page.text for page in extraction.pages if page.text)
    if len(reference) > MAX_REFERENCE_LENGTH:
        raise HTTPException(
            status_code=413,
            detail=f"Extracted PDF text exceeds the maximum allowed length of {MAX_REFERENCE_LENGTH} characters.",
        )

    page_text = [(page.page_number, page.text) for page in extraction.pages]
    try:
        report = verify_answer(reference, answer, threshold, reference_pages=page_text).to_dict()
    except VerificationInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    report["source_document"] = {
        "filename": filename,
        "total_pages": extraction.total_pages,
        "pages_with_text": extraction.pages_with_text,
        "warning": extraction.warning,
    }
    return report
