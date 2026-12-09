"""Dark mode in a real browser (lane R6): light stays the default, one press turns dark on, and nothing moves.

Light is the default for everybody, even for a browser that asks for dark. The worker turns dark on with the
switch at the right end of the top bar (in the title row of a phone, left of the mute icon); the choice is
remembered and the other press turns it off again. Dark changes colour and nothing else: every box on the page
(idle, with a draft, with the BP panel open) is where it was, at the four sizes the programme measures. In dark
the red banner is still red and readable, and every word is at least 4.5 to 1 on what it stands on. The switch
is 48 px, inside the window, clear of the title and the mute icon, reachable with Tab and shows the 3 px ring.

This file was written in lane R6, which was silent (no browser at all): it was collected, not run. It uses no
microphone, no sample voice and no sound, and needs no speech engine (typed flow). The name sorts after
`test_ui_contract.py` for the reason in the neighbours: the session browser that `open_ui` starts keeps
Playwright's event loop alive, and an `open_app` test after it fails.
"""

from __future__ import annotations

import colorsys
import re
from typing import Any

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.colour import contrast
from tests.helpers.page_waits import wait_until

pytestmark = pytest.mark.e2e

HOUSEHOLDS = 6
DRAFT_WAIT_MS = 30_000
SETTLE_MS = 700
# What the neighbours type: a garbled BP and a danger sign, so the red banner, the BP row and its button are all there.
SENTENCE = "लक्ष्मी देवी की आज एनसी जांच की पी एक सौ पचास पाता सौ है तेज सिर दर्द है"
LIGHT_CANVAS = "rgb(243, 245, 242)"
DARK_CANVAS = "rgb(17, 22, 20)"
FOCUS = {"light": "rgb(11, 87, 208)", "dark": "rgb(138, 180, 248)"}
SIZES = [
    pytest.param(1280, 720, id="1280x720"),
    pytest.param(853, 480, id="853x480"),
    pytest.param(390, 844, id="390x844"),
    pytest.param(320, 568, id="320x568"),
]
PHONES = [pytest.param(390, 844, id="390x844"), pytest.param(320, 568, id="320x568")]
STATES = ["idle", "draft", "bp-panel"]
MOVED_PX = 0.5
TARGET_PX = 48
MIN_TEXT_CONTRAST = 4.5
CONTROLS_GAP_PX = 8

# The box of every visible element that has an id (a data-testid is always equal to it), in page coordinates so
# that a scroll changes nothing.
BOXES_JS = """() => {
  const boxes = {};
  for (const el of document.querySelectorAll('[id], [data-testid]')) {
    const style = getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden' || el.closest('[hidden]')) continue;
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) continue;
    boxes[el.id || el.dataset.testid] = [r.left + scrollX, r.top + scrollY, r.width, r.height];
  }
  return { boxes, scrollHeight: document.documentElement.scrollHeight, scrollWidth: document.documentElement.scrollWidth };
}"""
# Every visible element that owns a text node: its text colour and what is behind it (a bottom-up composite of
# the translucent layers up to the first opaque one). An element on a gradient or an image is counted, not judged.
TEXT_JS = """() => {
  const parse = (text) => {
    const m = /rgba?\\(([^)]+)\\)/.exec(text);
    const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number);
    return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 };
  };
  const over = (top, ground) => ({
    r: top.r * top.a + ground.r * (1 - top.a), g: top.g * top.a + ground.g * (1 - top.a),
    b: top.b * top.a + ground.b * (1 - top.a), a: 1,
  });
  const behind = (el) => {
    const layers = [];
    for (let up = el; up; up = up.parentElement) {
      const style = getComputedStyle(up);
      if (style.backgroundImage !== 'none') return null;
      const colour = parse(style.backgroundColor);
      if (colour.a > 0) layers.push(colour);
      if (colour.a >= 0.99) break;
    }
    const base = layers.length && layers.at(-1).a >= 0.99 ? layers.pop() : parse(getComputedStyle(document.body).backgroundColor);
    return layers.reduceRight((ground, layer) => over(layer, ground), base);
  };
  const found = [], skipped = [];
  for (const el of document.body.querySelectorAll('*')) {
    if (el.closest('script, style, canvas, [hidden]')) continue;
    const own = [...el.childNodes].filter((n) => n.nodeType === 3 && n.textContent.trim()).map((n) => n.textContent.trim());
    if (!own.length) continue;
    const style = getComputedStyle(el), r = el.getBoundingClientRect();
    if (style.display === 'none' || style.visibility === 'hidden' || parseFloat(style.opacity) === 0) continue;
    if (r.width <= 2 || r.height <= 2) continue; // drawn for a screen reader only
    const what = (el.id ? '#' + el.id : el.localName + (el.className ? '.' + String(el.className).split(' ')[0] : '')) + ' "' + own[0].slice(0, 24) + '"';
    // A glyph set to transparent and drawn by a mask (the done step's check) is not a word: judge the fill the mask cuts, on what the badge stands on.
    const drawn = parse(style.color).a === 0 && (style.maskImage || style.webkitMaskImage || 'none') !== 'none';
    const ground = behind(drawn ? el.parentElement : el);
    if (!ground) { skipped.push(what); continue; }
    const ink = over(parse(drawn ? style.backgroundColor : style.color), ground);
    found.push({ what, ink: [ink.r, ink.g, ink.b].map(Math.round), ground: [ground.r, ground.g, ground.b].map(Math.round) });
  }
  return { found, skipped };
}"""
HEAD_JS = """() => {
  const head = document.querySelector('#danger-banner .danger-head');
  const save = document.getElementById('confirm-button');
  const words = head.querySelector('strong');
  return { headBackground: getComputedStyle(head).backgroundColor, headWords: getComputedStyle(words).color,
           saveBackground: getComputedStyle(save).backgroundColor, saveLabel: getComputedStyle(save).color };
}"""
TOGGLE_JS = """() => {
  const box = (el) => { const r = el.getBoundingClientRect(); return { left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height }; };
  const toggle = document.getElementById('theme-toggle');
  const name = document.querySelector('#topbar h1 > span');
  const range = document.createRange();
  range.selectNodeContents(name);
  const lines = [...range.getClientRects()].filter((r) => r.width > 1);
  const mute = document.getElementById('mute-toggle');
  const centre = document.elementFromPoint(toggle.getBoundingClientRect().left + toggle.getBoundingClientRect().width / 2,
    toggle.getBoundingClientRect().top + toggle.getBoundingClientRect().height / 2);
  return { toggle: box(toggle), name: lines.map((r) => ({ left: r.left, top: r.top, right: r.right, bottom: r.bottom })),
           mute: mute.getClientRects().length ? box(mute) : null, onTop: toggle.contains(centre),
           window: { width: innerWidth, height: innerHeight } };
}"""
ONE_STOP_JS = """() => { const el = document.activeElement; const s = getComputedStyle(el);
  return { id: el.id, width: s.outlineWidth, style: s.outlineStyle, colour: s.outlineColor }; }"""


# ---- helpers ----


def rgb(text: str) -> tuple[int, int, int]:
    match = re.search(r"rgba?\(([^)]+)\)", text)
    assert match, text
    red, green, blue = (float(part) for part in re.split(r"[ ,/]+", match[1].strip())[:3])
    return round(red), round(green), round(blue)


def open_page(
    open_ui: Any, base_url: str, width: int, height: int, *, empty_day: bool = False
) -> Page:
    """The idle page; `empty_day` answers the list of saved visits empty, whatever other tests saved."""
    page: Page = open_ui(base_url).page
    if empty_day:
        page.route(
            "**/api/visits",
            lambda route: (
                route.fulfill(status=200, content_type="application/json", body="[]")
                if route.request.method == "GET"
                else route.continue_()
            ),
        )
    page.set_viewport_size({"width": width, "height": height})
    if empty_day:
        page.reload()
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    wait_until(page, "document.body.dataset.state !== 'booting'", timeout_ms=30_000)
    try:  # the engine report changes its words once, when the speech engine says what it is; wait for that
        wait_until(
            page,
            "document.getElementById('engine-status').dataset.ready !== 'loading'",
            timeout_ms=10_000,
        )
    except AssertionError:
        pass  # a slow engine: the boxes are compared within a second, which the poll (every 2 s) rarely crosses
    page.wait_for_timeout(SETTLE_MS)
    return page


def open_draft(page: Page) -> None:
    """A typed draft, still: the voice is muted first, so the read-back that follows a draft makes no sound and
    ends by itself (muted), and the page is at rest in `awaiting-confirm` when the boxes are taken."""
    page.locator("#mute-toggle").click()
    expect(page.locator("#mute-toggle")).to_have_attribute("aria-pressed", "true")
    page.locator("#typed-input").fill(SENTENCE)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#danger-banner")).to_be_visible(timeout=DRAFT_WAIT_MS)
    expect(page.locator("#danger-banner")).to_have_attribute("data-level", "red")
    expect(page.locator("#status")).to_have_attribute(
        "data-state", "awaiting-confirm", timeout=DRAFT_WAIT_MS
    )
    expect(page.locator("#toast")).to_be_hidden()
    page.wait_for_timeout(SETTLE_MS)


def reach(page: Page, state: str) -> None:
    if state in ("draft", "bp-panel"):
        open_draft(page)
    if state == "bp-panel":
        page.locator("#bp-fix-open").click()
        expect(page.locator("#numeric-fix")).to_be_visible()
        page.wait_for_timeout(SETTLE_MS)


def theme_of(page: Page) -> str | None:
    value: str | None = page.evaluate("document.documentElement.getAttribute('data-theme')")
    return value


def background_of(page: Page) -> str:
    colour: str = page.evaluate("getComputedStyle(document.body).backgroundColor")
    return colour


def press(page: Page) -> None:
    """A click on the switch that moves nothing: the page is not scrolled to it first."""
    page.locator("#theme-toggle").dispatch_event("click")
    page.wait_for_timeout(300)


def boxes(page: Page) -> dict[str, Any]:
    found: dict[str, Any] = page.evaluate(BOXES_JS)
    return found


def moved(before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    """What is in one set and not the other, and every box that differs by more than half a pixel."""
    one, other = before["boxes"], after["boxes"]
    found = [f"only in one theme: {key}" for key in sorted(one.keys() ^ other.keys())]
    for key in sorted(one.keys() & other.keys()):
        if any(abs(a - b) > MOVED_PX for a, b in zip(one[key], other[key], strict=True)):
            found.append(f"{key}: {one[key]} -> {other[key]}")
    return found


# ---- (1) light is the default, even for a browser that asks for dark ----


def test_a_browser_that_asks_for_dark_still_opens_in_light(open_ui, base_url):
    page = open_ui(base_url).page
    page.emulate_media(color_scheme="dark")
    page.reload()
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    assert page.evaluate("matchMedia('(prefers-color-scheme: dark)').matches") is True, (
        "the browser asks"
    )
    assert theme_of(page) in (None, "light")
    assert background_of(page) == LIGHT_CANVAS
    expect(page.locator("#theme-toggle")).to_have_attribute("aria-pressed", "false")


# ---- (2) one press turns dark on, the choice is kept, the other press turns it off ----


def test_a_press_turns_dark_on_a_reload_keeps_it_and_the_next_press_turns_it_off(open_ui, base_url):
    page = open_ui(base_url).page
    toggle = page.locator("#theme-toggle")
    expect(toggle).to_have_attribute("aria-pressed", "false")
    assert theme_of(page) in (None, "light") and background_of(page) == LIGHT_CANVAS
    toggle.click()
    expect(toggle).to_have_attribute("aria-pressed", "true")
    assert theme_of(page) == "dark" and background_of(page) == DARK_CANVAS
    assert page.evaluate("localStorage.getItem('bd-theme')") == "dark"
    page.reload()
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    assert theme_of(page) == "dark" and background_of(page) == DARK_CANVAS, "dark is kept"
    expect(toggle).to_have_attribute("aria-pressed", "true")
    toggle.click()
    expect(toggle).to_have_attribute("aria-pressed", "false")
    assert theme_of(page) == "light" and background_of(page) == LIGHT_CANVAS
    assert page.evaluate("localStorage.getItem('bd-theme')") == "light"
    page.reload()
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    assert theme_of(page) in (None, "light") and background_of(page) == LIGHT_CANVAS, (
        "light is kept"
    )


def test_dark_is_on_before_the_style_sheet_paints_when_it_was_saved(open_ui, base_url):
    """No flash: a saved dark is on <html> after a reload, and the script that sets it is in the head, before the sheet."""
    page = open_ui(base_url).page
    page.evaluate("localStorage.setItem('bd-theme', 'dark')")
    page.reload()
    assert theme_of(page) == "dark"
    assert page.evaluate("document.querySelector('script[src=\"/static/theme-init.js\"]') !== null")
    order = page.evaluate(
        "[...document.head.children].map((el) => el.getAttribute('src') || el.getAttribute('href') || '')"
    )
    assert order.index("/static/theme-init.js") < order.index("/static/styles.css"), order


# ---- (3) nothing moves ----


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize(("width", "height"), SIZES)
def test_every_box_stays_where_it_was_when_the_theme_changes(
    open_ui, base_url, width, height, state
):
    page = open_page(open_ui, base_url, width, height)
    reach(page, state)
    where = f"{state} at {width}x{height}"
    in_light = boxes(page)
    assert len(in_light["boxes"]) >= 15, f"{where}: too few boxes were collected"
    press(page)
    assert theme_of(page) == "dark", where
    in_dark = boxes(page)
    assert moved(in_light, in_dark) == [], f"{where}: dark moved: {moved(in_light, in_dark)}"
    assert in_dark["scrollHeight"] == in_light["scrollHeight"], (
        f"{where}: the page changed its height"
    )
    assert in_dark["scrollWidth"] == in_light["scrollWidth"], f"{where}: the page changed its width"
    press(page)
    assert theme_of(page) == "light", where
    assert moved(in_light, boxes(page)) == [], f"{where}: light did not come back to where it was"


def test_the_idle_page_stays_within_the_window_in_both_themes(open_ui, base_url):
    for width, height in ((1280, 720), (1440, 900)):
        page = open_page(open_ui, base_url, width, height, empty_day=True)
        for turn in ("light", "dark"):
            if turn == "dark":
                press(page)
            height_now = boxes(page)["scrollHeight"]
            assert height_now <= height, (
                f"{turn} at {width}x{height}: the idle page is {height_now} px tall"
            )


# ---- (4) in dark the red banner is red, and Save and the banner are readable ----


@pytest.mark.parametrize(("width", "height"), [(1280, 720), (390, 844)])
def test_in_dark_the_banner_head_is_red_and_its_words_and_the_save_label_are_readable(
    open_ui, base_url, width, height
):
    page = open_page(open_ui, base_url, width, height)
    open_draft(page)
    expect(page.locator("#confirm-button")).to_be_visible()
    press(page)
    assert theme_of(page) == "dark"
    found = page.evaluate(HEAD_JS)
    red, green, blue = rgb(found["headBackground"])
    hue, _, saturation = colorsys.rgb_to_hls(red / 255, green / 255, blue / 255)
    assert hue * 360 >= 345 or hue * 360 <= 5, (
        f"the banner head is not red: {found['headBackground']}"
    )
    assert saturation >= 0.55, f"the banner head is not saturated: {found['headBackground']}"
    words = contrast(found["headWords"], found["headBackground"])
    assert words >= MIN_TEXT_CONTRAST, f"the head's words are {words:.2f} to 1"
    save = contrast(found["saveLabel"], found["saveBackground"])
    assert save >= MIN_TEXT_CONTRAST, f"the Save label is {save:.2f} to 1"


# ---- (5) in dark every word is readable ----


@pytest.mark.parametrize("state", ["idle", "draft"])
@pytest.mark.parametrize(("width", "height"), [(1280, 720), (390, 844)])
def test_in_dark_every_word_is_at_least_4_5_to_1_on_what_it_stands_on(
    open_ui, base_url, width, height, state
):
    page = open_page(open_ui, base_url, width, height)
    reach(page, state)
    press(page)
    assert theme_of(page) == "dark"
    result = page.evaluate(TEXT_JS)
    assert len(result["found"]) >= 12, f"{state} at {width}x{height}: too few words were judged"
    weak = [
        f"{item['what']} {ratio:.2f}"
        for item in result["found"]
        if (
            ratio := contrast(
                f"rgb({', '.join(map(str, item['ink']))})",
                f"rgb({', '.join(map(str, item['ground']))})",
            )
        )
        < MIN_TEXT_CONTRAST
    ]
    print(
        f"{state} at {width}x{height}: {len(result['found'])} judged, {len(result['skipped'])} skipped (on an image or a gradient)"
    )
    assert weak == [], f"{state} at {width}x{height}: {weak}"


# ---- (6) the switch: 48 px, in the window, clear of the title and the mute icon, reachable, with a ring ----


@pytest.mark.parametrize("state", ["idle", "draft"])
@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_switch_is_48_px_inside_the_window_and_clear_of_the_title_and_the_mute_icon(
    open_ui, base_url, width, height, state
):
    page = open_page(open_ui, base_url, width, height)
    reach(page, state)
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(200)
    found = page.evaluate(TOGGLE_JS)
    toggle, window = found["toggle"], found["window"]
    where = f"{state} at {width}x{height}"
    assert toggle["width"] >= TARGET_PX - MOVED_PX and toggle["height"] >= TARGET_PX - MOVED_PX, (
        where,
        toggle,
    )
    assert 0 <= toggle["left"] and toggle["right"] <= window["width"], (
        f"{where}: out of the window: {toggle}"
    )
    assert 0 <= toggle["top"] and toggle["bottom"] <= window["height"], (
        f"{where}: out of the window: {toggle}"
    )
    assert found["onTop"], f"{where}: something stands over the switch"
    for line in found["name"]:  # the name of the app, "बोल डायरी"
        assert (
            line["right"] <= toggle["left"] - CONTROLS_GAP_PX + MOVED_PX
            or line["bottom"] <= toggle["top"]
            or line["top"] >= toggle["bottom"]
        ), f"{where}: the title and the switch meet: {line} {toggle}"
    mute = found["mute"]
    if mute:
        apart = (
            mute["left"] - toggle["right"]
            if mute["left"] >= toggle["right"]
            else toggle["left"] - mute["right"]
        )
        vertical = min(mute["bottom"], toggle["bottom"]) - max(mute["top"], toggle["top"])
        assert vertical <= 0 or apart >= CONTROLS_GAP_PX - MOVED_PX, (
            f"{where}: the two icons are {apart:.1f} px apart"
        )


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_switch_is_one_of_the_first_stops_of_tab_and_shows_the_3_px_ring(
    open_ui, base_url, width, height, theme
):
    page = open_page(open_ui, base_url, width, height)
    if theme == "dark":
        press(page)
    page.evaluate("document.activeElement.blur(); window.scrollTo(0, 0)")
    stops = []
    for _ in range(3):
        page.keyboard.press("Tab")
        stops.append(page.evaluate(ONE_STOP_JS))
        if stops[-1]["id"] == "theme-toggle":
            break
    reached = [stop["id"] for stop in stops]
    assert "theme-toggle" in reached, f"Tab did not reach the switch in three presses: {reached}"
    ring = stops[-1]
    assert ring["style"] == "solid" and ring["width"] == "3px", ring
    assert ring["colour"] == FOCUS[theme], f"the ring is {ring['colour']} in {theme}"


# ---- (7) the first line of the title does not wrap, even beside two icons ----


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize(("width", "height"), PHONES)
def test_on_a_phone_the_first_line_of_the_title_does_not_wrap_or_touch_the_icons(
    open_ui, base_url, width, height, theme
):
    page = open_page(open_ui, base_url, width, height)
    if theme == "dark":
        press(page)
    found = page.evaluate(TOGGLE_JS)
    tops = {round(line["top"]) for line in found["name"]}
    assert len(tops) == 1, f"the first line of the title is on {len(tops)} lines at {width}px"
    last = max(line["right"] for line in found["name"])
    assert last + CONTROLS_GAP_PX <= found["toggle"]["left"], (
        f"at {width}px the title ends at {last:.0f} px and the switch starts at {found['toggle']['left']:.0f} px"
    )
    assert (
        found["mute"]
        and found["toggle"]["right"] + CONTROLS_GAP_PX - MOVED_PX <= found["mute"]["left"]
    )
