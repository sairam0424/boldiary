"""The two moments of the draft are the big ones (lane R4: R4-6).

The heard danger-sign word in the red banner is a bold chip of about 24 px (20 px on the narrowest phone, where
there is no room for more) and "ANM या PHC को तुरंत बताइए" is bold and about as big; the number of a corrected BP
is 40 px bold in its green card; the dashed check chip of the banner starts with the word of the BP's label
("बीपी") in front of the heard numbers. The banner stays the biggest thing on the screen (not smaller than three
times the Save button) and is no taller than 1.05 times the height it had before this lane at any width, and
nothing in it is cut at 320x568.

Typed flow only: it needs no speech engine. The file name starts with test_ui_ so that it sorts after the tests
that use `open_app`: the session browser that `open_ui` starts keeps Playwright's event loop alive.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.page_waits import wait_until

pytestmark = pytest.mark.e2e

HI = json.loads(
    (Path(__file__).resolve().parents[2] / "app/static/i18n/hi.json").read_text(encoding="utf-8")
)
HOUSEHOLDS = 6
DRAFT_WAIT_MS = 30_000
SENTENCE = "लक्ष्मी देवी की आज एनसी जांच की पी एक सौ पचास पाता सौ है तेज सिर दर्द है"
# width, height, the height of the banner before this lane (the red banner with one chip), its chip size at least
SIZES = [
    pytest.param(1280, 720, 187, 24, id="1280x720"),
    pytest.param(853, 480, 208, 24, id="853x480"),
    pytest.param(390, 844, 236, 24, id="390x844"),
    pytest.param(320, 568, 264, 20, id="320x568"),
]
GROWTH_MAX = 1.05
BP_NUMBER_PX = 40

BANNER_JS = """() => {
  const css = (el) => getComputedStyle(el);
  const chip = document.querySelector('#danger-chips li');
  const action = document.querySelector('#danger-banner [data-i18n="danger.action"]');
  const banner = document.getElementById('danger-banner'), save = document.getElementById('confirm-button');
  const box = banner.getBoundingClientRect(), sb = save.getBoundingClientRect();
  const cut = [banner, ...banner.querySelectorAll('*')].filter((el) => el.getClientRects().length && el.scrollWidth > el.clientWidth + 1)
    .map((el) => el.id || el.localName);
  return { chip: { size: parseFloat(css(chip).fontSize), weight: css(chip).fontWeight, height: chip.getBoundingClientRect().height },
           action: { size: parseFloat(css(action).fontSize), weight: css(action).fontWeight },
           height: box.height, area: box.width * box.height, saveArea: sb.width * sb.height, cut,
           pageWidth: document.documentElement.scrollWidth, windowWidth: innerWidth };
}"""
NUMBER_JS = """() => { const el = document.querySelector('#record-bp dd:not([class])'); const s = getComputedStyle(el);
  return { size: parseFloat(s.fontSize), weight: s.fontWeight, text: el.textContent, width: el.getBoundingClientRect().width,
           card: document.getElementById('record-bp').getBoundingClientRect().width }; }"""


def open_draft(open_ui, base_url: str, width: int, height: int) -> Page:
    page = open_ui(base_url).page
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    wait_until(page, "document.body.dataset.state !== 'booting'", timeout_ms=30_000)
    page.locator("#typed-input").fill(SENTENCE)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#danger-banner")).to_be_visible(timeout=DRAFT_WAIT_MS)
    expect(page.locator("#bp-fix-open")).to_be_visible()
    page.wait_for_timeout(800)
    return page


def fix_the_bp(page: Page) -> None:
    page.locator("#bp-fix-open").click()
    page.locator("#numfix-sys").fill("150")
    page.locator("#numfix-dia").fill("100")
    page.locator("#numfix-send").click()
    expect(page.locator("#record-bp")).to_have_attribute("data-value", "150/100")
    page.wait_for_timeout(1500)


@pytest.mark.parametrize(("width", "height", "was", "chip_floor"), SIZES)
def test_the_heard_sign_and_the_action_line_are_bigger_and_the_banner_is_not_taller(
    open_ui, base_url, width, height, was, chip_floor
):
    page = open_draft(open_ui, base_url, width, height)
    banner = page.evaluate(BANNER_JS)
    where = f"{width}x{height}"
    assert banner["chip"]["size"] >= chip_floor and int(banner["chip"]["weight"]) >= 700, (
        where,
        banner["chip"],
    )
    assert int(banner["action"]["weight"]) >= 700, (where, banner["action"])
    assert banner["action"]["size"] >= min(chip_floor, 24), (where, banner["action"])
    assert banner["height"] <= was * GROWTH_MAX, (
        f"{where}: the banner is {banner['height']:.0f} px (was {was})"
    )
    assert banner["area"] >= 3 * banner["saveArea"], f"{where}: the banner is not three times Save"
    assert banner["cut"] == [], f"{where}: cut in the banner: {banner['cut']}"
    assert banner["pageWidth"] <= banner["windowWidth"], (
        f"{where}: the page is wider than the window"
    )


@pytest.mark.parametrize(
    ("width", "height"),
    [pytest.param(1280, 720, id="1280x720"), pytest.param(390, 844, id="390x844")],
)
def test_the_corrected_bp_is_forty_pixels_bold_and_the_check_chip_names_the_pressure(
    open_ui, base_url, width, height
):
    page = open_draft(open_ui, base_url, width, height)
    fix_the_bp(page)
    number = page.evaluate(NUMBER_JS)
    assert number["text"] == "150/100", number
    assert number["size"] >= BP_NUMBER_PX and int(number["weight"]) >= 700, number
    assert number["width"] <= number["card"], (
        f"{width}x{height}: the number runs out of its card: {number}"
    )
    chips = page.locator("#danger-chips li")
    checks = page.locator('#danger-chips li[data-level="check"]')
    expect(checks).to_have_count(1)
    assert re.fullmatch(
        rf"{re.escape(HI['field.bp'])} 150\s*/\s*100", checks.first.inner_text().strip()
    ), checks.first.inner_text()
    assert chips.count() == 2, "the red chip and the check chip are both there"
    expect(chips.first).not_to_contain_text(HI["field.bp"])


@pytest.mark.parametrize(
    ("width", "height", "was"),
    [
        pytest.param(320, 568, 264, id="320x568"),
        pytest.param(360, 640, 278, id="360x640"),
        pytest.param(390, 844, 236, id="390x844"),
        pytest.param(600, 900, 256, id="600x900"),
    ],
)
def test_the_two_chips_of_a_corrected_bp_share_one_row_and_the_banner_is_not_taller_or_cut(
    open_ui, base_url, width, height, was
):
    """The red chip and the BP check chip (now longer by the word of the label) fit side by side."""
    page = open_draft(open_ui, base_url, width, height)
    fix_the_bp(page)
    banner = page.evaluate(BANNER_JS)
    where = f"{width}x{height}"
    assert banner["cut"] == [], f"{where}: {banner['cut']}"
    assert banner["pageWidth"] <= banner["windowWidth"], where
    assert banner["height"] <= was * GROWTH_MAX, f"{where}: {banner['height']:.0f} px (was {was})"
    tops = page.evaluate(
        "() => [...document.querySelectorAll('#danger-chips li')].map((el) => Math.round(el.getBoundingClientRect().top))"
    )
    assert len(tops) == 2 and tops[0] == tops[1], f"{where}: the chips are on two rows: {tops}"
