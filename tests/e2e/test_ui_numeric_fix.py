"""The BP fix in a real browser: the BP row has a button, the panel under the rows takes two numbers and
sends them as the text the typed box sends, and only the BP row changes. Typed flow only: it needs no
speech engine.

The file name starts with test_ui_ so that it sorts after the tests that use `open_app`: the session
browser that `open_ui` starts keeps Playwright's event loop alive, and an `open_app` test after it fails.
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
# A report that says nothing about the pressure, so the BP row is empty and the button is the way in.
REPORT = "लक्ष्मी देवी की आज एएनसी जाँच की। तेज़ सिरदर्द है और आँखों के आगे धुंधला दिखता है।"
HALF_TYPED = "आधा लिखा हुआ बदलाव"
HOUSEHOLDS = 6
AFTER_DRAFT = re.compile(r"review|readback|awaiting-confirm")
DRAFT_WAIT_MS = 30_000
DESKTOP = {"width": 1280, "height": 720}

# The same read of the rows as tests/e2e/test_visit_flow.py: what a person sees, plus the two data hooks.
ROWS_JS = """() => Object.fromEntries(
  [...document.querySelectorAll('[data-testid^="record-"]')]
    .filter((el) => el.dataset.testid !== 'record-card')
    .map((el) => [el.id, [el.innerText, el.dataset.value || '', el.dataset.source || ''].join('|')])
)"""
OUTSIDE_THE_ROWS_JS = """() => !document.getElementById('record-rows')
  .contains(document.getElementById('numeric-fix'))"""


def open_with_draft(open_ui, base_url: str) -> Page:
    page = open_ui(base_url).page
    page.set_viewport_size(DESKTOP)
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    page.locator("#household-list li[data-id]", has_text=LAXMI).locator("button").click()
    page.locator("#typed-input").fill(REPORT)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#status")).to_have_attribute(
        "data-state", AFTER_DRAFT, timeout=DRAFT_WAIT_MS
    )
    return page


def fix_bp(page: Page, upper: str, lower: str) -> None:
    page.locator("#bp-fix-open").click()
    page.locator("#numfix-sys").fill(upper)
    page.locator("#numfix-dia").fill(lower)
    page.locator("#numfix-send").click()


def rows(page: Page) -> dict[str, str]:
    return page.evaluate(ROWS_JS)


def changed_rows(before: dict[str, str], after: dict[str, str]) -> set[str]:
    return {key for key in before.keys() | after.keys() if before.get(key) != after.get(key)}


def test_the_bp_row_has_a_button_that_opens_a_panel_outside_the_rows(open_ui, base_url):
    page = open_with_draft(open_ui, base_url)
    expect(page.locator("#record-bp")).to_have_attribute("data-value", "")
    expect(page.locator("#record-rows #bp-fix-open")).to_have_count(1)
    expect(page.locator("#record-rows button")).to_have_count(1)
    expect(page.locator("#numeric-fix")).to_be_hidden()
    page.locator("#bp-fix-open").click()
    expect(page.locator("#numeric-fix")).to_be_visible()
    expect(page.locator("#numfix-sys")).to_be_focused()
    assert page.evaluate(OUTSIDE_THE_ROWS_JS)
    expect(page.locator("#numfix-preview")).to_have_text("BP –/–")


def test_a_fix_from_the_row_sets_the_bp_and_the_banner_stays(open_ui, base_url):
    page = open_with_draft(open_ui, base_url)
    page.locator("#typed-input").fill(HALF_TYPED)
    fix_bp(page, "150", "100")
    row = page.locator("#record-bp")
    expect(row).to_have_attribute("data-value", "150/100")
    expect(row).to_have_attribute("data-source", "correction")
    expect(row).to_be_in_viewport()
    expect(page.locator("#danger-banner")).to_be_visible()
    expect(page.locator("#numeric-fix")).to_be_hidden()
    expect(page.locator("#bp-fix-open")).to_be_focused()
    expect(page.locator("#typed-input")).to_have_value(HALF_TYPED)


def test_only_the_bp_row_changes_when_the_fix_adds_no_sign(open_ui, base_url):
    page = open_with_draft(open_ui, base_url)
    before = rows(page)
    fix_bp(page, "120", "80")
    expect(page.locator("#record-bp")).to_have_attribute("data-value", "120/80")
    assert changed_rows(before, rows(page)) == {"record-bp"}


def test_a_number_that_does_not_fit_is_refused_in_the_panel_and_nothing_is_sent(open_ui, base_url):
    page = open_with_draft(open_ui, base_url)
    sent: list[str] = []
    page.on(
        "request",
        lambda request: sent.append(request.url) if request.url.endswith("/api/reply") else None,
    )
    page.locator("#bp-fix-open").click()
    page.locator("#numfix-sys").fill("300")
    page.locator("#numfix-dia").fill("100")
    # Send is switched off for 300/100 (aria-disabled), so the press that asks is Enter in the box; the grey
    # button gives the same answer (tests/e2e/test_ui_send_gate.py)
    page.locator("#numfix-dia").press("Enter")
    expect(page.locator("#numfix-message")).to_be_visible()
    expect(page.locator("#numfix-sys")).to_have_attribute("aria-invalid", "true")
    expect(page.locator("#numeric-fix")).to_be_visible()
    expect(page.locator("#record-bp")).to_have_attribute("data-value", "")
    assert sent == []


def test_an_empty_bp_row_says_not_recorded_and_points_to_its_button(open_ui, base_url):
    page = open_with_draft(open_ui, base_url)
    row = page.locator("#record-bp")
    expect(row).to_contain_text(HI["field.none_said"])
    expect(row.locator(".hint")).to_have_text(HI["numfix.hint"])
    expect(row.locator("button")).to_have_count(1)
    expect(page.locator("#record-danger_signs .hint")).to_have_count(0)
