"""Container health check (contract C8): ``python -m app.healthcheck [--ready] [--port N]``.

Default: GET /healthz, exit 0 only for HTTP 200, status "ok" and a speech model that is not
still loading (a model that failed to load counts as healthy, so the container stays up and
shows the real main screen). ``--ready``: GET /readyz, exit 0 only for HTTP 200 and ready true.
Uses ``http.client`` only; there is one HTTP stack in ``app/``.
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
from collections.abc import Sequence

from app.config import DEFAULT_PORT, env_value

HOST = "127.0.0.1"
TIMEOUT_S = 4
OK_EXIT = 0
FAIL_EXIT = 1


def _port_from_env() -> int:
    return int(env_value(os.environ, "BOLDIARY_PORT", str(DEFAULT_PORT)))


def _get_json(port: int, path: str) -> tuple[int, object]:
    conn = http.client.HTTPConnection(HOST, port, timeout=TIMEOUT_S)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        return response.status, json.loads(response.read())
    finally:
        conn.close()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.healthcheck")
    parser.add_argument("--ready", action="store_true", help="check /readyz instead of /healthz")
    parser.add_argument("--port", type=int, default=None, help="default: BOLDIARY_PORT, else 3000")
    args = parser.parse_args(argv)
    try:
        port = args.port if args.port is not None else _port_from_env()
        status, body = _get_json(port, "/readyz" if args.ready else "/healthz")
    except (OSError, OverflowError, ValueError, http.client.HTTPException):
        return FAIL_EXIT
    if status != 200 or not isinstance(body, dict):
        return FAIL_EXIT
    if args.ready:
        healthy = body.get("ready") is True
    else:
        healthy = body.get("status") == "ok" and body.get("stt") != "loading"
    return OK_EXIT if healthy else FAIL_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
