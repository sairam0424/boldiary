"""The speech WebSocket ``/ws/stt`` (canonical contract C1).

Server events: ``ready``, ``partial``, ``final``, ``turn_end``, ``error``. Every error is fatal: the
server sends it and closes. The one idle timer runs before ``hello`` and inside an open turn only.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping
from typing import Any

from fastapi import APIRouter, WebSocket
from starlette.websockets import WebSocketDisconnect

from app.voice.stt import ProtocolError, Session

router = APIRouter()

CLOSE_NORMAL = 1000
CLOSE_UNAVAILABLE = 1011
CLOSE_TRY_AGAIN_LATER = 1013


async def _send(ws: WebSocket, event: dict[str, Any]) -> bool:
    """Send one event; False when the peer is already gone."""
    try:
        await ws.send_json(event)
    except (WebSocketDisconnect, RuntimeError):
        return False
    return True


def _control(msg: Mapping[str, Any]) -> dict[str, Any]:
    """The text frame as a dict, or a ``bad_frame`` error."""
    try:
        parsed = json.loads(msg["text"])
    except (KeyError, TypeError, ValueError):
        raise ProtocolError("bad_frame", "a text frame must be JSON") from None
    if not isinstance(parsed, dict):
        raise ProtocolError("bad_frame", "a text frame must be a JSON object")
    return parsed


@router.websocket("/ws/stt")
async def stt_socket(ws: WebSocket) -> None:
    app, settings = ws.app, ws.app.state.settings
    if not app.state.sessions.try_acquire(settings.max_sessions):
        await ws.accept()
        await _send(
            ws, {"t": "error", "code": "busy", "msg": "all sessions are in use", "fatal": True}
        )
        await ws.close(code=CLOSE_TRY_AGAIN_LATER)
        return
    sess: Session | None = None
    try:
        await ws.accept()
        while True:
            timeout = (
                settings.idle_s if sess is None or sess.turn_open else None
            )  # the one idle timer
            try:
                msg = await asyncio.wait_for(ws.receive(), timeout)
            except TimeoutError as exc:
                raise ProtocolError("idle", "no audio received") from exc
            if msg["type"] == "websocket.disconnect":
                return
            if sess is None:
                stt = app.state.stt
                if stt.model is None:
                    raise ProtocolError("stt_unavailable", stt.reason or "loading")
                sess = Session(stt.model, stt.pool, model_name=stt.model_name)
            events = (
                await sess.feed(msg["bytes"])
                if msg.get("bytes") is not None
                else await sess.control(_control(msg))
            )
            for event in events:
                if not await _send(ws, event):
                    return
    except ProtocolError as err:
        await _send(ws, {"t": "error", "code": err.code, "msg": err.msg, "fatal": True})
        try:
            await ws.close(
                code=CLOSE_UNAVAILABLE if err.code == "stt_unavailable" else CLOSE_NORMAL
            )
        except RuntimeError:
            pass  # already closed by the peer
    finally:
        app.state.sessions.release()  # never assign app.state.sessions
        if sess is not None:
            sess.close()
