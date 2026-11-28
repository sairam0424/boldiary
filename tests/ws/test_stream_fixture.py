import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.domain.beneficiaries import load_roster
from app.domain.confirm import CommandKind, interpret_reply
from app.domain.extract import extract
from app.domain.normalize import WordConf, fold, normalize
from app.voice.fixtures import FixtureClip, load_manifest
from tests.helpers.wavstream import stream_turn
from tests.helpers.wer import wer
from tests.support.clock import NOW
from tests.ws.conftest import HELLO, clip_pcm

CLIPS = {c.id: c for c in load_manifest(load_settings().fixtures_dir)}
REPORT_IDS = ("danger_bp", "followup_corrected", "demo_visit_laxmi", "no_fever")
MAX_MEAN_WER = 0.25


def _stream(client: TestClient, clip: FixtureClip) -> list[dict]:
    with client.websocket_connect("/ws/stt") as ws:
        ws.send_json(HELLO)
        assert ws.receive_json()["t"] == "ready"
        return stream_turn(ws, clip_pcm(clip.id), mode=clip.mode)


def _end(events: list[dict]) -> dict:
    assert events[-1]["t"] == "turn_end", events[-1]
    return events[-1]


def _word_conf(events: list[dict]) -> list[WordConf]:
    return [WordConf(w=x["w"], c=x["c"]) for e in events if e["t"] == "final" for x in e["words"]]


@pytest.mark.parametrize("clip_id", REPORT_IDS)
def test_report_clip(stt_client: TestClient, clip_id: str) -> None:
    clip = CLIPS[clip_id]
    events = _stream(stt_client, clip)
    assert any(e["t"] == "partial" for e in events)
    assert [e["t"] for e in events].count("turn_end") == 1
    end = _end(events)
    assert end["reason"] == "silence"
    heard = fold(normalize(end["text"]))
    for word in clip.must_contain:
        assert fold(word) in heard, (word, end["text"])


def test_mean_wer_over_report_clips(stt_client: TestClient) -> None:
    scores = [wer(CLIPS[i].text, _end(_stream(stt_client, CLIPS[i]))["text"]) for i in REPORT_IDS]
    assert sum(scores) / len(scores) <= MAX_MEAN_WER, scores


def test_confirm_clip_ends_silence(stt_client: TestClient) -> None:
    end = _end(_stream(stt_client, CLIPS["demo_confirm_haan"]))
    assert end["reason"] == "silence"


def test_silence_clip_ends_no_speech(stt_client: TestClient) -> None:
    end = _end(_stream(stt_client, CLIPS["silence"]))
    assert end["reason"] == "no_speech"


def test_two_turns_one_socket(stt_client: TestClient) -> None:
    with stt_client.websocket_connect("/ws/stt") as ws:
        ws.send_json(HELLO)
        assert ws.receive_json()["t"] == "ready"
        first = _end(stream_turn(ws, clip_pcm("danger_bp")))
        second = _end(stream_turn(ws, clip_pcm("followup_corrected")))
    assert "कमला" in first["text"]
    assert "कमला" not in second["text"]


def test_demo_clips_drive_the_visit_flow(stt_client: TestClient) -> None:
    roster = load_roster()
    with stt_client.websocket_connect("/ws/stt") as ws:
        ws.send_json(HELLO)
        assert ws.receive_json()["t"] == "ready"
        visit = stream_turn(ws, clip_pcm("demo_visit_laxmi"), mode="report")
        correction = stream_turn(ws, clip_pcm("demo_correction_followup"), mode="correct")
        confirm = stream_turn(ws, clip_pcm("demo_confirm_haan"), mode="confirm")
    record = extract(_end(visit)["text"], NOW, roster=roster, word_conf=_word_conf(visit))
    bp = record.bp.value
    assert bp is not None and (bp.sys, bp.dia) == (150, 100)
    fix = interpret_reply(
        _end(correction)["text"],
        record,
        allow_confirm=False,
        word_conf=_word_conf(correction),
        roster=roster,
    )
    assert set(fix.patch) == {"follow_up_date"}
    done = interpret_reply(
        _end(confirm)["text"],
        record,
        allow_confirm=True,
        word_conf=_word_conf(confirm),
        roster=roster,
    )
    assert done.kind is CommandKind.CONFIRM
