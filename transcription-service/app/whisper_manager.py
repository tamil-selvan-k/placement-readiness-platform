from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from faster_whisper import WhisperModel

from app.lifecycle import BaseModelManager

if TYPE_CHECKING:
    from app.config import TranscriptionConfig

logger = logging.getLogger(__name__)


class WhisperModelManager(BaseModelManager[WhisperModel]):
    def __init__(self, config: TranscriptionConfig) -> None:
        super().__init__(ttl=config.model_ttl)
        self._config = config

    def _create_model(self, model_id: str) -> WhisperModel:
        logger.info(
            "Loading WhisperModel %s (device=%s, compute=%s)",
            model_id,
            self._config.device,
            self._config.compute_type,
        )
        return WhisperModel(
            model_id,
            device=self._config.device,
            compute_type=self._config.compute_type,
            cpu_threads=self._config.cpu_threads,
            num_workers=self._config.num_workers,
        )
