from __future__ import annotations

from functools import lru_cache

from app.config import TranscriptionConfig
from app.transcriber import TranscriptionService
from app.whisper_manager import WhisperModelManager


@lru_cache
def get_config() -> TranscriptionConfig:
    return TranscriptionConfig()


@lru_cache
def get_model_manager() -> WhisperModelManager:
    config = get_config()
    return WhisperModelManager(config)


@lru_cache
def get_transcription_service() -> TranscriptionService:
    config = get_config()
    manager = get_model_manager()
    return TranscriptionService(
        model_manager=manager,
        default_model_id=config.model_id,
        max_concurrent=config.max_concurrent_inferences,
        queue_size=config.inference_queue_size,
    )
