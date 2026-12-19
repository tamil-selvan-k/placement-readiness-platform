"""Tests for the deterministic PDF resume parser (server/app/services/resume_parser.py).

Two test strategies:
1. Synthetic PDF bytes built manually — real end-to-end parsing with pypdf.
2. Mocked pypdf.PdfReader — isolates the extraction heuristics from PDF I/O.
"""

from __future__ import annotations

import io
from unittest.mock import MagicMock, patch

# ---------------------------------------------------------------------------
# Minimal PDF builder
# ---------------------------------------------------------------------------


def _make_text_pdf(text: str) -> bytes:
    """Build a minimal valid PDF containing *text* that pypdf can parse.

    The PDF uses Helvetica (a standard Type1 font) with WinAnsiEncoding, which
    pypdf can decode for standard ASCII characters.
    """
    # Encode text: escape parentheses and backslashes for PDF string literals.
    safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream_content = f"BT /F1 10 Tf 50 750 Td ({safe}) Tj ET"
    stream_bytes = stream_content.encode("latin-1")
    stream_len = len(stream_bytes)

    header = b"%PDF-1.4\n"

    obj1 = b"1 0 obj\n<</Type /Catalog /Pages 2 0 R>>\nendobj\n"
    obj2 = b"2 0 obj\n<</Type /Pages /Kids [3 0 R] /Count 1>>\nendobj\n"
    obj3 = (
        b"3 0 obj\n<</Type /Page /Parent 2 0 R /MediaBox [0 0 612 792]"
        b" /Contents 4 0 R /Resources <</Font <</F1 5 0 R>>>>>>\nendobj\n"
    )
    obj4 = (
        f"4 0 obj\n<</Length {stream_len}>>\nstream\n".encode()
        + stream_bytes
        + b"\nendstream\nendobj\n"
    )
    obj5 = (
        b"5 0 obj\n<</Type /Font /Subtype /Type1 /BaseFont /Helvetica"
        b" /Encoding /WinAnsiEncoding>>\nendobj\n"
    )

    objects = [obj1, obj2, obj3, obj4, obj5]
    offsets: list[int] = []
    pos = len(header)
    for obj in objects:
        offsets.append(pos)
        pos += len(obj)

    xref_pos = pos

    xref = b"xref\n0 6\n0000000000 65535 f \n"
    for offset in offsets:
        xref += f"{offset:010d} 00000 n \n".encode()

    trailer = (
        f"trailer\n<</Size 6 /Root 1 0 R>>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    )

    return header + b"".join(objects) + xref + trailer


def _make_empty_pdf() -> bytes:
    """Build a minimal PDF with one blank page (no content stream)."""
    import pypdf

    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=612, height=792)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Tests using mocked pypdf (heuristic logic only)
# ---------------------------------------------------------------------------


def test_extracts_email_via_mock() -> None:
    """Email regex extracts the address from document text."""
    from app.services.resume_parser import parse_resume_pdf

    mock_page = MagicMock()
    mock_page.extract_text.return_value = (
        "John Smith\njohn@example.com\n555-123-4567\n"
        "Skills\nPython\nDjango\n"
    )
    mock_reader = MagicMock()
    mock_reader.pages = [mock_page]

    with patch("pypdf.PdfReader", return_value=mock_reader):
        result = parse_resume_pdf(b"fake-pdf")

    assert result["email"] == "john@example.com"


def test_extracts_phone_via_mock() -> None:
    """Phone regex extracts a phone number from document text."""
    from app.services.resume_parser import parse_resume_pdf

    mock_page = MagicMock()
    mock_page.extract_text.return_value = (
        "Jane Doe\njane@example.com\n+1 555-987-6543\n"
    )
    mock_reader = MagicMock()
    mock_reader.pages = [mock_page]

    with patch("pypdf.PdfReader", return_value=mock_reader):
        result = parse_resume_pdf(b"fake-pdf")

    assert result["phone"] != ""
    # Confirm digits match (strip non-digits for comparison)
    import re

    assert re.sub(r"\D", "", result["phone"]) == "15559876543"


def test_extracts_skills_section_via_mock() -> None:
    """Skills listed under a 'Skills' header are returned as a list."""
    from app.services.resume_parser import parse_resume_pdf

    mock_page = MagicMock()
    mock_page.extract_text.return_value = (
        "Alice Brown\nalice@test.com\n\nSkills\nPython, FastAPI, PostgreSQL\n"
    )
    mock_reader = MagicMock()
    mock_reader.pages = [mock_page]

    with patch("pypdf.PdfReader", return_value=mock_reader):
        result = parse_resume_pdf(b"fake-pdf")

    assert "Python" in result["skills"]
    assert "FastAPI" in result["skills"]
    assert "PostgreSQL" in result["skills"]


def test_result_dict_contains_all_schema_fields_via_mock() -> None:
    """The returned dict always contains all ResumeExtractionResult schema fields."""
    from app.services.resume_parser import parse_resume_pdf

    mock_page = MagicMock()
    mock_page.extract_text.return_value = "Name\nname@test.com\n"
    mock_reader = MagicMock()
    mock_reader.pages = [mock_page]

    with patch("pypdf.PdfReader", return_value=mock_reader):
        result = parse_resume_pdf(b"fake-pdf")

    for field in ("skills", "projects", "experience", "education", "technologies", "claims"):
        assert field in result, f"Missing schema field: {field}"
        assert isinstance(result[field], list), f"Field {field!r} should be a list"


# ---------------------------------------------------------------------------
# Tests using real PDF bytes
# ---------------------------------------------------------------------------


def test_empty_pdf_returns_empty_fields() -> None:
    """A PDF with no text content returns empty fields without raising."""
    from app.services.resume_parser import parse_resume_pdf

    empty_pdf = _make_empty_pdf()
    result = parse_resume_pdf(empty_pdf)

    assert result["email"] == ""
    assert result["phone"] == ""
    assert result["skills"] == []
    assert result["experience"] == []
    assert result["education"] == []
    assert result["claims"] == []


def test_completely_invalid_bytes_returns_empty_fields() -> None:
    """Garbage bytes never raise — parse_resume_pdf always returns a valid dict."""
    from app.services.resume_parser import parse_resume_pdf

    result = parse_resume_pdf(b"not a pdf at all \x00\x01\x02")

    assert isinstance(result, dict)
    assert result["skills"] == []
    assert result["email"] == ""
