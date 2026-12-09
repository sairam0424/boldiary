"""The sample picker inside the About sheet in a real browser (lane R75b2). Written and COLLECTED only; the silent
lane never runs it. The muted batch (step 2b) runs it against :3000 under the mute plugin, with the speech engine
ready, and never presses the microphone.

The picker is a collapsed `<details id="about-samples">` in the About dialog: a 48 px summary (`#about-pick`) and,
once opened, one 56 px button per story clip (`#about-sample-<fixture id>`), built from `/api/fixtures` in the
order demo_visit_laxmi, followup_corrected, no_fever. The section is drawn only while the sample button is enabled
(it is disabled without the speech engine), no draft is open and the page is idle. A pick closes the sheet first
(the focus goes back to the trigger) and starts the SAME pipeline as the tile with that clip: the page leaves
idle and the sample pill ("कंप्यूटर से बनी नमूना आवाज़") shows while the sample runs.

What these cases pin: hidden when the sample button is disabled (forced with the page's own DOM, in the same task
as the click that opens the sheet, so the status poll cannot undo it); collapsed on open with the sheet inside the
window and no scroll of its own at 1280x720; expanded, the buttons list the story clips in order with the Hindi and
English texts of the API in full (the Hindi starts "नमूना:", the English "Sample:"); the three buttons are
the same height; every button is at least 48 px high; a
pick closes the sheet, returns the focus, leaves idle and shows the pill; the section stays hidden while a typed
draft is open (no microphone and no sample voice, but the page reads a typed draft back aloud 1.5 s later,
so it is silent ONLY under the mute layer of the muted batch (Chromium with --mute-audio), never in a bare run); with the details open the dialog box stays inside the window (it may
scroll inside itself, it may not leave the window).

Not tested here, on purpose: that a clip's draft matches its label (the muted batch's own gate), the disclosure
marker's look, and the time a sample takes (the waits are generous: the page's own time, not a measurement).

The file name starts with test_ui_ and sorts after test_ui_contract.py: the session browser that `open_ui` starts
keeps Playwright's event loop alive, and an `open_app` test after it fails.
"""

from __future__ import annotations

from typing import Any

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.page_waits import wait_until

pytestmark = pytest.mark.e2e

LAPTOP = (1280, 720)
STORY_IDS = ["demo_visit_laxmi", "followup_corrected", "no_fever"]
ENGINE_WAIT_MS = 30_000
PICKER_WAIT_MS = 10_000
SAMPLE_WAIT_MS = 60_000  # a sample runs through the real engine: the page's own time
DRAFT_WAIT_MS = 30_000
SETTLE_MS = 500
TARGET_PX = 48
# A typed draft is read back aloud by the page 1.5 s later (a clip from /api/tts): run only under the mute layer.
# The BP is missing and "तेज सिर दर्द" is a red sign (as in test_ui_draft_fit.py).
SENTENCE = "लक्ष्मी देवी की आज एनसी जांच की पी एक सौ पचास पाता सौ है तेज सिर दर्द है"
# A typed visit that can be saved: it names the household and the visit type (the report of test_ui_decision_bar.py).
SAVE_SENTENCE = (
    "लक्ष्मी देवी की आज एएनसी जाँच की। बीपी एक सौ पचास बटा सौ है। तेज़ सिरदर्द है और आँखों के आगे धुंधला दिखता है।"
)
SAVE_WAIT_MS = 30_000

OPEN_JS = "document.getElementById('about-sheet').open"
DETAILS_OPEN_JS = "document.getElementById('about-samples').open"
# lane R75d (the same counter as tests/e2e/test_ui_judge_about.py): a swallowed click is missing from the list.
CLICKS_ARM_JS = """() => {
  window.__clicks = [];
  document.body.addEventListener('click', (e) => window.__clicks.push(e.detail));
}"""
PRESSED_HOUSEHOLD = '#household-list button[aria-pressed="true"]'
FOCUS_ID_JS = "document.activeElement ? document.activeElement.id : ''"
SAMPLE_READY_JS = "() => !document.getElementById('sample-button').disabled"
# Disables the sample button and opens the sheet in ONE task: the page's status poll cannot re-enable it in between.
DISABLE_AND_OPEN_JS = """() => {
  document.getElementById('sample-button').disabled = true;
  document.getElementById('about-open').click();
}"""
FIT_JS = """() => {
  const d = document.getElementById('about-sheet');
  const r = d.getBoundingClientRect();
  return {
    scrollHeight: d.scrollHeight, clientHeight: d.clientHeight, modal: d.matches(':modal'),
    left: r.left, right: r.right, top: r.top, bottom: r.bottom, height: r.height,
    viewportWidth: window.innerWidth, viewportHeight: window.innerHeight,
  };
}"""
BUTTONS_JS = """() => [...document.querySelectorAll('#about-samples button')].map((b) => ({
  id: b.id,
  testid: b.getAttribute('data-testid'),
  hindi: b.querySelector('span[lang="hi"]') ? b.querySelector('span[lang="hi"]').textContent.trim() : '',
  gloss: b.querySelector('small.gloss') ? b.querySelector('small.gloss').textContent.trim() : '',
  height: b.getBoundingClientRect().height,
}))"""
FIXTURES_JS = "() => fetch('/api/fixtures').then((r) => r.json())"


def open_ready_page(open_ui: Any, base_url: str) -> Page:
    """The idle page at 1280x720 with the speech engine ready (the sample button is enabled)."""
    page = open_ui(base_url).page
    page.set_viewport_size({"width": LAPTOP[0], "height": LAPTOP[1]})
    wait_until(page, SAMPLE_READY_JS, timeout_ms=ENGINE_WAIT_MS)
    wait_until(page, "document.body.dataset.state === 'idle'", timeout_ms=ENGINE_WAIT_MS)
    return page


def open_sheet(page: Page) -> None:
    page.click("#about-open")
    wait_until(page, OPEN_JS)


def wait_closed(page: Page) -> None:
    wait_until(page, f"!({OPEN_JS})")


def expand_picker(page: Page) -> None:
    expect(page.locator("#about-samples")).to_be_visible(timeout=PICKER_WAIT_MS)
    page.click("#about-pick")
    wait_until(page, DETAILS_OPEN_JS)


def expected_stories(listing: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The story clips the API really lists, in story order (what the picker must show)."""
    by_id = {clip["id"]: clip for clip in listing if clip.get("mode") == "report"}
    return [by_id[story] for story in STORY_IDS if story in by_id]


# ---- hidden and collapsed ----


def test_the_picker_is_hidden_while_the_sample_button_is_disabled(
    open_ui: Any, base_url: str, require_stt: None
) -> None:
    page = open_ready_page(open_ui, base_url)
    page.evaluate(DISABLE_AND_OPEN_JS)
    wait_until(page, OPEN_JS)
    page.wait_for_timeout(SETTLE_MS)
    assert page.locator("#about-sheet").is_visible()
    assert not page.locator("#about-samples").is_visible()
    assert page.evaluate("document.getElementById('about-samples').hidden") is True


def test_with_the_engine_ready_the_picker_is_collapsed_and_the_sheet_fits_the_window(
    open_ui: Any, base_url: str, require_stt: None
) -> None:
    page = open_ready_page(open_ui, base_url)
    open_sheet(page)
    expect(page.locator("#about-samples")).to_be_visible(timeout=PICKER_WAIT_MS)
    expect(page.locator("#about-pick")).to_be_visible()
    assert page.evaluate(DETAILS_OPEN_JS) is False, "the details are collapsed on open"
    assert page.locator("#about-samples button").first.is_hidden(), (
        "no story button while collapsed"
    )
    fit = page.evaluate(FIT_JS)
    assert fit["modal"] is True
    assert fit["scrollHeight"] <= fit["clientHeight"], (
        f"the collapsed sheet scrolls inside itself: {fit}"
    )
    assert fit["top"] >= 0 and fit["bottom"] <= fit["viewportHeight"], fit
    assert fit["left"] >= 0 and fit["right"] <= fit["viewportWidth"], fit


# ---- expanded ----


def test_expanding_lists_the_story_clips_in_order_with_the_texts_of_the_api(
    open_ui: Any, base_url: str, require_stt: None
) -> None:
    page = open_ready_page(open_ui, base_url)
    listing = page.evaluate(FIXTURES_JS)
    expected = expected_stories(listing)
    assert expected, "the API lists at least one of the three story clips"
    open_sheet(page)
    expand_picker(page)
    buttons = page.evaluate(BUTTONS_JS)
    assert [b["id"] for b in buttons] == [f"about-sample-{clip['id']}" for clip in expected]
    for button, clip in zip(buttons, expected, strict=True):
        assert button["testid"] == button["id"]
        assert button["hindi"] == clip["label_hi"]
        assert button["gloss"] == clip["label_en"]
        assert button["hindi"].startswith("नमूना:"), "the sample marker stays on the label"
        assert button["gloss"].startswith("Sample:"), "and on its English gloss"


def test_each_story_button_is_at_least_48_px_high(
    open_ui: Any, base_url: str, require_stt: None
) -> None:
    page = open_ready_page(open_ui, base_url)
    open_sheet(page)
    expand_picker(page)
    heights = {b["id"]: b["height"] for b in page.evaluate(BUTTONS_JS)}
    assert heights, "the picker lists at least one story"
    assert all(h >= TARGET_PX for h in heights.values()), heights


def test_with_the_details_open_the_dialog_box_stays_inside_the_window(
    open_ui: Any, base_url: str, require_stt: None
) -> None:
    page = open_ready_page(open_ui, base_url)
    open_sheet(page)
    expand_picker(page)
    fit = page.evaluate(FIT_JS)
    # The open sheet may scroll inside itself (the judge opened the details), it may not leave the window.
    assert fit["height"] <= fit["viewportHeight"], fit
    assert fit["top"] >= 0 and fit["bottom"] <= fit["viewportHeight"], fit
    assert fit["left"] >= 0 and fit["right"] <= fit["viewportWidth"], fit


def test_the_three_story_buttons_are_the_same_height(
    open_ui: Any, base_url: str, require_stt: None
) -> None:
    page = open_ready_page(open_ui, base_url)
    open_sheet(page)
    expand_picker(page)
    heights = page.evaluate(
        "() => [...document.querySelectorAll('#about-samples button')]"
        ".map((b) => b.getBoundingClientRect().height)"
    )
    assert len(heights) >= 2, heights
    assert max(heights) - min(heights) <= 0.5, heights


# ---- picking ----


@pytest.mark.parametrize("clip_id", STORY_IDS)
def test_picking_a_story_closes_the_sheet_and_the_page_leaves_idle_with_the_sample_pill(
    open_ui: Any, base_url: str, require_stt: None, clip_id: str
) -> None:
    page = open_ready_page(open_ui, base_url)
    open_sheet(page)
    expand_picker(page)
    page.click(f"#about-sample-{clip_id}")
    wait_closed(page)
    assert page.evaluate(FOCUS_ID_JS) == "about-open", "the focus is back on the trigger"
    expect(page.locator("#status")).not_to_have_attribute(
        "data-state", "idle", timeout=SAMPLE_WAIT_MS
    )
    expect(page.locator("#sample-pill")).to_be_visible(timeout=SAMPLE_WAIT_MS)


def test_a_double_click_on_a_story_does_not_click_what_is_under_it(
    open_ui: Any, base_url: str, require_stt: None
) -> None:
    page = open_ready_page(open_ui, base_url)
    open_sheet(page)
    expand_picker(page)
    page.evaluate(CLICKS_ARM_JS)
    page.dblclick(f"#about-sample-{STORY_IDS[0]}")
    wait_closed(page)
    page.wait_for_timeout(SETTLE_MS)
    assert page.evaluate("window.__clicks") == [1], (
        "the second click reached the page under the sheet"
    )
    assert page.locator(PRESSED_HOUSEHOLD).count() == 0


# ---- with a draft ----


def test_the_picker_stays_hidden_while_a_draft_is_open(
    open_ui: Any, base_url: str, require_stt: None
) -> None:
    page = open_ready_page(open_ui, base_url)
    page.locator("#typed-input").fill(SENTENCE)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible(timeout=DRAFT_WAIT_MS)
    page.wait_for_timeout(SETTLE_MS)
    open_sheet(page)
    page.wait_for_timeout(SETTLE_MS)
    assert page.locator("#about-sheet").is_visible()
    assert not page.locator("#about-samples").is_visible()
    assert page.evaluate("document.getElementById('about-samples').hidden") is True


# ---- after a save (lane R75c1) ----


def test_after_a_saved_visit_the_picker_is_still_offered(
    open_ui: Any, base_url: str, require_stt: None
) -> None:
    """The page stays in `saved` after a save and never returns to idle, yet the sample tile works there."""
    page = open_ready_page(open_ui, base_url)
    page.locator("#typed-input").fill(SAVE_SENTENCE)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible(timeout=DRAFT_WAIT_MS)
    page.locator("#confirm-button").click()
    expect(page.locator("#status")).to_have_attribute("data-state", "saved", timeout=SAVE_WAIT_MS)
    open_sheet(page)
    expect(page.locator("#about-samples")).to_be_visible(timeout=PICKER_WAIT_MS)
    assert page.evaluate("document.getElementById('about-samples').hidden") is False
    expand_picker(page)
    listed = page.evaluate(BUTTONS_JS)
    assert [button["id"] for button in listed] == [f"about-sample-{story}" for story in STORY_IDS]
