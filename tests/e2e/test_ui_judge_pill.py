"""The offline pill tells the truth: it is drawn only while the browser is offline (lane R7P1: NB1).

The pill "इंटरनेट के बिना चल रहा है" used to stand in the status strip in every state, online included, so it was
no evidence of anything. It now carries the `hidden` attribute in the markup (no flash before the script runs)
and `showNetwork()` of app.js shows it only while `navigator.onLine` is false, together with the offline
notice, on the `offline` and `online` events of the window. Checked on a laptop and on a phone with the
browser's own switch (`context.set_offline`): hidden online, drawn offline with its words, hidden again when the
line is back, and again on a second round trip. The sizes run from 1280x720 down to 320x568 and take in the
widths where the pill wraps or is borderline (600x900, 853x480, 360x640): drawn, it lies inside the window
width, overlaps no other chip of the strip and, from 853 px wide, shares the row of the chip before it (the
arithmetic is in the NB1b decision of the tests ledger).

Typed flow not needed, no speech engine, no saved visit and no date: nothing here depends on leftover data.

The file name starts with test_ui_ and sorts after test_ui_contract.py: the session browser that `open_ui`
starts keeps Playwright's event loop alive, and an `open_app` test after it fails.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.e2e

HI = json.loads(
    (Path(__file__).resolve().parents[2] / "app/static/i18n/hi.json").read_text(encoding="utf-8")
)
SIZES = [
    pytest.param(1280, 720, id="1280x720"),
    pytest.param(853, 480, id="853x480"),
    pytest.param(600, 900, id="600x900"),
    pytest.param(390, 844, id="390x844"),
    pytest.param(360, 640, id="360x640"),
    pytest.param(320, 568, id="320x568"),
]
SETTLE_MS = 300
SHARED_ROW_FROM_PX = 853  # from this width the three chips fit one row (NB1b decision)
SAME_ROW_PX = 1.0
OVERLAP_SLACK_PX = 0.5
PILL = "#offline-ok"
NOTICE = "#net-banner"
ONLINE_JS = "() => navigator.onLine"
DISPLAY_JS = "() => getComputedStyle(document.getElementById('offline-ok')).display"


# The pill and every other drawn child of the strip, as boxes (the pill's own, and the chip just before it).
PLACE_JS = """() => {
  const pill = document.getElementById('offline-ok');
  const box = (el) => {
    const r = el.getBoundingClientRect();
    return { id: el.id, left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width, height: r.height };
  };
  const before = pill.previousElementSibling;
  return {
    viewport: window.innerWidth,
    pill: box(pill),
    previous: before ? box(before) : null,
    others: Array.from(document.getElementById('status-pills').children)
      .filter((el) => el !== pill).map(box).filter((b) => b.width > 0 && b.height > 0),
  };
}"""


def overlaps(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Two boxes share area (a touching edge and a sub-pixel rounding do not count)."""
    return (
        a["left"] < b["right"] - OVERLAP_SLACK_PX
        and b["left"] < a["right"] - OVERLAP_SLACK_PX
        and a["top"] < b["bottom"] - OVERLAP_SLACK_PX
        and b["top"] < a["bottom"] - OVERLAP_SLACK_PX
    )


def assert_placed(found: dict[str, Any], width: int) -> None:
    """The drawn pill is inside the window width, on no other chip and, from 853 px, on the previous row."""
    pill, window = found["pill"], found["viewport"]
    assert pill["left"] >= 0 and pill["right"] <= window, (width, window, pill)
    for other in found["others"]:
        assert not overlaps(pill, other), (width, pill, other)
    previous = found["previous"]
    assert previous and previous["id"] == "status" and previous["width"] > 0, previous
    if width >= SHARED_ROW_FROM_PX:
        assert abs(pill["top"] - previous["top"]) <= SAME_ROW_PX, (width, pill, previous)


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
    page.wait_for_timeout(SETTLE_MS)
    assert_placed(page.evaluate(PLACE_JS), width)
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
