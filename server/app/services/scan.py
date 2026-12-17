"""AV scanner: magic-bytes structural check with optional python-magic MIME detection.

This module implements a lightweight file scanner that rejects clearly malicious
files without requiring ClamAV or any external AV binary.

Security checks (in order):
1. Filename safety (null bytes, path traversal)
2. File size limit
3. Malicious byte signatures (EICAR, PE, ELF, shell scripts)
4. Polyglot detection (extension vs magic-byte MIME mismatch)
5. MIME allowlist
6. Zip bomb heuristic (central directory only — no extraction)
7. Zip nesting depth check
"""

from __future__ import annotations

import logging
import zipfile
from dataclasses import dataclass, field
from io import BytesIO
from typing import Literal

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Known-malicious signatures
# ---------------------------------------------------------------------------

# EICAR test file string
_EICAR_SIGNATURE: bytes = (
    b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
)

# Windows PE / DOS header (MZ + standard stub)
_PE_MAGIC: bytes = b"MZ"

# ELF header
_ELF_MAGIC: bytes = b"\x7fELF"

# Shell script shebangs
_SHELL_SHEBANGS: tuple[bytes, ...] = (b"#!/bin/sh", b"#!/bin/bash")

# ---------------------------------------------------------------------------
# Magic-byte → MIME mapping (fallback when python-magic is unavailable)
# ---------------------------------------------------------------------------

_MAGIC_BYTES_MAP: list[tuple[bytes, str]] = [
    (b"%PDF", "application/pdf"),
    (b"\xd0\xcf\x11\xe0", "application/msword"),  # MS Office legacy (DOC/XLS/PPT)
    (b"\x50\x4b\x03\x04", "application/zip"),       # ZIP / DOCX / XLSX / PPTX
    (b"\x7fELF", "application/x-elf"),
    (b"MZ", "application/x-dosexec"),
]

# MIME types that map to ZIP containers — may be DOCX/XLSX/etc.
_ZIP_CONTAINER_MIMES: frozenset[str] = frozenset(
    {
        "application/zip",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    }
)

# Map from file extension to expected MIME prefix
_EXTENSION_MIME_MAP: dict[str, set[str]] = {
    ".pdf": {"application/pdf"},
    ".doc": {"application/msword"},
    ".docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/zip"},
    ".txt": {"text/plain", "text/"},
    ".rtf": {"text/rtf", "application/rtf"},
}

# Maximum zip nesting depth to inspect (without extracting)
_MAX_ZIP_NESTING: int = 2


@dataclass
class ScanResult:
    """Result of a file scan."""

    status: Literal["CLEAN", "QUARANTINED"]
    reason: str | None = field(default=None)


class MagicBytesScanner:
    """Lightweight structural file scanner.

    Does NOT require ClamAV. Uses python-magic if available; falls back to
    manual magic-byte MIME detection.

    All checks are non-extracting (central-directory only for ZIPs) so the
    scanner cannot itself trigger a zip-bomb denial of service.
    """

    ZIP_BOMB_RATIO: int = 50

    def __init__(
        self,
        max_bytes: int | None = None,
        allowed_mime_types: list[str] | None = None,
    ) -> None:
        from app.config import get_settings

        settings = get_settings()
        self._max_bytes: int = (
            max_bytes if max_bytes is not None else settings.AV_MAX_FILE_BYTES
        )
        self._allowed_mimes: frozenset[str] = frozenset(
            allowed_mime_types
            if allowed_mime_types is not None
            else settings.AV_ALLOWED_MIME_TYPES
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def scan(self, data: bytes, filename: str) -> ScanResult:
        """Scan *data* bytes and return a :class:`ScanResult`.

        Never raises — all exceptions are caught and treated as QUARANTINED.
        """
        try:
            return self._scan_internal(data, filename)
        except Exception as exc:  # noqa: BLE001
            log.exception("MagicBytesScanner.scan raised unexpectedly: %s", exc)
            return ScanResult(status="QUARANTINED", reason=f"Scanner error: {exc}")

    # ------------------------------------------------------------------
    # Internal pipeline
    # ------------------------------------------------------------------

    def _scan_internal(self, data: bytes, filename: str) -> ScanResult:
        # 1. Filename safety
        filename_issue = self._check_filename(filename)
        if filename_issue:
            return ScanResult(status="QUARANTINED", reason=filename_issue)

        # 2. Size check
        if len(data) > self._max_bytes:
            return ScanResult(
                status="QUARANTINED",
                reason=(
                    f"File size {len(data)} bytes exceeds limit of {self._max_bytes} bytes"
                ),
            )

        # 3. Malicious byte signatures
        sig_reason = self._check_signatures(data)
        if sig_reason:
            return ScanResult(status="QUARANTINED", reason=sig_reason)

        # 4. MIME detection (python-magic preferred, manual fallback)
        detected_mime = self._detect_mime(data)

        # 5. Polyglot check: claimed extension vs detected MIME
        polyglot_reason = self._check_polyglot(filename, detected_mime)
        if polyglot_reason:
            return ScanResult(status="QUARANTINED", reason=polyglot_reason)

        # 6. MIME allowlist
        if detected_mime not in self._allowed_mimes:
            return ScanResult(
                status="QUARANTINED",
                reason=f"Detected MIME type '{detected_mime}' is not allowed",
            )

        # 7. Zip bomb heuristic (central directory only — no extraction)
        if detected_mime in _ZIP_CONTAINER_MIMES:
            bomb_reason = self._check_zip_bomb(data)
            if bomb_reason:
                return ScanResult(status="QUARANTINED", reason=bomb_reason)

            depth_reason = self._check_zip_nesting(data, depth=1)
            if depth_reason:
                return ScanResult(status="QUARANTINED", reason=depth_reason)

        return ScanResult(status="CLEAN", reason=None)

    # ------------------------------------------------------------------
    # Individual checks
    # ------------------------------------------------------------------

    @staticmethod
    def _check_filename(filename: str) -> str | None:
        """Reject filenames with null bytes or path-traversal sequences."""
        if "\x00" in filename:
            return "Filename contains null byte"
        if ".." in filename:
            return "Filename contains path traversal sequence"
        return None

    @staticmethod
    def _check_signatures(data: bytes) -> str | None:
        """Return a description if a known-malicious signature is found."""
        if _EICAR_SIGNATURE in data:
            return "EICAR test string detected"
        if data[:4] == b"MZ\x90\x00" or data[:2] == _PE_MAGIC:
            return "Windows PE executable detected (MZ header)"
        if data[:4] == _ELF_MAGIC:
            return "ELF executable detected"
        for shebang in _SHELL_SHEBANGS:
            if data[: len(shebang)] == shebang:
                return f"Shell script detected ({shebang.decode()!r})"
        return None

    def _detect_mime(self, data: bytes) -> str:
        """Detect MIME type using python-magic if available; else manual fallback."""
        try:
            import magic as _magic  # type: ignore[import-not-found,unused-ignore]

            detected: str = _magic.from_buffer(data, mime=True)
            # Refine: python-magic returns "application/zip" for all ZIP containers.
            # Try to narrow DOCX.
            if detected == "application/zip":
                detected = self._refine_zip_mime(data)
            return detected
        except ImportError:
            pass

        # Manual magic-byte fallback
        for magic_bytes, mime_type in _MAGIC_BYTES_MAP:
            if data[: len(magic_bytes)] == magic_bytes:
                if mime_type == "application/zip":
                    return self._refine_zip_mime(data)
                return mime_type
        return "application/octet-stream"

    @staticmethod
    def _refine_zip_mime(data: bytes) -> str:
        """Narrow a ZIP blob to DOCX/XLSX if the central directory reveals it."""
        try:
            with zipfile.ZipFile(BytesIO(data)) as zf:
                names = zf.namelist()
                if any(n.startswith("word/") for n in names):
                    return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                if any(n.startswith("xl/") for n in names):
                    return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                if any(n.startswith("ppt/") for n in names):
                    return "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        except (zipfile.BadZipFile, Exception):
            pass
        return "application/zip"

    @staticmethod
    def _check_polyglot(filename: str, detected_mime: str) -> str | None:
        """Reject files where the extension and detected MIME type disagree."""
        import os

        ext = os.path.splitext(filename.lower())[1]
        expected_mimes = _EXTENSION_MIME_MAP.get(ext)
        if expected_mimes is None:
            # Unknown extension — no polyglot check possible
            return None

        # Check if detected MIME matches any expected MIME (some are prefix checks)
        for expected in expected_mimes:
            if expected.endswith("/"):
                if detected_mime.startswith(expected):
                    return None
            elif detected_mime == expected:
                return None

        return (
            f"Polyglot file: extension '{ext}' claims {expected_mimes} "
            f"but detected MIME is '{detected_mime}'"
        )

    def _check_zip_bomb(self, data: bytes) -> str | None:
        """Check zip bomb heuristic using central directory only (no extraction).

        Rejects if uncompressed > 50 × compressed OR > AV_MAX_FILE_BYTES.
        """
        compressed_size = len(data)
        if compressed_size == 0:
            return None
        try:
            with zipfile.ZipFile(BytesIO(data)) as zf:
                total_uncompressed = sum(info.file_size for info in zf.infolist())
            if total_uncompressed > self._max_bytes:
                return (
                    f"Potential zip bomb: uncompressed size {total_uncompressed} bytes "
                    f"exceeds limit of {self._max_bytes} bytes"
                )
            ratio = total_uncompressed / compressed_size
            if ratio > self.ZIP_BOMB_RATIO:
                return (
                    f"Potential zip bomb: uncompressed size is {ratio:.0f}× "
                    f"the compressed size (limit {self.ZIP_BOMB_RATIO}×)"
                )
        except zipfile.BadZipFile:
            # Not a valid ZIP — handled by MIME allowlist
            pass
        except Exception as exc:
            log.warning("Zip bomb check error: %s", exc)
        return None

    def _check_zip_nesting(self, data: bytes, depth: int) -> str | None:
        """Reject deeply nested archives without extracting them.

        Reads only entry names from the central directory; never decompresses.
        """
        if depth > _MAX_ZIP_NESTING:
            return f"Archive nesting depth exceeds limit ({_MAX_ZIP_NESTING})"
        try:
            with zipfile.ZipFile(BytesIO(data)) as zf:
                for info in zf.infolist():
                    if info.filename.lower().endswith(".zip"):
                        # Found a nested zip — check name only, do NOT read the bytes
                        return (
                            f"Nested archive detected at depth {depth}: "
                            f"'{info.filename}' (limit {_MAX_ZIP_NESTING})"
                        )
        except (zipfile.BadZipFile, Exception):
            pass
        return None
