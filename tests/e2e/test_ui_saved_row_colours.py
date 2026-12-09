"""A saved row follows the colour roles: red only on its chip, amber only on its missing-BP mark.

The first danger quote of a saved visit is plain working text in the neutral ink; the red "ख़तरा" chip on
the same row carries the red, so red stays rare. The amber mark of a visit saved with no BP stays amber
(amber means "look at this"). The quote keeps its words and its place in the row. Rows are drawn by the
page's own renderer, so nothing is saved. Typed flow only: it needs no speech engine.

The file name starts with test_ui_ so that it sorts after the tests that use `open_app`: the session
browser that `open_ui` starts keeps Playwright's event loop alive, and an `open_app` test after it fails.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.page_waits import wait_until

pytestmark = pytest.mark.e2e

HI = json.loads(
    (Path(__file__).resolve().parents[2] / "app/static/i18n/hi.json").read_text(encoding="utf-8")
)
HOUSEHOLDS = 6
QUOTE = "तेज सिर दर्द"
SIZES = [pytest.param(1280, 720, id="1280x720"), pytest.param(390, 844, id="390x844")]
MIN_WORKING_CONTRAST = 7.0

SAVED_ROWS_JS = """async (quote) => {
  const ui = await import('/static/modules/ui.js');
  const dict = await fetch('/static/i18n/hi.json').then((r) => r.json());
  const t = (key) => (dict[key] === undefined ? key : dict[key]);
  const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date());
  const visit = (id, name, bp, danger) => ({
    id, beneficiary_id: id, beneficiary_name: name, visit_date: today,
    created_at: today + 'T11:42:00+05:30', corrections: 1, confirmed_via: 'button',
    record: { bp }, danger,
  });
  ui.renderSaved({
    visits: [
      visit('role-a', 'लक्ष्मी देवी', { value: { sys: 150, dia: 100 } }, [{ source_quote: quote }]),
      visit('role-b', 'मीना कुमारी', null, []),
    ],
    todayIso: today,
    t,
  });
}"""
# The ink of every part of the saved rows, and what the page calls its colour roles.
INK_JS = """() => {
  const probe = document.createElement('i');
  document.body.append(probe);
  const token = (name) => {
    probe.style.color = 'var(' + name + ')';
    return getComputedStyle(probe).color;
  };
  const roles = {
    danger: token('--danger'), dangerInk: token('--danger-ink'), amberFg: token('--amber-fg'),
    fg: token('--fg'), muted: token('--muted'), bg: token('--bg'),
  };
  probe.remove();
  const rows = [...document.querySelectorAll('#saved-list li')].map((li) => ({
    parts: [...li.children].map((el) => ({
      cls: el.className, kind: el.dataset.kind || '', missing: el.dataset.missing || '',
      text: el.textContent.trim(), color: getComputedStyle(el).color,
      border: getComputedStyle(el).borderTopColor,
    })),
  }));
  return { roles, rows };
}"""


def draw_rows(open_ui, base_url: str, width: int, height: int) -> dict[str, Any]:
    page: Page = open_ui(base_url).page
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    wait_until(page, "document.body.dataset.state !== 'booting'", timeout_ms=30_000)
    page.evaluate(SAVED_ROWS_JS, QUOTE)
    expect(page.locator("#saved-list li")).to_have_count(2)
    found: dict[str, Any] = page.evaluate(INK_JS)
    return found


def rgb(text: str) -> tuple[int, int, int]:
    red, green, blue = (round(float(part)) for part in re.findall(r"\d+(?:\.\d+)?", text)[:3])
    return red, green, blue


def luminance(colour: tuple[int, int, int]) -> float:
    def channel(value: int) -> float:
        scaled = value / 255
        return scaled / 12.92 if scaled <= 0.03928 else ((scaled + 0.055) / 1.055) ** 2.4

    red, green, blue = colour
    return 0.2126 * channel(red) + 0.7152 * channel(green) + 0.0722 * channel(blue)


def contrast(one: tuple[int, int, int], other: tuple[int, int, int]) -> float:
    high, low = sorted((luminance(one), luminance(other)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_danger_quote_of_a_saved_row_is_neutral_working_text(open_ui, base_url, width, height):
    found = draw_rows(open_ui, base_url, width, height)
    roles = found["roles"]
    quote = next(part for part in found["rows"][0]["parts"] if "saved-quote" in part["cls"])
    assert quote["text"] == QUOTE, "the quote keeps its words"
    assert quote["color"] in (roles["fg"], roles["muted"]), (
        f"the quote is drawn in {quote['color']}"
    )
    assert quote["color"] not in (roles["danger"], roles["dangerInk"])
    assert contrast(rgb(quote["color"]), rgb(roles["bg"])) >= MIN_WORKING_CONTRAST


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_quote_keeps_its_place_and_the_red_chip_keeps_the_red(open_ui, base_url, width, height):
    found = draw_rows(open_ui, base_url, width, height)
    roles = found["roles"]
    parts = found["rows"][0]["parts"]
    assert "saved-quote" in parts[-1]["cls"], "the quote is the last part of its row"
    chips = [part for part in parts if part["kind"] == "danger"]
    assert len(chips) == 1, "the row has its red chip"
    assert chips[0]["color"] == roles["dangerInk"]
    assert chips[0]["border"] == roles["danger"]


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_no_other_part_of_a_saved_row_is_red_and_the_missing_bp_mark_stays_amber(
    open_ui, base_url, width, height
):
    found = draw_rows(open_ui, base_url, width, height)
    roles = found["roles"]
    for row in found["rows"]:
        for part in row["parts"]:
            if part["kind"] == "danger":
                continue
            assert part["color"] not in (roles["danger"], roles["dangerInk"]), part
    missing = [p for row in found["rows"] for p in row["parts"] if p["missing"] == "bp"]
    assert len(missing) == 1
    assert missing[0]["color"] == roles["amberFg"]
    assert HI["field.none_said"] in missing[0]["text"]
