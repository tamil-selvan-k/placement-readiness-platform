"""Read the canonical platform version from the repository root."""

from pathlib import Path


def get_platform_version() -> str:
    """Return the platform version stored in the root VERSION file."""
    version_file = Path(__file__).resolve().parents[2] / "VERSION"
    try:
        version = version_file.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise RuntimeError(
            f"Unable to read the canonical platform version file: {version_file}"
        ) from exc

    if not version:
        raise RuntimeError(f"The canonical platform version file is empty: {version_file}")

    return version
