import os
import socket
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.main import create_app
from app.selftest import exit_code_for

REPO = Path(__file__).resolve().parents[2]
FAKE_KEY = "-".join(["zz", "not", "a", "real", "key"])


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = replace(
        load_settings({}),
        data_dir=tmp_path,
        model_dir=tmp_path / "none",
        seed_demo=True,
        sarvam_api_key=FAKE_KEY,
    )
    with TestClient(create_app(settings)) as c:
        yield c


def test_selftest_reports_store_and_domain(client: TestClient) -> None:
    body = client.get("/api/selftest").json()
    assert body["keys_required"] is False
    checks = body["checks"]
    assert [c["id"] for c in checks][:2] == ["store", "domain"]
    assert checks[0]["ok"] is True
    assert checks[1]["ok"] is True
    assert all("ms" in c for c in checks)


def test_store_failure_is_reported_not_raised(client: TestClient) -> None:
    client.app.state.store.close()
    response = client.get("/api/selftest")
    assert response.status_code == 200
    body = response.json()
    assert body["checks"][0]["ok"] is False
    assert body["checks"][0]["error"].startswith("StoreError")
    assert body["ok"] is False


def test_fixture_param_validated(client: TestClient) -> None:
    assert client.get("/api/selftest", params={"fixture": "../x"}).status_code == 422


@pytest.mark.parametrize("report,code", [({"ok": True}, 0), ({"ok": False}, 1), ({}, 1)])
def test_exit_code_for(report: dict[str, bool], code: int) -> None:
    assert exit_code_for(report) == code


def _unused_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def test_cli_exits_1_when_server_down() -> None:
    env = {**os.environ, "BOLDIARY_PORT": str(_unused_port())}
    result = subprocess.run(
        [sys.executable, "-m", "app.selftest"],
        cwd=REPO,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 1
    assert "cannot reach" in result.stderr


def test_selftest_never_contains_the_key(client: TestClient) -> None:
    assert FAKE_KEY not in client.get("/api/selftest").text
