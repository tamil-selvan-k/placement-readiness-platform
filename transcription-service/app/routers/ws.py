from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

from app.audio import AudioBuffer
from app.dependencies import get_config, get_transcription_service
from app.protocol import TranscriptionRequest

logger = logging.getLogger(__name__)

router = APIRouter()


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
      - "END"       -> transcribe accumulated audio and respond
      - "RESET"     -> discard accumulated audio without transcribing
      - "PING"      -> server responds with {"type": "pong"}
      - JSON object -> override transcription params for this session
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

                    audio_bytes = buffer.consume()
                    result = await asyncio.to_thread(
                        service.transcribe_audio,
                        audio_bytes,
                        request,
                    )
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

                elif text == "RESET":
                    buffer.clear()
                    await _send_json(websocket, {"type": "reset", "detail": "buffer cleared"})

                elif text == "PING":
                    await _send_json(websocket, {"type": "pong"})

                elif text.startswith("{"):
                    try:
                        params = json.loads(text)
                        request = TranscriptionRequest(
                            model_id=params.get("model", request.model_id),
                            language=params.get("language", request.language),
                            temperature=params.get("temperature", request.temperature),
                            vad_filter=params.get("vad_filter", request.vad_filter),
                            initial_prompt=params.get(
                                "initial_prompt", request.initial_prompt
                            ),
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
