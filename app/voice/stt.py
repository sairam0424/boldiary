"""Speech to text with Vosk: the model loader, one recogniser session per socket, and a helper that
runs a whole recording through a session (canonical contracts C1 and C8).

``vosk`` is imported lazily, because the Mac has no wheel for it. A session is driven by one
coroutine at a time (``ws.py`` awaits it step by step), so a recogniser is never shared between
threads at the same moment. The recogniser runs on a thread pool so it never blocks the event loop.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import sys
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from app.config import Settings
from app.health import ComponentState
from app.voice.pcm import FRAME_BYTES, MAX_FRAME_BYTES, SAMPLE_RATE, frames
from app.voice.turnclock import LIMITS, TurnClock

log = logging.getLogger(__name__)

Event = dict[str, Any]

BYTES_PER_MS = 32  # 16 kHz, 16-bit, mono
# N-best: how many hypotheses Vosk gives for each result. With more than 0 a result has no top-level
# "text": the top hypothesis is result["alternatives"][0], and the others of a turn go to the client
# as `alts` in turn_end. 0 turns the feature off and restores the plain results of before.
NBEST_ALTERNATIVES = 5
MAX_TURN_ALTS = 4  # alternatives a turn_end carries (the API takes the same number back)
ALT_MAX_CHARS = 2000  # the longest alternative (the API's limit for one text)
REPORT_MAX_TURN_S = LIMITS["report"].max_turn_ms // 1000
SAMPLE_WIDTH = 2
HELLO_VERSION = 1
CANARY_TIMEOUT_S = 90
CANARY_NOT_INSTALLED = 3
STDERR_TAIL_CHARS = 400
CANARY = (
    "import sys\n"
    "try:\n"
    "    import vosk\n"
    "except ImportError:\n"
    "    sys.exit(3)\n"
    "vosk.SetLogLevel(-1)\n"
    "vosk.Model(sys.argv[1])\n"
)


class ProtocolError(Exception):
    """The client or the server broke the protocol. ``code`` is one of the C1 error codes."""

    def __init__(self, code: str, msg: str) -> None:
        super().__init__(f"{code}: {msg}")
        self.code = code
        self.msg = msg


def _bad_frame(msg: str) -> ProtocolError:
    return ProtocolError("bad_frame", msg)


def _new_recognizer(model: Any) -> Any:
    from vosk import KaldiRecognizer  # lazy: no macOS wheel

    recognizer = KaldiRecognizer(model, SAMPLE_RATE)
    recognizer.SetWords(True)
    if NBEST_ALTERNATIVES > 0:
        recognizer.SetMaxAlternatives(NBEST_ALTERNATIVES)
    return recognizer


def _accept(recognizer: Any, frame: bytes) -> tuple[bool, dict[str, Any]]:
    """Feed one frame. Returns (is_final, parsed Vosk JSON)."""
    if recognizer.AcceptWaveform(frame):
        return True, json.loads(recognizer.Result())
    return False, json.loads(recognizer.PartialResult())


def _alternatives(data: dict[str, Any]) -> list[dict[str, Any]]:
    """The hypotheses of a final result, best first; none when the result is a plain one."""
    found = data.get("alternatives")
    if not isinstance(found, list):
        return []
    return [item for item in found if isinstance(item, dict)]


def _hypotheses(data: dict[str, Any]) -> list[str]:
    return [str(item.get("text", "")).strip() for item in _alternatives(data)]


def _final_event(data: dict[str, Any]) -> Event:
    """The ``final`` event of a result. Its top hypothesis is ``alternatives[0]`` when the result
    has alternatives, the result itself when it has not. Vosk's N-best entries carry no word
    confidence, so there the list of words keeps only the words that have one (in practice none):
    a made-up 0.0 would turn every sign heard into a low-confidence check."""
    found = _alternatives(data)
    top = found[0] if found else data
    items = [item for item in top.get("result", []) if "conf" in item or not found]
    words = [
        {"w": str(item["word"]), "c": round(float(item.get("conf", 0.0)), 3)} for item in items
    ]
    return {"t": "final", "text": str(top.get("text", "")).strip(), "words": words}


def turn_alternatives(segments: Sequence[Sequence[str]], top: str) -> list[str]:
    """The alternatives of a turn. ``segments`` holds, for each final result of the turn, its
    hypotheses best first. Alternative k joins the k-th hypothesis of every segment that has one
    (a segment without it, or with an empty one, adds nothing). Empty strings, repeats and the top
    text itself are dropped, each is cut at ``ALT_MAX_CHARS`` and at most ``MAX_TURN_ALTS`` stay."""
    alternatives: list[str] = []
    ranks = max((len(segment) for segment in segments), default=0)
    for rank in range(1, ranks):
        words = [segment[rank] for segment in segments if rank < len(segment) and segment[rank]]
        text = " ".join(words)[:ALT_MAX_CHARS]
        if text and text != top and text not in alternatives:
            alternatives.append(text)
        if len(alternatives) == MAX_TURN_ALTS:
            break
    return alternatives


class Session:
    """One socket's recogniser state. ``control`` takes a parsed JSON message, ``feed`` one binary
    frame; each returns the events to send back."""

    def __init__(
        self,
        model: Any,
        pool: ThreadPoolExecutor,
        *,
        model_name: str = "",
        max_turn_s: float | None = None,
    ) -> None:
        self._model = model
        self._pool = pool
        self._model_name = model_name
        self._max_turn_s = max_turn_s
        self._hello = False
        self._recognizer: Any = None
        self._clock: TurnClock | None = None
        self._bytes = 0
        self._finals: list[str] = []
        self._segments: list[list[str]] = []  # the hypotheses of each final result of the turn
        self._last_partial = ""

    @property
    def turn_open(self) -> bool:
        return self._recognizer is not None

    def close(self) -> None:
        self._recognizer = None
        self._clock = None

    async def _run(self, fn: Any, *args: Any) -> Any:
        return await asyncio.get_running_loop().run_in_executor(self._pool, fn, *args)

    async def control(self, msg: dict[str, Any]) -> list[Event]:
        kind = msg.get("t")
        if kind == "hello":
            return self._hello_message(msg)
        if not self._hello:
            raise _bad_frame("hello must come first")
        if kind == "turn":
            return await self._begin_turn(msg.get("mode"))
        if kind == "end_turn":
            return await self._end("client") if self.turn_open else []
        raise _bad_frame("unknown message")

    def _hello_message(self, msg: dict[str, Any]) -> list[Event]:
        version, rate = msg.get("v"), msg.get("rate")
        if self._hello or type(version) is not int or version != HELLO_VERSION:
            raise _bad_frame("unsupported hello")
        if type(rate) is not int or rate != SAMPLE_RATE:
            raise _bad_frame("the sample rate must be 16000")
        self._hello = True
        max_turn = REPORT_MAX_TURN_S if self._max_turn_s is None else self._max_turn_s
        return [{"t": "ready", "model": self._model_name, "max_turn_s": max_turn}]

    async def _begin_turn(self, mode: object) -> list[Event]:
        if not isinstance(mode, str) or mode not in LIMITS:
            raise _bad_frame("the mode must be report, confirm or correct")
        events = await self._end("client") if self.turn_open else []
        self._recognizer = await self._run(_new_recognizer, self._model)
        self._clock = TurnClock(mode, max_turn_s=self._max_turn_s)
        self._bytes = 0
        self._finals = []
        self._segments = []
        self._last_partial = ""
        return events

    async def feed(self, frame: bytes) -> list[Event]:
        if not self._hello:
            raise _bad_frame("audio before hello")
        if not 2 <= len(frame) <= MAX_FRAME_BYTES or len(frame) % SAMPLE_WIDTH:
            raise _bad_frame("a frame is 2 to 32000 bytes and a whole number of samples")
        recognizer, clock = self._recognizer, self._clock
        if recognizer is None or clock is None:
            return []
        self._bytes += len(frame)
        audio_ms = self._bytes // BYTES_PER_MS
        is_final, data = await self._run(_accept, recognizer, frame)
        if self._recognizer is not recognizer:  # the turn was closed while this frame ran
            return []
        events: list[Event] = []
        if is_final:
            self._remember(data)
            final = _final_event(data)
            if final["text"]:
                events.append(final)
                self._finals.append(final["text"])
                clock.on_text(audio_ms, final["text"], is_final=True)
            self._last_partial = ""
        else:
            partial = str(data.get("partial", "")).strip()
            if partial and partial != self._last_partial:
                events.append({"t": "partial", "text": partial, "audio_ms": audio_ms})
            self._last_partial = partial
            clock.on_text(audio_ms, partial, is_final=False)
        reason = clock.check(audio_ms)
        if reason is not None:
            events.extend(await self._end(reason))
        return events

    async def _end(self, reason: str) -> list[Event]:
        recognizer = self._recognizer
        self._recognizer = None
        self._clock = None
        events: list[Event] = []
        if recognizer is not None:
            data = json.loads(await self._run(recognizer.FinalResult))
            self._remember(data)
            final = _final_event(data)
            if final["text"]:
                events.append(final)
                self._finals.append(final["text"])
        text = " ".join(self._finals)
        alts = turn_alternatives(self._segments, text)
        events.append({"t": "turn_end", "text": text, "reason": reason, "alts": alts})
        self._finals = []
        self._segments = []
        return events

    def _remember(self, data: dict[str, Any]) -> None:
        """Keep the hypotheses of one final result for the alternatives of the turn."""
        hypotheses = _hypotheses(data)
        if hypotheses:
            self._segments.append(hypotheses)


async def process_audio(
    model: Any,
    pcm: bytes,
    mode: str = "report",
    *,
    pool: ThreadPoolExecutor,
    pad_ms: int = 2000,
    end_turn: bool = False,
) -> list[Event]:
    """Run one recording through a fresh session and return its events (``ready`` left out)."""
    session = Session(model, pool)
    try:
        await session.control({"t": "hello", "v": HELLO_VERSION, "rate": SAMPLE_RATE})
        events = await session.control({"t": "turn", "mode": mode})
        for frame in frames(pcm + bytes(pad_ms * BYTES_PER_MS), FRAME_BYTES):
            events.extend(await session.feed(frame))
            if events and events[-1]["t"] == "turn_end":
                break
        if end_turn and session.turn_open:
            events.extend(await session.control({"t": "end_turn"}))
        return events
    finally:
        session.close()


def _canary_reason(argv: Sequence[str]) -> str | None:
    """Load the model in a child process. A native crash there cannot take the server down."""
    try:
        done = subprocess.run(
            list(argv),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=CANARY_TIMEOUT_S,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "vosk_load_timeout"
    except OSError:
        log.exception("the vosk canary could not start")
        return "vosk_load_failed"
    code = done.returncode
    if code == 0:
        return None
    tail = done.stderr.decode("utf-8", "replace")[-STDERR_TAIL_CHARS:]
    log.warning("the vosk canary exited with %s: %s", code, tail.strip())
    return "vosk_not_installed" if code == CANARY_NOT_INSTALLED else f"vosk_crashed_{code}"


def _load_model(path: Path) -> Any:
    import vosk

    vosk.SetLogLevel(-1)
    return vosk.Model(model_path=str(path))  # never lang= or model_name=: both download


class VoskProvider:
    """Holds the loaded model and the thread pool. ``load`` never raises: a failure is a state."""

    def __init__(self, settings: Settings, *, canary_argv: Sequence[str] | None = None) -> None:
        self._settings = settings
        self._canary_argv = canary_argv
        self.model_name = settings.vosk_model
        self.state: ComponentState = "loading"
        self.reason = ""
        self.model: Any = None
        self.pool: ThreadPoolExecutor | None = None

    def _fail(self, reason: str) -> None:
        self.reason = reason
        self.state = "unavailable"

    async def load(self) -> None:
        path = self._settings.model_dir / "vosk" / self.model_name
        if not path.is_dir():
            self._fail("model_missing")
            return
        argv = self._canary_argv or [sys.executable, "-c", CANARY, str(path)]
        reason = await asyncio.to_thread(_canary_reason, argv)
        if reason is not None:
            self._fail(reason)
            return
        try:
            self.model = await asyncio.to_thread(_load_model, path)
        except Exception:
            log.exception("the vosk model failed to load")
            self._fail("vosk_load_failed")
            return
        self.pool = ThreadPoolExecutor(os.cpu_count() or 2, thread_name_prefix="vosk")
        self.reason = ""
        self.state = "ready"

    def close(self) -> None:
        if self.pool is not None:
            self.pool.shutdown(wait=True)
            self.pool = None
        self.model = None
