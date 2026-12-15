"""Tests for application configuration."""

from app.config import get_settings


def test_default_settings() -> None:
    """Settings should have sensible defaults."""
    settings = get_settings()
    assert "postgresql" in settings.DATABASE_URL
    assert settings.JWT_ALGORITHM == "HS256"
    assert settings.ACCESS_TOKEN_EXPIRE_MINUTES == 15
    assert settings.REFRESH_TOKEN_EXPIRE_DAYS == 7


def test_settings_cors_origins() -> None:
    """CORS_ORIGINS should include localhost:3000 by default."""
    settings = get_settings()
    assert "http://localhost:3000" in settings.CORS_ORIGINS


def test_cors_origin_regex_default_is_empty() -> None:
    """CORS_ORIGIN_REGEX must default to empty string so *.local is NOT enabled
    without explicit opt-in. A non-empty default would allow any *.local origin
    on campus LANs to make credentialed cross-origin requests."""
    settings = get_settings()
    assert settings.CORS_ORIGIN_REGEX == ""


def test_cors_origin_regex_empty_disables_via_or_none() -> None:
    """The `or None` guard in main.py converts empty string to None, which tells
    CORSMiddleware to disable regex matching entirely."""
    settings = get_settings()
    # Simulate what main.py does: settings.CORS_ORIGIN_REGEX or None
    effective = settings.CORS_ORIGIN_REGEX or None
    assert effective is None, (
        "empty CORS_ORIGIN_REGEX must produce None so CORSMiddleware skips regex matching"
    )
