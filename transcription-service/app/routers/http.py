from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.dependencies import get_config, get_transcription_service
from app.protocol import TranscriptionRequest, TranscriptionResult
from app.transcriber import TranscriptionService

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
async def health() -> dict[str, str]:
    return {"status": "healthy"}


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
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty audio file")

    request = TranscriptionRequest(
        model_id=model or get_config().model_id,
        language=language,
        temperature=temperature,
        vad_filter=vad_filter,
        initial_prompt=initial_prompt,
    )

    try:
        return service.transcribe_audio(content, request)
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Transcription failed: {exc}"
        ) from exc
