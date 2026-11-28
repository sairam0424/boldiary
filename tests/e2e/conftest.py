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
