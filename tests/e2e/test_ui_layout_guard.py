"""A layout guard in a real browser: the page does not run sideways at a phone width or at 150 percent zoom
on a small laptop, the mic is in the first view, the households stand beside it, and in a draft the banner
and the decision buttons share the first view with the record rows in three columns on a laptop (two on a
tablet, one on a phone). Typed flow only: it needs no speech engine.

The file name starts with test_ui_ so that it sorts after the tests that use `open_app`: the session
browser that `open_ui` starts keeps Playwright's event loop alive, and an `open_app` test after it fails.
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
LAPTOP_AT_150_PERCENT = {"width": 853, "height": 480}
PHONE = {"width": 390, "height": 844}
TABLET = {"width": 768, "height": 1024}
IDLE_SIZES = [
    pytest.param(PHONE, id="390x844"),
    pytest.param(LAPTOP_AT_150_PERCENT, id="853x480"),
    pytest.param(DESKTOP, id="1280x720"),
]
DRAFT_SIZES = [pytest.param(PHONE, id="390x844"), pytest.param(DESKTOP, id="1280x720")]
DECISION_BUTTONS = (
    "readback-play",
    "stop-button",
    "confirm-button",
    "correct-button",
    "cancel-draft",
)

# What runs past the right edge of the window: the widest the document gets, minus the window.
OVERFLOW_JS = """() => {
  const root = document.documentElement;
  return Math.max(root.scrollWidth, document.body.scrollWidth) - root.clientWidth;
}"""
# The decision buttons that are on the page right now, with where they are in the window: one snapshot, so a
# button that goes away between two calls (Stop, when a read-back ends) cannot make the test flaky.
VISIBLE_BUTTONS_JS = """(ids) => ({
  height: window.innerHeight,
  buttons: ids.flatMap((id) => {
    const el = document.getElementById(id);
    if (!el || el.closest('[hidden]')) return [];
    const box = el.getBoundingClientRect();
    return [{ id, top: box.top, bottom: box.bottom }];
  }),
})"""
ROW_COLUMNS_JS = """() => [...document.querySelectorAll('#record-rows > div')]
  .map((row) => Math.round(row.getBoundingClientRect().left))"""


def open_idle(open_ui, base_url: str, size: dict[str, int]) -> Page:
    page = open_ui(base_url).page
    page.set_viewport_size(size)
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    return page


def open_with_draft(open_ui, base_url: str, size: dict[str, int]) -> Page:
    page = open_idle(open_ui, base_url, size)
    page.locator("#household-list li[data-id]", has_text=LAXMI).locator("button").click()
    page.locator("#typed-input").fill(REPORT)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#status")).to_have_attribute(
        "data-state", AFTER_DRAFT, timeout=DRAFT_WAIT_MS
    )
    return page


def box(page: Page, selector: str) -> dict[str, float]:
    found = page.locator(selector).bounding_box()
    assert found is not None, selector
    return found


@pytest.mark.parametrize("size", IDLE_SIZES)
def test_the_idle_page_does_not_run_sideways(open_ui, base_url, size):
    page = open_idle(open_ui, base_url, size)
    assert page.evaluate(OVERFLOW_JS) <= 0, "the page is wider than the window"


@pytest.mark.parametrize("size", DRAFT_SIZES)
def test_a_page_with_a_draft_does_not_run_sideways(open_ui, base_url, size):
    page = open_with_draft(open_ui, base_url, size)
    assert page.evaluate(OVERFLOW_JS) <= 0, "the page is wider than the window"


@pytest.mark.parametrize("size", [DESKTOP, LAPTOP_AT_150_PERCENT], ids=["1280x720", "853x480"])
def test_the_mic_is_in_the_first_view(open_ui, base_url, size):
    page = open_idle(open_ui, base_url, size)
    mic = box(page, "#mic-button")
    assert mic["y"] >= 0
    assert mic["y"] + mic["height"] <= size["height"], "the mic is below the first view"


def test_the_households_stand_beside_the_mic_on_a_wide_screen(open_ui, base_url):
    page = open_idle(open_ui, base_url, DESKTOP)
    capture = box(page, "#capture")
    households = box(page, "#household-list")
    assert households["x"] >= capture["x"] + capture["width"] - 1, (
        "the list is not in the next column"
    )
    assert households["y"] < capture["y"] + capture["height"], "the list is not level with the mic"
    expect(page.locator("#household-list li[data-id] button").first).to_be_in_viewport()


def test_the_banner_and_the_decision_buttons_share_the_first_view_in_a_draft(open_ui, base_url):
    page = open_with_draft(open_ui, base_url, DESKTOP)
    expect(page.locator("#danger-banner")).to_be_visible()
    banner = box(page, "#danger-banner")
    assert banner["y"] >= 0, "the banner is above the first view"
    assert banner["y"] + banner["height"] <= DESKTOP["height"], (
        "the banner runs below the first view"
    )
    shown = page.evaluate(VISIBLE_BUTTONS_JS, list(DECISION_BUTTONS))
    ids = {button["id"] for button in shown["buttons"]}
    assert {"confirm-button", "correct-button", "cancel-draft"} <= ids
    for button in shown["buttons"]:
        assert button["top"] >= 0, f"{button['id']} is above the first view"
        assert button["bottom"] <= shown["height"], f"{button['id']} is below the first view"


@pytest.mark.parametrize(
    ("size", "columns"),
    [
        pytest.param(DESKTOP, 3, id="1280x720-three"),
        pytest.param(TABLET, 2, id="768x1024-two"),
        pytest.param(PHONE, 1, id="390x844-one"),
    ],
)
def test_the_record_rows_are_in_three_columns_on_a_laptop_two_on_a_tablet_and_one_on_a_phone(
    open_ui, base_url, size, columns
):
    page = open_with_draft(open_ui, base_url, size)
    assert len(set(page.evaluate(ROW_COLUMNS_JS))) == columns
