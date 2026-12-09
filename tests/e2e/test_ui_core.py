"""The page in a real browser: it boots, lists the households, builds a record from typed text."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from playwright.sync_api import expect

from tests.helpers.page_waits import wait_until

pytestmark = pytest.mark.e2e

HI = json.loads(
    (Path(__file__).resolve().parents[2] / "app/static/i18n/hi.json").read_text(encoding="utf-8")
)
LAXMI = "लक्ष्मी देवी"
REPORT = (
    "लक्ष्मी देवी की आज एएनसी जाँच की। बीपी एक सौ पचास बटा सौ है। तेज़ सिरदर्द है और आँखों के आगे धुंधला दिखता है।"
)
HOUSEHOLDS = 6
STATE_AFTER_DRAFT = re.compile(r"review|readback|awaiting-confirm")


def test_main_screen_renders_without_javascript(open_ui, spawned_url):
    ui = open_ui(spawned_url, js=False)
    assert ui.page.title().startswith("BolDiary")
    for selector in ('[data-boldiary="main"]', "#engine-status", "#mic-button"):
        expect(ui.page.locator(selector)).to_be_visible()


def test_six_households_no_external_requests_no_console_errors(open_ui, spawned_url):
    ui = open_ui(spawned_url)
    cards = ui.page.locator("#household-list li[data-id]")
    expect(cards).to_have_count(HOUSEHOLDS)
    wait_until(
        ui.page, "document.getElementById('status').dataset.state !== 'booting'", timeout_ms=30_000
    )
    assert ui.external == []
    assert ui.console_errors == []


def test_tapping_a_card_selects_only_that_card(open_ui, spawned_url):
    ui = open_ui(spawned_url)
    cards = ui.page.locator("#household-list li[data-id]")
    expect(cards).to_have_count(HOUSEHOLDS)
    ui.page.locator("#household-list li[data-id]", has_text=LAXMI).locator("button").click()
    pressed = ui.page.locator('#household-list li[data-id] button[aria-pressed="true"]')
    expect(pressed).to_have_count(1)
    expect(pressed).to_contain_text(LAXMI)


def test_typed_report_makes_record_and_danger_banner(open_ui, spawned_url):
    ui = open_ui(spawned_url)
    expect(ui.page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    ui.page.locator("#household-list li[data-id]", has_text=LAXMI).locator("button").click()
    ui.page.locator("#typed-input").fill(REPORT)
    ui.page.locator("#typed-submit").click()
    expect(ui.page.locator("#record-card")).to_be_visible()
    expect(ui.page.locator("#danger-banner")).to_be_visible()
    expect(ui.page.locator("#record-bp")).to_have_attribute("data-value", "150/100")
    expect(ui.page.locator("#status")).to_have_attribute("data-state", STATE_AFTER_DRAFT)


def test_typed_markup_is_shown_as_text_not_run(open_ui, spawned_url):
    ui = open_ui(spawned_url)
    expect(ui.page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    ui.page.locator("#typed-input").fill(
        '<img src=x onerror="window.__x=1">बीपी एक सौ बीस बटा अस्सी'
    )
    ui.page.locator("#typed-submit").click()
    expect(ui.page.locator("#transcript")).to_contain_text("<img")
    expect(ui.page.locator("#record-card")).to_be_visible()
    assert ui.page.evaluate("typeof window.__x") == "undefined"


def test_saved_list_starts_empty(open_ui, spawned_url):
    ui = open_ui(spawned_url)
    expect(ui.page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    expect(ui.page.locator("#saved-empty")).to_have_text(HI["saved.empty"])
    expect(ui.page.locator("#saved-list li")).to_have_count(0)
