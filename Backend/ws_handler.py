"""Asynchronous connection loop for simulation WebSocket sessions.

``serve_connection`` is written against two small callables instead of a
framework object, so it can be exercised without a web server.
``serve_websocket`` adapts any object with the Starlette ``WebSocket`` surface
(``accept``, ``receive``, ``send_json``) to those callables.

All outgoing messages go through a single queue drained by one task, which
delivers them in the order they were produced: every progress payload
precedes the final ``result`` message.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Awaitable, Callable, Dict, Optional

from session import (ERROR_INTERNAL, ERROR_INVALID_JSON,
                     ERROR_INVALID_MESSAGE, RUN_MESSAGE_TYPES, RunRequest,
                     SessionError, SimulationBusy, SimulationSession)

RESULT_MESSAGE_TYPE = "result"
ERROR_MESSAGE_TYPE = "error"

ReceiveCallable = Callable[[], Awaitable[Optional[str]]]
SendCallable = Callable[[Dict[str, Any]], Awaitable[None]]

logger = logging.getLogger(__name__)


class ConnectionClosed(Exception):
    """Raised by the receive and send callables when the peer is gone."""


async def serve_websocket(websocket: Any, session: SimulationSession) -> None:
    """Accepts a Starlette-style WebSocket and serves it until it closes.

    Args:
        websocket: Object exposing ``accept()``, ``receive()`` returning ASGI
            message dicts, and ``send_json(data)``.
        session: State holder for this connection.
    """
    await websocket.accept()

    async def receive() -> Optional[str]:
        message = await websocket.receive()
        if message["type"] == "websocket.disconnect":
            raise ConnectionClosed()
        return message.get("text")

    async def send(message: Dict[str, Any]) -> None:
        try:
            await websocket.send_json(message)
        except Exception as exc:
            logger.debug("send_json failed", exc_info=True)
            raise ConnectionClosed() from exc

    await serve_connection(receive, send, session)


async def serve_connection(receive: ReceiveCallable, send: SendCallable,
                           session: SimulationSession) -> None:
    """Serves one client connection until it closes.

    When the connection ends, the session is closed, which aborts a running
    simulation at its next progress emission, and the function returns only
    after the simulation thread has stopped.

    Args:
        receive: Awaitable returning the next text frame, ``None`` for a
            non-text frame, and raising :class:`ConnectionClosed` once the
            peer disconnects.
        send: Awaitable delivering one JSON message to the client, raising
            :class:`ConnectionClosed` if the peer is gone.
        session: State holder for this connection.
    """
    outbound: asyncio.Queue = asyncio.Queue()
    sender = asyncio.create_task(_pump(outbound, send))
    active_run: Optional[asyncio.Task] = None
    try:
        outbound.put_nowait(session.start_message())
        while True:
            try:
                raw = await receive()
            except ConnectionClosed:
                break
            request_type = None
            try:
                message = _decode(raw)
                request_type = _request_type(message)
                if request_type in RUN_MESSAGE_TYPES:
                    if active_run is not None and not active_run.done():
                        raise SimulationBusy()
                    request = session.prepare_run(message)
                    active_run = asyncio.create_task(
                        _execute(session, request, request_type, outbound))
                else:
                    outbound.put_nowait(session.handle(message))
            except SessionError as exc:
                outbound.put_nowait(_error(exc.code, exc.message, request_type))
            except Exception:
                logger.exception("Unexpected failure while handling a message")
                outbound.put_nowait(_error(
                    ERROR_INTERNAL, "Internal error while handling the message.",
                    request_type))
    finally:
        session.close()
        if active_run is not None:
            await active_run
        outbound.put_nowait(None)
        await sender


async def _execute(session: SimulationSession, request: RunRequest,
                   request_type: str, outbound: asyncio.Queue) -> None:
    loop = asyncio.get_running_loop()

    def forward(payload: Dict[str, Any]) -> None:
        loop.call_soon_threadsafe(outbound.put_nowait, dict(payload))

    try:
        envelope = await asyncio.to_thread(session.execute, request, forward)
    except SessionError as exc:
        outbound.put_nowait(_error(exc.code, exc.message, request_type))
        return
    except Exception:
        logger.exception("Simulation task failed")
        outbound.put_nowait(_error(
            ERROR_INTERNAL, "Internal error while running the simulation.",
            request_type))
        return
    outbound.put_nowait({**envelope, "type": RESULT_MESSAGE_TYPE})


async def _pump(outbound: asyncio.Queue, send: SendCallable) -> None:
    while True:
        message = await outbound.get()
        if message is None:
            return
        try:
            await send(message)
        except ConnectionClosed:
            return
        except Exception:
            logger.exception("Failed to send a message; dropping the writer")
            return


def _decode(raw: Optional[str]) -> Dict[str, Any]:
    if raw is None:
        raise SessionError(ERROR_INVALID_MESSAGE,
                           "Only text frames are supported.")
    try:
        message = json.loads(raw)
    except (ValueError, RecursionError):
        raise SessionError(ERROR_INVALID_JSON, "Invalid JSON.") from None
    if not isinstance(message, dict):
        raise SessionError(ERROR_INVALID_MESSAGE, "Expected a JSON object.")
    return message


def _request_type(message: Dict[str, Any]) -> Optional[str]:
    message_type = message.get("type")
    return message_type if isinstance(message_type, str) else None


def _error(code: str, message: str,
           request_type: Optional[str] = None) -> Dict[str, Any]:
    reply: Dict[str, Any] = {
        "type": ERROR_MESSAGE_TYPE, "code": code, "message": message}
    if request_type is not None:
        reply["request"] = request_type
    return reply
