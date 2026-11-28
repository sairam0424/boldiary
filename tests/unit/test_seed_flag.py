"""BOLDIARY_SEED_DEMO=0 starts with no households, and no demo name is then resolved either.

The flag used to empty only the database: extraction still matched the demo roster, so a saved
record named a household that was not in the database and carried no link to it.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.main import create_app

SITA = "सीता कुमारी का बीपी एक सौ बीस बटा अस्सी है"
NO_NAME = "बीपी एक सौ बीस बटा अस्सी है"


def _client(tmp_path: Path, *, seed_demo: bool) -> TestClient:
    settings = replace(
        load_settings({}), data_dir=tmp_path, model_dir=tmp_path / "none", seed_demo=seed_demo
    )
    return TestClient(create_app(settings))


@pytest.fixture
def seeded(tmp_path: Path) -> Iterator[TestClient]:
    with _client(tmp_path / "on", seed_demo=True) as c:
        yield c


@pytest.fixture
def empty(tmp_path: Path) -> Iterator[TestClient]:
    with _client(tmp_path / "off", seed_demo=False) as c:
        yield c


def _beneficiary(c: TestClient, text: str) -> dict[str, Any] | None:
    response = c.post("/api/extract", json={"text": text})
    assert response.status_code == 200, response.text
    value: dict[str, Any] | None = response.json()["record"]["beneficiary"]["value"]
    return value


def test_with_the_demo_households_a_roster_name_is_resolved(seeded: TestClient) -> None:
    assert len(seeded.get("/api/beneficiaries").json()) == 17
    resolved = _beneficiary(seeded, SITA)
    assert resolved is not None
    assert resolved["id"] == "B15"


def test_without_them_there_are_no_households(empty: TestClient) -> None:
    assert empty.get("/api/beneficiaries").json() == []


def test_without_them_a_demo_name_is_not_resolved_by_extraction(empty: TestClient) -> None:
    assert _beneficiary(empty, SITA) is None


def test_without_them_a_demo_name_is_not_resolved_by_a_spoken_reply(empty: TestClient) -> None:
    record = empty.post("/api/extract", json={"text": NO_NAME}).json()["record"]
    body = {"text": "नहीं, सीता कुमारी", "record": record, "state": "awaiting-confirm"}
    response = empty.post("/api/reply", json=body)
    assert response.status_code == 200, response.text
    assert response.json()["record"]["beneficiary"]["value"] is None


def test_without_them_nothing_in_a_saved_record_points_at_a_demo_household(
    empty: TestClient,
) -> None:
    record = empty.post("/api/extract", json={"text": SITA}).json()["record"]
    body = {"record": record, "confirmed_via": "button", "corrections": 0}
    response = empty.post("/api/visits", json=body)
    # No household can be named, so the visit cannot be saved: it is refused, not saved unlinked.
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "missing_required"
    assert empty.get("/api/visits").json() == []
