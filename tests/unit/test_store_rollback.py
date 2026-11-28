"""A save or a seed that fails for any reason leaves no open transaction behind.

One connection is shared by every request, so a transaction left open by one failure used to make
every later save fail until the process restarted. A lone surrogate in a string is a failure that is
not a `sqlite3.Error`: the database refuses to encode it.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from app.config import load_settings
from app.domain.beneficiaries import load_roster
from app.domain.dates import IST
from app.domain.extract import extract
from app.domain.schema import RosterEntry, VisitType
from app.main import create_app
from app.store import Store, StoreError

NOW = datetime(2026, 11, 28, 14, 30, tzinfo=IST)
SITA = "सीता कुमारी का बीपी एक सौ बीस बटा अस्सी है"
REC = extract(SITA, NOW, roster=load_roster())
SURROGATE = "x\ud800y"  # a lone surrogate: valid in a Python str, impossible to store as UTF-8
INVALID = {"error": {"code": "invalid_request"}}


@pytest.fixture
def store(tmp_path: Path) -> Iterator[Store]:
    opened = Store.open(tmp_path / "boldiary.db", roster=load_roster())
    try:
        yield opened
    finally:
        opened.close()


def _in_transaction(store: Store) -> bool:
    conn = store._conn
    assert conn is not None
    return conn.in_transaction


def test_a_failure_that_is_not_sqlite_rolls_the_save_back(store: Store) -> None:
    unencodable = REC.model_copy(update={"transcript": SURROGATE})
    with pytest.raises(UnicodeEncodeError):
        store.save_visit(unencodable, confirmed_via="voice", corrections=0, now=NOW)
    assert not _in_transaction(store)
    store.self_check()  # raises StoreError while a transaction is still open


def test_the_next_save_succeeds_after_such_a_failure(store: Store) -> None:
    unencodable = REC.model_copy(update={"transcript": SURROGATE})
    with pytest.raises(UnicodeEncodeError):
        store.save_visit(unencodable, confirmed_via="voice", corrections=0, now=NOW)
    visit_id = store.save_visit(REC, confirmed_via="button", corrections=1, now=NOW)
    assert [v.id for v in store.list_visits()] == [visit_id]
    assert not _in_transaction(store)


def test_the_failed_visit_leaves_no_row_behind(store: Store) -> None:
    unencodable = REC.model_copy(update={"transcript": SURROGATE})
    with pytest.raises(UnicodeEncodeError):
        store.save_visit(unencodable, confirmed_via="voice", corrections=0, now=NOW)
    assert store.list_visits() == []


def test_a_sqlite_failure_is_still_a_store_error_and_is_rolled_back(store: Store) -> None:
    with pytest.raises(StoreError):  # the table allows only 'voice' and 'button'
        store.save_visit(REC, confirmed_via="phone", corrections=0, now=NOW)
    assert not _in_transaction(store)
    assert store.save_visit(REC, confirmed_via="voice", corrections=0, now=NOW)


def test_a_failed_seed_is_rolled_back(tmp_path: Path) -> None:
    opened = Store.open(tmp_path / "boldiary.db")
    try:
        bad = RosterEntry(
            id="B90",
            name_hi=SURROGATE,
            name_en="Test",
            husband="Test",
            village="Test",
            visit_type=VisitType.antenatal,
        )
        with pytest.raises(UnicodeEncodeError):
            opened._seed([bad])
        assert not _in_transaction(opened)
        opened._seed(load_roster())  # raises StoreError while a transaction is still open
        assert len(opened.list_beneficiaries()) == 17
    finally:
        opened.close()


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = replace(
        load_settings({}), data_dir=tmp_path, model_dir=tmp_path / "none", seed_demo=True
    )
    with TestClient(create_app(settings)) as c:
        yield c


def _record(c: TestClient) -> dict[str, Any]:
    response = c.post("/api/extract", json={"text": SITA})
    assert response.status_code == 200, response.text
    record: dict[str, Any] = response.json()["record"]
    return record


def _post_visit(c: TestClient, record: dict[str, Any]) -> Response:
    # json.dumps escapes the surrogate as \ud800, so the request itself is plain ASCII.
    body = json.dumps({"record": record, "confirmed_via": "voice", "corrections": 0})
    return c.post("/api/visits", content=body, headers={"content-type": "application/json"})


def test_a_surrogate_in_the_transcript_is_refused_before_it_reaches_the_database(
    client: TestClient,
) -> None:
    response = _post_visit(client, {**_record(client), "transcript": SURROGATE})
    assert response.status_code == 422
    assert response.json() == INVALID
    assert _post_visit(client, _record(client)).status_code == 201


def test_a_surrogate_anywhere_else_in_the_record_is_refused_and_does_not_poison_saving(
    client: TestClient,
) -> None:
    record = _record(client)
    named = {**record["beneficiary"]["value"], "name": SURROGATE}
    response = _post_visit(
        client, {**record, "beneficiary": {**record["beneficiary"], "value": named}}
    )
    assert response.status_code == 422
    assert response.json() == INVALID
    assert _post_visit(client, record).status_code == 201
    assert client.get("/api/selftest").status_code == 200
    assert len(client.get("/api/visits").json()) == 1
