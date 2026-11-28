"""A stand-in for ``python -m piper.http_server``, run as its own process by the unit tests.

It speaks the same one-route HTTP protocol (``POST /synthesize`` answers a WAV), so the supervisor
under test starts, probes, stops and restarts a real child. A marker in the text picks the answer:
``REJECT`` gets a 500, ``SLOW`` sleeps, ``CRASH`` prints the text to stderr and dies. Every start
and request is appended to ``--log`` (one line each, the text length only, never the text). ``--fail-first N`` makes the
first N starts print a fatal line and exit; ``--chatter N`` prints N long stderr lines at start.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SAMPLE_RATE = 22050
SILENCE_S = 0.1
CHATTER_WIDTH = 200


def silent_wav() -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(SAMPLE_RATE)
        writer.writeframes(bytes(int(SAMPLE_RATE * SILENCE_S) * 2))
    return buffer.getvalue()


def note(log: Path, line: str) -> None:
    with log.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def handler(args: argparse.Namespace) -> type[BaseHTTPRequestHandler]:
    wav = silent_wav()
    log = Path(args.log)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *rest: object) -> None:
            return None

        def _answer(self, status: int, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:
            size = int(self.headers.get("Content-Length", "0"))
            text = str(json.loads(self.rfile.read(size))["text"])
            note(log, f"post {len(text)}")
            if "CRASH" in text:
                print(f"fake piper traceback for input: {text}", file=sys.stderr, flush=True)
                os._exit(1)
            if "REJECT" in text:
                self._answer(500, b"cannot say this")
                return
            if "SLOW" in text:
                time.sleep(args.slow_s)
            self._answer(200, wav)

    return Handler


def starts_so_far(log: Path) -> int:
    if not log.exists():
        return 0
    return sum(1 for line in log.read_text(encoding="utf-8").splitlines() if line == "start")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--log", required=True)
    parser.add_argument("--slow-s", type=float, default=3.0)
    parser.add_argument("--fail-first", type=int, default=0)
    parser.add_argument("--chatter", type=int, default=0)
    args = parser.parse_args()
    log = Path(args.log)
    note(log, "start")
    if starts_so_far(log) <= args.fail_first:
        print("FAKE_PIPER_FATAL: cannot open the voice model", file=sys.stderr, flush=True)
        return 1
    for number in range(args.chatter):
        print(f"fake piper chatter {number} " + "x" * CHATTER_WIDTH, file=sys.stderr, flush=True)
    print("fake piper listening", file=sys.stderr, flush=True)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler(args))
    server.daemon_threads = True
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
