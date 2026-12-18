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
    """CORS_ORIGINS default includes both common dev ports (3000 and 5173).
    Uses monkeypatching to bypass .env so the class default is exercised."""
    import os

    saved = os.environ.pop("CORS_ORIGINS", None)
    try:
        from pydantic_settings import SettingsConfigDict

        from app.config import Settings

        class _TestSettings(Settings):
            model_config = SettingsConfigDict(env_file=None)

        defaults = _TestSettings(
            DATABASE_URL="postgresql+asyncpg://user:pass@localhost/db",
            JWT_SECRET_KEY="test-secret-at-least-32-chars-long!!",
            ENVIRONMENT="development",
        )
        assert "http://localhost:3000" in defaults.CORS_ORIGINS
        assert "http://localhost:5173" in defaults.CORS_ORIGINS
    finally:
        if saved is not None:
            os.environ["CORS_ORIGINS"] = saved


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
