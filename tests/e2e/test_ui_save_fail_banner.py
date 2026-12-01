"""A failed save never pushes the red danger banner out of the window.

The card's own alert is brought into view when a save fails. That scroll used to move the page without a
thought for the banner: with a red-flag draft the banner ended up above the top of the window (its bottom
edge at -94 px at 1280x720 and at -477 px at 390x844). The scroll now goes through the rule that every other
courtesy scroll of the page follows: a banner that is in the window stays in it. Typed flow only: it needs no
speech engine.

The file name starts with test_ui_ so that it sorts after the tests that use `open_app`: the session
browser that `open_ui` starts keeps Playwright's event loop alive, and an `open_app` test after it fails.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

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
SIZES = [
    pytest.param(1280, 720, id="1280x720"),
    pytest.param(390, 844, id="390x844"),
    pytest.param(320, 568, id="320x568"),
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


def open_red_draft(open_ui, base_url: str, width: int, height: int) -> Page:
    page = open_ui(base_url).page
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    page.wait_for_function("document.body.dataset.state !== 'booting'")
    refuse_saves(page)
    page.locator("#typed-input").fill(SENTENCE)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#danger-banner")).to_have_attribute("data-level", "red")
    expect(page.locator("#status")).to_have_attribute(
        "data-state", AFTER_DRAFT, timeout=DRAFT_WAIT_MS
    )
    page.wait_for_timeout(SETTLE_MS)
    return page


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
