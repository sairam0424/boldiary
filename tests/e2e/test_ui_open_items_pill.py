"""The pill beside Save says WHAT is open when the one open item is the BP.

With the BP not recorded (the one amber row of the draft) the pill reads the BP label and the words for "not
recorded", both already in the dictionary ("बीपी दर्ज नहीं हुआ"), with its chevron; it keeps its dashed amber look
and at least 48 px of height; a tap brings the BP row into view and puts the focus on its button (the same as
before, so the BP fix flow takes the same number of taps). With several open items it keeps the count. The wording
itself, and the doubtful BP and the count, are pinned without a browser by tests/js/open-items-text.test.mjs.

Written for lane R5 and NOT RUN there (the owner's silent mode: no browser may start); a later muted batch runs it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.ui_geometry import BOX_JS

pytestmark = pytest.mark.e2e

HI = json.loads(
    (Path(__file__).resolve().parents[2] / "app/static/i18n/hi.json").read_text(encoding="utf-8")
)
LAXMI = "लक्ष्मी देवी"
REPORT_WITHOUT_BP = "लक्ष्मी देवी की आज एएनसी जाँच की। तेज़ सिरदर्द है।"
HOUSEHOLDS = 6
AFTER_DRAFT = re.compile(r"review|readback|awaiting-confirm")
DRAFT_WAIT_MS = 30_000
SETTLE_MS = 700
MIN_HEIGHT_PX = 48
BP_NOT_RECORDED = f"{HI['field.bp']} {HI['field.none_said']}"
SIZES = [
    pytest.param(1280, 720, id="1280x720"),
    pytest.param(853, 480, id="853x480"),
    pytest.param(390, 844, id="390x844"),
    pytest.param(320, 568, id="320x568"),
]
PILL_JS = """() => {
  const pill = document.getElementById('open-items');
  const style = getComputedStyle(pill);
  const after = getComputedStyle(pill, '::after');
  const box = pill.getBoundingClientRect();
  return { text: pill.querySelector('span').textContent, count: pill.dataset.count, borderStyle: style.borderTopStyle,
           background: style.backgroundColor, height: box.height, chevron: after.maskImage || after.webkitMaskImage || '',
           chevronWidth: after.width, left: box.left, right: box.right, windowWidth: innerWidth };
}"""


def open_draft(open_ui, base_url: str, width: int, height: int) -> Page:
    page = open_ui(base_url).page
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    page.wait_for_selector("body[data-state]:not([data-state='booting'])")
    page.locator("#household-list li[data-id]", has_text=LAXMI).locator("button").click()
    page.locator("#typed-input").fill(REPORT_WITHOUT_BP)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#status")).to_have_attribute(
        "data-state", AFTER_DRAFT, timeout=DRAFT_WAIT_MS
    )
    page.wait_for_timeout(SETTLE_MS)
    return page


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_with_only_the_bp_open_the_pill_names_it_in_words_the_page_already_has(
    open_ui, base_url, width, height
):
    page = open_draft(open_ui, base_url, width, height)
    pill = page.locator("#open-items")
    expect(pill).to_be_visible()
    expect(pill.locator("span").first).to_have_text(BP_NOT_RECORDED)
    expect(pill).not_to_contain_text(HI["review.open_one"])
    state = page.evaluate(PILL_JS)
    where = f"at {width}x{height}"
    assert state["count"] == "1", where
    assert state["borderStyle"] == "dashed" and state["background"] == "rgb(255, 243, 205)", state
    assert state["height"] >= MIN_HEIGHT_PX, f"{where}: the pill is {state['height']:.0f} px high"
    assert "svg" in state["chevron"], f"{where}: the chevron is gone"
    assert 0 <= state["left"] and state["right"] <= state["windowWidth"], (
        f"{where}: the pill leaves the window"
    )
    assert page.evaluate(BOX_JS, "#open-items")["bottom"] <= height, (
        f"{where}: the pill is out of the window"
    )


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_a_tap_on_the_pill_brings_the_bp_row_into_view_and_the_focus_to_its_button(
    open_ui, base_url, width, height
):
    page = open_draft(open_ui, base_url, width, height)
    page.locator("#open-items").click()
    page.wait_for_timeout(SETTLE_MS)
    expect(page.locator("#bp-fix-open")).to_be_focused()
    expect(page.locator("#record-bp")).to_be_in_viewport()
    row = page.evaluate(BOX_JS, "#record-bp")
    assert 0 <= row["top"] < height, f"at {width}x{height} the BP row is not in the window"


def test_the_bp_fix_after_the_pill_takes_the_same_taps_as_without_it(open_ui, base_url):
    """AC14: open the panel, type 150 and 100, send. The pill adds no step, and the pill goes with the open item."""
    page = open_draft(open_ui, base_url, 1280, 720)
    expect(page.locator("#open-items")).to_have_text(re.compile(re.escape(BP_NOT_RECORDED)))
    page.locator("#bp-fix-open").click()
    page.locator("#numfix-sys").fill("150")
    page.locator("#numfix-dia").fill("100")
    page.locator("#numfix-send").click()
    expect(page.locator("#record-bp")).to_have_attribute("data-value", "150/100")
