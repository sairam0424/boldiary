"""Piper says a phrase, Vosk hears it back: both models agree on the numbers. Docker or CI only."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import replace
from pathlib import Path

import pytest
from app.config import load_settings
from app.domain.normalize import fold, normalize
from app.voice.stt import VoskProvider, process_audio
from app.voice.tts import TtsService
from tests.helpers.audio import to_pcm16k

PHRASE = "बी पी एक सौ चालीस बटा नब्बे"
MUST_HEAR = ("चालीस", "नब्बे")


@pytest.fixture
async def models(tmp_path: Path) -> AsyncIterator[tuple[TtsService, VoskProvider]]:
    settings = replace(load_settings(), data_dir=tmp_path)
    tts = TtsService(settings)
    stt = VoskProvider(settings)
    await tts.start()
    await stt.load()
    assert tts.state == "ready", tts.reason
    assert stt.state == "ready", stt.reason
    try:
        yield tts, stt
    finally:
        await tts.stop()
        stt.close()


async def test_piper_speech_is_heard_by_vosk(models: tuple[TtsService, VoskProvider]) -> None:
    tts, stt = models
    result = await tts.speak(PHRASE, use_cache=False)
    events = await process_audio(stt.model, to_pcm16k(result.wav), "report", pool=stt.pool)
    heard = fold(normalize(str(events[-1]["text"])))
    for word in MUST_HEAR:
        assert fold(word) in heard, heard
