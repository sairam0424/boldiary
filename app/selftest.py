"""The one-function selftest: ``run_selftest`` builds a report, ``main`` asks a running server.

Each check is recorded as ``{id, ok, ms}`` and, on failure, ``error``. A failing check never
raises out of ``run_selftest``: the report says what failed. No check needs a key. Later tasks
append their own checks (speech, extraction accuracy, voice) inside ``run_selftest``.
"""

from __future__ import annotations

import asyncio
import difflib
import http.client
import json
import sys
import time
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI

from app.config import load_settings
from app.domain.extract import extract
from app.domain.normalize import fold, normalize
from app.store import StoreError
from app.voice.fixtures import AUDIO_SUBDIR, FixtureClip
from app.voice.pcm import wav_to_pcm16k
from app.voice.stt import process_audio
from app.voice.tts import wav_seconds

CHECK_TIMEOUT_S = 30
STT_TIMEOUT_S = 90
TTS_TEXT = "बी पी एक सौ चालीस बटा नब्बे"
MIN_TTS_SECONDS = 0.5
MIN_TRANSCRIPT_CHARS = 9
MS_PER_S = 1000
RATIO_DIGITS = 3
CLI_TIMEOUT_S = 120
CLI_HOST = "127.0.0.1"
ERROR_CHARS = 120
DOMAIN_TEXT = "कमला देवी का बीपी एक सौ पचास बटा एक सौ, सिर में बहुत दर्द है"
DOMAIN_BP = (150, 100)

Report = dict[str, Any]


class UnknownFixture(LookupError):
    """The requested audio fixture is not in the manifest."""


async def _step(
    report: Report,
    check_id: str,
    check: Callable[[], Awaitable[None]],
    timeout: float = CHECK_TIMEOUT_S,
) -> bool:
    started = time.monotonic()
    entry: dict[str, Any] = {"id": check_id, "ok": True}
    try:
        await asyncio.wait_for(check(), timeout)
    except Exception as error:
        entry["ok"] = False
        entry["error"] = f"{type(error).__name__}: {str(error)[:ERROR_CHARS]}"
    entry["ms"] = round((time.monotonic() - started) * 1000)
    report["checks"].append(entry)
    return bool(entry["ok"])


async def _check_store(app: FastAPI) -> None:
    store = app.state.store
    if store is None:
        raise StoreError("the database is not open")
    await asyncio.to_thread(store.self_check)


async def _check_domain(app: FastAPI) -> None:
    record = extract(DOMAIN_TEXT, app.state.clock(), roster=app.state.roster)
    bp = record.bp.value
    if bp is None or (bp.sys, bp.dia) != DOMAIN_BP:
        raise ValueError("the blood pressure was not read as 150/100")
    if len(record.red_codes) != 1:
        raise ValueError(f"expected one red danger sign, got {len(record.red_codes)}")


def _folded_words(text: str) -> list[str]:
    return [fold(word) for word in normalize(text).split()]


def _clip(app: FastAPI, fixture_id: str) -> FixtureClip:
    clip = next((c for c in app.state.fixtures if c.id == fixture_id), None)
    if clip is None:
        raise UnknownFixture(fixture_id)
    return clip


async def _check_stt(app: FastAPI, clip: FixtureClip, report: Report) -> None:
    """Run the fixture through the recogniser and read the transcript as a visit."""
    stt = app.state.stt
    if stt.model is None:
        raise RuntimeError(f"the speech model is not loaded ({stt.reason or 'loading'})")
    wav_path = app.state.settings.fixtures_dir / AUDIO_SUBDIR / clip.file
    pcm = wav_to_pcm16k(await asyncio.to_thread(wav_path.read_bytes))
    started = time.monotonic()
    events = await process_audio(stt.model, pcm, clip.mode, pool=stt.pool)
    elapsed_ms = round((time.monotonic() - started) * MS_PER_S)
    transcript = str(events[-1].get("text", "")) if events else ""
    if len(transcript) < MIN_TRANSCRIPT_CHARS:
        raise ValueError("the transcript is too short")
    record = extract(transcript, app.state.clock(), roster=app.state.roster)
    bp = record.bp.value
    follow_up = record.follow_up_date.value
    ratio = difflib.SequenceMatcher(
        None, _folded_words(clip.text), _folded_words(transcript)
    ).ratio()
    report["stt"] = {"transcript": transcript, "ms": elapsed_ms}
    report["match_ratio"] = round(ratio, RATIO_DIGITS)
    report["danger"] = {"flag": bool(record.red_codes), "codes": list(record.red_codes)}
    report["extract"] = {
        "bp": None if bp is None else [bp.sys, bp.dia],
        "follow_up_date": None if follow_up is None else follow_up.isoformat(),
    }


async def _check_tts(app: FastAPI, report: Report) -> None:
    """Say a fixed phrase with the real voice (never from the cache) and check the audio."""
    started = time.monotonic()
    result = await app.state.tts.speak(TTS_TEXT, use_cache=False)
    elapsed_ms = round((time.monotonic() - started) * MS_PER_S)
    seconds = wav_seconds(result.wav)
    if seconds <= MIN_TTS_SECONDS:
        raise ValueError(f"the speech is only {seconds:.2f} s long")
    report["tts"] = {
        "wav_ok": True,
        "bytes": len(result.wav),
        "ms": elapsed_ms,
        "engine": result.engine,
        "cached": False,
    }


async def run_selftest(app: FastAPI, fixture_id: str = "danger_bp") -> Report:
    """Run every check once, one run at a time. ``fixture_id`` names the audio fixture for the
    speech check; an unknown one raises ``UnknownFixture`` before anything runs."""
    clip = _clip(app, fixture_id)
    async with app.state.selftest_lock:
        report: Report = {"ok": False, "keys_required": False, "checks": []}
        await _step(report, "store", lambda: _check_store(app))
        await _step(report, "domain", lambda: _check_domain(app))
        await _step(report, "stt", lambda: _check_stt(app, clip, report), timeout=STT_TIMEOUT_S)
        if app.state.settings.tts_engine != "off":
            await _step(report, "tts", lambda: _check_tts(app, report))
        report["ok"] = all(check["ok"] for check in report["checks"])
        return report


def exit_code_for(report: Report) -> int:
    return 0 if report.get("ok") is True else 1


def main() -> int:
    port = load_settings().port
    try:
        connection = http.client.HTTPConnection(CLI_HOST, port, timeout=CLI_TIMEOUT_S)
        try:
            connection.request("GET", "/api/selftest?fixture=danger_bp")
            body = connection.getresponse().read().decode("utf-8")
        finally:
            connection.close()
    except (OSError, http.client.HTTPException):
        print(f"selftest: cannot reach {CLI_HOST}:{port}", file=sys.stderr)
        return 1
    print(body)
    try:
        report = json.loads(body)
    except ValueError:
        return 1
    return exit_code_for(report) if isinstance(report, dict) else 1


if __name__ == "__main__":
    raise SystemExit(main())
