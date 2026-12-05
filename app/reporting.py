"""PDF rendering for completed verification reports."""

from datetime import datetime
from typing import Any, Mapping, Optional, Tuple

import pymupdf


PAGE_SIZE = (595, 842)  # A4 in points.
MARGIN = 48
BOTTOM = 790
NAVY = (0.07, 0.12, 0.20)
INK = (0.12, 0.16, 0.22)
MUTED = (0.36, 0.41, 0.48)
ACCENT = (0.12, 0.34, 0.60)


def _report_strings(report: Mapping[str, Any], reference_name: str, generated_at: str) -> list[str]:
    values = [
        "Grounded or Not",
        "Evidence-Based AI Answer Verification",
        generated_at,
        reference_name,
        "Verification summary",
    ]
    values.extend(str(value) for value in report.get("summary", {}).values())
    for result in report.get("results", []):
        values.extend(str(result.get(key, "")) for key in ("claim", "verdict", "explanation"))
        values.extend(str(item) for item in result.get("evidence", []))
    values.append("Method limitations")
    values.append(
        "Results are produced by a deterministic lexical heuristic, not a calibrated probability or semantic entailment model. "
        "PDF extraction reads selectable text and does not run OCR. Review claims and citations manually, especially for consequential decisions."
    )
    return values


def _wrap_text(text: str, font: pymupdf.Font, font_size: float, max_width: float) -> list[str]:
    """Wrap paragraphs using the actual report font metrics."""
    width_cache = {}

    def text_width(value: str) -> float:
        if value not in width_cache:
            width_cache[value] = font.text_length(value, fontsize=font_size)
        return width_cache[value]

    lines = []
    for paragraph in str(text).splitlines() or [""]:
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        line = ""
        for word in words:
            if text_width(word) > max_width:
                if line:
                    lines.append(line)
                    line = ""
                part = ""
                for char in word:
                    if part and text_width(part + char) > max_width:
                        lines.append(part)
                        part = char
                    else:
                        part += char
                line = part
                continue
            candidate = f"{line} {word}".strip()
            if not line or text_width(candidate) <= max_width:
                line = candidate
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines


def build_pdf_report(
    report: Mapping[str, Any],
    reference_name: str,
    generated_at: Optional[datetime] = None,
) -> bytes:
    """Render a verification report to PDF using PyMuPDF only.

    The built-in Unicode fallback font is embedded only when report content
    needs glyphs outside Helvetica's character set.
    """
    if not isinstance(report, Mapping):
        raise ValueError("Report data must be a mapping.")
    if not isinstance(reference_name, str) or not reference_name.strip():
        raise ValueError("A reference document name is required.")

    stamp = generated_at or datetime.now().astimezone()
    stamp_text = stamp.astimezone().strftime("%Y-%m-%d %H:%M %Z") if stamp.tzinfo else stamp.strftime("%Y-%m-%d %H:%M")
    all_text = "\n".join(_report_strings(report, reference_name, stamp_text))

    font = pymupdf.Font("helv")
    font_name = "helv"
    if any(not char.isspace() and not font.has_glyph(ord(char)) for char in all_text):
        font = pymupdf.Font("cjk")
        font_name = "reportunicode"

    document = pymupdf.open()
    page = None
    y = 0.0
    page_number = 0

    def new_page():
        nonlocal page, y, page_number
        page_number += 1
        page = document.new_page(width=PAGE_SIZE[0], height=PAGE_SIZE[1])
        if font_name != "helv":
            page.insert_font(fontname=font_name, fontbuffer=font.buffer)
        page.draw_rect(pymupdf.Rect(0, 0, PAGE_SIZE[0], 104), color=NAVY, fill=NAVY)
        page.insert_text((MARGIN, 46), "Grounded or Not", fontname=font_name, fontsize=22, color=(1, 1, 1))
        page.insert_text((MARGIN, 72), "Evidence-Based AI Answer Verification", fontname=font_name, fontsize=10, color=(0.83, 0.88, 0.95))
        page.draw_line((MARGIN, 812), (PAGE_SIZE[0] - MARGIN, 812), color=(0.83, 0.86, 0.90), width=0.6)
        page.insert_text((MARGIN, 830), f"Generated {stamp_text}", fontname=font_name, fontsize=8, color=MUTED)
        page.insert_text((PAGE_SIZE[0] - MARGIN - 48, 830), f"Page {page_number}", fontname=font_name, fontsize=8, color=MUTED)
        y = 132

    def add_paragraph(text: str, font_size: float = 10, color: Tuple[float, float, float] = INK, indent: float = 0):
        nonlocal y
        max_width = PAGE_SIZE[0] - (2 * MARGIN) - indent
        line_height = font_size * 1.45
        for line in _wrap_text(text, font, font_size, max_width):
            if y + line_height > BOTTOM:
                new_page()
            if line:
                page.insert_text((MARGIN + indent, y), line, fontname=font_name, fontsize=font_size, color=color)
            y += line_height

    def add_heading(text: str):
        nonlocal y
        if y + 32 > BOTTOM:
            new_page()
        y += 11
        add_paragraph(text, font_size=14, color=ACCENT)
        y += 3

    def add_rule():
        nonlocal y
        if y + 10 > BOTTOM:
            new_page()
        page.draw_line((MARGIN, y), (PAGE_SIZE[0] - MARGIN, y), color=(0.84, 0.87, 0.90), width=0.6)
        y += 13

    new_page()
    add_paragraph(f"Reference document: {reference_name}", font_size=10, color=MUTED)
    add_paragraph(f"Generated: {stamp_text}", font_size=10, color=MUTED)
    add_heading("Verification summary")
    summary = report.get("summary", {})
    summary_labels = (
        ("total_claims", "Total claims"),
        ("supported", "Supported"),
        ("unsupported", "Unsupported"),
        ("partially_supported", "Partially supported"),
        ("uncertain", "Uncertain"),
    )
    for key, label in summary_labels:
        add_paragraph(f"{label}: {summary.get(key, 0)}")

    add_heading("Claim-by-claim results")
    results = report.get("results", [])
    if not results:
        add_paragraph("No candidate claims were detected.", color=MUTED)
    for index, result in enumerate(results, start=1):
        add_rule()
        add_paragraph(f"Claim {index} — {str(result.get('verdict', 'uncertain')).replace('_', ' ').title()}", font_size=12, color=ACCENT)
        add_paragraph(f"Claim: {result.get('claim', '')}")
        add_paragraph(f"Explanation: {result.get('explanation', '')}")
        confidence = result.get("confidence")
        if confidence is not None:
            add_paragraph(f"Heuristic score: {confidence} (not a calibrated probability)", font_size=9, color=MUTED)

        evidence = result.get("evidence", [])
        evidence_pages = result.get("evidence_pages", [])
        if evidence:
            add_paragraph("Evidence:", font_size=10, color=ACCENT)
            for evidence_index, item in enumerate(evidence):
                page_ref = evidence_pages[evidence_index] if evidence_index < len(evidence_pages) else None
                citation = f"PDF page {page_ref}: " if isinstance(page_ref, int) and page_ref > 0 else ""
                add_paragraph(f"{citation}{item}", indent=12)
        else:
            add_paragraph("Evidence: no matching passage identified.", font_size=9, color=MUTED)

    add_rule()
    add_heading("Method limitations")
    add_paragraph(
        "This report uses a deterministic lexical heuristic. It does not establish truth, perform semantic entailment, or provide calibrated probabilities. "
        "PDF extraction reads selectable text only; scanned pages without a text layer are not OCR-processed. Review evidence and page citations manually."
    )

    try:
        return document.tobytes(garbage=4, deflate=True)
    finally:
        document.close()
