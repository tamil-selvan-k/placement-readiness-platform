"""Application configuration via pydantic-settings."""

from pydantic_settings import BaseSettings, SettingsConfigDict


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

    # Cookies — set SECURE_COOKIES=true in production (requires HTTPS)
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

    # Transcription service
    TRANSCRIPTION_SERVICE_URL: str = "http://localhost:8001"
    # Must match TRANSCRIPTION_SERVICE_AUTH_TOKEN in transcription-service/.env
    # Leave empty in dev (auth disabled). Required in production.
    TRANSCRIPTION_SERVICE_AUTH_TOKEN: str = ""

    # Coding platform
    CODING_PLATFORM_PROVIDER: str = "mock"
    CODING_PLATFORM_API_KEY: str = ""

    # File storage — set STORAGE_BACKEND=s3 to use S3; leave "local" for dev
    STORAGE_BACKEND: str = "local"
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_REGION: str = "us-east-1"
    S3_BUCKET_NAME: str = "placement-readiness-files"
    # Seconds a presigned PUT/GET URL remains valid
    S3_PRESIGN_EXPIRY_SECONDS: int = 3600


def get_settings() -> Settings:
    """Return application settings (cached at module level)."""
    return _settings


_settings = Settings()
