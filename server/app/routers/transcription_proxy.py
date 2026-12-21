"""WebSocket proxy: forwards /transcription/ws/transcribe to the transcription service."""

import asyncio
import contextlib
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from app.config import get_settings

logger = logging.getLogger(__name__)

router = APIRouter()


@router.websocket("/transcription/ws/transcribe")
async def transcription_proxy(client_ws: WebSocket) -> None:
    """Proxy WebSocket from browser to the internal transcription service.

    Uses two concurrent tasks (client->service, service->client).  When either
    side disconnects the peer task is cancelled so both connections are torn down
    promptly — no hung tasks or resource leaks.
    """
    await client_ws.accept()
    settings = get_settings()
    target = settings.TRANSCRIPTION_SERVICE_URL.replace("http://", "ws://").replace(
        "https://", "wss://"
    )
    target_url = f"{target}/ws/transcribe"

    try:
        async with connect(target_url) as svc_ws:

            async def client_to_service() -> None:
                """Forward messages from browser client to transcription service."""
                try:
                    while True:
                        msg = await client_ws.receive()
                        # Starlette returns a disconnect message when client leaves
                        if msg.get("type") == "websocket.disconnect":
                            break
                        if "bytes" in msg and msg["bytes"]:
                            await svc_ws.send(msg["bytes"])
                        elif "text" in msg and msg["text"]:
                            await svc_ws.send(msg["text"])
                except (WebSocketDisconnect, ConnectionClosed, asyncio.CancelledError):
                    pass
                except Exception:
                    logger.debug("client_to_service relay error", exc_info=True)

            async def service_to_client() -> None:
                """Forward messages from transcription service back to browser."""
                try:
                    async for msg in svc_ws:
                        if client_ws.client_state != WebSocketState.CONNECTED:
                            break
                        if isinstance(msg, bytes):
                            await client_ws.send_bytes(msg)
                        else:
                            await client_ws.send_text(msg)
                except (ConnectionClosed, WebSocketDisconnect, asyncio.CancelledError):
                    pass
                except Exception:
                    logger.debug("service_to_client relay error", exc_info=True)

            # Run both relay loops; when either finishes (disconnect on one
            # side), cancel the other so we don't leak a hanging task.
            tasks = [
                asyncio.create_task(client_to_service()),
                asyncio.create_task(service_to_client()),
            ]
            try:
                _done, pending = await asyncio.wait(
                    tasks, return_when=asyncio.FIRST_COMPLETED
                )
            finally:
                for t in tasks:
                    t.cancel()
                # Allow cancellation to propagate before tearing down connections
                await asyncio.gather(*tasks, return_exceptions=True)

            # Explicitly close the service-side WS so the transcription service
            # knows the session ended (the ``async with connect`` context will
            # also attempt to close, but doing it here is more prompt).
            with contextlib.suppress(Exception):
                await svc_ws.close()

    except Exception as exc:
        logger.warning("Transcription proxy error: %s", exc)
        try:
            if client_ws.client_state == WebSocketState.CONNECTED:
                await client_ws.send_json(
                    {"type": "error", "text": "Transcription service unavailable."}
                )
        except Exception:
            pass
    finally:
        try:
            if client_ws.client_state == WebSocketState.CONNECTED:
                await client_ws.close()
        except Exception:
            pass
