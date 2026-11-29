"""N-best on the real Vosk model: ``turn_end`` carries ``alts``, and the top text is what it was.

These tests need the Vosk model, so they run in the Docker test stage (or CI), not on the Mac.
They were written without the model at hand and have not been run locally."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.voice.stt import ALT_MAX_CHARS, MAX_TURN_ALTS
from tests.helpers.wavstream import stream_turn
from tests.ws.conftest import HELLO, clip_pcm

CLIP_IDS = ("danger_bp", "followup_corrected", "demo_visit_laxmi", "no_fever")


def _turn(client: TestClient, clip_id: str, mode: str = "report") -> list[dict]:
    with client.websocket_connect("/ws/stt") as ws:
        ws.send_json(HELLO)
        assert ws.receive_json()["t"] == "ready"
        return stream_turn(ws, clip_pcm(clip_id), mode=mode)


@pytest.mark.parametrize("clip_id", CLIP_IDS)
def test_turn_end_carries_distinct_alternatives_other_than_the_top_text(
    stt_client: TestClient, clip_id: str
) -> None:
    events = _turn(stt_client, clip_id)
    end = events[-1]
    assert end["t"] == "turn_end", end
    assert end["text"].strip()
    alts = end["alts"]
    assert isinstance(alts, list) and len(alts) <= MAX_TURN_ALTS
    assert all(isinstance(alt, str) and alt.strip() for alt in alts)
    assert all(len(alt) <= ALT_MAX_CHARS for alt in alts)
    assert end["text"] not in alts
    assert len(set(alts)) == len(alts)


@pytest.mark.parametrize("clip_id", CLIP_IDS)
def test_the_top_text_is_still_the_join_of_the_final_results(
    stt_client: TestClient, clip_id: str
) -> None:
    events = _turn(stt_client, clip_id)
    finals = [e["text"] for e in events if e["t"] == "final"]
    assert events[-1]["text"] == " ".join(finals)
    assert any(e["t"] == "partial" for e in events)  # partial results are unchanged
    assert events[-1]["reason"] == "silence"


@pytest.mark.parametrize("clip_id", CLIP_IDS)
def test_a_final_word_carries_a_confidence_between_zero_and_one_when_it_has_any(
    stt_client: TestClient, clip_id: str
) -> None:
    for event in _turn(stt_client, clip_id):
        if event["t"] == "final":
            assert all(0.0 <= word["c"] <= 1.0 for word in event["words"])


def test_a_silent_clip_has_no_alts(stt_client: TestClient) -> None:
    end = _turn(stt_client, "silence")[-1]
    assert (end["t"], end["reason"], end["text"], end["alts"]) == ("turn_end", "no_speech", "", [])
