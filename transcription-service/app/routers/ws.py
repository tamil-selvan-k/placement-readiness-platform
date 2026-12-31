from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

from app.audio import AudioBuffer, AudioValidator
from app.dependencies import get_config, get_transcription_service
from app.protocol import PartialTranscriptEvent, TranscriptionRequest
from app.transcriber import InferenceCapacityError, TranscriptionService

logger = logging.getLogger(__name__)

router = APIRouter()


def _run_stream(
    service: TranscriptionService,
    audio_bytes: bytes,
    request: TranscriptionRequest,
) -> list[PartialTranscriptEvent]:
    """Run streaming transcription in a thread. Avoids B023 lambda-in-loop."""
    return list(service.transcribe_stream(audio_bytes, request))


def _validate_audio_buffer(audio_bytes: bytes) -> str | None:
    """Validate accumulated audio buffer. Returns error message or None if valid."""
    config = get_config()
    try:
        fmt = AudioValidator.validate_format(audio_bytes, config.audio_accepted_formats)
        if fmt not in config.audio_accepted_formats:
            return f"Unsupported audio format: {fmt}"
    except ValueError as exc:
        return str(exc)
    return None


@router.websocket("/ws/transcribe")
async def ws_transcribe(websocket: WebSocket) -> None:
    """WebSocket endpoint for streaming audio transcription.

    Protocol:
      1. Client connects.
      2. Client sends binary frames containing audio data.
      3. Client sends a text frame "END" to trigger transcription.
      4. Server responds with JSON transcription result.
      5. Repeat from step 2 for next utterance, or close.

    Control messages (text frames):
      - "END"        -> transcribe accumulated audio and respond
      - "STREAM_END" -> streaming transcription with partial events
      - "RESET"      -> discard accumulated audio without transcribing
      - "PING"       -> server responds with {"type": "pong"}
      - JSON object  -> override transcription params for this session
    """
    config = get_config()
    service = get_transcription_service()
    await websocket.accept()

    buffer = AudioBuffer(max_bytes=config.ws_max_audio_bytes)
    request = TranscriptionRequest(model_id=config.model_id)

    try:
        while True:
            try:
                message = await asyncio.wait_for(
                    websocket.receive(),
                    timeout=config.ws_idle_timeout_seconds,
                )
            except TimeoutError:
                await _send_json(websocket, {"type": "error", "detail": "idle timeout"})
                break

            if message["type"] == "websocket.disconnect":
                break

            if "bytes" in message and message["bytes"]:
                chunk: bytes = message["bytes"]
                if not buffer.append(chunk):
                    await _send_json(
                        websocket,
                        {"type": "error", "detail": "audio buffer exceeds maximum size"},
                    )
                    buffer.clear()
                continue

            if "text" in message and message["text"]:
                text: str = message["text"].strip()

                if text == "END":
                    if buffer.is_empty:
                        await _send_json(
                            websocket,
                            {"type": "error", "detail": "no audio received"},
                        )
                        continue

                    audio_bytes = buffer.peek()

                    # P0-1: Validate audio format
                    validation_error = _validate_audio_buffer(audio_bytes)
                    if validation_error:
                        buffer.clear()
                        await _send_json(
                            websocket,
                            {"type": "error", "detail": validation_error},
                        )
                        continue

                    try:
                        result = await service.transcribe_audio_async(
                            audio_bytes, request
                        )
                    except InferenceCapacityError:
                        await _send_json(
                            websocket,
                            {"type": "error", "detail": "Service busy, try again later"},
                        )
                        continue
                    except Exception as exc:
                        logger.exception("Transcription failed on END")
                        await _send_json(
                            websocket,
                            {"type": "error", "detail": f"Transcription failed: {exc}"},
                        )
                        continue

                    buffer.clear()
                    await _send_json(
                        websocket,
                        {
                            "type": "transcription",
                            "text": result.text,
                            "language": result.language,
                            "duration": result.duration,
                            "segments": [s.model_dump() for s in result.segments],
                        },
                    )

                elif text == "STREAM_END":
                    if buffer.is_empty:
                        await _send_json(
                            websocket,
                            {"type": "error", "detail": "no audio received"},
                        )
                        continue

                    audio_bytes = buffer.peek()

                    # P0-1: Validate audio format
                    validation_error = _validate_audio_buffer(audio_bytes)
                    if validation_error:
                        buffer.clear()
                        await _send_json(
                            websocket,
                            {"type": "error", "detail": validation_error},
                        )
                        continue

                    try:
                        events = await asyncio.to_thread(
                            _run_stream, service, audio_bytes, request
                        )
                    except InferenceCapacityError:
                        await _send_json(
                            websocket,
                            {"type": "error", "detail": "Service busy, try again later"},
                        )
                        continue
                    except Exception as exc:
                        logger.exception("Transcription failed on STREAM_END")
                        await _send_json(
                            websocket,
                            {"type": "error", "detail": f"Transcription failed: {exc}"},
                        )
                        continue

                    buffer.clear()
                    for event in events:
                        await _send_json(
                            websocket,
                            event.model_dump(),
                        )

                    # Send final complete transcription result
                    full_text = " ".join(e.text for e in events).strip()
                    await _send_json(
                        websocket,
                        {
                            "type": "transcription",
                            "text": full_text,
                            "language": request.language,
                            "duration": None,
                            "segments": [],
                        },
                    )

                elif text == "RESET":
                    buffer.clear()
                    await _send_json(websocket, {"type": "reset", "detail": "buffer cleared"})

                elif text == "PING":
                    await _send_json(websocket, {"type": "pong"})

                elif text.startswith("{"):
                    try:
                        params = json.loads(text)

                        new_initial_prompt = params.get(
                            "initial_prompt", request.initial_prompt
                        )
                        if new_initial_prompt is not None and not config.allow_initial_prompt:
                            await _send_json(
                                websocket,
                                {
                                    "type": "error",
                                    "detail": "initial_prompt is disabled on this service",
                                },
                            )
                            continue

                        resolved_model = params.get("model", request.model_id)
                        if (
                            config.allowed_model_ids
                            and resolved_model not in config.allowed_model_ids
                        ):
                            await _send_json(
                                websocket,
                                {
                                    "type": "error",
                                    "detail": f"Model '{resolved_model}' is not allowed",
                                },
                            )
                            continue

                        request = TranscriptionRequest(
                            model_id=resolved_model,
                            language=params.get("language", request.language),
                            temperature=params.get("temperature", request.temperature),
                            vad_filter=params.get("vad_filter", request.vad_filter),
                            initial_prompt=new_initial_prompt,
                        )
                        await _send_json(
                            websocket,
                            {"type": "config_updated", "config": request.model_dump()},
                        )
                    except (ValueError, KeyError) as e:
                        await _send_json(
                            websocket,
                            {"type": "error", "detail": f"invalid config: {e}"},
                        )

    except WebSocketDisconnect:
        logger.debug("WebSocket client disconnected")
    except Exception:
        logger.exception("WebSocket error")
    finally:
        if websocket.client_state == WebSocketState.CONNECTED:
            await websocket.close()


async def _send_json(ws: WebSocket, data: dict[str, object]) -> None:
    if ws.client_state == WebSocketState.CONNECTED:
        await ws.send_json(data)
