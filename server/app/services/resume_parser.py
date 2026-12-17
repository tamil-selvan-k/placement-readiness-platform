"""Deterministic PDF resume parser (OpenResume approach — no LLM)."""

from __future__ import annotations

import io
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Section-header detection
# ---------------------------------------------------------------------------

_SECTION_PATTERNS: dict[str, re.Pattern[str]] = {
    "skills": re.compile(
        r"^(skills?|technical\s+skills?|core\s+competencies|areas?\s+of\s+expertise)\s*:?\s*$",
        re.I,
    ),
    "experience": re.compile(
        r"^(experience|work\s+experience|employment|work\s+history|professional\s+experience|career)\s*:?\s*$",
        re.I,
    ),
    "education": re.compile(
        r"^(education|academic|academic\s+background|educational\s+background|qualifications?)\s*:?\s*$",
        re.I,
    ),
    "projects": re.compile(
        r"^(projects?|personal\s+projects?|side\s+projects?|notable\s+projects?)\s*:?\s*$",
        re.I,
    ),
    "technologies": re.compile(
        r"^(technologies|tech\s+stack|tools?\s*&?\s*technologies?|languages?\s*&?\s*tools?)\s*:?\s*$",
        re.I,
    ),
    "certifications": re.compile(
        r"^(certifications?|certificates?|licenses?\s*(and\s+certifications?)?)\s*:?\s*$",
        re.I,
    ),
    "summary": re.compile(
        r"^(summary|objective|professional\s+summary|profile|about\s+me?|overview)\s*:?\s*$",
        re.I,
    ),
    "links": re.compile(
        r"^(links?|urls?|social|web\s+presence|online\s+profiles?)\s*:?\s*$",
        re.I,
    ),
}

# ---------------------------------------------------------------------------
# Regex patterns for inline field extraction
# ---------------------------------------------------------------------------

_EMAIL_RE = re.compile(r"[\w.+\-]+@[\w\-]+\.[a-z]{2,}", re.I)
_PHONE_RE = re.compile(
    r"(?:\+?\d[\d\s\-().]{7,}\d)"
)
_URL_RE = re.compile(
    r"https?://[^\s)>\"]+|(?:linkedin|github)\.com/[^\s)>\"]+",
    re.I,
)
_BULLET_RE = re.compile(r"^[\u2022\u2023\u25e6\u2219\u2043\-\*\+]\s+")
_ACTION_VERB_RE = re.compile(
    r"^(led|built|developed|designed|implemented|created|managed|delivered|reduced|increased|"
    r"improved|optimized|architected|engineered|collaborated|coordinated|mentored|automated|"
    r"deployed|maintained|refactored|migrated|integrated|launched|scaled|analyzed|researched)",
    re.I,
)


# ---------------------------------------------------------------------------
# Text extraction from PDF
# ---------------------------------------------------------------------------


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    """Extract all text from a PDF, returning a single string.

    Returns an empty string on any error.
    """
    try:
        import pypdf

        reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
        parts: list[str] = []
        for page in reader.pages:
            try:
                text = page.extract_text() or ""
                parts.append(text)
            except Exception:  # noqa: BLE001
                pass
        return "\n".join(parts)
    except Exception:  # noqa: BLE001
        return ""


# ---------------------------------------------------------------------------
# Section parsing
# ---------------------------------------------------------------------------


def _classify_section(line: str) -> str | None:
    """Return the section key if the line is a section header, else None."""
    stripped = line.strip()
    if not stripped:
        return None
    for key, pattern in _SECTION_PATTERNS.items():
        if pattern.match(stripped):
            return key
    return None


def _split_into_sections(lines: list[str]) -> dict[str, list[str]]:
    """Walk the lines and bucket them into named sections.

    Lines before the first recognised header go into the special "header" bucket
    (name, contact info, links).
    """
    sections: dict[str, list[str]] = {"header": []}
    current_section = "header"
    for line in lines:
        section_key = _classify_section(line)
        if section_key is not None:
            current_section = section_key
            sections.setdefault(current_section, [])
        else:
            sections.setdefault(current_section, [])
            sections[current_section].append(line)
    return sections


# ---------------------------------------------------------------------------
# Field extractors
# ---------------------------------------------------------------------------


def _extract_skills(lines: list[str]) -> list[str]:
    """Extract individual skill tokens from a skills section."""
    skills: list[str] = []
    for line in lines:
        clean = line.strip().lstrip("\u2022\u2023\u25e6\u2219\u2043-*+ ")
        # Split by common delimiters
        for token in re.split(r"[,;|/]", clean):
            token = token.strip()
            if 1 < len(token) <= 60:
                skills.append(token)
    return skills


def _group_entries(lines: list[str]) -> list[dict[str, Any]]:
    """Group consecutive non-empty lines into entry dicts.

    Each blank-line-separated block becomes one entry with key "raw".
    """
    entries: list[dict[str, Any]] = []
    current: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped:
            current.append(stripped)
        else:
            if current:
                entries.append({"raw": " | ".join(current)})
                current = []
    if current:
        entries.append({"raw": " | ".join(current)})
    return entries


def _extract_links_from_text(text: str) -> list[str]:
    return list(dict.fromkeys(_URL_RE.findall(text)))  # deduplicate, preserve order


def _extract_claims(lines: list[str]) -> list[str]:
    """Extract lines that look like bullet-point achievements."""
    claims: list[str] = []
    for line in lines:
        stripped = line.strip()
        if _BULLET_RE.match(stripped):
            claims.append(_BULLET_RE.sub("", stripped).strip())
        elif _ACTION_VERB_RE.match(stripped):
            claims.append(stripped)
    return claims


def _infer_name(header_lines: list[str]) -> str:
    """Heuristically pick the person's name from the top of the resume.

    Strategy: find the first line that is NOT an email, URL, or phone number
    and looks like a name (1–4 words, each title-cased or all-caps).
    """
    name_re = re.compile(r"^([A-Z][a-z]+(?:\s+[A-Z][a-zA-Z'\-]+){0,3})$")
    for line in header_lines[:8]:
        clean = line.strip()
        if not clean:
            continue
        if _EMAIL_RE.search(clean) or _URL_RE.search(clean):
            continue
        if _PHONE_RE.search(clean) and len(clean) <= 20:
            continue
        if name_re.match(clean):
            return clean
        # All-caps names like "JOHN SMITH"
        if re.match(r"^[A-Z][A-Z\s\-']{1,40}$", clean) and " " in clean:
            return clean.title()
    return ""


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def parse_resume_pdf(pdf_bytes: bytes) -> dict[str, Any]:
    """Extract structured resume data from PDF bytes.

    Returns a dict compatible with ResumeExtractionResult schema.
    Never raises — returns empty fields on any parse failure.
    """
    empty: dict[str, Any] = {
        # ResumeExtractionResult schema fields
        "skills": [],
        "projects": [],
        "experience": [],
        "education": [],
        "technologies": [],
        "claims": [],
        # Extended contact / meta fields
        "name": "",
        "email": "",
        "phone": "",
        "location": "",
        "summary": "",
        "certifications": [],
        "links": [],
    }

    try:
        raw_text = _extract_pdf_text(pdf_bytes)
        if not raw_text.strip():
            return empty

        lines = raw_text.splitlines()
        sections = _split_into_sections(lines)
        full_text = raw_text  # for regex sweeps that span all pages

        # --- Contact info from anywhere in the document ---
        email_match = _EMAIL_RE.search(full_text)
        email = email_match.group(0) if email_match else ""

        phone_candidates = _PHONE_RE.findall(full_text)
        # Filter out things that are clearly not phone numbers (too short, all same digit)
        phone = ""
        for cand in phone_candidates:
            digits = re.sub(r"\D", "", cand)
            if 7 <= len(digits) <= 15:
                phone = cand.strip()
                break

        links = _extract_links_from_text(full_text)

        # --- Name from header block ---
        header_lines = sections.get("header", [])
        name = _infer_name(header_lines)

        # --- Summary ---
        summary_lines = sections.get("summary", [])
        summary = " ".join(line.strip() for line in summary_lines if line.strip())

        # --- Skills ---
        skills_lines = sections.get("skills", [])
        skills = _extract_skills(skills_lines) if skills_lines else []

        # --- Technologies: dedicated section or fall through to skills ---
        tech_lines = sections.get("technologies", [])
        technologies = _extract_skills(tech_lines) if tech_lines else []

        # --- Experience ---
        exp_lines = sections.get("experience", [])
        experience = _group_entries(exp_lines) if exp_lines else []

        # --- Education ---
        edu_lines = sections.get("education", [])
        education = _group_entries(edu_lines) if edu_lines else []

        # --- Projects ---
        proj_lines = sections.get("projects", [])
        projects = _group_entries(proj_lines) if proj_lines else []

        # --- Certifications ---
        cert_lines = sections.get("certifications", [])
        certifications = [
            line.strip().lstrip("\u2022\u2023\u25e6-*+ ")
            for line in cert_lines
            if line.strip()
        ]

        # --- Claims: bullet-point achievements from experience/projects sections ---
        claims_source = exp_lines + proj_lines + sections.get("header", [])
        claims = _extract_claims(claims_source)

        return {
            "skills": skills,
            "projects": projects,
            "experience": experience,
            "education": education,
            "technologies": technologies,
            "claims": claims,
            "name": name,
            "email": email,
            "phone": phone,
            "location": "",
            "summary": summary,
            "certifications": certifications,
            "links": links,
        }

    except Exception:  # noqa: BLE001
        logger.exception("parse_resume_pdf: unexpected error — returning empty result")
        return empty
