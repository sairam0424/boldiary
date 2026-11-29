"""N-best on the real Vosk model: two recognisers per turn.

The primary recogniser gives the text, the partials and the word confidences exactly as before
N-best; the secondary one (``stt.NBEST_ALTERNATIVES`` above 0) only gives ``alts`` in ``turn_end``.

These tests need the Vosk wheel and the model, so they run in the Docker test stage (or CI), not on
the Mac. They were written without the model at hand and are UNVERIFIED locally: expect them to run
green there, and treat a red one as a real finding about the two-recogniser design."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import app.voice.stt as stt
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
def test_the_final_events_keep_their_word_confidences_with_alternatives_on(
    stt_client: TestClient, clip_id: str
) -> None:
    assert stt.NBEST_ALTERNATIVES > 0
    finals = [e for e in _turn(stt_client, clip_id) if e["t"] == "final"]
    assert finals
    for final in finals:
        assert final["text"].strip()
        assert final["words"], final
        assert all(isinstance(w["w"], str) and 0.0 <= w["c"] <= 1.0 for w in final["words"])


@pytest.mark.parametrize("clip_id", CLIP_IDS)
def test_the_turn_has_text_and_partials_with_alternatives_on(
    stt_client: TestClient, clip_id: str
) -> None:
    events = _turn(stt_client, clip_id)
    assert any(e["t"] == "partial" for e in events)
    assert events[-1]["t"] == "turn_end" and events[-1]["text"].strip()


# Not asserted here, on purpose: that the events are equal with alternatives on and off. Vosk itself
# gives different partials and finals for the SAME clip on two identical runs with no second
# recogniser at all (seen in the Docker image: off against off differed for followup_corrected), so
# equality across runs cannot be promised. That the primary recogniser never depends on the second
# one is proved by construction in tests/unit/test_stt_nbest_isolation.py (separate recogniser
# objects, the same frames, the primary's events byte-identical with the feature on and off).


@pytest.mark.parametrize("clip_id", CLIP_IDS)
def test_turn_end_carries_a_list_of_distinct_alternatives_other_than_the_top_text(
    stt_client: TestClient, clip_id: str
) -> None:
    end = _turn(stt_client, clip_id)[-1]
    assert end["t"] == "turn_end", end
    alts = end["alts"]
    assert isinstance(alts, list) and len(alts) <= MAX_TURN_ALTS
    assert all(isinstance(alt, str) and alt.strip() for alt in alts)
    assert all(len(alt) <= ALT_MAX_CHARS for alt in alts)
    assert end["text"] not in alts
    assert len(set(alts)) == len(alts)


@pytest.mark.parametrize("clip_id", CLIP_IDS)
def test_turn_end_has_an_empty_alts_list_when_alternatives_are_off(
    stt_client: TestClient, monkeypatch: pytest.MonkeyPatch, clip_id: str
) -> None:
    monkeypatch.setattr(stt, "NBEST_ALTERNATIVES", 0)
    end = _turn(stt_client, clip_id)[-1]
    assert (end["t"], end["alts"]) == ("turn_end", [])


def test_a_silent_clip_has_no_alts(stt_client: TestClient) -> None:
    end = _turn(stt_client, "silence")[-1]
    assert (end["t"], end["reason"], end["text"], end["alts"]) == ("turn_end", "no_speech", "", [])
