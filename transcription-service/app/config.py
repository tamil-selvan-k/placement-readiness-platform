from __future__ import annotations

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

Device = Literal["cpu", "cuda", "auto"]
Quantization = Literal[
    "int8",
    "int8_float16",
    "int8_float32",
    "int16",
    "float16",
    "float32",
    "default",
]


class TranscriptionConfig(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TRANSCRIPTION_",
        env_nested_delimiter="__",
    )

    model_id: str = Field(default="large-v3")
    device: Device = Field(default="auto")
    compute_type: Quantization = Field(default="default")
    cpu_threads: int = Field(default=0)
    num_workers: int = Field(default=1)

    model_ttl: int = Field(default=300, ge=-1)

    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8001)

    allowed_origins: list[str] = Field(
        default=["http://localhost:3000", "http://localhost:8000"]
    )

    ws_max_audio_bytes: int = Field(default=50 * 1024 * 1024)
    ws_idle_timeout_seconds: float = Field(default=300.0)

    # P0-1: Standard audio protocol
    audio_sample_rate: int = Field(default=16000)
    audio_channels: int = Field(default=1)
    audio_bit_depth: int = Field(default=16)
    audio_encoding: str = Field(default="pcm_s16le")
    audio_accepted_formats: list[str] = Field(
        default=["wav", "webm", "ogg", "mp3", "flac", "raw"]
    )

    # P0-3: Service authentication
    service_auth_token: str | None = Field(default=None)

    # P1-2: Bounded inference concurrency
    max_concurrent_inferences: int = Field(default=4)
    inference_queue_size: int = Field(default=8)

    # P2-1: Model warm-up
    warmup_on_startup: bool = Field(default=False)

    # Security: allowlist of permitted model IDs (empty = any model allowed, dev only)
    # e.g. TRANSCRIPTION_ALLOWED_MODEL_IDS=["large-v3","medium"]
    allowed_model_ids: list[str] = Field(default=[])

    # Security: allow callers to supply initial_prompt (disabled by default)
    # Enable only for trusted internal callers that need Whisper prompt injection.
    allow_initial_prompt: bool = Field(default=False)
