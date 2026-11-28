"""Browser tests: a real server, headless Chromium and a page wrapper that records what leaves it."""

from __future__ import annotations

import http.client
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright

REPO = Path(__file__).resolve().parents[2]
SPAWN_PORT = 3199
SPAWN_TIMEOUT_S = 60
LOCAL_HOSTS = {"localhost", "127.0.0.1"}
STT_WAIT_S = 60

# Counts the sources the page starts and stops, so a test can tell that a read-back really played.
SPY_AUDIO_JS = """
window.__starts = 0;
window.__stops = 0;
(() => {
  const proto = window.AudioBufferSourceNode && AudioBufferSourceNode.prototype;
  if (!proto) return;
  const start = proto.start;
  const stop = proto.stop;
  proto.start = function (...args) { window.__starts += 1; return start.apply(this, args); };
  proto.stop = function (...args) { window.__stops += 1; return stop.apply(this, args); };
})();
"""


@dataclass
class UiPage:
    page: Page
    base_url: str
    external: list[str] = field(default_factory=list)
    console_errors: list[str] = field(default_factory=list)


def _healthz_ok(port: int) -> bool:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        conn.request("GET", "/healthz")
        response = conn.getresponse()
        body: dict[str, Any] = json.loads(response.read())
        return response.status == 200 and body.get("status") == "ok"
    except (OSError, ValueError):
        return False
    finally:
        conn.close()


@pytest.fixture(scope="session")
def spawned_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """The app started here with an empty data folder, no speech engine and a fixed port."""
    env = {
        **os.environ,
        "BOLDIARY_PORT": str(SPAWN_PORT),
        "BOLDIARY_DATA_DIR": str(tmp_path_factory.mktemp("e2e-data")),
        "BOLDIARY_TTS_ENGINE": "off",
    }
    with subprocess.Popen(
        [sys.executable, "-m", "app"],
        cwd=REPO,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as server:
        try:
            deadline = time.monotonic() + SPAWN_TIMEOUT_S
            while not _healthz_ok(SPAWN_PORT):
                assert server.poll() is None, "the server exited"
                assert time.monotonic() < deadline, "the server never answered /healthz"
                time.sleep(0.2)
            yield f"http://127.0.0.1:{SPAWN_PORT}"
        finally:
            server.terminate()
            server.wait(timeout=30)


@pytest.fixture(scope="session")
def base_url(request: pytest.FixtureRequest) -> str:
    """BOLDIARY_URL when set (the container), else the server started by `spawned_url`."""
    given = os.environ.get("BOLDIARY_URL")
    return given.rstrip("/") if given else str(request.getfixturevalue("spawned_url"))


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch(headless=True)
        try:
            yield chromium
        finally:
            chromium.close()


def _status(url: str) -> dict[str, Any]:
    parts = urlsplit(url)
    conn = http.client.HTTPConnection(parts.hostname or "127.0.0.1", parts.port or 80, timeout=3)
    try:
        conn.request("GET", "/api/status")
        body: dict[str, Any] = json.loads(conn.getresponse().read())
        return body
    except (OSError, ValueError):
        return {}
    finally:
        conn.close()


@pytest.fixture
def spy_audio_js() -> str:
    return SPY_AUDIO_JS


@pytest.fixture
def require_stt(base_url: str) -> None:
    """Sample visits need the real speech engines: wait until both report ready, else fail."""
    deadline = time.monotonic() + STT_WAIT_S
    while time.monotonic() < deadline:
        status = _status(base_url)
        stt = status.get("stt") or {}
        tts = status.get("tts") or {}
        if stt.get("state") == "ready" and tts.get("state") == "ready":
            return
        time.sleep(1)
    pytest.fail("sample tests need the container: set BOLDIARY_URL")


OpenUi = Callable[..., UiPage]


@pytest.fixture
def open_ui(browser: Browser) -> Iterator[OpenUi]:
    """`open_ui(base_url, path="/", *, init=None, js=True) -> UiPage`; every page closes at teardown."""
    contexts: list[BrowserContext] = []

    def open_page(url: str, path: str = "/", *, init: str | None = None, js: bool = True) -> UiPage:
        context = browser.new_context(locale="hi-IN", java_script_enabled=js)
        contexts.append(context)
        if init:
            context.add_init_script(init)
        page = context.new_page()
        ui = UiPage(page=page, base_url=url)
        page.on(
            "request",
            lambda req: (
                ui.external.append(req.url)
                if urlsplit(req.url).hostname not in LOCAL_HOSTS
                and urlsplit(req.url).scheme in ("http", "https", "ws", "wss")
                else None
            ),
        )
        page.on(
            "console",
            lambda msg: ui.console_errors.append(msg.text) if msg.type == "error" else None,
        )
        page.on("pageerror", lambda err: ui.console_errors.append(str(err)))
        page.goto(url + path)
        return ui

    try:
        yield open_page
    finally:
        for context in contexts:
            context.close()


MIC_FLAGS = [
    "--use-fake-ui-for-media-stream",
    "--use-fake-device-for-media-stream",
    "--autoplay-policy=no-user-gesture-required",
]
DEGRADED_NAME = "bd-degraded"
DEGRADED_PORT = 3199


@pytest.fixture
def open_app(base_url: str) -> Iterator[Callable[..., tuple[Page, list[str]]]]:
    """`open_app(clip=None, *, path="/?raw=1", init=None, url=None) -> (page, external)`.

    One browser per call, because the fake-microphone clip flag is process-wide.
    """
    playwright = sync_playwright().start()
    browsers: list[Browser] = []

    def _open(
        clip: str | None = None,
        *,
        path: str = "/?raw=1",
        init: str | None = None,
        url: str | None = None,
    ) -> tuple[Page, list[str]]:
        flags = list(MIC_FLAGS)
        if clip:
            wav = REPO / "fixtures" / "audio" / clip
            assert wav.is_file(), f"missing fixture {wav}"
            flags.append(f"--use-file-for-fake-audio-capture={wav}%noloop")
        chromium = playwright.chromium.launch(args=flags)
        browsers.append(chromium)
        context = chromium.new_context(permissions=["microphone"], locale="hi-IN")
        external: list[str] = []

        def note(request: Any) -> None:
            if urlsplit(request.url).scheme in ("http", "https", "ws", "wss") and (
                urlsplit(request.url).hostname not in LOCAL_HOSTS
            ):
                external.append(request.url)

        context.on("request", note)
        if init:
            context.add_init_script(init)
        page = context.new_page()
        page.goto((url or base_url).rstrip("/") + path)
        return page, external

    try:
        yield _open
    finally:
        for chromium in browsers:
            chromium.close()
        playwright.stop()


@pytest.fixture
def degraded_stack() -> Iterator[tuple[str, str]]:
    """A second container with no speech model, on its own port: `(url, container name)`."""
    subprocess.run(
        [
            "docker",
            "run",
            "-d",
            "--rm",
            "--name",
            DEGRADED_NAME,
            "-p",
            f"{DEGRADED_PORT}:3000",
            "-e",
            "BOLDIARY_MODEL_DIR=/nonexistent",
            "boldiary:local",
        ],
        check=True,
        capture_output=True,
    )
    try:
        yield f"http://127.0.0.1:{DEGRADED_PORT}", DEGRADED_NAME
    finally:
        subprocess.run(["docker", "stop", DEGRADED_NAME], capture_output=True)
