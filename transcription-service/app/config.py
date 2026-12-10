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
