"""Messages appear where she is looking: the toast is inside the window, and a failed save is written
in the card next to the Save button. Typed flow only: it needs no speech engine."""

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
REPORT = (
    "लक्ष्मी देवी की आज एएनसी जाँच की। बीपी एक सौ पचास बटा सौ है। तेज़ सिरदर्द है और आँखों के आगे धुंधला दिखता है।"
)
QUIET_REPORT = "लक्ष्मी देवी की आज एएनसी जाँच की। बीपी एक सौ बीस बटा अस्सी है।"
HOUSEHOLDS = 6
AFTER_DRAFT = re.compile(r"review|readback|awaiting-confirm")
DRAFT_WAIT_MS = 30_000
NEXT_TO_SAVE_PX = 400


def refuse_saves(page: Page) -> None:
    """Answers every save with a server error and lets every other request through."""

    def answer(route):
        if route.request.method == "POST":
            route.fulfill(
                status=503,
                content_type="application/json",
                body=json.dumps({"error": {"code": "db_unavailable"}}),
            )
        else:
            route.continue_()

    page.route("**/api/visits", answer)


def typed_report(page: Page, text: str = REPORT) -> None:
    page.locator("#household-list li[data-id]", has_text=LAXMI).locator("button").click()
    page.locator("#typed-input").fill(text)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#status")).to_have_attribute(
        "data-state", AFTER_DRAFT, timeout=DRAFT_WAIT_MS
    )


def test_the_empty_box_toast_is_inside_the_window(open_ui, base_url):
    ui = open_ui(base_url)
    expect(ui.page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    ui.page.locator("#typed-submit").click()
    toast = ui.page.locator("#toast")
    expect(toast).to_have_text(HI["typed.empty"])
    expect(toast).to_be_in_viewport()
    box = toast.bounding_box()
    viewport = ui.page.viewport_size
    assert box is not None and viewport is not None
    assert box["y"] >= 0 and box["y"] + box["height"] <= viewport["height"]
    assert box["x"] >= 0 and box["x"] + box["width"] <= viewport["width"]


def test_the_toast_stays_in_the_window_when_the_page_is_scrolled_down(open_ui, base_url):
    ui = open_ui(base_url)
    expect(ui.page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    ui.page.locator("#saved-list").scroll_into_view_if_needed()
    ui.page.locator("#typed-submit").click()
    expect(ui.page.locator("#toast")).to_be_in_viewport()


def test_a_failed_save_is_written_in_the_bar_next_to_save_and_once(open_ui, base_url):
    ui = open_ui(base_url)
    expect(ui.page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    refuse_saves(ui.page)
    # no red flag here; with one the red banner keeps its place in the window (tests/e2e/test_ui_save_fail_banner.py)
    typed_report(ui.page, QUIET_REPORT)
    ui.page.locator("#confirm-button").click()
    alert = ui.page.locator("#card-alert")
    expect(alert).to_have_text(HI["save.failed"])
    expect(alert).to_be_in_viewport()
    expect(ui.page.locator("#error-banner")).to_be_hidden()  # it is told once, in the bar
    expect(ui.page.locator("#toast")).to_be_hidden()
    alert_box = alert.bounding_box()
    # Save is not drawn while the save has failed; the retry button stands where Save stood
    save_box = ui.page.locator("#save-retry").bounding_box()
    assert alert_box is not None and save_box is not None
    assert abs(alert_box["y"] - save_box["y"]) < NEXT_TO_SAVE_PX
    expect(ui.page.locator("#record-card")).to_be_visible()
