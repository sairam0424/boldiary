import wave
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.domain.beneficiaries import load_roster
from app.domain.extract import extract
from app.main import create_app
from app.voice.fixtures import load_manifest
from tests.helpers.wavstream import rms_dbfs
from tests.support.clock import NOW

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"
IDS = {
    "danger_bp",
    "followup_corrected",
    "demo_visit_laxmi",
    "demo_correction_followup",
    "demo_confirm_haan",
    "no_fever",
    "silence",
}
LEAD_CHECK_BYTES = 900 * 32


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(create_app(replace(load_settings({}), fixtures_dir=FIXTURES)))


def test_manifest_ids() -> None:
    assert {c.id for c in load_manifest(FIXTURES)} == IDS


def test_clips_are_16k_mono_pcm16_with_lead_silence() -> None:
    for clip in load_manifest(FIXTURES):
        with wave.open(str(FIXTURES / "audio" / clip.file), "rb") as w:
            assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)
            pcm = w.readframes(w.getnframes())
        seconds = len(pcm) / 32000
        if clip.id == "silence":
            assert seconds == pytest.approx(7.0)
            assert not any(pcm)
        else:
            assert 1.5 <= seconds <= 15, clip.id
        assert rms_dbfs(pcm[:LEAD_CHECK_BYTES]) < -50, clip.id
        assert clip.duration_ms == pytest.approx(seconds * 1000, abs=1), clip.id


def test_labels_mark_samples() -> None:
    for clip in load_manifest(FIXTURES):
        assert clip.label_en.startswith("Sample"), clip.id
        assert clip.label_hi.startswith("नमूना"), clip.id
        assert clip.origin in {"piper", "human"}, clip.id


@pytest.mark.parametrize(
    "clip_id", ["danger_bp", "followup_corrected", "demo_visit_laxmi", "no_fever"]
)
def test_text_semantics(clip_id: str) -> None:
    clip = next(c for c in load_manifest(FIXTURES) if c.id == clip_id)
    record = extract(clip.text, NOW, roster=load_roster())
    assert bool(record.red_codes) is clip.expect_danger
    bp = record.bp.value
    if clip_id == "danger_bp":
        assert bp is not None and (bp.sys, bp.dia) == (150, 100)
    if clip_id in {"no_fever", "followup_corrected"}:
        assert bp is not None and (bp.sys, bp.dia) == (120, 80)
    if clip_id == "followup_corrected":
        assert record.follow_up_date.value == date(2026, 11, 30)


def test_wav_route(client: TestClient) -> None:
    response = client.get("/fixtures/audio/danger_bp.wav")
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/wav"
    assert response.content[:4] == b"RIFF"


@pytest.mark.parametrize("clip_id", ["nope", "..%2Fmanifest"])
def test_wav_route_rejects(client: TestClient, clip_id: str) -> None:
    assert client.get(f"/fixtures/audio/{clip_id}.wav").status_code == 404


def test_api_fixtures_has_no_text_field(client: TestClient) -> None:
    body = client.get("/api/fixtures").json()
    assert len(body) == 7
    for entry in body:
        assert set(entry) == {"id", "label_hi", "label_en", "mode", "duration_ms", "origin"}
