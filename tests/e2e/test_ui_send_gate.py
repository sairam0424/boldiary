"""Send in the BP panel looks and behaves switched off until both numbers can be sent.

Empty, half-filled and out-of-range boxes leave "बदलाव भेजिए / Send the change" grey with grey words and
aria-disabled="true"; a press on it, or Enter in a box, sends nothing and says which number is at fault (the
existing messages); once the upper number is 60 to 260, the lower 30 to 160 and the upper above the lower, it
is the green of ok and aria-disabled is "false". The BP fix flow (AC14: open, type 150 and 100, send) takes the
same number of taps as before. The arithmetic is pinned without a browser by tests/js/ui-send-gate.test.mjs.

Written for lane R5 and NOT RUN there (the owner's silent mode: no browser may start); a later muted batch runs it.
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
LAXMI = "लक्ष्मी देवी"
REPORT_WITHOUT_BP = "लक्ष्मी देवी की आज एएनसी जाँच की। तेज़ सिरदर्द है।"
HOUSEHOLDS = 6
AFTER_DRAFT = re.compile(r"review|readback|awaiting-confirm")
DRAFT_WAIT_MS = 30_000
OK_GREEN = "rgb(27, 94, 32)"
SURFACE_GREY = "rgb(245, 245, 245)"
MUTED_GREY = "rgb(89, 89, 89)"
SIZES = [pytest.param(1280, 720, id="1280x720"), pytest.param(390, 844, id="390x844")]
SWITCHED_OFF = [
    pytest.param("", "", id="empty"),
    pytest.param("150", "", id="only-the-upper-number"),
    pytest.param("", "100", id="only-the-lower-number"),
    pytest.param("59", "40", id="upper-below-60"),
    pytest.param("261", "100", id="upper-above-260"),
    pytest.param("150", "29", id="lower-below-30"),
    pytest.param("150", "161", id="lower-above-160"),
    pytest.param("100", "100", id="upper-not-above-lower"),
]


def open_panel(open_ui, base_url: str, width: int, height: int) -> tuple[Page, list[str]]:
    """A draft with no BP and the BP panel open. Returns the page and the replies the page sent (their bodies)."""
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
    replies: list[str] = []
    page.on(
        "request",
        lambda request: (
            replies.append(request.post_data or "") if request.url.endswith("/api/reply") else None
        ),
    )
    page.locator("#bp-fix-open").click()
    expect(page.locator("#numeric-fix")).to_be_visible()
    return page, replies


def fill(page: Page, upper: str, lower: str) -> None:
    page.locator("#numfix-sys").fill(upper)
    page.locator("#numfix-dia").fill(lower)


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_panel_opens_with_send_switched_off_and_grey(open_ui, base_url, width, height):
    page, _ = open_panel(open_ui, base_url, width, height)
    send = page.locator("#numfix-send")
    expect(send).to_have_attribute("aria-disabled", "true")
    expect(send).to_have_css("background-color", SURFACE_GREY)
    expect(send).to_have_css("color", MUTED_GREY)
    expect(send).to_have_css("cursor", "not-allowed")
    expect(page.locator("#numfix-preview")).to_have_text("BP –/–")


@pytest.mark.parametrize(("upper", "lower"), SWITCHED_OFF)
def test_a_press_on_a_switched_off_send_sends_nothing_and_says_which_number_is_at_fault(
    open_ui, base_url, upper, lower
):
    page, replies = open_panel(open_ui, base_url, 1280, 720)
    fill(page, upper, lower)
    send = page.locator("#numfix-send")
    expect(send).to_have_attribute("aria-disabled", "true")
    expect(send).to_have_css("background-color", SURFACE_GREY)
    send.click(
        force=True
    )  # the button is aria-disabled, which Playwright waits on unless it is forced
    expect(page.locator("#numfix-message")).to_be_visible()
    expect(page.locator("#numeric-fix")).to_be_visible()
    expect(page.locator("#record-bp")).to_have_attribute("data-value", "")
    assert replies == [], "a switched-off Send sent a reply"


def test_enter_in_a_box_of_a_switched_off_panel_sends_nothing_either(open_ui, base_url):
    page, replies = open_panel(open_ui, base_url, 1280, 720)
    fill(page, "300", "100")
    page.locator("#numfix-dia").press("Enter")
    expect(page.locator("#numfix-message")).to_have_text(
        HI["numfix.sys_range"].format(min=60, max=260)
    )
    expect(page.locator("#numfix-sys")).to_have_attribute("aria-invalid", "true")
    assert replies == []


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_send_turns_green_when_both_numbers_are_good_and_sends_in_the_same_taps_as_before(
    open_ui, base_url, width, height
):
    """AC14: open the panel (one tap), type 150 and 100, press Send (one tap): the BP row reads 150/100."""
    page, replies = open_panel(open_ui, base_url, width, height)
    send = page.locator("#numfix-send")
    fill(page, "150", "100")
    expect(send).to_have_attribute("aria-disabled", "false")
    expect(send).to_have_css("background-color", OK_GREEN)
    send.click()
    expect(page.locator("#record-bp")).to_have_attribute("data-value", "150/100")
    assert len(replies) == 1


def test_the_bounds_themselves_are_good_and_a_mended_number_switches_send_back_off(
    open_ui, base_url
):
    page, _ = open_panel(open_ui, base_url, 1280, 720)
    send = page.locator("#numfix-send")
    fill(page, "60", "30")
    expect(send).to_have_attribute("aria-disabled", "false")
    fill(page, "260", "160")
    expect(send).to_have_attribute("aria-disabled", "false")
    page.locator("#numfix-sys").fill("300")
    expect(send).to_have_attribute("aria-disabled", "true")
    expect(send).to_have_css("background-color", SURFACE_GREY)


def test_a_hand_over_a_switched_off_send_does_not_turn_it_green(open_ui, base_url):
    page, _ = open_panel(open_ui, base_url, 1280, 720)
    send = page.locator("#numfix-send")
    send.hover(force=True)
    expect(send).to_have_css("background-color", SURFACE_GREY)


def test_a_switched_off_send_is_still_in_the_tab_order(open_ui, base_url):
    page, _ = open_panel(open_ui, base_url, 1280, 720)
    page.locator("#numfix-dia").focus()
    page.keyboard.press("Tab")
    expect(page.locator("#numfix-send")).to_be_focused()
