"""The decision bar and the scrolling around it in a real browser at 1280x720: after a draft the banner and
the buttons are on one screen, the bar covers neither the mic nor the typed submit, a typed change brings
the changed row into view above the bar, a save brings the households into view, and the bar is pinned on a
phone too. The typed box is beside the card from 1000 px and under it below that. Typed flow only: it needs
no speech engine.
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
TYPED_BESIDE_FROM_PX = 1000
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
# Where the element is in the page (not in the window), so a scrolled page gives the same numbers.
PAGE_BOX_JS = """(selector) => {
  const r = document.querySelector(selector).getBoundingClientRect();
  return { left: r.left + window.scrollX, right: r.right + window.scrollX,
           top: r.top + window.scrollY, bottom: r.bottom + window.scrollY };
}"""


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


def test_the_bar_is_pinned_on_a_wide_screen_and_on_a_phone(open_ui, base_url):
    wide = open_with_draft(open_ui, base_url).page
    assert wide.evaluate(POSITION_JS, "#decision-bar") == "sticky"
    phone = open_with_draft(open_ui, base_url, PHONE).page
    assert phone.evaluate(POSITION_JS, "#decision-bar") == "sticky"


@pytest.mark.parametrize(
    ("selector", "size"),
    [("#typed-submit", DESKTOP), ("#mic-button", PHONE)],
    ids=["typed-submit-on-a-laptop", "mic-on-a-phone"],
)
def test_the_bar_covers_neither_the_mic_nor_the_typed_submit(open_ui, base_url, selector, size):
    page = open_with_draft(open_ui, base_url, size).page
    page.locator(selector).scroll_into_view_if_needed()
    assert page.evaluate(HIT_TEST_JS, selector), f"{selector} is under something else"


def test_the_waiting_mic_is_not_drawn_in_the_rail_of_a_laptop_draft(open_ui, base_url):
    """R4-1: the rail of a draft holds only draft actions; the mic that waits for the save is put away there."""
    page = open_with_draft(open_ui, base_url, DESKTOP).page
    expect(page.locator("#mic-button")).to_be_hidden()
    assert page.locator("#mic-button").count() == 1, "the control is still in the page"
    page.locator("#cancel-draft").click()
    expect(page.locator("#mic-button")).to_be_visible()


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


@pytest.mark.parametrize("width", [400, 999, 1000, 1280])
def test_after_a_draft_the_typed_box_is_beside_the_card_from_1000px_and_under_it_below(
    open_ui, base_url, width
):
    page = open_with_draft(open_ui, base_url, {"width": width, "height": 800}).page
    card = page.evaluate(PAGE_BOX_JS, "#record-card")
    typed = page.evaluate(PAGE_BOX_JS, "#typed-input")
    households = page.evaluate(PAGE_BOX_JS, "#household-list")
    assert typed["top"] < households["top"], "the typed box is not above the households"
    if width >= TYPED_BESIDE_FROM_PX:
        assert card["top"] <= typed["top"] < card["bottom"], (
            "the typed box is not level with the card"
        )
        assert typed["left"] >= card["right"] - 1, (
            "the typed box is not in the column right of the card"
        )
    else:
        assert typed["top"] >= card["bottom"] - 1, "the typed box is not under the card"
