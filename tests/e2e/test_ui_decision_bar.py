"""The decision bar and the scrolling around it in a real browser at 1280x720: after a draft the banner and
the buttons are on one screen, the bar covers neither the mic nor the typed submit, a typed change brings
the changed row into view above the bar, a save brings the households into view, and the bar stays in the
flow on a phone. The typed box follows the record card. Typed flow only: it needs no speech engine.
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
BANNER_NEAR_TOP_PX = 60

# True when the element at the middle of `selector`, as it stands now, is that element or inside it.
HIT_TEST_JS = """(selector) => {
  const el = document.querySelector(selector);
  const box = el.getBoundingClientRect();
  const hit = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
  return Boolean(hit) && (hit === el || el.contains(hit));
}"""
POSITION_JS = "(selector) => getComputedStyle(document.querySelector(selector)).position"
PAGE_TOP_JS = (
    "(selector) => document.querySelector(selector).getBoundingClientRect().top + window.scrollY"
)
PAGE_BOTTOM_JS = (
    "(selector) => document.querySelector(selector).getBoundingClientRect().bottom + window.scrollY"
)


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


def test_the_banner_and_the_decision_buttons_share_the_first_view(open_ui, base_url):
    page = open_with_draft(open_ui, base_url).page
    expect(page.locator("#danger-banner")).to_be_visible()
    banner = box(page, "#danger-banner")
    assert 0 <= banner["y"] <= BANNER_NEAR_TOP_PX, (
        "the page lands on the banner, not in the middle of the card"
    )
    for selector in BAR_BUTTONS:
        found = box(page, selector)
        assert found["y"] + found["height"] <= DESKTOP["height"], (
            f"{selector} is below the first view"
        )
    expect(page.locator("#record-heading")).to_be_focused()


def test_a_typed_change_brings_the_changed_row_into_view_above_the_bar(open_ui, base_url):
    page = open_with_draft(open_ui, base_url).page
    page.locator("#typed-input").fill("नहीं, फ़ॉलो-अप परसों")
    page.locator("#typed-submit").click()
    row = page.locator("#record-follow_up_date")
    expect(row).to_have_attribute("data-source", "correction")
    expect(row).to_be_in_viewport()
    changed = box(page, "#record-follow_up_date")
    assert changed["y"] + changed["height"] <= box(page, "#decision-bar")["y"] + 1, (
        "the changed row is under the bar"
    )


def test_after_a_save_the_households_are_in_view(open_ui, base_url):
    page = open_with_draft(open_ui, base_url).page
    page.locator("#confirm-button").click()
    expect(page.locator("#status")).to_have_attribute("data-state", "saved", timeout=DRAFT_WAIT_MS)
    expect(page.locator("#household-list li[data-id] button").first).to_be_in_viewport()


def test_before_a_draft_the_typed_box_is_a_row_under_the_mic(open_ui, base_url):
    page = open_ui(base_url).page
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    expect(page.locator("#typed-input")).to_be_visible()
    assert (
        box(page, "#typed-input")["y"]
        > box(page, "#mic-button")["y"] + box(page, "#mic-button")["height"] - 1
    )
    page.locator("#typed-input").fill(REPORT)
    expect(page.locator("#typed-submit")).to_be_enabled()


def test_after_a_draft_the_typed_box_comes_after_the_card_and_before_the_households(
    open_ui, base_url
):
    page = open_with_draft(open_ui, base_url).page
    typed_top = page.evaluate(PAGE_TOP_JS, "#typed-input")
    assert typed_top >= page.evaluate(PAGE_BOTTOM_JS, "#record-card") - 1
    assert typed_top < page.evaluate(PAGE_TOP_JS, "#household-list")
