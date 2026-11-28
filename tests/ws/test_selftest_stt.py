from fastapi.testclient import TestClient


def test_selftest_danger_clip(stt_client: TestClient) -> None:
    body = stt_client.get("/api/selftest", params={"fixture": "danger_bp"}).json()
    assert body["ok"] is True, body
    assert body["danger"]["flag"] is True
    assert body["match_ratio"] >= 0.6
    assert len(body["stt"]["transcript"]) > 8


def test_selftest_no_fever_clip(stt_client: TestClient) -> None:
    body = stt_client.get("/api/selftest", params={"fixture": "no_fever"}).json()
    assert body["danger"]["flag"] is False


def test_selftest_transcripts_differ(stt_client: TestClient) -> None:
    danger = stt_client.get("/api/selftest", params={"fixture": "danger_bp"}).json()
    other = stt_client.get("/api/selftest", params={"fixture": "followup_corrected"}).json()
    assert other["danger"]["flag"] is False
    assert other["stt"]["transcript"] != danger["stt"]["transcript"]


def test_selftest_unknown_fixture(stt_client: TestClient) -> None:
    response = stt_client.get("/api/selftest", params={"fixture": "nope"})
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "unknown_fixture"}}
