"""Lane DD, finding D8: a record with a reference time that has no zone is an invalid request.

The record the browser sends back with a reply carries `reference_time`. A time without a zone
cannot be placed on the calendar, so /api/reply refuses it with the standard 422 `invalid_request`
envelope instead of failing with a plain 500 outside it.
"""

from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from app.config import load_settings
from app.domain.dates import IST
from app.main import create_app
from fastapi.testclient import TestClient

NOW = datetime(2026, 11, 28, 14, 30, tzinfo=IST)
FOLLOW_UP = "बीपी एक सौ बीस बटा अस्सी फॉलो अप कल"


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = replace(
        load_settings({}), data_dir=tmp_path, model_dir=tmp_path / "none", seed_demo=True
    )
    app = create_app(settings)
    with TestClient(app, raise_server_exceptions=False) as c:
        c.app.state.clock = lambda: NOW
        yield c


def _record(c: TestClient) -> dict[str, Any]:
    response = c.post("/api/extract", json={"text": FOLLOW_UP, "visit_type": "antenatal"})
    assert response.status_code == 200, response.text
    record: dict[str, Any] = response.json()["record"]
    return record


def _reply(c: TestClient, text: str, reference_time: str) -> Any:
    record = {**_record(c), "reference_time": reference_time}
    return c.post("/api/reply", json={"text": text, "record": record, "state": "awaiting-confirm"})


NAIVE = [
    "2026-11-29T10:00:00",
    "2026-11-29 10:00:00",
    "2026-11-29T10:00:00.250000",
    "2026-11-29T00:00:00",
]
AWARE = [
    "2026-11-29T10:00:00+05:30",
    "2026-11-29T04:30:00Z",
    "2026-11-29T10:00:00+00:00",
    "2026-11-28T23:00:00-05:00",
]


@pytest.mark.parametrize("reference_time", NAIVE)
@pytest.mark.parametrize("text", ["वज़न पैंसठ किलो", "नहीं फॉलो अप परसों", "बीपी एक सौ तीस बटा नब्बे"])
def test_a_naive_reference_time_is_a_422_invalid_request(client, text, reference_time):
    response = _reply(client, text, reference_time)
    assert response.status_code == 422
    assert response.json() == {"error": {"code": "invalid_request"}}


@pytest.mark.parametrize("reference_time", NAIVE)
def test_a_naive_reference_time_is_refused_for_a_confirm_too(client, reference_time):
    response = _reply(client, "हाँ", reference_time)
    assert response.status_code == 422
    assert response.json() == {"error": {"code": "invalid_request"}}


def test_the_refusal_never_echoes_the_record(client):
    response = _reply(client, "वज़न पैंसठ किलो", "2026-11-29T10:00:00")
    assert "reference_time" not in response.text
    assert "वज़न" not in response.text


@pytest.mark.parametrize("reference_time", AWARE)
@pytest.mark.parametrize("text", ["वज़न पैंसठ किलो", "नहीं फॉलो अप परसों"])
def test_an_aware_reference_time_is_answered_as_before(client, text, reference_time):
    response = _reply(client, text, reference_time)
    assert response.status_code == 200
    assert response.json()["command"]["kind"] == "patch"


def test_the_record_the_server_itself_sent_goes_back_unchanged(client):
    record = _record(client)
    response = client.post(
        "/api/reply",
        json={"text": "वज़न पैंसठ किलो", "record": record, "state": "awaiting-confirm"},
    )
    assert response.status_code == 200
    assert response.json()["changed"] == ["weight_kg"]


def test_a_bad_request_body_is_still_the_same_422(client):
    response = client.post("/api/reply", json={"text": "", "record": {}, "state": "x"})
    assert response.status_code == 422
    assert response.json() == {"error": {"code": "invalid_request"}}
