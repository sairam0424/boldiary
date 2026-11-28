from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app.domain.beneficiaries import load_roster
from app.domain.dates import IST
from app.domain.extract import extract
from app.domain.schema import Beneficiary, Fld
from app.store import Store, StoreError

NOW = datetime(2026, 11, 28, 14, 30, tzinfo=IST)
REC = extract("सीता कुमारी का बीपी एक सौ बीस बटा अस्सी है", NOW, roster=load_roster())


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "boldiary.db"


def test_open_without_roster_is_empty(db_path: Path) -> None:
    store = Store.open(db_path)
    try:
        assert store.list_beneficiaries() == []
    finally:
        store.close()


def test_seed_is_idempotent(db_path: Path) -> None:
    for _ in range(2):
        store = Store.open(db_path, roster=load_roster())
        try:
            assert len(store.list_beneficiaries()) == 17
        finally:
            store.close()


def test_demo_cards(db_path: Path) -> None:
    store = Store.open(db_path, roster=load_roster())
    try:
        rows = {row.id: row for row in store.list_beneficiaries()}
    finally:
        store.close()
    assert all(row.is_demo for row in rows.values())
    assert sum(row.due_days is not None for row in rows.values()) == 6
    assert rows["B16"].due_days == 0
    assert rows["B17"].due_days == 1
    assert rows["B16"].category == "antenatal"


def test_save_roundtrip(db_path: Path) -> None:
    store = Store.open(db_path, roster=load_roster())
    try:
        visit_id = store.save_visit(REC, confirmed_via="voice", corrections=1, now=NOW)
        saved = store.get_visit(visit_id)
    finally:
        store.close()
    assert saved is not None
    assert saved.record["bp"]["value"] == {"sys": 120, "dia": 80}
    assert saved.created_at.endswith("+05:30")
    assert (saved.confirmed_via, saved.corrections) == ("voice", 1)
    assert saved.beneficiary_id == "B15"
    assert saved.beneficiary_name == "सीता कुमारी"
    assert saved.visit_date == "2026-11-28"
    assert saved.transcript == REC.transcript
    assert saved.danger == []


def test_unknown_beneficiary_saves_null_id(db_path: Path) -> None:
    ghost = REC.model_copy(
        update={
            "beneficiary": Fld[Beneficiary](
                value=Beneficiary(id="B99", name="सीता कुमारी", score=1.0),
                source_quote="सीता कुमारी",
            )
        }
    )
    store = Store.open(db_path, roster=load_roster())
    try:
        saved = store.get_visit(
            store.save_visit(ghost, confirmed_via="button", corrections=0, now=NOW)
        )
    finally:
        store.close()
    assert saved is not None
    assert saved.beneficiary_id is None


def test_list_newest_first(db_path: Path) -> None:
    store = Store.open(db_path, roster=load_roster())
    try:
        ids = [
            store.save_visit(
                REC, confirmed_via="button", corrections=0, now=NOW + timedelta(minutes=n)
            )
            for n in range(3)
        ]
        assert [v.id for v in store.list_visits()] == ids[::-1]
        assert len(store.list_visits(limit=2)) == 2
    finally:
        store.close()


def test_survives_reopen(db_path: Path) -> None:
    store = Store.open(db_path, roster=load_roster())
    visit_id = store.save_visit(REC, confirmed_via="button", corrections=0, now=NOW)
    store.close()
    again = Store.open(db_path)
    try:
        assert again.get_visit(visit_id) is not None
    finally:
        again.close()


def test_closed_store_raises(db_path: Path) -> None:
    store = Store.open(db_path)
    store.close()
    with pytest.raises(StoreError):
        store.save_visit(REC, confirmed_via="button", corrections=0, now=NOW)


def test_self_check_leaves_no_row(db_path: Path) -> None:
    store = Store.open(db_path, roster=load_roster())
    try:
        store.self_check()
        assert store.list_visits() == []
    finally:
        store.close()
