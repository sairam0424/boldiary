"""Piper says a phrase, Vosk hears it back: both models agree on the numbers. Docker or CI only.

This is a statistical check, on purpose. Piper adds random noise to every synthesis (six takes of the
same sentence were six different audio files) and Vosk's reading of synthetic speech varies with the
audio, so a single take can miss a number: on the amd64 CI runner the same commit failed one run
("... चालीस बताना बे", no नब्बे) and passed the next. The models agree when ANY of ATTEMPTS independent
takes is heard with every number; a real disagreement (a wrong voice, a wrong model, a wrong sample
rate) fails all of them, so the check keeps its meaning and the false-red rate drops from p to p ** 3.
"""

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
ATTEMPTS = 3  # independent takes; the first one that is heard with every number settles it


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


async def hear_one_take(tts: TtsService, stt: VoskProvider) -> str:
    """One fresh synthesis of PHRASE (no cache), as Vosk transcribes it, normalised."""
    result = await tts.speak(PHRASE, use_cache=False)
    events = await process_audio(stt.model, to_pcm16k(result.wav), "report", pool=stt.pool)
    return fold(normalize(str(events[-1]["text"])))


async def test_piper_speech_is_heard_by_vosk(models: tuple[TtsService, VoskProvider]) -> None:
    tts, stt = models
    heard_per_take: list[str] = []
    for _ in range(ATTEMPTS):
        heard = await hear_one_take(tts, stt)
        heard_per_take.append(heard)
        if all(fold(word) in heard for word in MUST_HEAR):
            return
    pytest.fail(f"Vosk never heard {MUST_HEAR} in {ATTEMPTS} takes: {heard_per_take}")
