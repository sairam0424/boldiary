"""Text to speech: Piper runs as a separate child process, never imported (canonical contract C9).

``PiperSupervisor`` starts ``python -m piper.http_server`` on a free loopback port, probes it with a
first synthesis, and restarts it (at most three times a minute) when it dies, does not answer or is
too slow. A live child that refuses one text (``PiperRejected``) costs no restart. ``TtsService``
turns display text into Hindi words (``pronounce.to_spoken``), refuses text with nothing to say,
asks the supervisor for a WAV and keeps the result in a ``WavStore``. When Piper cannot start, or
hits the restart limit, the service tries again in the background and reports every state change.
Only the fixed app phrases (``WARM_PHRASES``) are written to disk; a patient read-back stays in a
bounded memory cache so audio about a person is never persisted. Every failure ends as
``TtsUnavailable``: the app then falls back to browser speech, then to text.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import http.client
import io
import json
import logging
import os
import re
import shutil
import socket
import sys
import tempfile
import time
import wave
from collections import OrderedDict, deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from app.config import Settings
from app.domain.readback import FIXED_PHRASES
from app.health import ComponentState
from app.voice.pronounce import PRONOUNCE_VERSION, to_spoken

log = logging.getLogger(__name__)

PIPER_PATH = "/synthesize"
LENGTH_SCALE = 1.1
WARM_PHRASES: tuple[str, ...] = tuple(dict.fromkeys(FIXED_PHRASES.values()))

PIPER_HOST = "127.0.0.1"
PROBE_TEXT = "नमस्ते"
START_DEADLINE_S = 20.0
PROBE_TIMEOUT_S = 5.0
PROBE_PAUSE_S = 0.5
SYNTH_TIMEOUT_S = 10.0  # the ceiling for one synthesis, however long the text
MIN_SYNTH_TIMEOUT_S = 4.0  # the budget of a very short text
SYNTH_TIMEOUT_PER_CHAR_S = 0.02
MAX_SPOKEN_CHARS = 1000  # the longest golden read-back is 166; a rich record is a few hundred
STOP_WAIT_S = 5.0
MAX_RESTARTS = 3
RESTART_WINDOW_S = 60.0
START_RETRY_DELAYS_S: tuple[float, ...] = (5.0, 10.0, 20.0, 30.0)  # four tries over a minute
RECOVERY_COOLDOWN_S = 30.0  # a request may start a new round of tries this long after the last
RETRYABLE_REASONS = frozenset({"piper_did_not_start", "restart_limit"})
MEMORY_ITEMS = 32
MEMORY_BYTES = 24 * 1024 * 1024  # one read-back is up to a few MB, so items alone do not bound it
STDERR_TAIL_LINES = 20
STDERR_LINE_CHARS = 200
STDERR_DRAIN_WAIT_S = 1.0
KEY_HEX_CHARS = 32
SHA_PREFIX_CHARS = 8
HASH_CHUNK = 1024 * 1024
WAV_MAGIC = b"RIFF"
CHILD_ENV_KEEP = ("PATH", "LANG", "LC_ALL", "TMPDIR")
HOME_PREFIX = "boldiary-piper-"
CACHE_DIR_NAME = "tts-cache"

_KEY = re.compile(r"[0-9a-f]{32}")

Engine = Literal["piper", "cache"]


class TtsUnavailable(Exception):
    """Speech could not be produced. The caller falls back to the browser voice, then to text."""


class PiperRejected(TtsUnavailable):
    """The child is alive and refused this one text. Nothing is wrong with Piper itself."""


class PiperTimeout(TtsUnavailable):
    """The child did not answer in time: it is hung, or the text is too slow to say."""


def cache_key(
    spoken: str,
    *,
    voice: str,
    onnx_sha8: str,
    length_scale: float,
    version: int = PRONOUNCE_VERSION,
) -> str:
    """Name of the audio for ``spoken``: changes with the voice file, the speed and the table."""
    material = f"{voice}|{onnx_sha8}|{length_scale}|{version}|{spoken}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:KEY_HEX_CHARS]


def child_env(environ: Mapping[str, str]) -> dict[str, str]:
    """The environment Piper gets: no keys, a fresh empty HOME."""
    env = {name: environ[name] for name in CHILD_ENV_KEEP if name in environ}
    env["HOME"] = tempfile.mkdtemp(prefix=HOME_PREFIX)
    return env


def synth_timeout(spoken: str) -> float:
    """Seconds Piper may take for ``spoken``: less for a short text, never above the ceiling."""
    return min(SYNTH_TIMEOUT_S, MIN_SYNTH_TIMEOUT_S + len(spoken) * SYNTH_TIMEOUT_PER_CHAR_S)


class WavStore:
    """Audio by key. Persistent entries live on disk; the rest only in a bounded memory cache."""

    def __init__(
        self,
        disk_dir: Path,
        *,
        memory_items: int = MEMORY_ITEMS,
        memory_bytes: int = MEMORY_BYTES,
    ) -> None:
        self._disk_dir = disk_dir
        self._memory_items = memory_items
        self._memory_bytes = memory_bytes
        self._memory_size = 0
        self._memory: OrderedDict[str, tuple[bytes, bool]] = OrderedDict()

    def get(self, key: str) -> tuple[bytes, bool] | None:
        if _KEY.fullmatch(key) is None:
            return None
        entry = self._memory.get(key)
        if entry is not None:
            self._memory.move_to_end(key)
            return entry
        try:
            wav = (self._disk_dir / f"{key}.wav").read_bytes()
        except OSError:
            return None
        self._remember(key, wav, True)
        return wav, True

    def put(self, key: str, wav: bytes, *, persist: bool) -> None:
        if _KEY.fullmatch(key) is None:
            raise ValueError("a cache key is 32 lowercase hex characters")
        persisted = persist and self._write(key, wav)
        self._remember(key, wav, persisted)

    def _write(self, key: str, wav: bytes) -> bool:
        target = self._disk_dir / f"{key}.wav"
        temporary = self._disk_dir / f"{key}.wav.tmp"
        try:
            self._disk_dir.mkdir(parents=True, exist_ok=True)
            temporary.write_bytes(wav)
            os.replace(temporary, target)
        except OSError:
            log.warning("could not write %s to the audio cache; keeping it in memory", key)
            return False
        return True

    def _remember(self, key: str, wav: bytes, persistent: bool) -> None:
        """Keep ``wav`` in memory, then drop the oldest entries while there are too many or too
        many bytes. The newest entry always stays, even when it alone is over the byte budget."""
        previous = self._memory.pop(key, None)
        if previous is not None:
            self._memory_size -= len(previous[0])
        self._memory[key] = (wav, persistent)
        self._memory_size += len(wav)
        while len(self._memory) > 1 and (
            len(self._memory) > self._memory_items or self._memory_size > self._memory_bytes
        ):
            _, (evicted, _) = self._memory.popitem(last=False)
            self._memory_size -= len(evicted)


async def _stop_process(proc: asyncio.subprocess.Process) -> None:
    """Ask the child to exit, kill it after ``STOP_WAIT_S``, and reap it either way."""
    with contextlib.suppress(ProcessLookupError):
        proc.terminate()
    try:
        await asyncio.wait_for(proc.wait(), STOP_WAIT_S)
    except TimeoutError:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        await proc.wait()


def _free_port() -> int:
    """A free loopback port. Never 5000: macOS AirPlay listens there."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind((PIPER_HOST, 0))
        return int(probe.getsockname()[1])


def _post(port: int, spoken: str, timeout: float) -> bytes:
    """One synthesis request to the child. Anything but a 200 with a WAV is ``TtsUnavailable``: a
    live child that refuses the text is ``PiperRejected``, one that is too slow ``PiperTimeout``."""
    body = json.dumps({"text": spoken, "length_scale": LENGTH_SCALE}).encode("utf-8")
    connection = http.client.HTTPConnection(PIPER_HOST, port, timeout=timeout)
    try:
        connection.request("POST", PIPER_PATH, body, {"Content-Type": "application/json"})
        response = connection.getresponse()
        data = response.read()
    except TimeoutError as error:
        raise PiperTimeout("piper did not answer in time") from error
    except (OSError, http.client.HTTPException) as error:
        raise TtsUnavailable(f"piper request failed: {type(error).__name__}") from error
    finally:
        connection.close()
    if response.status != http.HTTPStatus.OK or not data.startswith(WAV_MAGIC):
        raise PiperRejected(f"piper answered {response.status}")
    return data


class PiperSupervisor:
    """Owns the Piper child process: start, probe, restart, stop."""

    def __init__(
        self,
        model_dir: Path,
        voice: str,
        *,
        argv: Sequence[str] | None = None,
        on_change: Callable[[], None] | None = None,
    ) -> None:
        self._voice_dir = model_dir / "piper"
        self._voice_path = self._voice_dir / f"{voice}.onnx"
        self._argv = argv
        self._on_change = on_change
        self._proc: asyncio.subprocess.Process | None = None
        self._home: str | None = None
        self._port: int | None = None
        self._spawns: deque[float] = deque()
        self._stderr_tail: deque[str] = deque(maxlen=STDERR_TAIL_LINES)
        self._drain: asyncio.Task[None] | None = None
        self.state: ComponentState = "loading"
        self.reason = ""

    @property
    def pid(self) -> int | None:
        return None if self._proc is None else self._proc.pid

    @property
    def port(self) -> int | None:
        return self._port

    @property
    def voice_path(self) -> Path:
        return self._voice_path

    @property
    def stderr_tail(self) -> list[str]:
        """The last lines the current child printed (at most ``STDERR_TAIL_LINES``)."""
        return list(self._stderr_tail)

    def _set(self, state: ComponentState, reason: str = "") -> None:
        """Change the state and tell the owner, so the readiness state follows the real one."""
        self.state = state
        self.reason = reason
        if self._on_change is not None:
            self._on_change()

    def _fail(self, reason: str) -> None:
        self._set("unavailable", reason)

    async def start(self) -> None:
        if not self._voice_path.is_file():
            log.warning("the piper voice file is missing: %s", self._voice_path)
            self._fail("voice_missing")
            return
        await self._spawn()

    def _command(self, port: int) -> list[str]:
        if self._argv is not None:
            return [part.format(port=port) for part in self._argv]
        return [
            sys.executable,
            "-m",
            "piper.http_server",
            "-m",
            str(self._voice_path),
            "--data-dir",
            str(self._voice_dir),
            "--host",
            PIPER_HOST,
            "--port",
            str(port),
        ]

    async def _spawn(self) -> None:
        await self._terminate()
        self._set("loading")
        port = _free_port()
        env = child_env(os.environ)
        self._home = env["HOME"]
        self._stderr_tail.clear()
        try:
            self._proc = await asyncio.create_subprocess_exec(
                *self._command(port),
                env=env,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
            )
        except OSError:
            log.exception("piper could not be started")
            self._fail("piper_did_not_start")
            return
        self._port = port
        if self._proc.stderr is not None:
            self._drain = asyncio.create_task(self._read_stderr(self._proc.stderr))
        if await self._wait_until_answering(self._proc, port):
            self._set("ready")
        else:
            await self._log_start_failure(self._proc)
            await self._terminate()
            self._fail("piper_did_not_start")

    async def _read_stderr(self, stream: asyncio.StreamReader) -> None:
        """Read the child's stderr to its end and keep the last lines. Without a reader a full
        pipe would block the child. Only a start-up failure ever logs these lines."""
        try:
            while True:
                try:
                    raw = await stream.readline()
                except ValueError:  # one over-long line: it is dropped, keep reading
                    continue
                if not raw:
                    return
                self._stderr_tail.append(
                    raw.decode("utf-8", "replace").rstrip()[:STDERR_LINE_CHARS]
                )
        except Exception as error:
            log.warning("piper stderr could not be read: %s", type(error).__name__)

    async def _log_start_failure(self, proc: asyncio.subprocess.Process) -> None:
        """Say why Piper did not start: how it ended and what it printed last (never user text:
        only the fixed probe phrase has been sent to a child that has just started)."""
        exited = proc.returncode is not None
        if exited and self._drain is not None:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(asyncio.shield(self._drain), STDERR_DRAIN_WAIT_S)
        outcome = (
            f"exit code {proc.returncode}" if exited else f"no answer in {START_DEADLINE_S:.0f} s"
        )
        log.warning(
            "piper did not start (%s); last output: %s",
            outcome,
            " | ".join(self._stderr_tail) or "(nothing)",
        )

    async def _wait_until_answering(self, proc: asyncio.subprocess.Process, port: int) -> bool:
        """The first synthesis is the probe: the server is up only once it can speak."""
        deadline = time.monotonic() + START_DEADLINE_S
        while proc.returncode is None and time.monotonic() < deadline:
            try:
                await asyncio.to_thread(_post, port, PROBE_TEXT, PROBE_TIMEOUT_S)
            except TtsUnavailable:
                await asyncio.sleep(PROBE_PAUSE_S)
            else:
                return True
        return False

    async def _terminate(self) -> None:
        proc, self._proc = self._proc, None
        if proc is not None and proc.returncode is None:
            await _stop_process(proc)
        drain, self._drain = self._drain, None
        if drain is not None:
            drain.cancel()
            await asyncio.gather(drain, return_exceptions=True)
        if self._home is not None:
            shutil.rmtree(self._home, ignore_errors=True)
            self._home = None
        self._port = None

    async def stop(self) -> None:
        await self._terminate()
        self._fail("stopped")

    async def restart(self) -> bool:
        """Start a fresh child. At most ``MAX_RESTARTS`` per ``RESTART_WINDOW_S``, then give up."""
        now = time.monotonic()
        while self._spawns and now - self._spawns[0] > RESTART_WINDOW_S:
            self._spawns.popleft()
        if len(self._spawns) >= MAX_RESTARTS:
            log.warning(
                "piper was restarted %d times in %.0f s; not again for now",
                MAX_RESTARTS,
                RESTART_WINDOW_S,
            )
            await self._terminate()
            self._fail("restart_limit")
            return False
        self._spawns.append(now)
        await self._spawn()
        return self.state == "ready"

    def _child_alive(self) -> bool:
        return self._proc is not None and self._proc.returncode is None

    async def synth(self, spoken: str, timeout: float | None = None) -> bytes:
        """The WAV for ``spoken``. A refusal from a child that is still running stays a
        ``PiperRejected``; from one that has exited it is a plain failure and gets a restart."""
        if self.state != "ready" or self._port is None:
            raise TtsUnavailable(self.reason or self.state)
        limit = synth_timeout(spoken) if timeout is None else timeout
        try:
            return await asyncio.to_thread(_post, self._port, spoken, limit)
        except PiperRejected:
            if self._child_alive():
                raise
            raise TtsUnavailable("piper exited while answering") from None


@dataclass(frozen=True, slots=True)
class TtsResult:
    key: str
    url: str
    cached: bool
    engine: Engine
    wav: bytes


class TtsService:
    """Speech for the app: pronounce, synthesise once, cache by key."""

    def __init__(
        self,
        settings: Settings,
        *,
        argv: Sequence[str] | None = None,
        retry_delays: Sequence[float] = START_RETRY_DELAYS_S,
    ) -> None:
        self._settings = settings
        self._supervisor = PiperSupervisor(
            settings.model_dir, settings.piper_voice, argv=argv, on_change=self._publish
        )
        self._lock = asyncio.Lock()
        self._onnx_sha8 = ""
        self._failure = ""
        self._retry_delays = tuple(retry_delays)
        self._recovery: asyncio.Task[None] | None = None
        self._recovery_ended = float("-inf")
        self._listener: Callable[[], None] | None = None
        self.store = WavStore(settings.data_dir / CACHE_DIR_NAME)
        self.synth_calls = 0

    @property
    def state(self) -> ComponentState:
        if self._settings.tts_engine == "off":
            return "off"
        if self._failure:
            return "unavailable"
        state = self._supervisor.state
        return "loading" if state == "ready" and not self._onnx_sha8 else state

    @property
    def reason(self) -> str:
        if self._settings.tts_engine == "off":
            return "engine_off"
        return self._failure or self._supervisor.reason

    @property
    def pid(self) -> int | None:
        return self._supervisor.pid

    def subscribe(self, listener: Callable[[], None]) -> None:
        """Call ``listener`` whenever ``state`` or ``reason`` may have changed (one listener)."""
        self._listener = listener

    def _publish(self) -> None:
        if self._listener is None:
            return
        try:
            self._listener()
        except Exception:
            log.exception("a text to speech state listener failed")

    async def start(self) -> None:
        """Start Piper once. A failure that can pass (it did not answer, or it was restarted too
        often) goes on with a few more tries in the background, so this never waits for them."""
        if self._settings.tts_engine == "off":
            return
        try:
            await self._supervisor.start()
            await self._learn_voice_hash()
        except Exception:
            log.exception("text to speech could not start")
            self._failure = "tts_start_failed"
        self._publish()
        if self._can_recover():
            self._schedule_recovery()

    async def stop(self) -> None:
        recovery, self._recovery = self._recovery, None
        if recovery is not None:
            recovery.cancel()
            await asyncio.gather(recovery, return_exceptions=True)
        await self._supervisor.stop()

    async def _learn_voice_hash(self) -> None:
        if self._supervisor.state == "ready" and not self._onnx_sha8:
            self._onnx_sha8 = await asyncio.to_thread(_file_sha8, self._supervisor.voice_path)

    def _can_recover(self) -> bool:
        supervisor = self._supervisor
        return (
            not self._failure
            and supervisor.state == "unavailable"
            and supervisor.reason in RETRYABLE_REASONS
        )

    def _schedule_recovery(self) -> None:
        if self._recovery is None or self._recovery.done():
            self._recovery = asyncio.create_task(self._recover(self._retry_delays))

    def _revive_when_idle(self) -> None:
        """A request that finds Piper down starts a new round of tries, once per cool-down."""
        if self._can_recover() and time.monotonic() - self._recovery_ended >= RECOVERY_COOLDOWN_S:
            self._schedule_recovery()

    async def _recover(self, delays: Sequence[float]) -> None:
        """Bring Piper back: one restart after each pause. The restart limit still applies, so a
        round that starts inside the limit's window simply waits it out."""
        try:
            for attempt, delay in enumerate(delays, start=1):
                await asyncio.sleep(delay)
                async with self._lock:
                    if not self._can_recover():
                        return
                    log.info("trying to bring piper back (try %d of %d)", attempt, len(delays))
                    restored = await self._supervisor.restart()
                    await self._learn_voice_hash()
                if restored:
                    self._publish()
                    log.info("piper is back")
                    await self.warm()
                    return
        except Exception:
            log.exception("bringing piper back failed")
            self._failure = "tts_start_failed"
            self._publish()
        finally:
            self._recovery_ended = time.monotonic()

    def _key(self, spoken: str) -> str:
        return cache_key(
            spoken,
            voice=self._settings.piper_voice,
            onnx_sha8=self._onnx_sha8,
            length_scale=LENGTH_SCALE,
        )

    @staticmethod
    def _result(key: str, wav: bytes, *, cached: bool) -> TtsResult:
        return TtsResult(key, f"/tts/{key}.wav", cached, "cache" if cached else "piper", wav)

    async def speak(self, text: str, *, persist: bool = False, use_cache: bool = True) -> TtsResult:
        if self.state != "ready":
            self._revive_when_idle()
            raise TtsUnavailable(self.reason or self.state)
        spoken = to_spoken(text)
        if not any(char.isalnum() for char in spoken):
            raise TtsUnavailable("nothing_to_say")  # Piper answers 500 to marks with no word
        if len(spoken) > MAX_SPOKEN_CHARS:
            raise TtsUnavailable("too_long")
        key = self._key(spoken)
        if use_cache and (hit := self.store.get(key)) is not None:
            return self._result(key, hit[0], cached=True)
        async with self._lock:
            if use_cache and (hit := self.store.get(key)) is not None:
                return self._result(key, hit[0], cached=True)
            wav = await self._synth_with_one_restart(spoken)
            self.synth_calls += 1
        if use_cache:
            self.store.put(key, wav, persist=persist)
        return self._result(key, wav, cached=False)

    async def _synth_with_one_restart(self, spoken: str) -> bytes:
        """Synthesise ``spoken``. A refusal by a live child (``PiperRejected``) is about this text
        alone and costs no restart. A refused connection, a dead child or a timeout replaces the
        child; only a fast failure is retried, so one text holds the lock for one timeout."""
        try:
            return await self._supervisor.synth(spoken)
        except PiperRejected:
            raise
        except TtsUnavailable as failure:
            log.warning("piper failed (%s); restarting it", failure)
            if not await self._supervisor.restart():
                self._revive_when_idle()
                raise TtsUnavailable(self._supervisor.reason) from failure
            if isinstance(failure, PiperTimeout):
                raise
        return await self._supervisor.synth(spoken)

    async def warm(self) -> None:
        """Synthesise the fixed phrases once so later requests are served from disk."""
        for phrase in WARM_PHRASES:
            try:
                await self.speak(phrase, persist=True)
            except TtsUnavailable:
                log.warning("the fixed phrases were not cached: text to speech is unavailable")
                return


def _file_sha8(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(HASH_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()[:SHA_PREFIX_CHARS]


def wav_seconds(wav: bytes) -> float:
    """Duration of a WAV. Raises ``wave.Error`` or ``EOFError`` when the bytes are not a WAV."""
    with wave.open(io.BytesIO(wav), "rb") as reader:
        return reader.getnframes() / reader.getframerate()
