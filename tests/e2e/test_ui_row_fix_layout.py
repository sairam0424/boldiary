"""After a BP fix the BP row shows the value, the heard quote, the source ("सुधार") and the fix button.

The button's place depends on the width. Below 1000 px it stands in the row's header line, next to the label
and the source chip and above the value, so the text under it is not pushed down. From 1000 px to 1199 px, where
the rows are narrow columns (228 px) beside the side panel, it sits on a line of its own below all of the row's
text. From 1200 px the columns are 256 px and more and the button is back in the header line (lane R4: the card
is then no taller than its neighbours); the source tag drops under the heard words to make the room.

The file name starts with test_ui_ so that it sorts after the tests that use `open_app`: the session
browser that `open_ui` starts keeps Playwright's event loop alive, and an `open_app` test after it fails.
"""

from __future__ import annotations

import re
from typing import Any

import pytest
from playwright.sync_api import expect

pytestmark = pytest.mark.e2e

LAXMI = "लक्ष्मी देवी"
HOUSEHOLDS = 6
# A report that says nothing about the pressure, so the row has no number and the fix adds one.
REPORT = "लक्ष्मी देवी की आज एएनसी जाँच की। तेज़ सिरदर्द है और आँखों के आगे धुंधला दिखता है।"
AFTER_DRAFT = re.compile(r"review|readback|awaiting-confirm")
DRAFT_WAIT_MS = 30_000
HEADER_WIDTHS = (390, 900, 1280, 1440)
OWN_LINE_WIDTHS = (1000, 1100)
TOLERANCE_PX = 1

BOXES_JS = """() => {
  const row = document.querySelector("[data-testid='record-bp']");
  const box = (el) => {
    const r = el.getBoundingClientRect();
    return { top: r.top, bottom: r.bottom };
  };
  return {
    row: box(row),
    label: box(row.querySelector('dt')),
    value: box(row.querySelector('dd:not([class])')),
    button: box(row.querySelector('.row-fix')),
    text: [...row.querySelectorAll('dt, dd')].map(box),
  };
}"""


def boxes_after_a_bp_fix(open_ui, base_url: str, width: int) -> dict[str, Any]:
    """Open a draft with no BP at this width, fix it to 150/100 and measure the BP row."""
    page = open_ui(base_url).page
    page.set_viewport_size({"width": width, "height": 900})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    page.locator("#household-list li[data-id]", has_text=LAXMI).locator("button").click()
    page.locator("#typed-input").fill(REPORT)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#status")).to_have_attribute(
        "data-state", AFTER_DRAFT, timeout=DRAFT_WAIT_MS
    )

    page.locator("#bp-fix-open").click()
    page.locator("#numfix-sys").fill("150")
    page.locator("#numfix-dia").fill("100")
    page.locator("#numfix-send").click()
    expect(page.locator("[data-testid='record-bp']")).to_contain_text("150/100")

    found: dict[str, Any] = page.evaluate(BOXES_JS)
    return found


@pytest.mark.parametrize("width", HEADER_WIDTHS)
def test_below_1000px_and_from_1200px_the_fix_button_is_in_the_header_line_above_the_value_of_the_bp_row(
    open_ui, base_url: str, width: int
) -> None:
    boxes = boxes_after_a_bp_fix(open_ui, base_url, width)
    button, label, value = boxes["button"], boxes["label"], boxes["value"]
    assert button["bottom"] <= value["top"] + TOLERANCE_PX, (
        f"at {width}px the fix button ends at {button['bottom']:.0f}px but the value starts at "
        f"{value['top']:.0f}px: the button is not above the value"
    )
    assert button["top"] < label["bottom"] and label["top"] < button["bottom"], (
        f"at {width}px the fix button is not on the line of the label"
    )
    assert button["bottom"] <= boxes["row"]["bottom"] + TOLERANCE_PX


@pytest.mark.parametrize("width", OWN_LINE_WIDTHS)
def test_the_fix_button_sits_on_its_own_line_below_the_text_of_the_bp_row(
    open_ui, base_url: str, width: int
) -> None:
    boxes = boxes_after_a_bp_fix(open_ui, base_url, width)
    lowest_text = max(box["bottom"] for box in boxes["text"])
    assert boxes["button"]["top"] >= lowest_text - TOLERANCE_PX, (
        f"at {width}px the fix button starts at {boxes['button']['top']:.0f}px but the row's text "
        f"reaches {lowest_text:.0f}px: the button shares a line with the text"
    )
    assert boxes["button"]["bottom"] <= boxes["row"]["bottom"] + TOLERANCE_PX
