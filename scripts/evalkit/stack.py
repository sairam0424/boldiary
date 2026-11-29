"""Talking to the running stack over HTTP and WebSocket (it is never started or stopped here).

``speak`` is the app's own voice (contract C4), ``transcribe`` is ``/ws/stt`` (C1, through
``scripts.wsflow``) and ``extract_fields`` is ``POST /api/extract``.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from functools import cache
from pathlib import Path
from typing import Any, NamedTuple

from websockets.exceptions import WebSocketException

from scripts import wsflow
from scripts.evalkit.audio import write_wav
from scripts.evalkit.metrics import Bp
from tests.helpers.audio import to_pcm16k

HTTP_TIMEOUT_S = 60.0


class Heard(NamedTuple):
    """What ``/ws/stt`` made of one recording: the top text, whether the stream failed, and the
    other hypotheses (N-best) of the turn."""

    text: str
    failed: bool
    alts: tuple[str, ...] = ()


def post_json(url: str, body: Mapping[str, Any]) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_S) as response:
        answer: dict[str, Any] = json.loads(response.read().decode("utf-8"))
    return answer


def readyz(base: str) -> tuple[bool, str]:
    """Whether ``GET /readyz`` says the stack is ready, with what it said."""
    try:
        with urllib.request.urlopen(f"{base}/readyz", timeout=HTTP_TIMEOUT_S) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code}"
    return bool(json.loads(body).get("ready")), body


@cache
def speak(base: str, text: str) -> bytes:
    """16 kHz mono PCM of the app's own voice saying ``text``."""
    made = post_json(f"{base}/api/tts", {"text": text})
    with urllib.request.urlopen(f"{base}/tts/{made['key']}.wav", timeout=HTTP_TIMEOUT_S) as reply:
        return to_pcm16k(reply.read())


def transcribe_file(ws: str, path: Path) -> Heard:
    """What ``/ws/stt`` heard in a 16 kHz WAV, and whether the stream itself failed."""
    try:
        result = wsflow.run_clip(ws, str(path))
    except (TimeoutError, WebSocketException):
        return Heard("", True)
    turn_end = result.get("turn_end")
    if result.get("error") or not turn_end:
        return Heard("", True)
    return Heard(str(turn_end.get("text", "")), False, tuple(wsflow.turn_alts(result)))


def transcribe(ws: str, pcm: bytes, workdir: Path) -> Heard:
    """Like ``transcribe_file`` for audio in memory, written to a WAV under ``workdir`` first."""
    path = workdir / "clip.wav"
    write_wav(path, pcm)
    return transcribe_file(ws, path)


def extract_fields(
    base: str, text: str, visit_type: str | None, alternatives: Sequence[str] | None = None
) -> tuple[Bp | None, bool, frozenset[str]]:
    """Blood pressure, whether it is uncertain, and the red codes ``/api/extract`` finds in text.
    The other hypotheses of the turn (``alternatives``) go along when there are any."""
    if not text.strip():
        return None, False, frozenset()  # the route refuses an empty text: nothing was said
    body: dict[str, Any] = {"text": text}
    if visit_type is not None:
        body["visit_type"] = visit_type
    if alternatives:
        body["alternatives"] = list(alternatives)
    answer = post_json(f"{base}/api/extract", body)
    bp = answer["record"]["bp"]
    pair = None if bp.get("value") is None else (bp["value"]["sys"], bp["value"]["dia"])
    return pair, bool(bp.get("uncertain")), frozenset(answer.get("red", []))
