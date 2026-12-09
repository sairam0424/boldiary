"""The look, the states and the room of the four-step strip, read from the style sheets (lane R7, R7-1).

There is no browser in this lane, so the questions a browser would answer are answered here from the sheet:
which step is done, which is current and which is later in every state the page can be in (a small selector
engine reads the rules of judge.css the way the browser matches them); which strip is drawn at which width;
and how much room the strip has in the top bar and beside the card heading (the real advance widths of the
Hind files and the numbers of the sheets). The browser checks are in tests/e2e/test_ui_judge_layer.py, which
is collected here and run later with the sound off.
"""

from __future__ import annotations

import json
import re

import pytest
from fontTools.ttLib import TTFont

from tests.helpers.judge_sheet import (
    BP_PANEL_OPEN,
    STATIC,
    Node,
    css_length,
    judge_declared,
    judge_rules,
    matches,
    split_top_level,
)
from tests.helpers.page_markup import declared

HI = json.loads((STATIC / "i18n" / "hi.json").read_text(encoding="utf-8"))
MACHINE = (STATIC / "modules" / "machine.js").read_text(encoding="utf-8")
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
WIDE = "@media (min-width: 1100px)"
FROM_840 = "@media (min-width: 840px)"
# lane R76b: under 375 px the open-items line stacks its two languages
PHONE_OPEN_ITEMS = "@media (max-width: 374px)"
ALLOWED_TOKENS = {
    "--ok",
    "--on-ok",
    "--fg",
    "--muted",
    "--edge",
    "--line",
    "--bg",
    "--canvas",
    "--i-check-circle",
}
DRAFT_STATES = {"review", "readback", "awaiting-confirm"}
FONT_FILES = {400: "Hind-Regular", 500: "Hind-Medium", 600: "Hind-SemiBold", 700: "Hind-Bold"}
CLEAR_PX = 24  # what the strip keeps from the title block and from the switch
SHAPING_ALLOWANCE_PX = (
    16  # the advance widths below are not shaped: a few px can differ in a browser
)
HEADER_MIN_PX = 48  # the shortest the top bar is made (a window at most 860 px tall)
PAGE_MAX_PX = 1200  # main { max-width: 75rem }


def _states() -> list[str]:
    block = re.search(r"STATES = Object\.freeze\(\{(.*?)\}\)", MACHINE, re.S)
    assert block
    return re.findall(r':\s*"([a-z-]+)"', block[1])


def _px(value: str) -> float:
    assert value.endswith("px"), value
    return float(value.removesuffix("px"))


def _width(weight: int, size: float, text: str) -> float:
    """The advance width of `text` in the real Hind file (no shaping: these strings have no conjunct)."""
    font = TTFont(STATIC / "fonts" / f"{FONT_FILES[weight]}.woff2")
    cmap, hmtx = font.getBestCmap(), font["hmtx"]
    return sum(hmtx[cmap[ord(c)]][0] for c in text) * size / font["head"].unitsPerEm


# ---- the model: one li of a strip, in a state of the page ----


def _li(
    state: str, strip: str, index: int, *, bp_open: bool = False, leaf: str | None = None
) -> Node:
    body = Node("body", attrs={"data-state": state})
    main = Node("main", body, bp_open=bp_open)
    holder = (
        Node("header", main, id="topbar")
        if strip == "steps-top"
        else Node("section", main, id="record-card")
    )
    ol = Node("ol", holder, id=strip, classes=("steps",))
    li = Node("li", ol, nth=index)
    return li if leaf is None else Node("span", li, classes=(leaf,))


def _role_of_rule(declaration: dict[str, str], leaf: str | None) -> str | None:
    if leaf is None:
        if declaration.get("font-weight") == "700":
            return "current"
        return "done" if declaration.get("color") == "var(--fg)" else None
    if leaf == "n":
        return {"var(--on-ok)": "current", "transparent": "done"}.get(declaration.get("color", ""))
    return None


def _roles(state: str, strip: str, *, bp_open: bool = False) -> list[str]:
    """done, current or later for each of the four steps; fails if a step would be two things at once."""
    rules = [r for r in judge_rules() if r[0] is None]
    found = []
    for index in range(1, 5):
        seen: dict[str | None, set[str]] = {None: set(), "n": set()}
        for leaf in (None, "n"):
            node = _li(state, strip, index, bp_open=bp_open, leaf=leaf)
            for _, selectors, declaration in rules:
                role = _role_of_rule(declaration, leaf)
                if role and any(matches(selector, node) for selector in selectors):
                    seen[leaf].add(role)
        assert len(seen[None]) <= 1, f"{state} bp={bp_open} step {index}: the li is {seen[None]}"
        assert seen[None] == seen["n"], (
            f"{state} bp={bp_open} step {index}: li {seen[None]} vs circle {seen['n']}"
        )
        found.append(next(iter(seen[None]), "later"))
    return found


def _expected(state: str, bp_open: bool) -> list[str]:
    if bp_open or state == "correcting":
        return ["done", "done", "current", "later"]
    if state in DRAFT_STATES:
        return ["done", "current", "later", "later"]
    if state == "saved":
        return ["done"] * 4
    return ["current", "later", "later", "later"]


def _drawn(state: str, strip: str, width: int) -> bool:
    """Whether the strip is displayed: hidden everywhere unless a rule of the wide query shows it."""
    assert judge_declared(".steps").get("display") == "none"
    if width < 1100:
        return False
    ol = _li(state, strip, 1).parent
    assert ol is not None
    return any(
        declaration.get("display") == "flex" and any(matches(s, ol) for s in selectors)
        for media, selectors, declaration in judge_rules()
        if media == WIDE
    )


# ---- the states ----


def test_the_machine_has_thirteen_states_and_the_test_knows_them_all() -> None:
    states = _states()
    assert len(states) == 13 and {"idle", "saved", "correcting", "awaiting-confirm"} <= set(states)


@pytest.mark.parametrize("strip", ["steps-top", "steps-card"])
@pytest.mark.parametrize("state", _states())
def test_in_every_state_each_step_is_done_current_or_later_as_the_brief_says(
    state: str, strip: str
) -> None:
    assert _roles(state, strip) == _expected(state, False)


@pytest.mark.parametrize("state", _states())
def test_with_the_bp_panel_open_steps_one_and_two_are_done_and_three_is_current(state: str) -> None:
    assert _roles(state, "steps-top", bp_open=True) == _expected(state, True)
    assert _roles(state, "steps-card", bp_open=True) == ["done", "done", "current", "later"]


def test_the_engine_can_tell_a_matching_selector_from_one_that_does_not() -> None:
    node = _li("saved", "steps-top", 3)
    assert matches("body[data-state=saved] .steps li:nth-child(n+3)", node)
    assert not matches("body[data-state=idle] .steps li:nth-child(n+3)", node)
    assert not matches("li:nth-child(-n+2)", node)
    assert matches("li:nth-child(-n+3)", node)
    assert not matches(f"main:has({BP_PANEL_OPEN}) li", node)
    assert matches(f"main:not(:has({BP_PANEL_OPEN})) li", node)


# ---- which strip is drawn, and when ----


@pytest.mark.parametrize("width", [1099, 1000, 853, 600, 390, 320])
@pytest.mark.parametrize("state", _states())
def test_below_1100_px_neither_strip_is_drawn_in_any_state(state: str, width: int) -> None:
    assert not _drawn(state, "steps-top", width)
    assert not _drawn(state, "steps-card", width)


@pytest.mark.parametrize("width", [1100, 1280, 1366, 1440])
@pytest.mark.parametrize("state", _states())
def test_from_1100_px_the_top_strip_shows_except_while_a_draft_is_checked(
    state: str, width: int
) -> None:
    checking = state in DRAFT_STATES | {"correcting"}
    assert _drawn(state, "steps-top", width) is (not checking)
    assert _drawn(state, "steps-card", width) is checking


def test_the_only_media_queries_are_the_1100_px_the_840_px_and_the_374_px_open_items_one() -> None:
    assert {media for media, _, _ in judge_rules() if media} == {WIDE, FROM_840, PHONE_OPEN_ITEMS}


def test_the_offline_notice_hides_the_top_strip_it_would_stand_over() -> None:
    hidden = [
        (selectors, body)
        for media, selectors, body in judge_rules()
        if body.get("visibility") == "hidden"
    ]
    assert len(hidden) == 1
    selectors, _ = hidden[0]
    assert all("#net-banner:not([hidden])" in s and s.endswith("#steps-top") for s in selectors)


# ---- the look ----


def test_the_strip_uses_only_the_tokens_of_the_brief() -> None:
    used: set[str] = set()
    for _, selectors, body in judge_rules():
        if any(".steps" in s or "#steps-" in s for s in selectors):
            for value in body.values():
                used.update(re.findall(r"var\((--[\w-]+)", value))
    assert used, "the strip rules use tokens"
    assert used <= ALLOWED_TOKENS, f"outside the brief's list: {sorted(used - ALLOWED_TOKENS)}"
    assert not used & {"--danger", "--danger-bg", "--danger-ink", "--danger-edge", "--amber-fg"}
    assert not used & {"--amber-bg", "--amber-border", "--focus", "--notice-bg", "--notice-edge"}


def test_the_numbers_of_the_look() -> None:
    steps, item = judge_declared(".steps"), judge_declared(".steps li")
    circle = judge_declared(".steps .n")
    assert steps["max-width"] == "560px"
    assert steps["font-size"] == "18px" and steps["list-style"] == "none"
    assert item["min-height"] == "36px"
    assert (circle["width"], circle["height"], circle["border-radius"]) == ("28px", "28px", "50%")
    assert circle["border"] == "2px solid var(--edge)", "later: outlined 2 px"
    assert circle["color"] == "var(--muted)", "later: the number is muted"
    assert steps["color"] == "var(--muted)", "later: the label is muted"
    connector = judge_declared(".steps li + li::before")
    assert (connector["width"], connector["height"]) == ("16px", "2px")
    assert connector["background"] == "var(--line)"
    assert "font-weight" not in steps, "a later or done label is the page's own 500"


def test_the_connector_has_the_same_air_on_both_sides() -> None:
    gap = css_length(judge_declared(".steps")["gap"], declared(":root"))
    connector = judge_declared(".steps li + li::before")
    drawn = css_length(connector["width"], declared(":root"))
    right = css_length(connector["margin"].split()[1], declared(":root"))
    assert gap - drawn - right == right, "the connector is centred between two steps"


def _role_rule(kind: str) -> dict[str, str]:
    found = [
        body
        for media, selectors, body in judge_rules()
        if media is None
        and body.get("color") == "var(--fg)"
        and any(split_top_level(s, " ")[-1].startswith("li:") for s in selectors)
    ]
    return next(b for b in found if (b.get("font-weight") == "700") == (kind == "current"))


def test_the_current_step_is_a_bold_label_on_a_filled_green_circle() -> None:
    assert _role_rule("current")["font-weight"] == "700"
    circle = next(
        body
        for _, selectors, body in judge_rules()
        if body.get("color") == "var(--on-ok)" and selectors[0].endswith(" .n")
    )
    assert circle["background"] == "var(--ok)" and circle["border-color"] == "var(--ok)"
    gloss = next(
        body
        for _, selectors, body in judge_rules()
        if selectors[0].endswith(" .gloss") and ".steps" in selectors[0]
    )
    assert gloss["color"] == "var(--fg)", "the English word is dark on the current step"


def test_a_done_step_is_the_check_circle_mask_in_green_with_a_label_at_the_normal_weight() -> None:
    assert "font-weight" not in _role_rule("done")
    circle = next(
        body
        for _, selectors, body in judge_rules()
        if body.get("color") == "transparent" and selectors[0].endswith(" .n")
    )
    assert circle["background"] == "var(--ok)"
    for name in ("mask", "-webkit-mask"):
        assert circle[name].startswith("var(--i-check-circle)"), name
    assert declared(":root")["--i-check-circle"].startswith('url("data:image/svg+xml,')


ABOUT_IDS = {
    "#about-open",
    "#about-sheet",
    "#about-title",
    "#about-samples",
    "#about-probe",
    "#about-result",
    "#about-close",
}


def test_the_card_strip_sits_in_the_heading_row_and_nothing_else_of_the_page_gets_a_rule() -> None:
    card = judge_declared("#steps-card")
    assert (card["position"], card["top"], card["right"]) == ("absolute", "-6px", "0")
    assert judge_declared("#record-card") == {"position": "relative"}, "no offset: it does not move"
    assert judge_declared("#steps-top") == {"margin-left": "auto"}
    others = {
        selector
        for media, selectors, _ in judge_rules()
        for selector in selectors
        if "#" in selector
        and "steps" not in selector
        and "net-banner" not in selector
        and not set(__import__("re").findall(r"#[\w-]+", selector)) <= ABOUT_IDS
        and not (
            media == PHONE_OPEN_ITEMS
            and set(__import__("re").findall(r"#[\w-]+", selector)) == {"#open-items"}
        )
    }
    assert all(s == "#record-card" or "#sample-button" in s for s in others), others


# ---- the room ----


def _strip_width() -> float:
    circle = _px(judge_declared(".steps .n")["width"])
    column_gap = _px(judge_declared(".steps li")["column-gap"])
    gap = _px(judge_declared(".steps")["gap"])
    label = _px(judge_declared(".steps")["font-size"])
    gloss = _px(declared(".gloss")["font-size"])
    widths = []
    for key, english in (
        ("step.speak", "Speak"),
        ("step.check", "Check"),
        ("step.change", "Change"),
        ("step.save", "Save"),
    ):
        text = max(
            _width(500, label, HI[key]), _width(700, label, HI[key])
        )  # the bold one is the widest
        widths.append(circle + column_gap + max(text, _width(400, gloss, english)))
    return sum(widths) + gap * 3


def _title_widths() -> tuple[float, float]:
    """(stacked, beside): the title block of the top bar, with its English line under the name or beside it."""
    h1 = declared("h1")
    logo = _px(declared("#topbar h1::before")["width"])
    gap = _px(declared(":root")["--s3"])
    name = _width(int(h1["font-weight"]), _px(h1["font-size"]), HI["app.name"])
    found = re.search(r'<h1>.*?<small class="gloss" lang="en">([^<]*)</small></h1>', INDEX)
    assert found
    english = _width(400, _px(declared(".gloss")["font-size"]), found[1])
    return logo + gap + max(name, english), logo + gap + name + gap + english


def _gutter(viewport: int) -> float:
    return (
        _px(declared(":root", "@media (min-width: 1440px)")["--gutter"])
        if viewport >= 1440
        else (_px(declared(":root", "@media (min-width: 600px)")["--gutter"]))
    )


def _about_drawn_from() -> int:
    """The width from which judge.css draws the About trigger: the one min-width query that gives it a display."""
    starts = [
        int(found.group(1))
        for media, selectors, body in judge_rules()
        if "#about-open" in selectors
        and body.get("display", "none") != "none"
        and (found := re.fullmatch(r"@media \(min-width: (\d+)px\)", media or ""))
    ]
    assert len(starts) == 1, starts
    return starts[0]


def _about_slot(viewport: int) -> float:
    """What the About trigger takes of the header row at this width: its box and its margin, as judge.css has them."""
    if viewport < _about_drawn_from():
        return 0.0
    own, tokens = judge_declared("#about-open"), declared(":root")
    return css_length(own["width"], tokens) + css_length(own["margin-left"], tokens)


def test_the_strip_is_at_most_560_px_wide() -> None:
    assert 300 <= _strip_width() <= _px(judge_declared(".steps")["max-width"]), _strip_width()


@pytest.mark.parametrize("viewport", [1100, 1280, 1366, 1440])
def test_the_top_strip_keeps_24_px_from_the_title_and_from_the_switch(viewport: int) -> None:
    """Two auto margins (the strip's and the switch's) share what is left, so the two gaps are equal.

    The About trigger stands right of the switch, 4 px away, from the width judge.css draws it: its box and its
    margin come out of the same row.
    """
    assert judge_declared("#steps-top") == {"margin-left": "auto"}
    assert declared("#theme-toggle").get("margin-left") == "auto"
    assert viewport >= _about_drawn_from(), "the trigger is drawn at every width this test reads"
    inside = min(viewport, PAGE_MAX_PX) - 2 * _gutter(viewport)
    switch = _px(declared(":root")["--target"])
    about = _about_slot(viewport)
    assert about > 0
    for title in _title_widths():
        left_over = inside - title - _strip_width() - switch - about
        assert left_over / 2 >= CLEAR_PX + SHAPING_ALLOWANCE_PX, (
            f"{viewport}: {left_over / 2:.1f} px each side (title {title:.0f}, strip {_strip_width():.0f})"
        )


@pytest.mark.parametrize("viewport", [1100, 1280, 1366, 1440])
def test_the_card_strip_keeps_clear_of_the_heading_text(viewport: int) -> None:
    inside = min(viewport, PAGE_MAX_PX) - 2 * _gutter(viewport)
    side = (
        20 * 16
    )  # main:has(#record-card:not([hidden])) { grid-template-columns: minmax(0, 1fr) 20rem }
    assert declared("main", "@media (min-width: 800px)")["column-gap"] == "var(--s5)"
    column_gap = _px(declared(":root")["--s5"])
    card = inside - side - column_gap
    heading = declared("#record-heading")
    text = _width(int(heading["font-weight"]), _px(heading["font-size"]), HI["card.title"])
    assert card - _strip_width() - text >= CLEAR_PX + SHAPING_ALLOWANCE_PX, (
        f"{viewport}: card {card:.0f}, strip {_strip_width():.0f}, heading {text:.0f}"
    )


def test_the_strip_is_not_taller_than_the_shortest_top_bar_and_the_card_row_below_the_heading() -> (
    None
):
    label_line = _px(judge_declared(".steps")["font-size"]) * float(
        judge_declared(".steps")["line-height"]
    )
    gloss = declared(".gloss")
    gloss_line = _px(gloss["font-size"]) * float(gloss["line-height"])
    height = label_line + gloss_line
    assert height >= _px(judge_declared(".steps li")["min-height"])
    assert height <= HEADER_MIN_PX, f"{height:.1f} px would make the 48 px top bar taller"
    heading = declared("#record-heading")
    row = _px(heading["font-size"]) * float(heading["line-height"])
    top = _px(judge_declared("#steps-card")["top"])
    short_laptop = "@media (min-width: 1100px) and (max-height: 800px)"
    gap = _px(declared("main > #record-card:not([hidden])", short_laptop)["gap"])
    assert top + height <= row + gap, (
        f"the strip would reach {top + height:.1f} px, the next row is at {row + gap:.1f}"
    )
