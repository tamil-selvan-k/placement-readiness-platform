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
