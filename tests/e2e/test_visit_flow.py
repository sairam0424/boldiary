"""The visit loop in a real browser: typed and spoken records, read-back, confirm, correct, mic states.

The typed and mic tests run against the Mac server or the container. The sample tests feed committed
clips through the real speech socket and need the container (`BOLDIARY_URL`).
"""

from __future__ import annotations

import json
import re
import time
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
HOUSEHOLDS = 6
DRAFT_WAIT_MS = 30_000
SAMPLE_WAIT_MS = 60_000
FOLLOW_UP = "record-follow_up_date"
AFTER_DRAFT = re.compile(r"review|readback|awaiting-confirm")
ROWS_JS = """() => Object.fromEntries(
  [...document.querySelectorAll('[data-testid^="record-"]')]
    .filter((el) => el.dataset.testid !== 'record-card')
    .map((el) => [el.id, [el.innerText, el.dataset.value || '', el.dataset.source || ''].join('|')])
)"""
NO_MEDIA_DEVICES_JS = 'Object.defineProperty(navigator, "mediaDevices", {value: undefined});'
BANNER_ORDER_JS = """
(() => {
  const note = () => {
    const banner = document.getElementById('danger-banner');
    const status = document.getElementById('status');
    if (banner && !banner.hidden && window.__bannerAt === undefined)
      window.__bannerAt = performance.now();
    if (status && status.dataset.state === 'readback' && window.__readbackAt === undefined)
      window.__readbackAt = performance.now();
  };
  new MutationObserver(note).observe(document, {subtree: true, attributes: true, childList: true});
})();
"""


def reject_mic_js(name: str) -> str:
    return (
        "Object.defineProperty(navigator.mediaDevices, 'getUserMedia', {value: () => "
        f'Promise.reject(new DOMException("x", "{name}"))}});'
    )


def state(page: Page):
    return page.locator("#status")


def open_page(open_ui, base_url: str, *, path: str = "/", init: str | None = None):
    ui = open_ui(base_url, path, init=init)
    expect(ui.page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    return ui


def select_laxmi(page: Page) -> None:
    page.locator("#household-list li[data-id]", has_text=LAXMI).locator("button").click()


def type_text(page: Page, text: str) -> None:
    page.locator("#typed-input").fill(text)
    page.locator("#typed-submit").click()


def typed_report(page: Page, *, select: bool = True) -> None:
    if select:
        select_laxmi(page)
    type_text(page, REPORT)
    expect(page.locator("#record-card")).to_be_visible()
    expect(state(page)).to_have_attribute("data-state", AFTER_DRAFT)


def rows(page: Page) -> dict[str, str]:
    return page.evaluate(ROWS_JS)


def changed_rows(before: dict[str, str], after: dict[str, str]) -> set[str]:
    return {key for key in before.keys() | after.keys() if before.get(key) != after.get(key)}


def wait_for_starts(page: Page, at_least: int, timeout_s: float = 20) -> None:
    """Polls the spy counter; `wait_for_function` is not used because the page's CSP forbids eval."""
    deadline = time.monotonic() + timeout_s
    while page.evaluate("window.__starts") < at_least:
        assert time.monotonic() < deadline, f"fewer than {at_least} playbacks started"
        time.sleep(0.25)


def saved_count(page: Page) -> int:
    return page.locator('[data-testid="saved-item"]').count()


# ---- typed (Mac server or container) ----


def test_typed_report_reaches_awaiting_confirm(open_ui, base_url):
    ui = open_page(open_ui, base_url)
    typed_report(ui.page)
    expect(state(ui.page)).to_have_attribute(
        "data-state", "awaiting-confirm", timeout=DRAFT_WAIT_MS
    )
    expect(ui.page.locator("#readback-text")).to_contain_text("संकेत")


def test_typed_correction_changes_only_follow_up(open_ui, base_url):
    ui = open_page(open_ui, base_url)
    typed_report(ui.page)
    before = rows(ui.page)
    type_text(ui.page, "नहीं, फ़ॉलो-अप परसों")
    row = ui.page.locator(f"#{FOLLOW_UP}")
    expect(row).to_have_attribute("data-source", "correction")
    assert changed_rows(before, rows(ui.page)) == {FOLLOW_UP}


def test_typed_two_fields_changes_nothing(open_ui, base_url):
    ui = open_page(open_ui, base_url)
    typed_report(ui.page)
    before = rows(ui.page)
    type_text(ui.page, "नहीं बीपी एक सौ तीस और फॉलो अप कल")
    expect(ui.page.locator("#toast")).to_have_text(HI["correct.multi"])
    assert changed_rows(before, rows(ui.page)) == set()


def test_typed_bare_no_asks_which_field(open_ui, base_url):
    ui = open_page(open_ui, base_url)
    typed_report(ui.page)
    type_text(ui.page, "नहीं")
    expect(ui.page.locator("#toast")).to_have_text(HI["correct.unclear"])


def test_typed_confirm_button_saves(open_ui, base_url):
    ui = open_page(open_ui, base_url)
    before = saved_count(ui.page)
    typed_report(ui.page)
    ui.page.locator("#confirm-button").click()
    expect(state(ui.page)).to_have_attribute("data-state", "saved", timeout=DRAFT_WAIT_MS)
    items = ui.page.locator('[data-testid="saved-item"]')
    expect(items).to_have_count(before + 1)
    expect(items.first).to_have_attribute("data-confirmed-via", "button")
    card = ui.page.locator("#household-list li[data-id]", has_text=LAXMI)
    expect(card).to_contain_text(HI["household.done"])


def test_typed_correction_never_removes_danger_banner(open_ui, base_url):
    ui = open_page(open_ui, base_url)
    typed_report(ui.page)
    expect(ui.page.locator("#danger-banner")).to_be_visible()
    type_text(ui.page, "नहीं सिरदर्द नहीं है")
    expect(state(ui.page)).to_have_attribute(
        "data-state", "awaiting-confirm", timeout=DRAFT_WAIT_MS
    )
    expect(ui.page.locator("#danger-banner")).to_be_visible()


def test_typed_mute_skips_playback(open_ui, base_url, spy_audio_js):
    ui = open_page(open_ui, base_url, init=spy_audio_js)
    ui.page.locator("#mute-toggle").click()
    expect(ui.page.locator("#mute-toggle")).to_have_attribute("aria-pressed", "true")
    typed_report(ui.page)
    expect(state(ui.page)).to_have_attribute(
        "data-state", "awaiting-confirm", timeout=DRAFT_WAIT_MS
    )
    assert ui.page.evaluate("window.__starts") == 0


# ---- microphone states ----


def test_mic_denied(open_ui, base_url):
    ui = open_page(open_ui, base_url, init=reject_mic_js("NotAllowedError"))
    ui.page.locator("#mic-button").click()
    expect(ui.page.locator("#error-banner")).to_have_text(HI["mic.denied"])
    expect(state(ui.page)).to_have_attribute("data-state", "mic-blocked")
    expect(ui.page.locator("#typed-input")).to_be_focused()


def test_mic_no_device(open_ui, base_url):
    ui = open_page(open_ui, base_url, init=reject_mic_js("NotFoundError"))
    ui.page.locator("#mic-button").click()
    expect(ui.page.locator("#error-banner")).to_have_text(HI["mic.no_device"])
    expect(state(ui.page)).to_have_attribute("data-state", "mic-blocked")
    expect(ui.page.locator("#typed-input")).to_be_focused()


def test_mic_unavailable_without_media_devices(open_ui, base_url):
    ui = open_page(open_ui, base_url, init=NO_MEDIA_DEVICES_JS)
    expect(ui.page.locator("#mic-button")).to_be_disabled()
    expect(ui.page.locator("#error-banner")).to_have_text(HI["mic.insecure"])
    expect(ui.page.locator("#sample-button")).to_be_enabled()


# ---- sample visit (container only) ----


def open_sample(open_ui, base_url: str, init: str):
    return open_page(open_ui, base_url, path="/?pace=0", init=init)


def play_sample(page: Page) -> None:
    page.locator("#sample-button").click()
    expect(page.locator("#record-card")).to_be_visible(timeout=SAMPLE_WAIT_MS)
    expect(page.locator("#danger-banner")).to_be_visible(timeout=SAMPLE_WAIT_MS)


def test_sample_visit_fills_card_and_banner(open_ui, base_url, require_stt, spy_audio_js):
    ui = open_sample(open_ui, base_url, spy_audio_js)
    play_sample(ui.page)
    expect(ui.page.locator("#transcript")).not_to_be_empty()
    expect(ui.page.locator("#record-bp")).to_have_attribute("data-value", "150/100")
    expect(ui.page.locator("#sample-pill")).to_be_visible()


def test_sample_banner_is_visible_before_readback(open_ui, base_url, require_stt, spy_audio_js):
    ui = open_sample(open_ui, base_url, spy_audio_js + BANNER_ORDER_JS)
    play_sample(ui.page)
    expect(state(ui.page)).to_have_attribute(
        "data-state", re.compile("readback|awaiting-confirm"), timeout=SAMPLE_WAIT_MS
    )
    banner_at, readback_at = ui.page.evaluate("[window.__bannerAt, window.__readbackAt]")
    assert banner_at is not None and readback_at is not None
    assert banner_at <= readback_at


def test_sample_readback_autostarts_and_replays(open_ui, base_url, require_stt, spy_audio_js):
    ui = open_sample(open_ui, base_url, spy_audio_js)
    play_sample(ui.page)
    wait_for_starts(ui.page, 1)
    expect(state(ui.page)).to_have_attribute(
        "data-state", "awaiting-confirm", timeout=SAMPLE_WAIT_MS
    )
    first = ui.page.evaluate("window.__starts")
    ui.page.locator("#readback-play").click()
    wait_for_starts(ui.page, first + 1)


def test_sample_correct_changes_only_follow_up(open_ui, base_url, require_stt, spy_audio_js):
    ui = open_sample(open_ui, base_url, spy_audio_js)
    play_sample(ui.page)
    before = rows(ui.page)
    ui.page.locator("#sample-correct-button").click()
    expect(ui.page.locator(f"#{FOLLOW_UP}")).to_have_attribute(
        "data-source", "correction", timeout=SAMPLE_WAIT_MS
    )
    assert changed_rows(before, rows(ui.page)) == {FOLLOW_UP}
    expect(ui.page.locator("#danger-banner")).to_be_visible()


def test_sample_confirm_saves_by_voice(open_ui, base_url, require_stt, spy_audio_js):
    ui = open_sample(open_ui, base_url, spy_audio_js)
    before = saved_count(ui.page)
    play_sample(ui.page)
    ui.page.locator("#sample-confirm-button").click()
    expect(state(ui.page)).to_have_attribute("data-state", "saved", timeout=SAMPLE_WAIT_MS)
    items = ui.page.locator('[data-testid="saved-item"]')
    expect(items).to_have_count(before + 1)
    expect(items.first).to_have_attribute("data-confirmed-via", "voice")


@pytest.mark.parametrize("how", ["button", "escape"])
def test_stop_ends_readback(open_ui, base_url, require_stt, spy_audio_js, how):
    ui = open_sample(open_ui, base_url, spy_audio_js)
    play_sample(ui.page)
    expect(state(ui.page)).to_have_attribute("data-state", "readback", timeout=SAMPLE_WAIT_MS)
    wait_for_starts(ui.page, 1)  # the clip is fetched and decoded: a stop now reaches the audio
    if how == "button":
        ui.page.locator("#stop-button").click()
    else:
        ui.page.keyboard.press("Escape")
    expect(state(ui.page)).to_have_attribute("data-state", "awaiting-confirm", timeout=1000)
    assert ui.page.evaluate("window.__stops") >= 1


def test_sample_works_without_media_devices(open_ui, base_url, require_stt, spy_audio_js):
    ui = open_sample(open_ui, base_url, spy_audio_js + NO_MEDIA_DEVICES_JS)
    play_sample(ui.page)
