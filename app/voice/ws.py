"""The speech WebSocket ``/ws/stt`` (canonical contract C1).

Server events: ``ready``, ``partial``, ``final``, ``turn_end``, ``error``. ``turn_end`` carries
``alts``: up to four other hypotheses of the turn (an empty list when there are none or N-best is
off, see ``stt.NBEST_ALTERNATIVES``). Every error is fatal: the server sends it and closes. Two
timers bound a session: ``settings.idle_s`` runs before ``hello`` and inside an open turn, and
``BETWEEN_TURN_IDLE_S`` runs between turns, so no socket holds one of the few session slots for
ever. The between-turn timer starts when a turn ends (or at ``hello``) and only a new turn restarts
it; a message that changes nothing does not. A slot is given back before the close handshake
starts, because a peer that does not answer the handshake would otherwise keep it for seconds.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import Mapping
from typing import Any

from fastapi import APIRouter, WebSocket
from starlette.websockets import WebSocketDisconnect

from app.health import SessionCounter
from app.voice.stt import ProtocolError, Session

log = logging.getLogger(__name__)

router = APIRouter()

CLOSE_NORMAL = 1000
CLOSE_UNAVAILABLE = 1011
CLOSE_TRY_AGAIN_LATER = 1013
BETWEEN_TURN_IDLE_S = 300.0  # a nurse may pause for minutes between turns, but not for ever
CLOSE_WAIT_S = 1.0  # how long the server waits for the peer to finish the close handshake
INTERNAL_ERROR_MSG = "the speech engine failed"


class _Slot:
    """One session slot, given back exactly once however many paths try to."""

    def __init__(self, counter: SessionCounter) -> None:
        self._counter = counter
        self._held = True

    def release(self) -> None:
        if self._held:
            self._held = False
            self._counter.release()  # never assign app.state.sessions


async def _send(ws: WebSocket, event: dict[str, Any]) -> bool:
    """Send one event; False when the peer is already gone."""
    try:
        await ws.send_json(event)
    except (WebSocketDisconnect, RuntimeError):
        return False
    return True


async def _close(ws: WebSocket, code: int) -> None:
    """Close the socket, waiting at most ``CLOSE_WAIT_S`` for the peer to answer."""
    with contextlib.suppress(RuntimeError, TimeoutError, WebSocketDisconnect, OSError):
        await asyncio.wait_for(ws.close(code=code), CLOSE_WAIT_S)


async def _fatal(
    ws: WebSocket, slot: _Slot, sess: Session | None, code: str, msg: str, close_code: int
) -> None:
    """Send the fatal error, give the slot back, then close: in that order."""
    slot.release()
    if sess is not None:
        sess.close()
    await _send(ws, {"t": "error", "code": code, "msg": msg, "fatal": True})
    await _close(ws, close_code)


def _control(msg: Mapping[str, Any]) -> dict[str, Any]:
    """The text frame as a dict, or a ``bad_frame`` error."""
    try:
        parsed = json.loads(msg["text"])
    except (KeyError, TypeError, ValueError, RecursionError):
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
        await _close(ws, CLOSE_TRY_AGAIN_LATER)
        return
    slot = _Slot(app.state.sessions)
    sess: Session | None = None
    idle_since: float | None = None  # when the session last went idle between turns
    clock = asyncio.get_running_loop().time
    try:
        await ws.accept()
        while True:
            between_turns = sess is not None and not sess.turn_open
            if between_turns:
                # The limit counts from the moment the turn ended, not from the last message: a
                # no-op end_turn or a stray audio frame must not hold the slot for ever.
                idle_since = clock() if idle_since is None else idle_since
                timeout = max(0.0, idle_since + BETWEEN_TURN_IDLE_S - clock())
            else:
                idle_since = None
                timeout = settings.idle_s
            try:
                msg = await asyncio.wait_for(ws.receive(), timeout)
            except TimeoutError as exc:
                raise ProtocolError(
                    "idle",
                    "the session was idle for too long" if between_turns else "no audio received",
                ) from exc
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
        close_code = CLOSE_UNAVAILABLE if err.code == "stt_unavailable" else CLOSE_NORMAL
        await _fatal(ws, slot, sess, err.code, err.msg, close_code)
    except Exception as exc:  # the recogniser, the thread pool or the JSON parser failed
        log.warning("the speech socket failed with %s", type(exc).__name__)
        await _fatal(ws, slot, sess, "stt_unavailable", INTERNAL_ERROR_MSG, CLOSE_UNAVAILABLE)
    finally:
        slot.release()
        if sess is not None:
            sess.close()
