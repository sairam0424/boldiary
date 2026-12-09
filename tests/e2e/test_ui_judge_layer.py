"""The judge layer in a real browser (lane R7, tier P0): the step strip, the saved list's place, the try-it tile.

`app/static/judge.css` is a thin second sheet that loads after `styles.css`. It adds the four-step strip
(Speak, Check, Change, Save) in two places, drawn from 1100 px up; it moves nothing that was on the page; the
saved records stand above the status band; and the sample-voice tile looks like the path that always works.

This file was written in lane R7, which was silent (no browser at all): it was collected, not run. It uses no
microphone, no sample voice and no sound (typed flow, the voice muted first) and needs no speech engine. The
name sorts after `test_ui_contract.py` for the reason in the neighbours: the session browser that `open_ui`
starts keeps Playwright's event loop alive, and an `open_app` test after it fails.

"Judge.css off" below means the link is disabled and the two strips are taken out of the page: with the sheet
off a bare `<ol>` is a list that would push the top bar around, and what is asked is that the SHEET moves no
box of the page, not that a list without a sheet is pretty.
"""

from __future__ import annotations

import colorsys
import json
import os
import re
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.request import urlopen

import pytest
from playwright.sync_api import Page, expect

from tests.helpers.colour import contrast
from tests.helpers.page_waits import wait_until

pytestmark = pytest.mark.e2e

REPO = Path(__file__).resolve().parents[2]
HI = json.loads((REPO / "app/static/i18n/hi.json").read_text(encoding="utf-8"))
HOUSEHOLDS = 6
DRAFT_WAIT_MS = 30_000
SETTLE_MS = 700
PRIVATE_APP_WAIT_S = 60
LAXMI = "लक्ष्मी देवी"
# What the neighbours type: a garbled BP and a danger sign, so the red banner, the BP row and its button are all there.
DANGER_SENTENCE = "लक्ष्मी देवी की आज एनसी जांच की पी एक सौ पचास पाता सौ है तेज सिर दर्द है"
QUIET_REPORT = "लक्ष्मी देवी की आज एएनसी जाँच की।"
WIDE = [
    pytest.param(1100, 720, id="1100x720"),
    pytest.param(1280, 720, id="1280x720"),
    pytest.param(1366, 768, id="1366x768"),
    pytest.param(1440, 900, id="1440x900"),
]
NARROW = [
    pytest.param(1099, 720, id="1099x720"),
    pytest.param(853, 480, id="853x480"),
    pytest.param(390, 844, id="390x844"),
    pytest.param(320, 568, id="320x568"),
]
THEMES = ["light", "dark"]
MOVED_PX = 0.5
CLEAR_PX = 24  # the strip keeps this far from the title block and from the switch
SHORT_WINDOW_PX = 860  # a window at most this tall has the 48 px top bar (and the title on one row)
CURRENT_LABEL_CONTRAST = 7.0
LATER_LABEL_CONTRAST = 4.5
NUMBER_ON_FILL_CONTRAST = 4.5
# The 13 states of the page (machine.js) and which are "a draft is being checked".
STATES = [
    "booting", "idle", "listening", "thinking", "review", "readback", "awaiting-confirm",
    "correcting", "reconnecting", "saved", "error", "mic-blocked", "no-speech",
]  # fmt: skip
CHECKING = {"review", "readback", "awaiting-confirm", "correcting"}
# The box of every visible element that has an id (a data-testid is always equal to it), in page coordinates.
BOXES_JS = """() => {
  const boxes = {};
  for (const el of document.querySelectorAll('[id], [data-testid]')) {
    const style = getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden' || el.closest('[hidden]')) continue;
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) continue;
    boxes[el.id || el.dataset.testid] = [r.left + scrollX, r.top + scrollY, r.width, r.height];
  }
  return { boxes, scrollHeight: document.documentElement.scrollHeight };
}"""
# The sheet off: the link disabled, the two strips and the About trigger taken out (see the module docstring).
SHEET_OFF_JS = """() => {
  document.querySelector('link[href="/static/judge.css"]').disabled = true;
  document.querySelectorAll('.steps, #about-open').forEach((strip) => strip.remove());
}"""
# The left margin the About trigger keeps from the switch, as the page computes it (read with the sheet on).
ABOUT_MARGIN_JS = "parseFloat(getComputedStyle(document.getElementById('about-open')).marginLeft)"
ABOUT_PX = 48  # the About trigger is a 48 px square (--target)
# Below 840 px the trigger is not drawn and nothing may move at all. Each wide size of the test below is paired with
# one narrower size that its idle case also checks, so the number of collected cases of this file does not change.
BELOW_TRIGGER_SIZES = {1100: (839, 720), 1280: (700, 900), 1366: (600, 900), 1440: (390, 844)}
# What the colour tokens are in the theme that is on (a probe through the style object, which the policy allows).
TOKENS_JS = """(names) => {
  const probe = document.createElement('i');
  document.body.append(probe);
  const found = {};
  for (const name of names) { probe.style.color = 'var(' + name + ')'; found[name] = getComputedStyle(probe).color; }
  probe.remove();
  return found;
}"""
# One strip as the eye sees it: its box, what it is made of, and for each of its four steps the look.
STRIP_JS = """(id) => {
  const ol = document.getElementById(id);
  const box = (el) => { const r = el.getBoundingClientRect(); return { left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height }; };
  const style = getComputedStyle(ol);
  const range = (el) => { const r = document.createRange(); r.selectNodeContents(el); return [...r.getClientRects()].filter((b) => b.width > 1).map((b) => ({ left: b.left, top: b.top, right: b.right, bottom: b.bottom })); };
  const items = [...ol.children].map((li) => {
    const n = li.querySelector('.n'), label = li.children[1], gloss = li.querySelector('.gloss');
    const ns = getComputedStyle(n), ls = getComputedStyle(label), gs = getComputedStyle(gloss);
    return { number: n.textContent, background: ns.backgroundColor, border: ns.borderTopColor, numberColour: ns.color,
             mask: ns.maskImage || ns.webkitMaskImage || 'none', label: ls.color, weight: ls.fontWeight, size: ls.fontSize,
             gloss: gs.color, glossSize: gs.fontSize, circle: box(n), text: range(label), box: box(li) };
  });
  return { display: style.display, visibility: style.visibility, box: box(ol), items };
}"""
HEADER_JS = """() => {
  const box = (el) => { const r = el.getBoundingClientRect(); return { left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height }; };
  const name = document.querySelector('#topbar h1');
  const range = document.createRange();
  range.selectNodeContents(name);
  const words = [...range.getClientRects()].filter((r) => r.width > 1);
  return { header: box(document.getElementById('topbar')), title: box(name), switch: box(document.getElementById('theme-toggle')),
           titleRight: Math.max(...words.map((r) => r.right)) };
}"""
CARD_JS = """() => {
  const box = (el) => { const r = el.getBoundingClientRect(); return { left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height }; };
  const range = (el) => { const r = document.createRange(); r.selectNodeContents(el); return [...r.getClientRects()].filter((b) => b.width > 1).map((b) => ({ left: b.left, top: b.top, right: b.right, bottom: b.bottom })); };
  const rows = document.getElementById('record-rows');
  return { card: box(document.getElementById('record-card')), heading: range(document.getElementById('record-heading')),
           firstRow: rows.firstElementChild ? box(rows.firstElementChild) : null, banner: document.getElementById('danger-banner').hidden ? null : box(document.getElementById('danger-banner')) };
}"""
FORCE_STATE_JS = """(args) => {
  document.body.dataset.state = args.state;
  document.getElementById('record-card').hidden = !args.card;
  document.getElementById('numeric-fix').hidden = !args.bp;
}"""


# ---- helpers ----


def rgb(text: str) -> tuple[int, int, int]:
    match = re.search(r"rgba?\(([^)]+)\)", text)
    assert match, text
    red, green, blue = (float(part) for part in re.split(r"[ ,/]+", match[1].strip())[:3])
    return round(red), round(green), round(blue)


def alpha(text: str) -> float:
    parts = re.split(r"[ ,/]+", re.search(r"rgba?\(([^)]+)\)", text)[1].strip())  # type: ignore[index]
    return float(parts[3]) if len(parts) > 3 else 1.0


def hue_and_saturation(colour: str) -> tuple[float, float]:
    red, green, blue = (c / 255 for c in rgb(colour))
    hue, _, saturation = colorsys.rgb_to_hls(red, green, blue)
    return hue * 360, saturation * 100


def open_page(open_ui: Any, base_url: str, width: int, height: int, *, dark: bool = False) -> Page:
    """The idle page at a size, light or dark (the theme is chosen before the page loads, as a worker would)."""
    init = "localStorage.setItem('bd-theme', 'dark')" if dark else None
    page: Page = open_ui(base_url, init=init).page
    page.set_viewport_size({"width": width, "height": height})
    expect(page.locator("#household-list li[data-id]")).to_have_count(HOUSEHOLDS)
    wait_until(page, "document.body.dataset.state !== 'booting'", timeout_ms=30_000)
    try:  # the engine report changes its words once, when the speech engine says what it is
        wait_until(
            page,
            "document.getElementById('engine-status').dataset.ready !== 'loading'",
            timeout_ms=10_000,
        )
    except AssertionError:
        pass
    page.wait_for_timeout(SETTLE_MS)
    return page


def open_draft(page: Page, sentence: str = DANGER_SENTENCE) -> None:
    """A typed draft, still: the voice is muted first, so the read-back makes no sound and ends by itself."""
    page.locator("#mute-toggle").click()
    expect(page.locator("#mute-toggle")).to_have_attribute("aria-pressed", "true")
    page.locator("#typed-input").fill(sentence)
    page.locator("#typed-submit").click()
    expect(page.locator("#record-card")).to_be_visible()
    expect(page.locator("#status")).to_have_attribute(
        "data-state", "awaiting-confirm", timeout=DRAFT_WAIT_MS
    )
    expect(page.locator("#toast")).to_be_hidden()
    page.wait_for_timeout(SETTLE_MS)


def open_bp_panel(page: Page) -> None:
    page.locator("#bp-fix-open").click()
    expect(page.locator("#numeric-fix")).to_be_visible()
    page.wait_for_timeout(SETTLE_MS)


def force(page: Page, state: str, *, card: bool = False, bp: bool = False) -> None:
    page.evaluate(FORCE_STATE_JS, {"state": state, "card": card, "bp": bp})


def strip(page: Page, strip_id: str) -> dict[str, Any]:
    result: dict[str, Any] = page.evaluate(STRIP_JS, strip_id)
    return result


def tokens(page: Page, *names: str) -> dict[str, str]:
    result: dict[str, str] = page.evaluate(TOKENS_JS, list(names))
    return result


def role_of(item: dict[str, Any], palette: dict[str, str]) -> str:
    """current: a filled circle with no mask; done: the check-circle mask; later: no fill at all."""
    if item["mask"] != "none":
        return "done"
    return "current" if rgb(item["background"]) == rgb(palette["--ok"]) else "later"


def roles_of(page: Page, strip_id: str) -> list[str]:
    palette = tokens(page, "--ok")
    return [role_of(item, palette) for item in strip(page, strip_id)["items"]]


def expected_roles(state: str, *, bp: bool = False) -> list[str]:
    if bp or state == "correcting":
        return ["done", "done", "current", "later"]
    if state in {"review", "readback", "awaiting-confirm"}:
        return ["done", "current", "later", "later"]
    if state == "saved":
        return ["done"] * 4
    return ["current", "later", "later", "later"]


def overlap(a: dict[str, float], b: dict[str, float], by: float = 1.0) -> bool:
    across = min(a["right"], b["right"]) - max(a["left"], b["left"])
    down = min(a["bottom"], b["bottom"]) - max(a["top"], b["top"])
    return across > by and down > by


@pytest.fixture
def private_app(tmp_path: Path) -> Iterator[str]:
    """A second copy of the app on a free port with an empty data folder of its own (a save is real)."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    env = {
        **os.environ,
        "BOLDIARY_PORT": str(port),
        "BOLDIARY_DATA_DIR": str(tmp_path),
        "BOLDIARY_TTS_ENGINE": "off",
    }
    with subprocess.Popen(
        [sys.executable, "-m", "app"],
        cwd=REPO,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as server:
        try:
            deadline = time.monotonic() + PRIVATE_APP_WAIT_S
            while True:
                assert server.poll() is None, "the private copy of the app exited"
                try:
                    with urlopen(f"http://127.0.0.1:{port}/healthz", timeout=2) as answer:
                        if answer.status == 200:
                            break
                except OSError:
                    pass
                assert time.monotonic() < deadline, "the private copy never answered /healthz"
                time.sleep(0.2)
            yield f"http://127.0.0.1:{port}"
        finally:
            server.terminate()
            server.wait(timeout=30)


# ---- R7-1: the step strip ----


@pytest.mark.parametrize(("width", "height"), NARROW)
def test_below_1100_px_neither_strip_is_drawn(open_ui, base_url, width, height):
    page = open_page(open_ui, base_url, width, height)
    for strip_id in ("steps-top", "steps-card"):
        assert strip(page, strip_id)["display"] == "none", strip_id
    force(page, "review", card=True)
    assert strip(page, "steps-card")["display"] == "none", "not in a draft either"


@pytest.mark.parametrize(("width", "height"), WIDE)
def test_the_top_strip_sits_inside_the_top_bar_clear_of_the_title_and_the_switch(
    open_ui, base_url, width, height
):
    page = open_page(open_ui, base_url, width, height)
    top = strip(page, "steps-top")
    assert top["display"] == "flex" and top["visibility"] == "visible"
    head = page.evaluate(HEADER_JS)
    box = top["box"]
    assert head["header"]["left"] <= box["left"] and box["right"] <= head["header"]["right"]
    assert head["header"]["top"] <= box["top"] and box["bottom"] <= head["header"]["bottom"]
    assert box["left"] - head["title"]["right"] >= CLEAR_PX, "clear of the title block"
    assert box["left"] - head["titleRight"] >= CLEAR_PX, "and of the last word of its English line"
    assert head["switch"]["left"] - box["right"] >= CLEAR_PX, "clear of the dark-mode switch"
    assert box["width"] <= 560 + 0.5, "at most 560 px wide"


@pytest.mark.parametrize(("width", "height"), WIDE)
def test_the_top_bar_keeps_its_height_with_the_strip_in_it(open_ui, base_url, width, height):
    page = open_page(open_ui, base_url, width, height)
    with_strip = page.evaluate(HEADER_JS)["header"]["height"]
    page.evaluate(SHEET_OFF_JS)
    without = page.evaluate(HEADER_JS)["header"]["height"]
    assert abs(with_strip - without) <= MOVED_PX, (
        f"{with_strip} px with the strip, {without} px without"
    )
    short = height <= SHORT_WINDOW_PX
    assert with_strip >= (48 if short else 56) - MOVED_PX


def sheet_on_and_off(page: Page) -> tuple[dict[str, Any], dict[str, Any], float]:
    """The boxes of the page with the sheet on and then off, and the About trigger's computed left margin."""
    on = page.evaluate(BOXES_JS)
    margin = page.evaluate(ABOUT_MARGIN_JS)
    page.evaluate(SHEET_OFF_JS)
    page.wait_for_timeout(SETTLE_MS)
    return on, page.evaluate(BOXES_JS), margin


def moved_boxes(on: dict[str, Any], off: dict[str, Any], switch_shift: float) -> dict[str, Any]:
    """The boxes (the two strips and the About trigger aside) that are not where the sheet-off page has them.

    The switch is expected `switch_shift` px further left with the sheet on (the width of the About trigger and its
    margin, or 0 where the trigger is not drawn); its top, width and height and every other box stay within 0.5 px.
    """
    own = {"steps-top", "steps-card", "about-open"}
    assert set(on["boxes"]) - own == set(off["boxes"]) - own
    moved = {}
    for key, box in off["boxes"].items():
        if key in own:
            continue
        expected = [box[0] - switch_shift, *box[1:]] if key == "theme-toggle" else box
        if max(abs(a - b) for a, b in zip(expected, on["boxes"][key], strict=True)) > MOVED_PX:
            moved[key] = (box, on["boxes"][key])
    return moved


@pytest.mark.parametrize("state", ["idle", "draft", "bp-panel"])
@pytest.mark.parametrize(("width", "height"), WIDE)
def test_the_sheet_moves_no_box_of_the_page(open_ui, base_url, width, height, state):
    """Every visible element with an id is where it was with the sheet off (the strips themselves aside).

    The one move that is allowed is exact: the About trigger stands right of the switch from 840 px, so with the
    sheet on the switch is further left by the trigger's width plus its margin, read from the page (the old test
    exempted the switch's left edge altogether). The trigger is a 48 by 48 px box that starts exactly that margin
    right of the switch. Below 840 px (the idle case checks one narrower size per wide size) the trigger is not
    drawn and no box moves at all, the switch's left edge included.
    """
    page = open_page(open_ui, base_url, width, height)
    if state in ("draft", "bp-panel"):
        open_draft(page)
    if state == "bp-panel":
        open_bp_panel(page)
    on, off, margin = sheet_on_and_off(page)
    assert "about-open" in on["boxes"], "the About trigger is not drawn at this width"
    about, switch_on, switch_off = (
        on["boxes"]["about-open"],
        on["boxes"]["theme-toggle"],
        off["boxes"]["theme-toggle"],
    )
    assert abs(about[2] - ABOUT_PX) <= MOVED_PX and abs(about[3] - ABOUT_PX) <= MOVED_PX, (
        f"the About trigger is {about[2]} x {about[3]} px, not {ABOUT_PX} x {ABOUT_PX}"
    )
    gap = about[0] - (switch_on[0] + switch_on[2])
    assert abs(gap - margin) <= MOVED_PX, (
        f"the trigger starts {gap} px right of the switch, its margin is {margin} px"
    )
    shift = switch_off[0] - switch_on[0]
    assert abs(shift - (about[2] + margin)) <= MOVED_PX, (
        f"the switch moved {shift} px left, the trigger and its margin are {about[2] + margin} px"
    )
    moved = moved_boxes(on, off, about[2] + margin)
    assert moved == {}, f"{len(moved)} box(es) moved because of judge.css: {moved}"
    assert abs(on["scrollHeight"] - off["scrollHeight"]) <= MOVED_PX
    if state != "idle":
        return
    narrow_width, narrow_height = BELOW_TRIGGER_SIZES[width]
    narrow = open_page(open_ui, base_url, narrow_width, narrow_height)
    narrow_on, narrow_off, _ = sheet_on_and_off(narrow)
    assert "about-open" not in narrow_on["boxes"], f"the trigger is drawn at {narrow_width} px"
    narrow_moved = moved_boxes(narrow_on, narrow_off, 0)
    assert narrow_moved == {}, (
        f"{narrow_width}x{narrow_height}: {len(narrow_moved)} box(es) moved: {narrow_moved}"
    )
    assert abs(narrow_on["scrollHeight"] - narrow_off["scrollHeight"]) <= MOVED_PX


@pytest.mark.parametrize("state", STATES)
def test_in_every_state_the_right_strip_shows_the_right_steps(open_ui, base_url, state):
    """The 13 states of the page, forced one by one (the CSS reads the page's own `data-state`)."""
    page = open_page(open_ui, base_url, 1280, 720)
    checking = state in CHECKING
    force(page, state, card=checking)
    page.wait_for_timeout(100)
    assert strip(page, "steps-top")["display"] == ("none" if checking else "flex"), state
    assert strip(page, "steps-card")["display"] == ("flex" if checking else "none"), state
    shown = "steps-card" if checking else "steps-top"
    assert roles_of(page, shown) == expected_roles(state), state


@pytest.mark.parametrize("state", ["review", "readback", "awaiting-confirm", "correcting", "idle"])
def test_with_the_bp_panel_open_steps_one_and_two_are_done_and_three_is_current(
    open_ui, base_url, state
):
    page = open_page(open_ui, base_url, 1280, 720)
    force(page, state, card=state in CHECKING, bp=True)
    page.wait_for_timeout(100)
    shown = "steps-card" if state in CHECKING else "steps-top"
    assert roles_of(page, shown) == expected_roles(state, bp=True)


def test_after_a_real_typed_draft_the_card_strip_says_check_and_the_top_strip_steps_aside(
    open_ui, base_url
):
    page = open_page(open_ui, base_url, 1280, 720)
    assert roles_of(page, "steps-top") == ["current", "later", "later", "later"]
    open_draft(page)
    assert strip(page, "steps-top")["display"] == "none"
    assert roles_of(page, "steps-card") == ["done", "current", "later", "later"]
    open_bp_panel(page)
    assert roles_of(page, "steps-card") == ["done", "done", "current", "later"]


def test_after_a_real_save_every_step_is_done_and_the_top_strip_is_back(open_ui, private_app):
    page = open_page(open_ui, private_app, 1280, 720)
    page.locator("#household-list li[data-id]", has_text=LAXMI).locator("button").click()
    open_draft(page, QUIET_REPORT)
    page.locator("#confirm-button").click()
    expect(page.locator("#status")).to_have_attribute("data-state", "saved", timeout=10_000)
    page.wait_for_timeout(SETTLE_MS)
    assert strip(page, "steps-top")["display"] == "flex"
    assert strip(page, "steps-card")["display"] == "none"
    assert roles_of(page, "steps-top") == ["done"] * 4


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("state", ["idle", "review", "correcting", "saved"])
def test_the_strip_reads_in_both_themes_and_never_borrows_red_or_amber(
    open_ui, base_url, theme, state
):
    page = open_page(open_ui, base_url, 1280, 720, dark=theme == "dark")
    checking = state in CHECKING
    force(page, state, card=checking)
    palette = tokens(
        page, "--ok", "--on-ok", "--fg", "--muted", "--edge", "--line", "--bg", "--canvas",
        "--danger", "--danger-bg", "--danger-ink", "--danger-edge",
        "--amber-fg", "--amber-bg", "--amber-border",
    )  # fmt: skip
    forbidden = {rgb(palette[name]) for name in palette if name.startswith(("--danger", "--amber"))}
    data = strip(page, "steps-card" if checking else "steps-top")
    for item, role in zip(data["items"], expected_roles(state), strict=True):
        for key in ("label", "gloss", "background", "border", "numberColour"):
            if key in ("background", "border", "numberColour") and alpha(item[key]) == 0:
                continue
            assert rgb(item[key]) not in forbidden, f"{theme} {state} {role} {key} {item[key]}"
        for ground in ("--canvas", "--bg"):
            floor = CURRENT_LABEL_CONTRAST if role == "current" else LATER_LABEL_CONTRAST
            assert contrast(item["label"], palette[ground]) >= floor, (theme, state, role, ground)
            assert contrast(item["gloss"], palette[ground]) >= LATER_LABEL_CONTRAST
        if role == "current":
            assert contrast(item["numberColour"], item["background"]) >= NUMBER_ON_FILL_CONTRAST
            assert rgb(item["background"]) == rgb(palette["--ok"])
        if role == "later":
            assert alpha(item["background"]) == 0, "later: outlined, not filled"
            assert rgb(item["border"]) == rgb(palette["--edge"]), "later: the 2 px edge token"
            assert contrast(item["numberColour"], palette["--canvas"]) >= LATER_LABEL_CONTRAST
        if role == "done":
            assert item["mask"] != "none", "done: the check-circle mask"
            assert rgb(item["background"]) == rgb(palette["--ok"])
    sizes = {(item["size"], item["glossSize"]) for item in data["items"]}
    assert sizes == {("18px", "16px")}, "labels 18 px, the English word 16 px"
    weights = {item["weight"] for item in data["items"]}
    assert weights <= {"500", "700"}


def test_the_look_is_not_red_amber_or_blue_by_hue(open_ui, base_url):
    page = open_page(open_ui, base_url, 1280, 720)
    for item in strip(page, "steps-top")["items"]:
        for key in ("background", "border"):
            if alpha(item[key]) == 0:
                continue
            hue, saturation = hue_and_saturation(item[key])
            assert saturation < 20 or 80 <= hue <= 160, (key, item[key], hue, saturation)


@pytest.mark.parametrize(("width", "height"), WIDE)
def test_the_card_strip_stands_at_the_right_end_of_the_heading_row_over_nothing(
    open_ui, base_url, width, height
):
    page = open_page(open_ui, base_url, width, height)
    open_draft(page)
    card = page.evaluate(CARD_JS)
    data = strip(page, "steps-card")
    box = data["box"]
    assert data["display"] == "flex"
    assert abs(box["right"] - card["card"]["right"]) <= MOVED_PX, "at the right end of the card"
    assert box["left"] >= card["card"]["left"] + CLEAR_PX
    for words in card["heading"]:
        assert not overlap(words, box), "the strip stands clear of the heading's words"
    for item in data["items"]:
        for words in item["text"]:
            assert card["firstRow"] is None or not overlap(words, card["firstRow"], 0.5)
    if card["firstRow"]:
        assert box["bottom"] <= card["firstRow"]["top"] + MOVED_PX, "above the first record card"


def test_the_offline_notice_keeps_its_place_and_the_top_strip_waits(open_ui, base_url):
    page = open_page(open_ui, base_url, 1280, 720)
    before = strip(page, "steps-top")["box"]
    page.context.set_offline(True)
    expect(page.locator("#net-banner")).to_be_visible()
    after = strip(page, "steps-top")
    assert after["visibility"] == "hidden", "the notice stands over this part of the top bar"
    assert all(
        abs(before[k] - after["box"][k]) <= MOVED_PX for k in ("left", "top", "width", "height")
    )


# ---- R7-2: the saved records stand above the status band ----

FIT_SIZES = [pytest.param(1280, 720, id="1280x720"), pytest.param(1440, 900, id="1440x900")]
SAVED_SIZES = [pytest.param(1280, 720, id="1280x720"), pytest.param(853, 480, id="853x480")]
FIRST_LINES_PX = 96  # saved-flash.js: how much of a saved card counts as its first lines
FIT_JS = """() => {
  const root = document.documentElement;
  const lines = [...document.querySelectorAll('#honesty p')].map((p) => p.getBoundingClientRect());
  const last = lines.at(-1);
  return { scrollHeight: root.scrollHeight, windowHeight: innerHeight, scrollTop: root.scrollTop,
           lastLineBottom: last.bottom, lastLineTop: last.top };
}"""
SAVED_FRAME_JS = """() => {
  const box = (el) => { const r = el.getBoundingClientRect(); return { top: r.top, bottom: r.bottom, left: r.left, right: r.right }; };
  const item = document.querySelector('#saved-list [data-testid="saved-item"]');
  const toast = document.getElementById('toast');
  const chip = item && item.querySelector('.chip[data-kind="danger"]');
  return { height: innerHeight, width: innerWidth, item: item && box(item), chip: chip && box(chip),
           toast: toast.hidden ? null : box(toast) };
}"""
ORDER_JS = """() => {
  const saved = document.getElementById('saved-list');
  const pills = document.getElementById('status-pills');
  const zone = document.getElementById('status-zone');
  const follows = (a, b) => Boolean(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
  return { savedBeforePills: follows(saved, pills), savedBeforeZone: follows(saved, zone),
           savedTop: saved.getBoundingClientRect().top, pillsTop: pills.getBoundingClientRect().top };
}"""
FOCUSABLE_JS = """() => {
  const found = [...document.querySelectorAll('a[href], button, input, select, textarea, [tabindex]')]
    .filter((el) => !el.disabled && el.tabIndex >= 0 && !el.closest('[hidden]') && getComputedStyle(el).visibility !== 'hidden'
      && el.getClientRects().length > 0);
  return { ids: found.map((el) => el.id || el.localName), inSaved: document.querySelectorAll(
    '#saved-list a, #saved-list button, #saved-list input, #saved-list [tabindex]').length };
}"""


@pytest.mark.parametrize(("width", "height"), FIT_SIZES)
def test_the_idle_page_fits_the_window_and_the_last_line_of_the_note_is_in_view(
    open_ui, private_app, width, height
):
    page = open_page(open_ui, private_app, width, height)
    fit = page.evaluate(FIT_JS)
    assert fit["scrollHeight"] <= height, f"{fit['scrollHeight']} px tall in a {height} px window"
    assert fit["scrollTop"] == 0
    assert 0 <= fit["lastLineTop"] and fit["lastLineBottom"] <= height, "the last line of #honesty"


@pytest.mark.parametrize(("width", "height"), [(390, 844), (853, 480), (1280, 720), (1440, 900)])
def test_the_saved_list_comes_before_the_status_pills_at_every_size(
    open_ui, private_app, width, height
):
    page = open_page(open_ui, private_app, width, height)
    order = page.evaluate(ORDER_JS)
    assert order["savedBeforePills"] and order["savedBeforeZone"]
    assert order["savedTop"] < order["pillsTop"], "and it is drawn above them"


def test_the_tab_order_is_the_order_of_the_page_and_the_saved_list_adds_no_stop(
    open_ui, private_app
):
    page = open_page(open_ui, private_app, 1280, 720)
    focusable = page.evaluate(FOCUSABLE_JS)
    assert focusable["inSaved"] == 0, "nothing in the saved list takes the keyboard"
    stops: list[str] = []
    page.evaluate("document.activeElement && document.activeElement.blur()")
    for _ in range(min(10, len(focusable["ids"]))):
        page.keyboard.press("Tab")
        stops.append(page.evaluate("document.activeElement.id || document.activeElement.localName"))
    assert stops == focusable["ids"][: len(stops)]


@pytest.mark.parametrize(("width", "height"), SAVED_SIZES)
def test_after_a_save_the_toast_the_new_record_and_its_red_chip_are_in_the_window(
    open_ui, private_app, width, height
):
    """With only the app's own scroll (no scrollTo here): the frame a judge is left looking at."""
    page = open_page(open_ui, private_app, width, height)
    page.locator("#household-list li[data-id]", has_text=LAXMI).locator("button").click()
    open_draft(page)  # a visit with a danger sign, typed
    expect(page.locator("#danger-banner")).to_be_visible(timeout=DRAFT_WAIT_MS)
    page.locator("#confirm-button").click()
    expect(page.locator("#status")).to_have_attribute("data-state", "saved", timeout=10_000)
    expect(page.locator("#toast")).to_be_visible()
    page.wait_for_timeout(SETTLE_MS)
    frame = page.evaluate(SAVED_FRAME_JS)
    assert frame["toast"] is not None, "the confirmation is up"
    assert 0 <= frame["toast"]["top"] and frame["toast"]["bottom"] <= frame["height"], "the toast"
    item = frame["item"]
    assert item is not None, "the saved record is in the list"
    first_lines = min(item["bottom"], item["top"] + FIRST_LINES_PX)
    assert 0 <= item["top"] and first_lines <= frame["height"], "the top 96 px of the saved record"
    chip = frame["chip"]
    assert chip is not None, "a visit with a danger sign keeps its red chip in the list"
    assert 0 <= chip["top"] and chip["bottom"] <= frame["height"], "the red chip"


# ---- R7-3: the try-it tile ----

TILE_SIZES = [pytest.param(1280, 720, id="1280x720"), pytest.param(390, 844, id="390x844")]
EDGE_CONTRAST = 3.0  # the 2 px edge against what it stands next to
TILE_LABEL_CONTRAST = 7.0
# The tile is made ready the way the page does it (the models loaded: `disabled` is off) without pressing it: this
# test never plays the sample voice, so it makes no sound whatever the speech engine is doing.
READY_JS = "(ready) => { document.getElementById('sample-button').disabled = !ready; }"
TILE_JS = """() => {
  const tile = document.getElementById('sample-button');
  const style = getComputedStyle(tile), glyph = getComputedStyle(tile, '::before');
  const box = tile.getBoundingClientRect();
  const around = (el) => (el ? getComputedStyle(el).backgroundColor : null);
  const mute = document.getElementById('mute-toggle');
  return { box: [box.left + scrollX, box.top + scrollY, box.width, box.height], shadow: style.boxShadow,
           background: style.backgroundColor, label: style.color, glyph: glyph.color, disabled: tile.disabled,
           workbench: around(document.getElementById('workbench')), strip: around(document.getElementById('status-zone')),
           muteShadow: mute ? getComputedStyle(mute).boxShadow : 'none', muteBackground: around(mute) };
}"""


def tile(page: Page, *, ready: bool) -> dict[str, Any]:
    page.evaluate(READY_JS, ready)
    page.wait_for_timeout(100)
    result: dict[str, Any] = page.evaluate(TILE_JS)
    return result


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize(("width", "height"), TILE_SIZES)
def test_the_tile_box_is_the_same_with_the_sheet_off_and_on(
    open_ui, base_url, width, height, theme
):
    page = open_page(open_ui, base_url, width, height, dark=theme == "dark")
    for ready in (True, False):
        on = tile(page, ready=ready)["box"]
        page.evaluate(SHEET_OFF_JS)
        off = tile(page, ready=ready)["box"]
        assert max(abs(a - b) for a, b in zip(on, off, strict=True)) <= MOVED_PX, (ready, on, off)
        page.reload()
        wait_until(page, "document.body.dataset.state !== 'booting'", timeout_ms=30_000)


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize(("width", "height"), TILE_SIZES)
def test_the_ready_tile_has_a_green_two_pixel_inset_edge_a_white_fill_and_a_dark_label(
    open_ui, base_url, width, height, theme
):
    page = open_page(open_ui, base_url, width, height, dark=theme == "dark")
    palette = tokens(page, "--ok", "--bg", "--fg", "--muted", "--surface", "--canvas", "--line")
    look = tile(page, ready=True)
    assert "inset" in look["shadow"] and "2px" in look["shadow"], look["shadow"]
    assert rgb(look["shadow"]) == rgb(palette["--ok"]), "the edge is the green token"
    assert rgb(look["background"]) == rgb(palette["--bg"]), "white (the card colour) fill"
    assert rgb(look["label"]) == rgb(palette["--fg"])
    assert rgb(look["glyph"]) == rgb(palette["--ok"]), "the play glyph is green"
    assert contrast(look["label"], look["background"]) >= TILE_LABEL_CONTRAST
    for neighbour in ("--bg", "--surface", "--canvas"):
        assert contrast(palette["--ok"], palette[neighbour]) >= EDGE_CONTRAST, neighbour
    assert contrast(palette["--ok"], look["workbench"]) >= EDGE_CONTRAST, (
        "against the card it is in"
    )


@pytest.mark.parametrize("theme", THEMES)
def test_the_disabled_tile_keeps_its_old_look_and_differs_from_the_ready_one(
    open_ui, base_url, theme
):
    page = open_page(open_ui, base_url, 1280, 720, dark=theme == "dark")
    palette = tokens(page, "--ok", "--muted", "--surface")
    ready = tile(page, ready=True)
    disabled = tile(page, ready=False)
    assert disabled["shadow"] == "none", "no green edge while the models load"
    assert rgb(disabled["label"]) == rgb(palette["--muted"])
    assert rgb(disabled["background"]) == rgb(palette["--surface"])
    assert rgb(disabled["glyph"]) == rgb(palette["--muted"]), "the glyph is as grey as the label"
    assert ready["shadow"] != disabled["shadow"] and ready["background"] != disabled["background"]


def test_mute_stays_quiet_and_the_tile_keeps_its_name(open_ui, base_url):
    page = open_page(open_ui, base_url, 1280, 720)
    look = tile(page, ready=True)
    assert look["muteShadow"] == "none", "Mute has no green edge"
    expect(page.locator("#sample-button")).to_have_accessible_name(
        f"{HI['sample.button']} Play a sample voice"
    )
    assert page.get_by_role("button", name=re.compile(HI["sample.button"])).count() == 1
