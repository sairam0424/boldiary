"""After a BP fix the BP row shows the value, the heard quote, the source ("सुधार") and the fix button.
From 900 px the quote and source are inline, and the button used to flow onto the same line right after
them, hanging above and below the text. It must sit on a line of its own, below all of the row's text, at
every width.

The file name starts with test_ui_ so that it sorts after the tests that use `open_app`: the session
browser that `open_ui` starts keeps Playwright's event loop alive, and an `open_app` test after it fails.
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

pytestmark = pytest.mark.e2e

LAXMI = "लक्ष्मी देवी"
HOUSEHOLDS = 6
# A report that says nothing about the pressure, so the row has no number and the fix adds one.
REPORT = "लक्ष्मी देवी की आज एएनसी जाँच की। तेज़ सिरदर्द है और आँखों के आगे धुंधला दिखता है।"
AFTER_DRAFT = re.compile(r"review|readback|awaiting-confirm")
DRAFT_WAIT_MS = 30_000
WIDTHS = (390, 900, 1280)
TOLERANCE_PX = 1

BOXES_JS = """() => {
  const row = document.querySelector("[data-testid='record-bp']");
  const box = (el) => {
    const r = el.getBoundingClientRect();
    return { top: r.top, bottom: r.bottom };
  };
  return {
    row: box(row),
    button: box(row.querySelector('.row-fix')),
    text: [...row.querySelectorAll('dt, dd')].map(box),
  };
}"""


@pytest.mark.parametrize("width", WIDTHS)
def test_the_fix_button_sits_on_its_own_line_below_the_text_of_the_bp_row(
    open_ui, base_url: str, width: int
) -> None:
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

    boxes = page.evaluate(BOXES_JS)
    lowest_text = max(box["bottom"] for box in boxes["text"])
    assert boxes["button"]["top"] >= lowest_text - TOLERANCE_PX, (
        f"at {width}px the fix button starts at {boxes['button']['top']:.0f}px but the row's text "
        f"reaches {lowest_text:.0f}px: the button shares a line with the text"
    )
    assert boxes["button"]["bottom"] <= boxes["row"]["bottom"] + TOLERANCE_PX
