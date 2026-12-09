"""A BP that was heard never pushes the head of the danger banner out of the window.

When a draft appears, the page is scrolled to the banner and then, for the BP row, as far as it takes to get
that row clear of the pinned bar. With a BP that is missing the row stands directly under the banner, so
that costs the banner nothing. With a BP that was heard (the realistic take, "बीपी एक सौ पचास बटा सौ है")
the row stands below the date, and bringing it above the bar scrolled the red head of the banner, its title
and its red chip, above the top of the window: the first screen showed the tail of the pink banner and the
rows. The danger sign comes first: the banner's title and chips stay on the screen, and the BP row is scrolled
to only as far as that allows. Checked by the boxes of the words, on the page as the app leaves it (its own
scroll), for the red banner and for the dashed check banner a plain BP of 150/100 raises. Typed flow only: it
needs no speech engine.

The file name starts with test_ui_ so that it sorts after the tests that use `open_app`: the session
browser that `open_ui` starts keeps Playwright's event loop alive, and an `open_app` test after it fails.
"""

from __future__ import annotations

import re
from typing import Any

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.page_waits import wait_until

pytestmark = pytest.mark.e2e

HOUSEHOLDS = 6
AFTER_DRAFT = re.compile(r"review|readback|awaiting-confirm")
DRAFT_WAIT_MS = 30_000
SETTLE_MS = 900
# The BP is heard as 150/100 and there is a danger sign: the red banner.
RED_TAKE = (
    "लक्ष्मी देवी की आज एएनसी जाँच की। बीपी एक सौ पचास बटा सौ है। तेज़ सिरदर्द है और आँखों के आगे धुंधला दिखता है।"
)
# The BP is heard as 150/100 and there is no danger sign: the dashed check banner.
CHECK_TAKE = "लक्ष्मी देवी की आज एनसी जांच की बीपी एक सौ पचास बटा सौ है"

SIZES = [
    pytest.param(1280, 720, id="1280x720"),
    pytest.param(853, 480, id="853x480"),
    pytest.param(700, 560, id="700x560"),
    pytest.param(412, 915, id="412x915"),
    pytest.param(393, 852, id="393x852"),
    pytest.param(390, 844, id="390x844"),
    pytest.param(320, 568, id="320x568"),
]
TAKES = [
    pytest.param(RED_TAKE, "red", id="red"),
    pytest.param(CHECK_TAKE, "check", id="check"),
]

# Every part of the banner a person has to read first, with how much of it is in the window and uncovered.
HEAD_PARTS_JS = """() => {
  const banner = document.getElementById('danger-banner');
  const parts = [
    ['title', banner.querySelector('.danger-head strong')],
    ...[...banner.querySelectorAll('#danger-chips li')].map((el, i) => ['chip' + i, el]),
  ];
  return parts.map(([name, el]) => {
    const r = el.getBoundingClientRect();
    const points = [
      [r.left + 2, r.top + 2],
      [r.right - 2, r.top + 2],
      [r.left + 2, r.bottom - 2],
      [r.right - 2, r.bottom - 2],
      [(r.left + r.right) / 2, (r.top + r.bottom) / 2],
    ];
    const covered = points.filter(([x, y]) => {
      if (x < 0 || y < 0 || x > innerWidth || y > innerHeight) return true;
      const hit = document.elementFromPoint(x, y);
      return !hit || !banner.contains(hit);
    }).length;
    return {
      name,
      top: r.top,
      bottom: r.bottom,
      inside: r.top >= 0 && r.bottom <= innerHeight && r.left >= 0 && r.right <= innerWidth,
      covered,
    };
  });
}"""


def open_draft(open_ui, base_url: str, width: int, height: int, sentence: str) -> Page:
    page = open_ui(base_url).page
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    wait_until(page, "document.body.dataset.state !== 'booting'", timeout_ms=30_000)
    page.locator("#typed-input").fill(sentence)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#status")).to_have_attribute(
        "data-state", AFTER_DRAFT, timeout=DRAFT_WAIT_MS
    )
    page.wait_for_timeout(SETTLE_MS)
    return page


def head_parts(page: Page) -> dict[str, dict[str, Any]]:
    found: list[dict[str, Any]] = page.evaluate(HEAD_PARTS_JS)
    return {part["name"]: part for part in found}


@pytest.mark.parametrize(("sentence", "level"), TAKES)
@pytest.mark.parametrize(("width", "height"), SIZES)
def test_a_heard_bp_leaves_the_banner_title_and_chips_on_the_first_screen(
    open_ui, base_url, width, height, sentence, level
):
    page = open_draft(open_ui, base_url, width, height, sentence)
    expect(page.locator("#record-bp")).to_have_attribute("data-status", "ok")
    expect(page.locator("#record-bp")).to_have_attribute("data-value", "150/100")
    expect(page.locator("#danger-banner")).to_have_attribute("data-level", level)
    parts = head_parts(page)
    assert any(name.startswith("chip") for name in parts), "the banner shows no chip"
    for name, part in parts.items():
        assert part["inside"], (
            f"at {width}x{height} ({level}) the banner's {name} is out of the window: "
            f"{part['top']:.0f}..{part['bottom']:.0f}px"
        )
        assert part["covered"] == 0, f"at {width}x{height} ({level}) something covers the {name}"
