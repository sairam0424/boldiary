"""The offline notice never touches the two icon buttons at the right end of the top bar.

The notice (`#net-banner`) stands left of the dark-mode switch (`#theme-toggle`), and from 840 px wide the About
trigger (`#about-open`) follows the switch. Offline, at ten widths from 600 to 1440 px (height 800) around the two
breakpoints of the sheet (839 and 840, 1099 and 1100) and the 853 px landscape phone, this file takes the boxes of
the three and asks: the notice meets neither button, it ends at least 8 px before the switch, and the About trigger
has no box at 839 px and below and has one from 840 px. It runs on the idle page and with a typed draft open (the
page is scrolled to the top first, as in `test_ui_notice_clear.py`, whose typed flow it follows).

It was written in a silent lane (no browser at all): it was collected, not run. It uses no microphone and no sample
voice, but its typed cases make a draft and the page reads a typed draft back aloud by itself 1.5 s later
(a clip from /api/tts), so it is silent ONLY under the mute layer of the muted batch (Chromium with --mute-audio), never in a bare run. The name sorts after `test_ui_contract.py`: the session browser that `open_ui` starts keeps
Playwright's event loop alive, and an `open_app` test after it fails.
"""

from __future__ import annotations

from typing import Any

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.page_waits import wait_until

pytestmark = pytest.mark.e2e

HEIGHT = 800
WIDTHS = (600, 700, 839, 840, 853, 1000, 1099, 1100, 1280, 1440)
ABOUT_FROM_PX = 840
CLEAR_PX = 8
HOUSEHOLDS = 6
DRAFT_WAIT_MS = 30_000
# What the recogniser heard in a real take (the same words as test_ui_notice_clear.py): a danger sign.
SENTENCE = "लक्ष्मी देवी की आज एनसी जांच की पी एक सौ पचास पाता सौ है तेज सिर दर्द है"
# The box of an element that is drawn, or None when it has no box (display none, hidden or empty).
BOXES_JS = """() => {
  const box = (id) => {
    const el = document.getElementById(id);
    if (!el || el.getClientRects().length === 0) return null;
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) return null;
    return { left: r.left, top: r.top, right: r.right, bottom: r.bottom };
  };
  return { notice: box('net-banner'), toggle: box('theme-toggle'), about: box('about-open') };
}"""


def open_idle(open_ui: Any, base_url: str, width: int) -> Page:
    page: Page = open_ui(base_url).page
    page.set_viewport_size({"width": width, "height": HEIGHT})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    wait_until(page, "document.body.dataset.state !== 'booting'", timeout_ms=30_000)
    return page


def open_draft(open_ui: Any, base_url: str, width: int) -> Page:
    page = open_idle(open_ui, base_url, width)
    page.locator("#typed-input").fill(SENTENCE)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#danger-banner")).to_be_visible(timeout=DRAFT_WAIT_MS)
    return page


def boxes_offline(page: Page) -> dict[str, dict[str, float] | None]:
    """The page goes offline the way a phone does; the boxes are read at the top of the page."""
    page.evaluate("window.scrollTo(0, 0)")
    page.context.set_offline(True)
    expect(page.locator("#net-banner")).to_be_visible()
    found: dict[str, dict[str, float] | None] = page.evaluate(BOXES_JS)
    return found


def meets(first: dict[str, float], second: dict[str, float]) -> bool:
    across = min(first["right"], second["right"]) - max(first["left"], second["left"])
    down = min(first["bottom"], second["bottom"]) - max(first["top"], second["top"])
    return across > 0 and down > 0


def assert_notice_clear_of_the_icons(found: dict[str, dict[str, float] | None], width: int) -> None:
    notice, toggle, about = found["notice"], found["toggle"], found["about"]
    assert notice is not None, f"{width}px: the offline notice has no box"
    assert toggle is not None, f"{width}px: the dark-mode switch has no box"
    assert not meets(notice, toggle), f"{width}px: the notice meets the switch: {notice} {toggle}"
    assert notice["right"] <= toggle["left"] - CLEAR_PX, (
        f"{width}px: the notice ends at {notice['right']}, the switch starts at {toggle['left']}"
    )
    if width < ABOUT_FROM_PX:
        assert about is None, (
            f"{width}px: the About trigger must have no box below {ABOUT_FROM_PX} px: {about}"
        )
        return
    assert about is not None, f"{width}px: the About trigger has no box from {ABOUT_FROM_PX} px"
    assert not meets(notice, about), (
        f"{width}px: the notice meets the About trigger: {notice} {about}"
    )
    assert about["left"] >= toggle["right"], (
        f"{width}px: the About trigger is not right of the switch"
    )


@pytest.mark.parametrize("width", WIDTHS)
def test_the_offline_notice_meets_neither_icon_on_the_idle_page(
    open_ui: Any, base_url: str, width: int
) -> None:
    page = open_idle(open_ui, base_url, width)
    assert_notice_clear_of_the_icons(boxes_offline(page), width)


@pytest.mark.parametrize("width", WIDTHS)
def test_the_offline_notice_meets_neither_icon_with_a_draft_open(
    open_ui: Any, base_url: str, width: int
) -> None:
    page = open_draft(open_ui, base_url, width)
    assert_notice_clear_of_the_icons(boxes_offline(page), width)
