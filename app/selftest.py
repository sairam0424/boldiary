"""The one-function selftest: ``run_selftest`` builds a report, ``main`` asks a running server.

Each check is recorded as ``{id, ok, ms}`` and, on failure, ``error``. A failing check never
raises out of ``run_selftest``: the report says what failed. No check needs a key. Later tasks
append their own checks (speech, extraction accuracy, voice) inside ``run_selftest``.
"""

from __future__ import annotations

import asyncio
import http.client
import json
import sys
import time
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI

from app.config import load_settings
from app.domain.extract import extract
from app.store import StoreError

CHECK_TIMEOUT_S = 30
CLI_TIMEOUT_S = 120
CLI_HOST = "127.0.0.1"
ERROR_CHARS = 120
DOMAIN_TEXT = "कमला देवी का बीपी एक सौ पचास बटा एक सौ, सिर में बहुत दर्द है"
DOMAIN_BP = (150, 100)

Report = dict[str, Any]


async def _step(
    report: Report,
    check_id: str,
    check: Callable[[], Awaitable[None]],
    timeout: float = CHECK_TIMEOUT_S,
) -> bool:
    started = time.monotonic()
    entry: dict[str, Any] = {"id": check_id, "ok": True}
    try:
        await asyncio.wait_for(check(), timeout)
    except Exception as error:
        entry["ok"] = False
        entry["error"] = f"{type(error).__name__}: {str(error)[:ERROR_CHARS]}"
    entry["ms"] = round((time.monotonic() - started) * 1000)
    report["checks"].append(entry)
    return bool(entry["ok"])


async def _check_store(app: FastAPI) -> None:
    store = app.state.store
    if store is None:
        raise StoreError("the database is not open")
    await asyncio.to_thread(store.self_check)


async def _check_domain(app: FastAPI) -> None:
    record = extract(DOMAIN_TEXT, app.state.clock(), roster=app.state.roster)
    bp = record.bp.value
    if bp is None or (bp.sys, bp.dia) != DOMAIN_BP:
        raise ValueError("the blood pressure was not read as 150/100")
    if len(record.red_codes) != 1:
        raise ValueError(f"expected one red danger sign, got {len(record.red_codes)}")


async def run_selftest(app: FastAPI, fixture_id: str = "danger_bp") -> Report:
    """Run every check once, one run at a time. ``fixture_id`` names the audio fixture for the
    speech checks added by later tasks."""
    async with app.state.selftest_lock:
        report: Report = {"ok": False, "keys_required": False, "checks": []}
        await _step(report, "store", lambda: _check_store(app))
        await _step(report, "domain", lambda: _check_domain(app))
        report["ok"] = all(check["ok"] for check in report["checks"])
        return report


def exit_code_for(report: Report) -> int:
    return 0 if report.get("ok") is True else 1


def main() -> int:
    port = load_settings().port
    try:
        connection = http.client.HTTPConnection(CLI_HOST, port, timeout=CLI_TIMEOUT_S)
        try:
            connection.request("GET", "/api/selftest?fixture=danger_bp")
            body = connection.getresponse().read().decode("utf-8")
        finally:
            connection.close()
    except (OSError, http.client.HTTPException):
        print(f"selftest: cannot reach {CLI_HOST}:{port}", file=sys.stderr)
        return 1
    print(body)
    try:
        report = json.loads(body)
    except ValueError:
        return 1
    return exit_code_for(report) if isinstance(report, dict) else 1


if __name__ == "__main__":
    raise SystemExit(main())
