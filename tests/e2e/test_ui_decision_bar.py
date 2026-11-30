"""The decision bar in a real browser at 1280x720: after a draft its buttons are on screen, the bar covers
neither the mic nor the typed submit, and it stays in the flow on a phone. Typed flow only: it needs no
speech engine.
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.e2e

LAXMI = "लक्ष्मी देवी"
REPORT = (
    "लक्ष्मी देवी की आज एएनसी जाँच की। बीपी एक सौ पचास बटा सौ है। तेज़ सिरदर्द है और आँखों के आगे धुंधला दिखता है।"
)
HOUSEHOLDS = 6
AFTER_DRAFT = re.compile(r"review|readback|awaiting-confirm")
DRAFT_WAIT_MS = 30_000
DESKTOP = {"width": 1280, "height": 720}
PHONE = {"width": 400, "height": 800}
BAR_BUTTONS = ("#confirm-button", "#correct-button", "#cancel-draft")

# True when the element at the middle of `selector`, as it stands now, is that element or inside it.
HIT_TEST_JS = """(selector) => {
  const el = document.querySelector(selector);
  const box = el.getBoundingClientRect();
  const hit = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
  return Boolean(hit) && (hit === el || el.contains(hit));
}"""
POSITION_JS = "(selector) => getComputedStyle(document.querySelector(selector)).position"


def open_with_draft(open_ui, base_url: str, size: dict[str, int] = DESKTOP):
    ui = open_ui(base_url)
    ui.page.set_viewport_size(size)
    expect(ui.page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    ui.page.locator("#household-list li[data-id]", has_text=LAXMI).locator("button").click()
    ui.page.locator("#typed-input").fill(REPORT)
    ui.page.locator("#typed-submit").click()
    expect(ui.page.locator("#record-card")).to_be_visible()
    expect(ui.page.locator("#status")).to_have_attribute(
        "data-state", AFTER_DRAFT, timeout=DRAFT_WAIT_MS
    )
    return ui


def box(page: Page, selector: str) -> dict[str, float]:
    found = page.locator(selector).bounding_box()
    assert found is not None, selector
    return found


def test_the_decision_buttons_and_the_status_mirror_are_on_screen_after_a_draft(open_ui, base_url):
    page = open_with_draft(open_ui, base_url).page
    for selector in BAR_BUTTONS:
        found = box(page, selector)
        assert found["y"] >= 0, selector
        assert found["y"] + found["height"] <= DESKTOP["height"], (
            f"{selector} is below the first view"
        )
    expect(page.locator("#status-mirror")).to_have_text(page.locator("#status").inner_text())


def test_the_bar_is_pinned_on_a_wide_screen_and_in_the_flow_on_a_phone(open_ui, base_url):
    wide = open_with_draft(open_ui, base_url).page
    assert wide.evaluate(POSITION_JS, "#decision-bar") == "sticky"
    phone = open_with_draft(open_ui, base_url, PHONE).page
    assert phone.evaluate(POSITION_JS, "#decision-bar") == "static"


@pytest.mark.parametrize("selector", ["#mic-button", "#typed-submit"])
def test_the_bar_covers_neither_the_mic_nor_the_typed_submit(open_ui, base_url, selector):
    page = open_with_draft(open_ui, base_url).page
    page.locator(selector).scroll_into_view_if_needed()
    assert page.evaluate(HIT_TEST_JS, selector), f"{selector} is under something else"
