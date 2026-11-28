import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

from app.healthcheck import main

REPO_ROOT = Path(__file__).resolve().parents[2]
START_TIMEOUT_S = 120


def _serve(path: str, status: int, body: dict[str, object]) -> ThreadingHTTPServer:
    payload = json.dumps(body).encode()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != path:
                self.send_error(404)
                return
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.fixture
def stub() -> Iterator[Callable[[str, int, dict[str, object]], int]]:
    servers: list[ThreadingHTTPServer] = []

    def start(path: str, status: int, body: dict[str, object]) -> int:
        server = _serve(path, status, body)
        servers.append(server)
        return int(server.server_address[1])

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (200, {"status": "ok", "stt": "unavailable"}, 0),
        (200, {"status": "ok", "stt": "loading"}, 1),
        (200, {"status": "ok", "stt": "ready"}, 0),
        (200, {"status": "down", "stt": "ready"}, 1),
        (500, {"status": "ok", "stt": "ready"}, 1),
    ],
)
def test_default_check_reads_healthz(stub, status, body, expected):
    port = stub("/healthz", status, body)
    assert main(["--port", str(port)]) == expected


@pytest.mark.parametrize(
    ("status", "body", "expected"), [(503, {"ready": False}, 1), (200, {"ready": True}, 0)]
)
def test_ready_check_reads_readyz(stub, status, body, expected):
    port = stub("/readyz", status, body)
    assert main(["--ready", "--port", str(port)]) == expected


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.mark.timeout(START_TIMEOUT_S + 30)
def test_real_server_is_healthy_while_it_runs_and_not_after(tmp_path):
    port = _free_port()
    env = {**os.environ, "BOLDIARY_PORT": str(port), "BOLDIARY_DATA_DIR": str(tmp_path)}
    with subprocess.Popen(
        [sys.executable, "-m", "app"],
        cwd=REPO_ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as proc:
        try:
            deadline = time.monotonic() + START_TIMEOUT_S
            while main(["--port", str(port)]) != 0:
                assert proc.poll() is None, "server exited before it became healthy"
                assert time.monotonic() < deadline, "server never became healthy"
                time.sleep(0.5)
        finally:
            proc.terminate()
            proc.wait(timeout=30)
    assert main(["--port", str(port)]) == 1
