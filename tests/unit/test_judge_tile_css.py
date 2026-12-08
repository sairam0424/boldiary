"""The try-it tile (lane R7, R7-3): the sample-voice button looks like the path that always works.

Today `#sample-button` is a grey tile of the same weight as Mute, yet it is the one path that always works in
a noisy hall: the sample is a recording sent through the same recogniser as the microphone. judge.css gives
the ready tile a 2 px green edge drawn as an inset shadow, a white fill, a green play glyph and a dark label.
It declares no size, border, padding or margin, so the box is the box it was; a disabled tile (while the models
load) keeps exactly the look it has, so nothing looks usable too early; Mute stays quiet.
"""

from __future__ import annotations

import re

import pytest

from tests.helpers.colour import contrast
from tests.helpers.judge_sheet import STATIC, judge_declared, judge_rules
from tests.helpers.page_markup import declared

INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
READY = "#sample-button:not(:disabled)"
BOX_PROPERTIES = (
    "border",
    "padding",
    "margin",
    "width",
    "height",
    "font-size",
    "min-height",
    "min-width",
    "display",
    "position",
    "transform",
    "outline",
    "line-height",
    "gap",
)
EDGE_FLOOR = 3.0  # the ring against what it stands next to
LABEL_FLOOR = 7.0
TILE_MARKUP = (
    '<button id="sample-button" data-testid="sample-button" type="button" disabled>'
    '<span data-i18n="sample.button">नमूना आवाज़ चलाइए</span>'
    '<small class="gloss" lang="en">Play a sample voice</small></button>'
)


def _tile_rules() -> list[tuple[str | None, list[str], dict[str, str]]]:
    return [r for r in judge_rules() if any("#sample-button" in s for s in r[1])]


def _rgb(hex_colour: str) -> str:
    assert re.fullmatch(r"#[0-9A-Fa-f]{6}", hex_colour), hex_colour
    return "rgb({}, {}, {})".format(*(int(hex_colour[i : i + 2], 16) for i in (1, 3, 5)))


def _theme(name: str) -> dict[str, str]:
    """The colour tokens as a theme has them, as rgb() text for the contrast helper."""
    block = declared(":root") if name == "light" else declared('html[data-theme="dark"]')
    merged = {**declared(":root"), **block}
    return {k: _rgb(v) for k, v in merged.items() if re.fullmatch(r"#[0-9A-Fa-f]{6}", v)}


# ---- what the rule says ----


def test_the_ready_tile_gets_a_white_fill_a_green_inset_edge_and_a_dark_label() -> None:
    rule = judge_declared(READY)
    assert rule == {
        "background": "var(--bg)",
        "box-shadow": "inset 0 0 0 2px var(--ok)",
        "color": "var(--fg)",
    }


def test_the_play_glyph_is_green() -> None:
    assert judge_declared(f"{READY}::before") == {"color": "var(--ok)"}


def test_a_hover_still_greys_the_ready_tile_a_little() -> None:
    assert judge_declared("#sample-button:hover:not(:disabled)") == {"background": "var(--surface)"}


def test_on_a_phone_the_tile_in_the_status_strip_is_white_too() -> None:
    """phone-tools.js moves it there, where `#status-pills > #sample-button` (two ids) would keep it grey."""
    assert declared("#status-pills > #sample-button", "@media (max-width: 599px)")[
        "background"
    ] == ("var(--surface)")
    assert judge_declared("#status-pills > #sample-button:not(:disabled)") == {
        "background": "var(--bg)"
    }


def test_no_rule_for_the_tile_can_change_its_box() -> None:
    for _, selectors, rule in _tile_rules():
        moved = [
            name
            for name in rule
            if name in BOX_PROPERTIES or name.startswith(("border", "margin", "padding"))
        ]
        assert not moved, f"{selectors} declares {moved}"
        assert set(rule) <= {"background", "box-shadow", "color"}, f"{selectors}: {sorted(rule)}"


def test_every_rule_for_the_tile_is_for_the_ready_tile_only() -> None:
    for _, selectors, _ in _tile_rules():
        for selector in selectors:
            assert ":not(:disabled)" in selector, f"{selector} would also restyle the disabled tile"
            assert ":disabled" not in selector.replace(":not(:disabled)", "")


def test_the_other_tiles_are_not_touched() -> None:
    text = " ".join(" ".join(selectors) for _, selectors, _ in judge_rules())
    for other in ("mute-toggle", "sample-correct-button", "sample-confirm-button", "mic-button"):
        assert other not in text, other


def test_the_markup_and_so_the_accessible_name_are_unchanged() -> None:
    assert TILE_MARKUP in INDEX
    assert "aria-label" not in re.search(r'<button id="sample-button"[^>]*>', INDEX)[0]  # type: ignore[index]


def test_the_styles_css_rules_the_tile_still_has_are_as_before() -> None:
    assert declared("#tools button").get("min-height") == "66px"
    assert declared("#tools button").get("border-color") == "transparent"
    assert declared("#tools button").get("background") == "var(--surface)"
    assert declared("button:disabled").get("background") == "var(--surface)"


# ---- the numbers, in both themes ----


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_edge_stands_out_from_its_neighbours_and_the_label_reads(theme: str) -> None:
    tokens = _theme(theme)
    ring, fill, label = tokens["--ok"], tokens["--bg"], tokens["--fg"]
    neighbours = {
        "its own fill": fill,
        "the card it stands in (#workbench)": tokens["--bg"],
        "the Mute tile beside it": tokens["--surface"],
        "the page": tokens["--canvas"],
    }
    for name, colour in neighbours.items():
        assert contrast(ring, colour) >= EDGE_FLOOR, f"{theme}: the edge against {name}"
    assert contrast(label, fill) >= LABEL_FLOOR, f"{theme}: the label"
    assert contrast(tokens["--ok"], fill) >= EDGE_FLOOR, f"{theme}: the glyph"


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_a_disabled_tile_still_differs_from_a_ready_one(theme: str) -> None:
    tokens = _theme(theme)
    ready_ring = contrast(tokens["--ok"], tokens["--bg"])
    disabled_label = contrast(tokens["--muted"], tokens["--surface"])
    assert ready_ring >= EDGE_FLOOR, "the ready tile has a ring that is seen"
    assert tokens["--bg"] != tokens["--surface"], "and a different fill"
    assert contrast(tokens["--fg"], tokens["--bg"]) > disabled_label, "and a stronger label"
    assert declared("button:disabled").get("border-color") == "var(--line)"
