"""The offline pill tells the truth: it is drawn only while the browser is offline (lane R7P1: NB1).

The pill "इंटरनेट के बिना चल रहा है" used to stand in the status strip in every state, online included, so it was
no evidence of anything. It now carries the `hidden` attribute in the markup (no flash before the script runs)
and `showNetwork()` of app.js shows it only while `navigator.onLine` is false, together with the offline
notice, on the `offline` and `online` events of the window. Checked on a laptop and on a phone with the
browser's own switch (`context.set_offline`): hidden online, drawn offline with its words, hidden again when the
line is back, and again on a second round trip.

Typed flow not needed, no speech engine, no saved visit and no date: nothing here depends on leftover data.

The file name starts with test_ui_ and sorts after test_ui_contract.py: the session browser that `open_ui`
starts keeps Playwright's event loop alive, and an `open_app` test after it fails.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.e2e

HI = json.loads(
    (Path(__file__).resolve().parents[2] / "app/static/i18n/hi.json").read_text(encoding="utf-8")
)
SIZES = [pytest.param(1280, 720, id="1280x720"), pytest.param(390, 844, id="390x844")]
PILL = "#offline-ok"
NOTICE = "#net-banner"
ONLINE_JS = "() => navigator.onLine"
DISPLAY_JS = "() => getComputedStyle(document.getElementById('offline-ok')).display"


def open_page(open_ui, base_url: str, width: int, height: int) -> Page:
    """The page once the app has booted: no household count, no saved visit, no date is waited for."""
    page = open_ui(base_url).page
    page.set_viewport_size({"width": width, "height": height})
    page.wait_for_function("document.body.dataset.state !== 'booting'")
    page.wait_for_timeout(300)
    return page


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_pill_is_not_drawn_while_the_line_is_online(open_ui, base_url, width, height):
    page = open_page(open_ui, base_url, width, height)
    assert page.evaluate(ONLINE_JS) is True
    pill = page.locator(PILL)
    expect(pill).to_have_count(1)
    expect(pill).to_have_attribute("hidden", "")
    expect(pill).to_be_hidden()
    assert page.evaluate(DISPLAY_JS) == "none"
    expect(page.get_by_text(HI["status.offline_ok"], exact=True)).to_be_hidden()
    expect(page.locator(NOTICE)).to_be_hidden()


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_pill_is_drawn_with_its_words_while_the_line_is_offline(
    open_ui, base_url, width, height
):
    page = open_page(open_ui, base_url, width, height)
    pill = page.locator(PILL)
    expect(pill).to_be_hidden()
    page.context.set_offline(True)
    expect(pill).to_be_visible()
    expect(pill).to_have_text(HI["status.offline_ok"])
    assert page.evaluate(ONLINE_JS) is False
    assert pill.get_attribute("hidden") is None
    assert page.evaluate(DISPLAY_JS) != "none"
    box = pill.bounding_box()
    assert box and box["width"] > 0 and box["height"] > 0, box
    expect(page.locator(NOTICE)).to_be_visible()
    page.context.set_offline(False)


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_pill_is_hidden_again_when_the_line_comes_back(open_ui, base_url, width, height):
    page = open_page(open_ui, base_url, width, height)
    pill = page.locator(PILL)
    for _round in range(2):
        page.context.set_offline(True)
        expect(pill).to_be_visible()
        page.context.set_offline(False)
        expect(pill).to_be_hidden()
        expect(pill).to_have_attribute("hidden", "")
        assert page.evaluate(ONLINE_JS) is True
        expect(page.locator(NOTICE)).to_be_hidden()
