"""A disabled mic button must look disabled: while the engine loads, the green of the ready button
(the orb above its label) must not stay on it, and its label goes muted."""

from __future__ import annotations

import json

import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.e2e

HOUSEHOLDS = 6
READY_GREEN = "rgb(27, 94, 32)"
MUTED_TEXT = "rgb(89, 89, 89)"
LINE = "rgb(208, 208, 208)"
LOADING = {
    "stt": {"state": "loading", "reason": ""},
    "tts": {"state": "loading", "reason": ""},
    "models": {"loaded": 0, "total": 2},
    "cloud": {"key_set": False},
}
COLORS_JS = """() => {
  const mic = document.getElementById('mic-button');
  return [getComputedStyle(mic).color, getComputedStyle(mic, '::before').backgroundColor];
}"""


def engine_loading(page: Page) -> None:
    page.route(
        "**/api/status",
        lambda route: route.fulfill(
            status=200, content_type="application/json", body=json.dumps(LOADING)
        ),
    )


def test_the_mic_is_muted_while_it_is_disabled(open_ui, base_url):
    ui = open_ui(base_url)
    engine_loading(ui.page)
    ui.page.reload()
    expect(ui.page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    expect(ui.page.locator("#mic-button")).to_be_disabled()
    color, orb = ui.page.evaluate(COLORS_JS)
    assert color == MUTED_TEXT, color
    assert orb == LINE, orb
    assert orb != READY_GREEN
