"""Application configuration via pydantic-settings."""

import logging
import secrets

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_config_logger = logging.getLogger(__name__)

# Permitted loopback prefixes for AV_INTERNAL_BASE_URL (SSRF guard)
_LOOPBACK_PREFIXES: tuple[str, ...] = (
    "http://localhost",
    "http://127.0.0.1",
)


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://localhost:5432/placement_readiness"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # JWT
    JWT_SECRET_KEY: str = "CHANGE-ME-IN-PRODUCTION"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # CORS — exact origins (JSON array in .env):
    #   CORS_ORIGINS=["http://localhost:5173","http://localhost:3000"]
    CORS_ORIGINS: list[str] = ["http://localhost:3000", "http://localhost:5173"]

    # CORS — regex for pattern-matched origins (empty string = disabled, the default).
    # Opt in per environment, e.g. in .env:
    #   CORS_ORIGIN_REGEX=https?://[^/]*\.local(:\d+)?
    CORS_ORIGIN_REGEX: str = ""

    # Cookies — set True in production (HTTPS). False is safe for local HTTP dev.
    SECURE_COOKIES: bool = False

    # LLM provider — set LLM_PROVIDER to switch (deepseek|openai|groq|gemini)
    # Only LLM_PROVIDER + LLM_API_KEY are required; base URL and model default
    # to sensible values per provider so a single env change switches everything.
    LLM_PROVIDER: str = "deepseek"
    LLM_API_KEY: str = ""
    # Leave blank to use the provider default base URL
    LLM_API_BASE_URL: str = ""
    # Leave blank to use the provider default model
    LLM_MODEL: str = ""
    LLM_MAX_TOKENS: int = 2048
    LLM_TEMPERATURE: float = 0.7
    LLM_MAX_PROMPT_TOKENS: int = 6000

    # Transcription service
    TRANSCRIPTION_SERVICE_URL: str = "http://localhost:8001"
    # Must match TRANSCRIPTION_SERVICE_AUTH_TOKEN in transcription-service/.env
    # Leave empty in dev (auth disabled). Required in production.
    TRANSCRIPTION_SERVICE_AUTH_TOKEN: str = ""

    # Coding platform
    CODING_PLATFORM_PROVIDER: str = "mock"
    CODING_PLATFORM_API_KEY: str = ""

    # Connection pool settings (passed to SQLAlchemy async engine)
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_RECYCLE: int = 3600  # seconds

    # Environment — "production" | "development" | "test"
    ENVIRONMENT: str = "development"

    # Rate limiting
    RATE_LIMIT_DEFAULT_RPM: int = 100   # requests/minute per IP
    RATE_LIMIT_WS_RPM: int = 10        # WebSocket connections/minute per user
    # Trusted reverse-proxy CIDRs for X-Forwarded-For (empty = trust none)
    # e.g. TRUSTED_PROXY_CIDRS=["10.0.0.0/8","172.16.0.0/12"]
    TRUSTED_PROXY_CIDRS: list[str] = []

    # Internal API secret for loopback endpoints (empty = dev mode, no auth)
    # Set a strong random value in production via INTERNAL_API_SECRET env var.
    INTERNAL_API_SECRET: str = ""

    # File storage — S3 is the only supported backend.
    # STORAGE_BACKEND is accepted for backwards-compat with existing .env files but
    # the value is never branched on; storage.py always uses S3StorageBackend.
    STORAGE_BACKEND: str = "s3"
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_REGION: str = "us-east-1"
    S3_BUCKET_NAME: str = "placement-readiness-files"
    # Seconds a presigned PUT/GET URL remains valid
    S3_PRESIGN_EXPIRY_SECONDS: int = 3600

    # ---------------------------------------------------------------------------
    # AV scanning
    # ---------------------------------------------------------------------------

    # Maximum file size accepted for scanning (default 10 MB).
    AV_MAX_FILE_BYTES: int = 10 * 1024 * 1024

    # MIME types that the scanner considers safe for resume uploads.
    # Set via environment as a JSON array:
    #   AV_ALLOWED_MIME_TYPES='["application/pdf","text/plain"]'
    AV_ALLOWED_MIME_TYPES: list[str] = [
        "application/pdf",
        "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "text/plain",
        "text/rtf",
        "application/rtf",
    ]

    # Base URL for the internal scan-result callback.
    # MUST be a loopback address (http://localhost or http://127.0.0.1).
    AV_INTERNAL_BASE_URL: str = "http://localhost:8000"

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> "Settings":
        # V-03: JWT secret validation is decoupled from SECURE_COOKIES.
        # Any non-development/test environment must have a changed, strong secret.
        if self.ENVIRONMENT not in ("development", "test"):
            if self.JWT_SECRET_KEY == "CHANGE-ME-IN-PRODUCTION":
                raise ValueError(
                    "JWT_SECRET_KEY must be changed from the default value in production"
                )
            if len(self.JWT_SECRET_KEY) < 32:
                raise ValueError(
                    "JWT_SECRET_KEY must be at least 32 characters for sufficient entropy"
                )
        # V-08: Warn when SECURE_COOKIES is disabled in a non-dev environment.
        if self.ENVIRONMENT not in ("development", "test") and not self.SECURE_COOKIES:
            _config_logger.warning(
                "SECURE_COOKIES=False in a non-development environment. "
                "Auth cookies will not have the Secure flag; use only behind HTTPS termination."
            )
        return self

    @model_validator(mode="after")
    def _validate_internal_secret(self) -> "Settings":
        # V-04: Enforce INTERNAL_API_SECRET in non-dev environments.
        if self.ENVIRONMENT == "development" and not self.INTERNAL_API_SECRET:
            # Auto-generate for developer convenience; log so it is visible.
            self.INTERNAL_API_SECRET = secrets.token_hex(32)
            _config_logger.warning(
                "INTERNAL_API_SECRET not configured; auto-generated for development: %s",
                self.INTERNAL_API_SECRET,
            )
        elif self.ENVIRONMENT not in ("development", "test") and not self.INTERNAL_API_SECRET:
            raise ValueError(
                "INTERNAL_API_SECRET must be set to a strong random value in production"
            )
        return self

    @model_validator(mode="after")
    def _validate_av_internal_base_url(self) -> "Settings":
        """SSRF guard: AV_INTERNAL_BASE_URL must be a loopback address."""
        url = self.AV_INTERNAL_BASE_URL
        if not any(url.startswith(prefix) for prefix in _LOOPBACK_PREFIXES):
            raise ValueError(
                f"AV_INTERNAL_BASE_URL must be a loopback address "
                f"(http://localhost or http://127.0.0.1), got: {url!r}"
            )
        return self


def get_settings() -> Settings:
    """Return application settings (cached at module level)."""
    return _settings


_settings = Settings()
