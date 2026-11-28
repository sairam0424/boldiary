from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.domain.dates import IST
from app.domain.readback import FIXED_PHRASES
from app.main import create_app

SITA = "सीता कुमारी का बीपी एक सौ बीस बटा अस्सी है"
FAKE_KEY = "-".join(["zz", "not", "a", "real", "key"])
NOW = datetime(2026, 11, 28, 14, 30, tzinfo=IST)


def _settings(tmp_path: Path, **changes: Any):
    base = replace(
        load_settings({}), data_dir=tmp_path, model_dir=tmp_path / "none", seed_demo=True
    )
    return replace(base, **changes)


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(_settings(tmp_path))) as c:
        yield c


@pytest.fixture
def fixed_client(client: TestClient) -> TestClient:
    client.app.state.clock = lambda: NOW
    return client


def _extract(c: TestClient, text: str, **extra: Any) -> dict[str, Any]:
    response = c.post("/api/extract", json={"text": text, **extra})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def test_status_shape_while_models_missing(client: TestClient) -> None:
    body = client.get("/api/status").json()
    assert body["app"] == "BolDiary"
    assert body["models"] == {"loaded": 0, "total": 2}
    assert body["cloud"] == {"key_set": False}
    assert body["offline_ok"] is True
    assert body["stt"]["state"] in ("loading", "unavailable")
    assert body["max_sessions"] == 4
    assert body["active_sessions"] == 0
    assert client.get("/readyz").json()["components"]["db"] == "ready"


def test_key_never_in_status_or_healthz(tmp_path: Path) -> None:
    with TestClient(create_app(_settings(tmp_path, sarvam_api_key=FAKE_KEY))) as c:
        status = c.get("/api/status")
        healthz = c.get("/healthz")
        assert FAKE_KEY not in status.text
        assert FAKE_KEY not in healthz.text
        assert status.json()["cloud"]["key_set"] is True


def test_default_clock_is_ist(client: TestClient) -> None:
    assert client.app.state.clock().utcoffset() == timedelta(hours=5, minutes=30)


def test_beneficiaries_demo_cards(client: TestClient) -> None:
    rows = client.get("/api/beneficiaries").json()
    assert len(rows) == 17
    assert all("name_hi" in r and "is_demo" in r and "due_days" in r for r in rows)
    by_id = {r["id"]: r for r in rows}
    assert sum(r["due_days"] is not None for r in rows) == 6
    assert by_id["B16"]["due_days"] == 0
    assert by_id["B17"]["due_days"] == 1


def test_extract_bp(client: TestClient) -> None:
    body = _extract(client, SITA)
    assert body["record"]["bp"]["value"] == {"sys": 120, "dia": 80}
    assert body["readback_hi"]
    assert body["red"] == []


def test_extract_lists_red_codes(client: TestClient) -> None:
    body = _extract(client, "कमला देवी का बीपी एक सौ पचास बटा एक सौ है, सिर में बहुत दर्द है")
    assert len(body["red"]) == 1
    assert body["red"][0].startswith("ANC_")


def test_extract_negated_fever_has_no_red(client: TestClient) -> None:
    assert _extract(client, SITA + ", बुखार नहीं है")["red"] == []


def test_extract_uses_injected_ist_clock(client: TestClient) -> None:
    client.app.state.clock = lambda: datetime(2026, 11, 30, 0, 30, tzinfo=IST)
    body = _extract(client, SITA + ", फॉलो अप परसों")
    assert body["record"]["follow_up_date"]["value"] == "2026-12-02"


def test_tapped_card_wins(client: TestClient) -> None:
    body = _extract(client, "बीपी एक सौ बीस बटा अस्सी है", beneficiary_id="B03")
    assert body["record"]["beneficiary"]["value"]["id"] == "B03"
    assert body["record"]["beneficiary"]["origin"] == "button"


@pytest.mark.parametrize("text", ["", "अ" * 2001])
def test_extract_rejects_bad_text(client: TestClient, text: str) -> None:
    response = client.post("/api/extract", json={"text": text})
    assert response.status_code == 422
    assert response.json() == {"error": {"code": "invalid_request"}}


def _reply(c: TestClient, record: dict[str, Any], text: str, state: str, **extra: Any):
    response = c.post("/api/reply", json={"text": text, "record": record, "state": state, **extra})
    assert response.status_code == 200, response.text
    return response.json()


def test_reply_confirm_only_when_awaiting(fixed_client: TestClient) -> None:
    record = _extract(fixed_client, SITA + ", फॉलो अप कल")["record"]
    confirmed = _reply(fixed_client, record, "हाँ सही है", "awaiting-confirm")
    assert confirmed["command"]["kind"] == "confirm"
    assert confirmed["speak_text"] == ""
    assert confirmed["changed"] == []
    other = _reply(fixed_client, record, "हाँ सही है", "correcting")
    assert other["command"]["kind"] != "confirm"


def test_reply_patches_one_field(fixed_client: TestClient) -> None:
    record = _extract(fixed_client, SITA + ", फॉलो अप कल")["record"]
    body = _reply(fixed_client, record, "नहीं, फॉलो अप परसों", "correcting")
    assert body["command"]["kind"] == "patch"
    assert body["changed"] == ["follow_up_date"]
    assert body["record"]["follow_up_date"]["value"] == "2026-11-30"
    assert body["record"]["follow_up_date"]["origin"] == "correction"
    assert body["record"]["bp"] == record["bp"]
    assert "बदलकर" in body["speak_text"]


def test_reply_low_confidence_yes_is_reasked(fixed_client: TestClient) -> None:
    record = _extract(fixed_client, SITA + ", फॉलो अप कल")["record"]
    body = _reply(
        fixed_client, record, "हाँ", "awaiting-confirm", word_conf=[{"w": "हाँ", "c": 0.31}]
    )
    assert body["command"]["ask"] == "reask"
    assert body["speak_text"] == FIXED_PHRASES["prompt.reask_confirm"]


def _save(c: TestClient, record: dict[str, Any], **extra: Any):
    return c.post(
        "/api/visits", json={"record": record, "confirmed_via": "voice", "corrections": 1, **extra}
    )


def test_save_and_fetch(client: TestClient) -> None:
    record = _extract(client, SITA)["record"]
    response = _save(client, record)
    assert response.status_code == 201
    saved = response.json()
    assert saved["red"] == []
    visit = client.get(f"/api/visits/{saved['id']}").json()
    assert visit["record"]["bp"]["value"] == {"sys": 120, "dia": 80}
    assert client.get("/api/visits").json()[0]["id"] == saved["id"]
    missing = client.get("/api/visits/v_missing")
    assert missing.status_code == 404
    assert missing.json() == {"error": {"code": "not_found"}}


def test_save_blocks_missing_required(client: TestClient) -> None:
    record = _extract(client, "वज़न पचास किलो")["record"]
    response = _save(client, record)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "missing_required"
    assert 0 < len(error["fields"]) <= 2


def test_save_rejects_invented_value(client: TestClient) -> None:
    record = _extract(client, SITA)["record"]
    record["bp"] = {
        "value": {"sys": 120, "dia": 80},
        "source_quote": None,
        "uncertain": False,
        "origin": "speech",
    }
    assert _save(client, record).status_code == 422


@pytest.mark.parametrize("key,value", [("confirmed_via", "magic"), ("corrections", 4)])
def test_save_rejects_bad_fields(client: TestClient, key: str, value: Any) -> None:
    record = _extract(client, SITA)["record"]
    assert _save(client, record, **{key: value}).status_code == 422


def test_save_failure_is_503(client: TestClient) -> None:
    record = _extract(client, SITA)["record"]
    client.app.state.store.close()
    response = _save(client, record)
    assert response.status_code == 503
    assert response.json()["error"] == {"code": "save_failed", "msg_hi": "सहेजा नहीं जा सका"}


def test_db_failure_keeps_main_screen(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("not a folder")
    with TestClient(create_app(_settings(blocker / "below"))) as c:
        page = c.get("/")
        assert page.status_code == 200
        assert 'data-boldiary="main"' in page.text
        assert c.get("/healthz").status_code == 200
        assert c.get("/readyz").status_code == 503
        response = c.get("/api/beneficiaries")
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "db_unavailable"
