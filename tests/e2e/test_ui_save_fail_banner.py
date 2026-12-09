"""A failed save never pushes the red danger banner out of the window.

The notice of a failed save stands in the pinned bar over Save, so there is nothing to scroll to; the page only
brings the last line of the record above the bar, which is taller with the notice. That scroll goes through the
rule that every other courtesy scroll of the page follows: a banner that is in the window stays in it. With a
red-flag draft the banner used to end up above the top of the window (its bottom edge at -94 px at 1280x720
and at -477 px at 390x844). Typed flow only: it needs no speech engine.

With a banner up the notice is in the window, in the bar, clear of the banner and of the rows' text that the
page holds, for a red banner and for the dashed check banner a plain BP of 150/100 raises, and no toast says
it again (the old toast above the bar is gone: the notice is in the bar).

The file name starts with test_ui_ so that it sorts after the tests that use `open_app`: the session
browser that `open_ui` starts keeps Playwright's event loop alive, and an `open_app` test after it fails.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.page_waits import wait_until

pytestmark = pytest.mark.e2e

HI = json.loads(
    (Path(__file__).resolve().parents[2] / "app/static/i18n/hi.json").read_text(encoding="utf-8")
)
HOUSEHOLDS = 6
AFTER_DRAFT = re.compile(r"review|readback|awaiting-confirm")
DRAFT_WAIT_MS = 30_000
SETTLE_MS = 700
# What the recogniser heard in a real take: the BP is missing and "तेज सिर दर्द" is a danger sign.
SENTENCE = "लक्ष्मी देवी की आज एनसी जांच की पी एक सौ पचास पाता सौ है तेज सिर दर्द है"
# The least of the banner that has to stay in the window: its bottom edge below this line (the rule of ui.js).
BANNER_LEAST_PX = 96
# The BP is "150/100", with no danger sign: the dashed check banner, not the red one.
CHECK_SENTENCE = "लक्ष्मी देवी की आज एनसी जांच की बीपी एक सौ पचास बटा सौ है"
# A BP in range and no danger sign: no banner at all.
QUIET_SENTENCE = "लक्ष्मी देवी की आज एएनसी जाँच की। बीपी एक सौ बीस बटा अस्सी है।"
SIZES = [
    pytest.param(1280, 720, id="1280x720"),
    pytest.param(390, 844, id="390x844"),
    pytest.param(320, 568, id="320x568"),
]
NOTICE_SIZES = [*SIZES, pytest.param(853, 480, id="853x480")]
BANNERS = [
    pytest.param(SENTENCE, "red", id="red"),
    pytest.param(CHECK_SENTENCE, "check", id="check"),
]

BANNER_JS = """() => {
  const r = document.getElementById('danger-banner').getBoundingClientRect();
  return { top: r.top, bottom: r.bottom, height: innerHeight };
}"""


def refuse_saves(page: Page) -> None:
    """Answers every save with a server error and lets every other request through."""

    def answer(route):
        if route.request.method == "POST":
            route.fulfill(
                status=503,
                content_type="application/json",
                body=json.dumps({"error": {"code": "db_unavailable"}}),
            )
        else:
            route.continue_()

    page.route("**/api/visits", answer)


def open_draft(
    open_ui, base_url: str, width: int, height: int, sentence: str, level: str | None
) -> Page:
    """A draft of `sentence` whose saves are refused; its banner is of `level` (None: no banner)."""
    page = open_ui(base_url).page
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    wait_until(page, "document.body.dataset.state !== 'booting'", timeout_ms=30_000)
    refuse_saves(page)
    page.locator("#typed-input").fill(sentence)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    if level is None:
        expect(page.locator("#danger-banner")).to_be_hidden()
    else:
        expect(page.locator("#danger-banner")).to_have_attribute("data-level", level)
    expect(page.locator("#status")).to_have_attribute(
        "data-state", AFTER_DRAFT, timeout=DRAFT_WAIT_MS
    )
    page.wait_for_timeout(SETTLE_MS)
    return page


def open_red_draft(open_ui, base_url: str, width: int, height: int) -> Page:
    return open_draft(open_ui, base_url, width, height, SENTENCE, "red")


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_a_failed_save_with_a_red_flag_leaves_the_banner_in_the_window(
    open_ui, base_url, width, height
):
    page = open_red_draft(open_ui, base_url, width, height)
    before = page.evaluate(BANNER_JS)
    assert before["bottom"] > BANNER_LEAST_PX, "the banner is not in the window before the save"
    page.locator("#confirm-button").click()
    expect(page.locator("#card-alert")).to_have_text(HI["save.failed"])
    page.wait_for_timeout(SETTLE_MS)
    after = page.evaluate(BANNER_JS)
    assert after["bottom"] > BANNER_LEAST_PX and after["top"] < after["height"], (
        f"at {width}x{height} the red banner left the window: it was at {before['top']:.0f}-"
        f"{before['bottom']:.0f}px and is at {after['top']:.0f}-{after['bottom']:.0f}px"
    )


BOX_JS = """(selector) => {
  const el = document.querySelector(selector);
  const r = el.getBoundingClientRect();
  return { top: r.top, bottom: r.bottom, left: r.left, right: r.right, height: innerHeight, width: innerWidth };
}"""
EDGE_PX = 0.5


@pytest.mark.parametrize(("width", "height"), NOTICE_SIZES)
@pytest.mark.parametrize(("sentence", "level"), BANNERS)
def test_a_failed_save_with_a_banner_up_leaves_a_failure_notice_in_the_window(
    open_ui, base_url, width, height, sentence, level
):
    page = open_draft(open_ui, base_url, width, height, sentence, level)
    page.locator("#confirm-button").click()
    alert = page.locator("#card-alert")
    expect(alert).to_have_text(HI["save.failed"])
    expect(alert).to_be_visible()
    expect(page.locator("#toast")).to_be_hidden()  # one notice, in the bar: no toast says it again
    box = page.evaluate(BOX_JS, "#card-alert")
    bar = page.evaluate(BOX_JS, "#decision-bar")
    banner = page.evaluate(BOX_JS, "#danger-banner")
    where = f"at {width}x{height} with a {level} banner"
    assert box["top"] >= bar["top"] - EDGE_PX and box["bottom"] <= bar["bottom"] + EDGE_PX, (
        f"{where} the failure notice is at {box['top']:.0f}-{box['bottom']:.0f}px, not in the bar "
        f"({bar['top']:.0f}-{bar['bottom']:.0f}px)"
    )
    assert 0 <= box["top"] and box["bottom"] <= box["height"], (
        f"{where} the notice leaves the window"
    )
    assert box["left"] >= 0 and box["right"] <= box["width"], (
        f"{where} the notice leaves the window"
    )
    assert box["top"] >= banner["bottom"] - EDGE_PX or box["bottom"] <= banner["top"] + EDGE_PX, (
        f"{where} the failure notice ({box['top']:.0f}-{box['bottom']:.0f}px) is drawn over the "
        f"banner ({banner['top']:.0f}-{banner['bottom']:.0f}px)"
    )


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_a_failed_save_with_no_banner_is_one_notice_in_the_bar_and_no_toast(
    open_ui, base_url, width, height
):
    page = open_draft(open_ui, base_url, width, height, QUIET_SENTENCE, None)
    page.locator("#confirm-button").click()
    alert = page.locator("#card-alert")
    expect(alert).to_have_text(HI["save.failed"])
    expect(alert).to_be_in_viewport()
    expect(page.locator("#toast")).to_be_hidden()


def test_the_failure_notice_goes_with_the_draft_that_failed(open_ui, base_url):
    page = open_red_draft(open_ui, base_url, 390, 844)
    page.locator("#confirm-button").click()
    expect(page.locator("#card-alert")).to_have_text(HI["save.failed"])
    expect(page.locator("#toast")).to_be_hidden()
    page.locator("#cancel-draft").click()
    expect(page.locator("#card-alert")).to_be_hidden()
    expect(page.locator("#save-retry")).to_be_hidden()
    expect(page.locator("#toast")).to_be_hidden()
