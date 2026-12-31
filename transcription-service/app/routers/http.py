from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.audio import AudioValidator
from app.dependencies import get_config, get_model_manager, get_transcription_service
from app.protocol import TranscriptionRequest, TranscriptionResult
from app.transcriber import InferenceCapacityError, TranscriptionService

logger = logging.getLogger(__name__)

router = APIRouter()


ServiceDep = Annotated[TranscriptionService, Depends(get_transcription_service)]


@router.get("/")
async def root() -> dict[str, str]:
    config = get_config()
    return {
        "status": "ok",
        "service": "transcription-service",
        "engine": f"whisper-{config.model_id}",
    }


@router.get("/health")
async def health() -> dict[str, Any]:
    config = get_config()
    service = get_transcription_service()
    manager = get_model_manager()

    # Check if the default model is loaded
    model_loaded: str | None = None
    with manager._lock:
        wrapper = manager._models.get(config.model_id)
        if wrapper is not None and wrapper.model is not None:
            model_loaded = config.model_id

    return {
        "status": "healthy",
        "ready": model_loaded is not None,
        "model_loaded": model_loaded,
        "active_inferences": service.active_inferences,
        "queued_inferences": service.queued_inferences,
    }


@router.get("/health/ready")
async def health_ready() -> dict[str, Any]:
    """Kubernetes readiness probe. Returns 200 if model is loaded, 503 if not."""
    config = get_config()
    manager = get_model_manager()

    with manager._lock:
        wrapper = manager._models.get(config.model_id)
        is_ready = wrapper is not None and wrapper.model is not None

    if not is_ready:
        raise HTTPException(status_code=503, detail="Model not loaded")

    return {"status": "ready", "model": config.model_id}


@router.post("/transcribe", response_model=TranscriptionResult)
async def transcribe(
    service: ServiceDep,
    file: UploadFile = File(...),  # noqa: B008
    language: str | None = Form(default=None),
    model: str | None = Form(default=None),
    temperature: float = Form(default=0.0),
    vad_filter: bool = Form(default=True),
    initial_prompt: str | None = Form(default=None),
) -> Any:
    config = get_config()
    # Bound the read itself, not just the later inference step, so oversized
    # multipart uploads cannot be fully buffered in application memory.
    content = await file.read(config.ws_max_audio_bytes + 1)
    if len(content) > config.ws_max_audio_bytes:
        raise HTTPException(status_code=413, detail="Audio file exceeds the maximum allowed size")
    if not content:
        raise HTTPException(status_code=400, detail="Empty audio file")

    # P0-1: Validate audio format before transcription
    try:
        fmt = AudioValidator.validate_format(content, config.audio_accepted_formats)
        if fmt not in config.audio_accepted_formats:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported audio format: {fmt}",
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    resolved_model = model or config.model_id
    if config.allowed_model_ids and resolved_model not in config.allowed_model_ids:
        raise HTTPException(
            status_code=400,
            detail=f"Model '{resolved_model}' is not in the allowed model list",
        )

    if initial_prompt is not None and not config.allow_initial_prompt:
        raise HTTPException(
            status_code=400,
            detail="initial_prompt is disabled on this service",
        )

    request = TranscriptionRequest(
        model_id=resolved_model,
        language=language,
        temperature=temperature,
        vad_filter=vad_filter,
        initial_prompt=initial_prompt,
    )

    try:
        return await service.transcribe_audio_async(content, request)
    except InferenceCapacityError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Transcription failed: {exc}"
        ) from exc
