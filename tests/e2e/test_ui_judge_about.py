"""The About sheet in a real browser (lane R7P1: R7-4c). Written and COLLECTED only; the silent lane never runs it.

The trigger is a 48 px icon button at the end of the top bar from 840 px up (not drawn below it). It opens a native
`<dialog>` through `showModal()`: the heading takes the focus, the sheet fits a 1280x720 window with no scroll of
its own, and it closes by the close button, by Esc and by a click on the dimmed area outside its box, each time
giving the focus back to the trigger. A click on the sheet's own padding (inside its box, outside every child) is a
click on the dialog element itself and must NOT close it. The three rows reuse existing Hindi and each carries an
English gloss.

The probe is checked tolerantly, because the page records what really happens and what Chromium reports for a
request that the page's own policy refuses is only known after the first muted batch: the blocked line starts with
the Hindi `about.blocked` and names `connect-src`; the attempt shows up in AT LEAST ONE of three independent places
(a non-local `request` or `requestfailed` event, a console message naming the host or the Content Security Policy,
or the result line saying blocked) and EVERY non-local request that does appear names the host
offline-check.invalid; there are one to three console errors, each naming that host or the Content Security
Policy; no page error; and no response from that host ever arrived. The result line reads at least 4.5:1 on the
sheet in both themes.

Not tested here, on purpose: Esc during a read-back does not stop it (tests/js/app-about-wiring.test.mjs covers it
with the real app.js), and the sample picker (its own file).

The file name starts with test_ui_ and sorts after test_ui_contract.py: the session browser that `open_ui` starts
keeps Playwright's event loop alive, and an `open_app` test after it fails.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.colour import contrast
from tests.helpers.page_waits import wait_until

pytestmark = pytest.mark.e2e

HI = json.loads(
    (Path(__file__).resolve().parents[2] / "app/static/i18n/hi.json").read_text(encoding="utf-8")
)
PROBE_HOST = "offline-check.invalid"
LOCAL_HOSTS = {"localhost", "127.0.0.1"}
NET_SCHEMES = {"http", "https", "ws", "wss"}
SETTLE_MS = 500
OPEN_SETTLE_MS = (
    500  # longer than the 400 ms after which a click on the backdrop may close the sheet
)
RESULT_TIMEOUT_MS = 5000  # far above the 800 ms wait of the probe itself
TRIGGER_PX = 48
SIZE_TOLERANCE_PX = 0.5
PADDING_PROBE_PX = 8  # inside the 2 px border and the 24 px padding, outside every child
MIN_TEXT_CONTRAST = 4.5
MAX_PROBE_CONSOLE_ERRORS = 3
DEVANAGARI = re.compile("[ऀ-ॿ]")
LAPTOP = (1280, 720)
TRIGGER_SIZES = [
    pytest.param(1280, 720, id="1280x720"),
    pytest.param(1100, 800, id="1100x800"),
    pytest.param(853, 480, id="853x480"),
]
NO_TRIGGER_SIZES = [
    pytest.param(700, 900, id="700x900"),
    pytest.param(600, 900, id="600x900"),
    pytest.param(390, 844, id="390x844"),
]
CLOSERS = [
    pytest.param("button", id="close-button"),
    pytest.param("escape", id="escape"),
    pytest.param("backdrop", id="click-outside"),
]
THEMES = [pytest.param("light", id="light"), pytest.param("dark", id="dark")]
ROW_KEYS = ["demo.chip", "privacy.note", "disclaimer.prototype"]

OPEN_JS = "document.getElementById('about-sheet').open"
FOCUS_ID_JS = "document.activeElement ? document.activeElement.id : ''"
RECT_JS = """() => {
  const r = document.getElementById('about-sheet').getBoundingClientRect();
  return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width, height: r.height };
}"""
FIT_JS = """() => {
  const d = document.getElementById('about-sheet');
  const r = d.getBoundingClientRect();
  return {
    scrollHeight: d.scrollHeight, clientHeight: d.clientHeight, modal: d.matches(':modal'),
    left: r.left, right: r.right, top: r.top, bottom: r.bottom,
    viewportWidth: window.innerWidth, viewportHeight: window.innerHeight,
  };
}"""
HIT_JS = """([x, y]) => {
  const el = document.elementFromPoint(x, y);
  return el ? el.id : '';
}"""
ROWS_JS = """() => [...document.querySelectorAll('#about-sheet .about-row')].map((row) => {
  const gloss = row.querySelector('small.gloss');
  return {
    hindi: row.querySelector('p').textContent.trim(),
    gloss: gloss ? gloss.textContent.trim() : '',
    lang: gloss ? gloss.getAttribute('lang') : '',
  };
})"""
RESULT_TEXT_JS = "document.getElementById('about-result').textContent.trim()"
# A typed visit with a red sign (the report of test_ui_decision_bar.py); the page reads a typed draft back aloud 1.5 s later (a clip from /api/tts),
# so this file runs only under the mute layer of the muted batch (Chromium with --mute-audio).
DANGER_SENTENCE = (
    "लक्ष्मी देवी की आज एएनसी जाँच की। बीपी एक सौ पचास बटा सौ है। तेज़ सिरदर्द है और आँखों के आगे धुंधला दिखता है।"
)
DRAFT_WAIT_MS = 30_000
# The page behind the modal sheet is inert, so the draft is sent by the page's own button in one task.
SUBMIT_TYPED_JS = """(text) => {
  document.getElementById('typed-input').value = text;
  document.getElementById('typed-submit').click();
}"""
BANNER_HIT_JS = """() => {
  const banner = document.getElementById('danger-banner');
  const r = banner.getBoundingClientRect();
  const hit = document.elementFromPoint(r.left + r.width / 2, r.top + Math.min(r.height / 2, 24));
  return {
    modal: document.querySelector('dialog:modal') !== null,
    hidden: banner.hidden,
    covered: !banner.contains(hit),
    inWindow: r.bottom > 0 && r.top < window.innerHeight,
  };
}"""
RESULT_FILLED_JS = "document.getElementById('about-result').textContent.trim() !== ''"
# The ink of the result line and the first background that is not see-through on the way up to the page.
RESULT_COLOURS_JS = r"""() => {
  const line = document.getElementById('about-result');
  const ink = getComputedStyle(line).color;
  let ground = null;
  for (let el = line; el && !ground; el = el.parentElement) {
    const bg = getComputedStyle(el).backgroundColor;
    const alpha = (/,\s*([\d.]+)\)$/.exec(bg) || [null, '1'])[1];
    if (bg !== 'transparent' && Number(alpha) > 0) ground = bg;
  }
  const gloss = line.querySelector('small.gloss');
  return { ink, glossInk: gloss ? getComputedStyle(gloss).color : '', ground };
}"""


# lane R75d: a double click is proved by what REACHES the page. The counter listens on the body in the bubble phase;
# the swallower stops the second click in the capture phase of the document, so a swallowed click is missing here.
CLICKS_ARM_JS = """() => {
  window.__clicks = [];
  document.body.addEventListener('click', (e) => window.__clicks.push(e.detail));
}"""
CLICKS_JS = "window.__clicks"
PRESSED_HOUSEHOLD = '#household-list button[aria-pressed="true"]'


def open_page(
    open_ui: Any, base_url: str, width: int, height: int, *, theme: str | None = None
) -> Any:
    """The idle page at a window size; with `theme` it reloads once with that theme saved (bd-theme)."""
    ui = open_ui(base_url)
    if theme:
        ui.page.evaluate("(theme) => localStorage.setItem('bd-theme', theme)", theme)
        ui.page.reload()
    ui.page.set_viewport_size({"width": width, "height": height})
    ui.page.wait_for_timeout(SETTLE_MS)
    return ui


def open_sheet(page: Page) -> None:
    page.click("#about-open")
    wait_until(page, OPEN_JS)


def wait_closed(page: Page) -> None:
    wait_until(page, f"!({OPEN_JS})")


def arm_click_counter(page: Page) -> None:
    page.evaluate(CLICKS_ARM_JS)


def settled_clicks(page: Page) -> list[int]:
    """Waits for the sheet to close and the swallow window to pass, then returns the `detail` of every click seen."""
    wait_closed(page)
    page.wait_for_timeout(SETTLE_MS)
    return page.evaluate(CLICKS_JS)


def probe_evidence(
    outbound: list[str], console_messages: list[str], line: str, kind: str | None
) -> dict[str, bool]:
    """The three places where the refused request can show up (see the probe test's docstring)."""
    return {
        "request-event": bool(outbound),
        "console-message": any(
            PROBE_HOST in text or "Content Security Policy" in text or "ERR_BLOCKED_BY_CSP" in text
            for text in console_messages
        ),
        "result-line": kind == "blocked" and line.startswith(HI["about.blocked"].strip()),
    }


def is_non_local(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme in NET_SCHEMES and parts.hostname not in LOCAL_HOSTS


# ---- the trigger ----


@pytest.mark.parametrize(("width", "height"), TRIGGER_SIZES)
def test_the_trigger_is_visible_48_px_square_and_inside_the_window(
    open_ui: Any, base_url: str, width: int, height: int
) -> None:
    page = open_page(open_ui, base_url, width, height).page
    trigger = page.locator("#about-open")
    assert trigger.is_visible()
    box = trigger.bounding_box()
    assert box is not None
    assert abs(box["width"] - TRIGGER_PX) <= SIZE_TOLERANCE_PX, box
    assert abs(box["height"] - TRIGGER_PX) <= SIZE_TOLERANCE_PX, box
    assert box["x"] >= 0 and box["x"] + box["width"] <= width, box
    assert box["y"] >= 0 and box["y"] + box["height"] <= height, box


@pytest.mark.parametrize(("width", "height"), NO_TRIGGER_SIZES)
def test_the_trigger_is_not_drawn_below_840_px(
    open_ui: Any, base_url: str, width: int, height: int
) -> None:
    page = open_page(open_ui, base_url, width, height).page
    assert not page.locator("#about-open").is_visible()
    assert (
        page.evaluate("getComputedStyle(document.getElementById('about-open')).display") == "none"
    )
    assert page.locator("#about-open").bounding_box() is None


# ---- the sheet: closed on load, open, fitting, closing ----


def test_the_sheet_is_not_there_on_load(open_ui: Any, base_url: str) -> None:
    page = open_page(open_ui, base_url, *LAPTOP).page
    assert page.evaluate(OPEN_JS) is False
    assert not page.locator("#about-sheet").is_visible()
    assert (
        page.evaluate("getComputedStyle(document.getElementById('about-sheet')).display") == "none"
    )


def test_the_trigger_opens_the_sheet_with_the_focus_on_its_heading_and_it_fits_the_window(
    open_ui: Any, base_url: str
) -> None:
    page = open_page(open_ui, base_url, *LAPTOP).page
    open_sheet(page)
    assert page.locator("#about-sheet").is_visible()
    assert page.evaluate(FOCUS_ID_JS) == "about-title"
    fit = page.evaluate(FIT_JS)
    assert fit["modal"] is True, "the sheet is shown with showModal(), not as a plain box"
    assert fit["scrollHeight"] <= fit["clientHeight"], f"the sheet scrolls inside itself: {fit}"
    assert fit["left"] >= 0 and fit["right"] <= fit["viewportWidth"], fit
    assert fit["top"] >= 0 and fit["bottom"] <= fit["viewportHeight"], fit


@pytest.mark.parametrize("how", CLOSERS)
def test_the_sheet_closes_and_the_focus_returns_to_the_trigger(
    open_ui: Any, base_url: str, how: str
) -> None:
    page = open_page(open_ui, base_url, *LAPTOP).page
    open_sheet(page)
    if how == "button":
        page.click("#about-close")
    elif how == "escape":
        page.keyboard.press("Escape")
    else:
        page.wait_for_timeout(
            OPEN_SETTLE_MS
        )  # a backdrop click in the first 400 ms is ignored (lane R74d2)
        rect = page.evaluate(RECT_JS)
        page.mouse.click(rect["left"] / 2, rect["top"] + rect["height"] / 2)
    wait_closed(page)
    assert not page.locator("#about-sheet").is_visible()
    wait_until(page, f"({FOCUS_ID_JS}) === 'about-open'")


def test_a_click_on_the_padding_inside_the_box_does_not_close_the_sheet(
    open_ui: Any, base_url: str
) -> None:
    page = open_page(open_ui, base_url, *LAPTOP).page
    open_sheet(page)
    rect = page.evaluate(RECT_JS)
    point = [rect["left"] + PADDING_PROBE_PX, rect["top"] + rect["height"] / 2]
    assert page.evaluate(HIT_JS, point) == "about-sheet", "the point must be on the dialog itself"
    page.mouse.click(*point)
    page.wait_for_timeout(SETTLE_MS)
    assert page.evaluate(OPEN_JS) is True


def test_the_three_rows_carry_the_existing_hindi_each_with_an_english_gloss(
    open_ui: Any, base_url: str
) -> None:
    page = open_page(open_ui, base_url, *LAPTOP).page
    open_sheet(page)
    rows = page.evaluate(ROWS_JS)
    assert [row["hindi"] for row in rows] == [HI[key].strip() for key in ROW_KEYS]
    for row in rows:
        assert row["gloss"], row
        assert row["lang"] == "en", row
        assert DEVANAGARI.search(row["gloss"]) is None, row
    assert page.locator("#about-sheet .about-row").count() == len(ROW_KEYS)
    assert all(
        page.locator("#about-sheet .about-row").nth(i).is_visible() for i in range(len(ROW_KEYS))
    )


# ---- the probe ----


def test_the_probe_shows_the_blocked_line_and_every_request_it_sends_names_the_test_host(
    open_ui: Any, base_url: str
) -> None:
    """The probe's attempt is evidenced from the browser's side: a request event or a console message.

    The places where it can show up are a non-local `request` or `requestfailed` event, a console message naming
    the probe host or 'Content Security Policy' or 'ERR_BLOCKED_BY_CSP', and the result line saying blocked. The
    result line is the page's own claim, not evidence of what the browser did: it is printed, but only the first two
    count, and at least one of them is required. What Chromium emits for a fetch that the page's own `connect-src`
    refuses is unverified (it may refuse before the network layer and send no request event at all), so no single
    browser-side path is demanded here. The first muted batch records which paths Chromium really takes: the test
    prints one `probe_evidence_paths {...}` line (run the file with `-rP`, because pytest hides the output of a
    passing test) and the operator copies it into RESULTS.md; the rule is then tightened to the paths that were
    seen. Every other pin is kept: every
    non-local request that does appear goes to the probe host only, one to three console errors each naming the host
    or the policy, no page error, no response from that host, and the blocked line text.
    """
    ui = open_page(open_ui, base_url, *LAPTOP)
    page = ui.page
    attempted: list[str] = []
    failed: list[str] = []
    responded: list[str] = []
    page_errors: list[str] = []
    console_messages: list[str] = []
    page.on("console", lambda message: console_messages.append(message.text))
    page.on("request", lambda request: attempted.append(request.url))
    page.on("requestfailed", lambda request: failed.append(request.url))
    page.on("response", lambda response: responded.append(response.url))
    page.on("pageerror", lambda error: page_errors.append(str(error)))
    errors_before = len(ui.console_errors)
    open_sheet(page)
    page.click("#about-probe")
    wait_until(page, RESULT_FILLED_JS, timeout_ms=RESULT_TIMEOUT_MS)
    line = page.evaluate(RESULT_TEXT_JS)
    assert line.startswith(HI["about.blocked"].strip()), line
    assert "connect-src" in line, line
    assert HI["about.blocked_gloss"] in line, line
    gloss = page.locator("#about-result small.gloss[lang='en']")
    assert gloss.count() == 1, "the result line has exactly one English line"
    assert gloss.inner_text().strip() == HI["about.blocked_gloss"]
    assert page.locator("#about-result").get_attribute("data-kind") == "blocked"
    assert page.locator("#about-probe").is_enabled(), "the button is usable again"
    assert page.evaluate(OPEN_JS) is True, "the sheet stays open after the probe"
    outbound = [url for url in [*attempted, *failed] if is_non_local(url)]
    seen = probe_evidence(
        outbound, console_messages, line, page.locator("#about-result").get_attribute("data-kind")
    )
    print(f"probe_evidence_paths {json.dumps(seen)}")
    assert seen["request-event"] or seen["console-message"], seen
    hosts = {urlsplit(url).hostname for url in outbound}
    assert hosts <= {PROBE_HOST}, f"a request went to another host: {sorted(map(str, hosts))}"
    recorded = {urlsplit(url).hostname for url in ui.external}
    assert recorded <= {PROBE_HOST}, f"the page's own record has another host: {recorded}"
    assert not [url for url in responded if urlsplit(url).hostname == PROBE_HOST], (
        "a response from the test host arrived"
    )
    assert page_errors == [], "the refused request raised an uncaught error"
    probe_errors = ui.console_errors[errors_before:]
    assert 1 <= len(probe_errors) <= MAX_PROBE_CONSOLE_ERRORS, probe_errors
    for message in probe_errors:
        assert (
            PROBE_HOST in message
            or "Content Security Policy" in message
            or "ERR_BLOCKED_BY_CSP" in message
        ), message


@pytest.mark.parametrize("theme", THEMES)
def test_the_result_line_reads_at_least_4_5_to_1_in_both_themes(
    open_ui: Any, base_url: str, theme: str
) -> None:
    page = open_page(open_ui, base_url, *LAPTOP, theme=theme).page
    shown = page.evaluate("document.documentElement.getAttribute('data-theme')")
    assert (shown == "dark") is (theme == "dark"), (
        f"the saved theme {theme} was not applied: {shown}"
    )
    open_sheet(page)
    page.click("#about-probe")
    wait_until(page, RESULT_FILLED_JS, timeout_ms=RESULT_TIMEOUT_MS)
    colours = page.evaluate(RESULT_COLOURS_JS)
    assert colours["ground"], "no background found behind the result line"
    assert colours["glossInk"], "the result line has no English line"
    gloss_ratio = contrast(colours["glossInk"], colours["ground"])
    assert gloss_ratio >= MIN_TEXT_CONTRAST, (
        f"{theme}: the English line {colours['glossInk']} on {colours['ground']} is {gloss_ratio:.2f}:1"
    )
    ratio = contrast(colours["ink"], colours["ground"])
    assert ratio >= MIN_TEXT_CONTRAST, (
        f"{theme}: {colours['ink']} on {colours['ground']} is {ratio:.2f}:1"
    )


# ---- lane R74d2: the double click, the drag and the focus of the probe button ----


def test_a_double_click_on_the_trigger_leaves_the_sheet_open(open_ui: Any, base_url: str) -> None:
    page = open_page(open_ui, base_url, *LAPTOP).page
    page.dblclick("#about-open")
    wait_until(page, OPEN_JS)
    page.wait_for_timeout(SETTLE_MS)
    assert page.evaluate(OPEN_JS) is True, "the second click of a double click hit the backdrop"


def test_a_press_inside_the_sheet_released_on_the_backdrop_leaves_it_open(
    open_ui: Any, base_url: str
) -> None:
    page = open_page(open_ui, base_url, *LAPTOP).page
    open_sheet(page)
    page.wait_for_timeout(OPEN_SETTLE_MS)  # the time rule must not be what keeps the sheet open
    rect = page.evaluate(RECT_JS)
    title = page.locator("#about-title").bounding_box()
    assert title is not None
    page.mouse.move(title["x"] + title["width"] / 2, title["y"] + title["height"] / 2)
    page.mouse.down()
    page.mouse.move(rect["left"] / 2, rect["top"] + rect["height"] / 2, steps=5)
    page.mouse.up()
    page.wait_for_timeout(SETTLE_MS)
    assert page.evaluate(OPEN_JS) is True, "a drag that ended on the backdrop closed the sheet"


def test_after_the_probe_the_focus_is_back_on_the_probe_button(open_ui: Any, base_url: str) -> None:
    page = open_page(open_ui, base_url, *LAPTOP).page
    open_sheet(page)
    page.click("#about-probe")
    wait_until(page, RESULT_FILLED_JS, timeout_ms=RESULT_TIMEOUT_MS)
    wait_until(page, f"({FOCUS_ID_JS}) === 'about-probe'")
    assert page.evaluate("document.getElementById('about-probe').disabled") is False


# ---- a draft behind the sheet (lane R75c1) ----


def test_a_danger_draft_that_arrives_while_the_sheet_is_open_closes_it_and_the_banner_is_not_under_the_backdrop(
    open_ui: Any, base_url: str
) -> None:
    page = open_page(open_ui, base_url, *LAPTOP).page
    open_sheet(page)
    page.evaluate(SUBMIT_TYPED_JS, DANGER_SENTENCE)
    wait_closed(page)
    expect(page.locator("#danger-banner")).to_be_visible(timeout=DRAFT_WAIT_MS)
    page.wait_for_timeout(SETTLE_MS)
    assert page.evaluate(FOCUS_ID_JS) == "record-heading", (
        "the focus is on the new record, not handed back to the About trigger by the late close event"
    )
    seen = page.evaluate(BANNER_HIT_JS)
    assert seen["modal"] is False, "no modal sheet is left over the banner"
    assert seen["hidden"] is False
    assert seen["inWindow"] is True, "the red banner is inside the window"
    assert seen["covered"] is False, "nothing (no backdrop, no sheet) covers the banner"


# ---- lane R75c2: the second click of a double tap, and the result line in view ----

SHORT_SCREEN = (853, 480)
SHEET_BORDER_PX = 2
RECTS_JS = """() => {
  const box = (id) => document.getElementById(id).getBoundingClientRect();
  const [sheet, result] = [box('about-sheet'), box('about-result')];
  return {
    sheet: { top: sheet.top, bottom: sheet.bottom },
    result: { top: result.top, bottom: result.bottom },
    viewportHeight: window.innerHeight,
  };
}"""


def test_a_double_click_on_the_close_button_does_not_click_what_is_under_it(
    open_ui: Any, base_url: str
) -> None:
    page = open_page(open_ui, base_url, *LAPTOP).page
    open_sheet(page)
    arm_click_counter(page)
    page.dblclick("#about-close")
    assert settled_clicks(page) == [1], (
        "the second click of the double click reached the page under the sheet"
    )
    assert page.locator(PRESSED_HOUSEHOLD).count() == 0
    expect(page.locator("#status")).to_have_attribute("data-state", "idle")


def test_a_double_click_on_the_backdrop_does_not_click_what_is_under_it(
    open_ui: Any, base_url: str
) -> None:
    page = open_page(open_ui, base_url, *LAPTOP).page
    open_sheet(page)
    page.wait_for_timeout(OPEN_SETTLE_MS)  # the first click must be one that closes the sheet
    rect = page.evaluate(RECT_JS)
    arm_click_counter(page)
    page.mouse.dblclick(rect["left"] / 2, rect["top"] + rect["height"] / 2)
    assert settled_clicks(page) == [1], (
        "the second click of the double click reached the page under the sheet"
    )
    assert page.locator(PRESSED_HOUSEHOLD).count() == 0
    expect(page.locator("#status")).to_have_attribute("data-state", "idle")


def test_after_the_probe_the_result_line_is_inside_the_visible_box_of_the_sheet_at_853x480(
    open_ui: Any, base_url: str
) -> None:
    page = open_page(open_ui, base_url, *SHORT_SCREEN).page
    open_sheet(page)
    page.click("#about-probe")
    wait_until(page, RESULT_FILLED_JS, timeout_ms=RESULT_TIMEOUT_MS)
    page.wait_for_timeout(SETTLE_MS)
    rects = page.evaluate(RECTS_JS)
    sheet, result = rects["sheet"], rects["result"]
    slack = SIZE_TOLERANCE_PX
    assert result["top"] >= sheet["top"] + SHEET_BORDER_PX - slack, rects
    assert result["bottom"] <= sheet["bottom"] - SHEET_BORDER_PX + slack, rects
    assert result["bottom"] <= rects["viewportHeight"] + slack, rects
