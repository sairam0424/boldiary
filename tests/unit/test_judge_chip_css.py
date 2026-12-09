"""The calm date chips (lane R7 tier P1, R7-6): only the overdue chip stays amber.

Today every date chip of the household list is amber (`.chip` in `styles.css`), so six chips read as six
warnings and dilute "amber means not recorded, not sure". ui.js now tags the overdue chip `data-kind="overdue"`
and every other date chip `data-kind="due"`; judge.css draws the `due` chip calm: the page fill, the neutral
edge and the text colour, with the calendar icon it already had. The rule is colour only (no width, height,
margin, padding, border width or font size), so a chip box is the box it was. The overdue chip gets no rule
from the layer, so it keeps the amber of `styles.css`, and so do the done and the danger chips theirs.

The numbers below are computed from the colour tokens of the light and the dark block of `styles.css`.
"""

from __future__ import annotations

import re

import pytest

from tests.helpers.colour import contrast
from tests.helpers.judge_sheet import (
    Rule,
    judge_declared,
    judge_rules,
    judge_text,
    rules_in,
    strip_comments,
)
from tests.helpers.page_markup import declared

CALM = '.chip[data-kind="due"]'
COLOUR_ONLY = {"border-color", "background", "color"}
BOX_PROPERTIES = frozenset(
    {
        "border",
        "border-width",
        "border-style",
        "padding",
        "margin",
        "width",
        "height",
        "min-height",
        "min-width",
        "font-size",
        "font-weight",
        "line-height",
        "gap",
        "display",
        "position",
        "transform",
        "outline",
    }
)
TEXT_FLOOR = 4.5
HEX = re.compile(r"#[0-9A-Fa-f]{6}")
# The class selector `.chip`, not `.chips`, `.chip-note`, `#demo-chip` or `#danger-chips li`.
CHIP_CLASS = re.compile(r"\.chip(?![\w-])")


def _rgb(hex_colour: str) -> str:
    return "rgb({}, {}, {})".format(*(int(hex_colour[i : i + 2], 16) for i in (1, 3, 5)))


def _theme(name: str) -> dict[str, str]:
    """The colour tokens of one theme as rgb() text; the dark block is laid over the light one."""
    merged = declared(":root")
    if name == "dark":
        merged = {**merged, **declared('html[data-theme="dark"]')}
    return {k: _rgb(v) for k, v in merged.items() if HEX.fullmatch(v)}


def _resolve(theme: dict[str, str], value: str) -> str:
    match = re.fullmatch(r"var\((--[\w-]+)\)", value)
    assert match, f"not a plain token: {value}"
    return theme[match.group(1)]


def _chip_rules(rules: list[Rule] | None = None) -> list[Rule]:
    """The rules of a sheet (judge.css by default) whose selectors hold the `.chip` class."""
    pool = judge_rules() if rules is None else rules
    return [rule for rule in pool if any(CHIP_CLASS.search(s) for s in rule[1])]


# A sheet with the calm chip rule and rules that merely carry the letters "chip" in another name.
OTHER_CHIP_NAMES = """
.chip[data-kind="due"] { border-color: var(--edge); background: var(--bg); color: var(--fg); }
#demo-chip { color: var(--fg); }
#danger-chips li { color: var(--fg); }
.chips { color: var(--fg); }
.chip-note { color: var(--fg); }
"""
# A sheet with two more rules that do style the `.chip` class, one of them nested in a longer selector.
TWO_MORE_CHIP_RULES = """
.chip[data-kind="due"] { border-color: var(--edge); background: var(--bg); color: var(--fg); }
.chip[data-kind="done"] { color: var(--fg); }
#household-list li .chip { color: var(--fg); }
"""


def test_a_rule_for_another_name_with_chip_in_it_is_not_a_chip_rule() -> None:
    found = _chip_rules(rules_in(OTHER_CHIP_NAMES))
    assert [selectors for _, selectors, _ in found] == [[CALM]], found


def test_a_second_rule_for_the_chip_class_is_still_counted() -> None:
    found = _chip_rules(rules_in(TWO_MORE_CHIP_RULES))
    assert len(found) == 3, found


def test_the_calm_chip_is_the_page_fill_the_neutral_edge_and_the_text_colour() -> None:
    assert judge_declared(CALM) == {
        "border-color": "var(--edge)",
        "background": "var(--bg)",
        "color": "var(--fg)",
    }


def test_the_layer_has_one_chip_rule_and_it_is_plain_tokens_in_no_media_query() -> None:
    rules = _chip_rules()
    assert len(rules) == 1, rules
    media, selectors, body = rules[0]
    assert media is None, "no new @media"
    assert selectors == [CALM]
    assert all("#" not in s for s in selectors), "no new # selector"
    assert set(body) == COLOUR_ONLY
    for name, value in body.items():
        assert re.fullmatch(r"var\(--[a-z][\w-]*\)", value), f"{name}: {value} is not a token"
    text = strip_comments(judge_text()).lower()
    assert "!important" not in text and "url(" not in text


def test_the_rule_is_colour_only_so_a_chip_box_is_the_box_it_was() -> None:
    body = judge_declared(CALM)
    sizing = [n for n in body if n in BOX_PROPERTIES or n.endswith(("-width", "-style", "-radius"))]
    assert not sizing, body
    assert not [name for name in body if name.startswith("--")], "no new custom property"


def test_the_overdue_the_done_and_the_danger_chips_get_no_rule_from_the_layer() -> None:
    selectors = [s for _, group, _ in judge_rules() for s in group]
    assert not [s for s in selectors if "overdue" in s], "the overdue chip keeps its amber"
    assert not [s for s in selectors if 'data-kind="done"' in s or 'data-kind="danger"' in s]
    assert not [s for s in selectors if s == ".chip" or s.startswith((".chip::", ".chip:"))]


def test_the_overdue_chip_is_still_the_amber_chip_of_styles_css() -> None:
    chip = declared(".chip")
    assert "var(--amber-border)" in chip["border"]
    assert chip["background"] == "var(--amber-bg)"
    assert chip["color"] == "var(--amber-fg)"
    assert chip["border-radius"] == "999px"


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_calm_chip_reads_in_both_themes(theme: str) -> None:
    tokens = _theme(theme)
    body = judge_declared(CALM)
    fill = _resolve(tokens, body["background"])
    text = contrast(_resolve(tokens, body["color"]), fill)
    edge = contrast(_resolve(tokens, body["border-color"]), fill)
    assert text >= TEXT_FLOOR, f"{theme}: the label is {text:.2f} to 1 on the fill"
    assert edge >= TEXT_FLOOR, f"{theme}: the edge is {edge:.2f} to 1 on the fill"


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_calm_chip_differs_from_the_amber_one_in_fill_edge_and_text(theme: str) -> None:
    tokens = _theme(theme)
    amber = (tokens["--amber-border"], tokens["--amber-bg"], tokens["--amber-fg"])
    body = judge_declared(CALM)
    calm = tuple(_resolve(tokens, body[k]) for k in ("border-color", "background", "color"))
    assert all(a != c for a, c in zip(amber, calm, strict=True)), (amber, calm)
