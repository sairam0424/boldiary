"""The SQLite store: the household roster and the saved visits (canonical contract C4).

One file, `boldiary.db`, opened in WAL mode with full synchronisation so a confirmed visit
survives a power cut. One connection is shared behind one lock; every statement is parameterised.
Any `sqlite3.Error` or `OSError` leaves this module as a `StoreError`. There are no migrations:
the tables are created if missing.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, Self

from app.domain.dates import IST
from app.domain.schema import RosterEntry, VisitRecord

DB_FILE = "boldiary.db"
BUSY_TIMEOUT_MS = 5000
DEFAULT_LIST_LIMIT = 50
# The list the page loads must stay small however the rows came to be: it stops once the stored
# text of the rows (transcript, record and danger signs) passes this many bytes. A real visit is
# about 10 KB, so 50 of them use a quarter of it.
LIST_BYTE_BUDGET = 2 * 1024 * 1024
ID_HEX_CHARS = 12

ConfirmedVia = Literal["voice", "button"]

_DDL = """
CREATE TABLE IF NOT EXISTS beneficiary(id TEXT PRIMARY KEY, name_hi TEXT NOT NULL, name_en TEXT,
  category TEXT NOT NULL, village TEXT, is_demo INTEGER NOT NULL DEFAULT 1, due_days INTEGER);
CREATE TABLE IF NOT EXISTS visit(id TEXT PRIMARY KEY,
  beneficiary_id TEXT REFERENCES beneficiary(id), visit_date TEXT NOT NULL,
  created_at TEXT NOT NULL, transcript TEXT NOT NULL, record_json TEXT NOT NULL,
  danger_json TEXT NOT NULL,
  confirmed_via TEXT NOT NULL CHECK(confirmed_via IN ('voice','button')),
  corrections INTEGER NOT NULL DEFAULT 0 CHECK(corrections BETWEEN 0 AND 3));
CREATE INDEX IF NOT EXISTS visit_date_idx ON visit(visit_date DESC, created_at DESC);
"""

_INSERT_VISIT = (
    "INSERT INTO visit(id, beneficiary_id, visit_date, created_at, transcript, record_json,"
    " danger_json, confirmed_via, corrections)"
    " SELECT ?, (SELECT id FROM beneficiary WHERE id = ?), ?, ?, ?, ?, ?, ?, ?"
)
_SELECT_VISIT = (
    "SELECT id, beneficiary_id, visit_date, created_at, transcript, record_json, danger_json,"
    " confirmed_via, corrections FROM visit"
)


class StoreError(RuntimeError):
    """The database could not be opened, read or written."""


def _rollback_if_open(conn: sqlite3.Connection) -> None:
    """End a transaction a failure left open. The one connection is shared by every request, so a
    transaction left behind would make every later write fail until the process restarts."""
    if conn.in_transaction:
        conn.execute("ROLLBACK")


@dataclass(frozen=True)
class BeneficiaryRow:
    id: str
    name_hi: str
    name_en: str | None
    category: str
    village: str | None
    is_demo: bool
    due_days: int | None


@dataclass(frozen=True)
class SavedVisit:
    id: str
    beneficiary_id: str | None
    beneficiary_name: str | None
    visit_date: str
    created_at: str
    transcript: str
    record: dict[str, Any]
    danger: list[dict[str, Any]]
    confirmed_via: str
    corrections: int


def _saved_visit(row: sqlite3.Row | tuple[Any, ...]) -> SavedVisit:
    (vid, beneficiary_id, visit_date, created_at, transcript, record_json, danger_json) = row[:7]
    record: dict[str, Any] = json.loads(record_json)
    named = (record.get("beneficiary") or {}).get("value") or {}
    return SavedVisit(
        id=vid,
        beneficiary_id=beneficiary_id,
        beneficiary_name=named.get("name"),
        visit_date=visit_date,
        created_at=created_at,
        transcript=transcript,
        record=record,
        danger=json.loads(danger_json),
        confirmed_via=row[7],
        corrections=row[8],
    )


def _rows_within_budget(rows: Iterable[tuple[Any, ...]]) -> list[tuple[Any, ...]]:
    kept: list[tuple[Any, ...]] = []
    used = 0
    for row in rows:
        used += sum(len(text.encode("utf-8")) for text in (row[4], row[5], row[6]))
        if kept and used > LIST_BYTE_BUDGET:
            break
        kept.append(row)
    return kept


class Store:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn: sqlite3.Connection | None = conn
        self._lock = threading.RLock()

    @classmethod
    def open(cls, path: Path, *, roster: Sequence[RosterEntry] = ()) -> Self:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=FULL")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
            conn.executescript(_DDL)
            store = cls(conn)
            store._seed(roster)
        except (sqlite3.Error, OSError) as error:
            raise StoreError(f"cannot open {path}: {error}") from error
        return store

    def _seed(self, roster: Sequence[RosterEntry]) -> None:
        conn = self._need()
        conn.execute("BEGIN IMMEDIATE")
        try:
            for entry in roster:
                conn.execute(
                    "INSERT OR IGNORE INTO beneficiary(id, name_hi, name_en, category, village,"
                    " is_demo, due_days) VALUES (?, ?, ?, ?, ?, 1, ?)",
                    (
                        entry.id,
                        entry.name_hi,
                        entry.name_en,
                        entry.visit_type.value,
                        entry.village,
                        entry.due_days,
                    ),
                )
            conn.execute("COMMIT")
        except BaseException:
            _rollback_if_open(conn)
            raise

    def _need(self) -> sqlite3.Connection:
        if self._conn is None:
            raise StoreError("the store is closed")
        return self._conn

    def close(self) -> None:
        with self._lock:
            conn, self._conn = self._conn, None
            if conn is None:
                return
            try:
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except sqlite3.Error:
                pass  # closing must not fail; the WAL file is replayed on the next open
            finally:
                conn.close()

    def list_beneficiaries(self) -> list[BeneficiaryRow]:
        with self._lock:
            try:
                rows = (
                    self._need()
                    .execute(
                        "SELECT id, name_hi, name_en, category, village, is_demo, due_days"
                        " FROM beneficiary ORDER BY id"
                    )
                    .fetchall()
                )
            except sqlite3.Error as error:
                raise StoreError(str(error)) from error
        return [BeneficiaryRow(r[0], r[1], r[2], r[3], r[4], bool(r[5]), r[6]) for r in rows]

    def _insert(
        self, conn: sqlite3.Connection, record: VisitRecord, via: str, n: int, now: datetime
    ) -> str:
        visit_id = "v_" + uuid.uuid4().hex[:ID_HEX_CHARS]
        dumped = record.model_dump(mode="json")
        visit_day = record.visit_date.value or now.astimezone(IST).date()
        beneficiary = record.beneficiary.value
        conn.execute(
            _INSERT_VISIT,
            (
                visit_id,
                beneficiary.id if beneficiary is not None else None,
                visit_day.isoformat(),
                now.astimezone(IST).isoformat(timespec="seconds"),
                record.transcript,
                json.dumps(dumped, ensure_ascii=False),
                json.dumps(dumped["danger_signs"], ensure_ascii=False),
                via,
                n,
            ),
        )
        return visit_id

    def save_visit(
        self, record: VisitRecord, *, confirmed_via: ConfirmedVia, corrections: int, now: datetime
    ) -> str:
        with self._lock:
            conn = self._need()
            try:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    visit_id = self._insert(conn, record, confirmed_via, corrections, now)
                    conn.execute("COMMIT")
                except BaseException:
                    # Not only sqlite3.Error: any failure, such as a string the database cannot
                    # encode, must end the transaction before it leaves this method.
                    _rollback_if_open(conn)
                    raise
            except (sqlite3.Error, OSError) as error:
                raise StoreError(f"cannot save the visit: {error}") from error
        return visit_id

    def get_visit(self, visit_id: str) -> SavedVisit | None:
        with self._lock:
            try:
                row = self._need().execute(_SELECT_VISIT + " WHERE id = ?", (visit_id,)).fetchone()
            except sqlite3.Error as error:
                raise StoreError(str(error)) from error
        return _saved_visit(row) if row is not None else None

    def list_visits(self, limit: int = DEFAULT_LIST_LIMIT) -> list[SavedVisit]:
        """The newest visits first: at most `limit`, and at most LIST_BYTE_BUDGET bytes of stored
        text. The newest visit is always listed, however large."""
        with self._lock:
            try:
                cursor = self._need().execute(
                    _SELECT_VISIT + " ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,)
                )
                try:
                    rows = _rows_within_budget(cursor)
                finally:
                    cursor.close()
            except sqlite3.Error as error:
                raise StoreError(str(error)) from error
        return [_saved_visit(r) for r in rows]

    def self_check(self) -> None:
        """Write one row and roll it back: proves the database is writable and leaves no trace."""
        with self._lock:
            conn = self._need()
            try:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    probe = VisitRecord(transcript="selftest", reference_time=datetime.now(IST))
                    self._insert(conn, probe, "button", 0, probe.reference_time)
                finally:
                    conn.execute("ROLLBACK")
            except sqlite3.Error as error:
                raise StoreError(f"self check failed: {error}") from error
