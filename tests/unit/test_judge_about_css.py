"""The About trigger and dialog in judge.css (lane R7 tier P1, R7-4b2).

The trigger `#about-open` is an icon-only 48 px button that stands last in the top bar, right of the dark-mode
switch, from 840 px up; the dialog `#about-sheet` is a plain centred sheet. Everything is tokens and plain
lengths: no colour literal, no `!important`, no `url(`, no `color-mix`, no new custom property. The colour
numbers are computed from the token blocks of the light and the dark theme of `styles.css`.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

import pytest

from tests.helpers.colour import contrast
from tests.helpers.judge_sheet import (
    JUDGE_CSS,
    css_length,
    judge_declared,
    judge_rules,
    judge_text,
    strip_comments,
)
from tests.helpers.page_markup import declared

WIDE = "@media (min-width: 1100px)"
FROM_840 = "@media (min-width: 840px)"
# lane R76b: under 375 px the open-items line stacks its two languages
PHONE_OPEN_ITEMS = "@media (max-width: 374px)"
OPEN = "#about-open"
SHEET = "#about-sheet"
SLOT = "calc(56px + var(--target) + var(--s1))"  # the 56 px of styles.css, the 48 px button and its 4 px gap
JUDGE_BYTES_MAX = 6_144  # tier P1 as a whole (test_css_judge_layer.py pins the same whole-file cap)
ABOUT_SHARE_MAX = 2_400  # the rules that mention `about` or `backdrop`: the About item and the picker in its dialog
TEXT_FLOOR = 4.5
HEX = re.compile(r"#[0-9A-Fa-f]{6}")


def _theme(name: str) -> dict[str, str]:
    """The colour tokens of one theme (the dark block laid over the light one) as hex text."""
    merged = declared(":root")
    if name == "dark":
        merged = {**merged, **declared('html[data-theme="dark"]')}
    return {k: v for k, v in merged.items() if HEX.fullmatch(v)}


def _rgb(hex_colour: str) -> str:
    return "rgb({}, {}, {})".format(*(int(hex_colour[i : i + 2], 16) for i in (1, 3, 5)))


def _colour(theme: dict[str, str], value: str) -> str:
    match = re.search(r"var\((--[\w-]+)\)", value)
    assert match, f"not a token: {value}"
    return _rgb(theme[match.group(1)])


def _px(value: str) -> float:
    token = re.fullmatch(r"var\((--[\w-]+)\)", value)
    if token:
        value = declared(":root")[token.group(1)]
    assert value.endswith("px"), value
    return float(value[:-2])


# ---- the size and the rule of the sheet ----


def _rule_texts(css: str) -> Iterator[tuple[str, str]]:
    """(selector, the rule as written from its selector to its closing brace) for every style rule, `@media` opened."""
    at = 0
    while (brace := css.find("{", at)) >= 0:
        prelude = " ".join(css[at:brace].split())
        depth, end = 1, brace + 1
        while depth:
            depth += (css[end] == "{") - (css[end] == "}")
            end += 1
        if prelude.startswith("@media"):
            yield from _rule_texts(css[brace + 1 : end - 1])
        else:
            yield prelude, css[at:end].strip()
        at = end


def about_share_bytes(css: str) -> int:
    """The bytes of the rules whose selector mentions `about` or `backdrop` (comments, `@media` lines and the space
    between rules are not counted): what the About item and the picker inside its dialog cost together."""
    return sum(
        len(rule.encode("utf-8"))
        for selector, rule in _rule_texts(strip_comments(css))
        if "about" in selector or "backdrop" in selector
    )


def test_the_sheet_is_within_the_tier_cap_and_the_about_rules_within_their_own_share() -> None:
    size = JUDGE_CSS.stat().st_size
    assert size <= JUDGE_BYTES_MAX, f"{size} bytes, the tier's limit is {JUDGE_BYTES_MAX}"
    share = about_share_bytes(judge_text())
    assert share <= ABOUT_SHARE_MAX, (
        f"the rules that mention about or backdrop are {share} bytes, their share is {ABOUT_SHARE_MAX}"
    )
    assert judge_declared(SHEET), "the dialog has a rule"


def test_the_share_counts_the_rules_that_mention_about_or_backdrop_and_nothing_else() -> None:
    css = (
        "/* about: a comment is not a rule */\n.steps { gap: 28px; }\n#about-x { top: 0; }\n"
        "@media (min-width: 840px) {\n  .about-sample { top: 1px; }\n  #net-banner { right: 0; }\n}\n"
        "dialog::backdrop { opacity: .45; }\n"
    )
    counted = [
        "#about-x { top: 0; }",
        ".about-sample { top: 1px; }",
        "dialog::backdrop { opacity: .45; }",
    ]
    assert about_share_bytes(css) == sum(len(rule) for rule in counted)


def test_the_new_rules_use_tokens_and_plain_lengths_only() -> None:
    text = strip_comments(judge_text()).lower()
    for banned in ("!important", "url(", "@import", "color-mix", "prefers-color-scheme"):
        assert banned not in text, banned
    for _, selectors, body in judge_rules():
        if not any("about" in s or "backdrop" in s for s in selectors):
            continue
        assert not [n for n in body if n.startswith("--")], (
            f"{selectors} declares a custom property"
        )
        for name in ("background", "color", "border", "border-color"):
            if name in body:
                assert "var(--" in body[name], f"{selectors}: {name}: {body[name]}"
                assert not re.search(r"#[0-9a-f]{3,8}\b|rgb|hsl", body[name]), body[name]


def test_a_picker_that_overshoots_its_share_by_one_byte_is_seen() -> None:
    """A synthetic sheet text (the file is never touched): today's rules plus one picker rule of a chosen size."""
    base = judge_text()
    room = ABOUT_SHARE_MAX - about_share_bytes(base)
    assert room > 0, "the share is already used up"

    def with_picker_rule(size: int) -> str:
        head = ".about-sample { top: 0;"
        return f"{base}\n{head}{' ' * (size - len(head) - 1)}}}\n"

    assert about_share_bytes(with_picker_rule(room)) == ABOUT_SHARE_MAX
    assert about_share_bytes(with_picker_rule(room + 1)) == ABOUT_SHARE_MAX + 1


# ---- the trigger ----


def test_the_trigger_is_a_48_px_square_icon_and_is_not_drawn_below_840_px() -> None:
    base = judge_declared(OPEN)
    assert base["display"] == "none", "hidden by default"
    assert _px(base["width"]) == 48
    assert _px(declared("button")["min-height"]) == 48, (
        "the base button rule gives the 48 px height"
    )
    assert base["padding"] == "0" and base["margin-left"] == "var(--s1)"
    assert [
        m for m, s, b in judge_rules() if OPEN in s and "display" in b and b["display"] != "none"
    ] == [FROM_840]


@pytest.mark.parametrize("child", ["span", ".gloss"])
def test_its_label_and_gloss_are_hidden_the_way_the_theme_switch_hides_its_words(
    child: str,
) -> None:
    hidden = judge_declared(f"{OPEN} > {child}")
    assert hidden and hidden == declared("#theme-toggle > *")


def test_nothing_hides_the_glyph_so_the_accessible_name_stays_and_the_icon_shows() -> None:
    selectors = {s for _, group, _ in judge_rules() for s in group if s.startswith(OPEN)}
    assert selectors == {OPEN, f"{OPEN} > span", f"{OPEN} > .gloss"}, selectors


def test_exactly_three_media_queries_and_the_840_px_one_holds_two_rules() -> None:
    assert {m for m, _, _ in judge_rules() if m} == {WIDE, FROM_840, PHONE_OPEN_ITEMS}
    inside = [(s, b) for m, s, b in judge_rules() if m == FROM_840]
    assert inside == [([OPEN], {"display": "inline-grid"}), (["#net-banner"], {"right": SLOT})], (
        inside
    )


def test_the_offline_notice_stands_left_of_the_switch_and_the_button() -> None:
    """Its `right` is what styles.css keeps free for the switch plus the box and the margin of the trigger."""
    tokens = declared(":root")
    keeps = css_length(declared("#net-banner", "@media (min-width: 600px)")["right"], tokens)
    own = judge_declared(OPEN)
    trigger = css_length(own["width"], tokens) + css_length(own["margin-left"], tokens)
    assert css_length(judge_declared("#net-banner", FROM_840)["right"], tokens) == keeps + trigger


# ---- the dialog ----


def test_the_dialog_box_is_the_brief_and_never_sets_display() -> None:
    sheet = judge_declared(SHEET)
    assert sheet["width"] == "min(720px, calc(100vw - 32px))"
    assert sheet["max-height"] == "calc(100dvh - 32px)" and sheet["overflow-y"] == "auto"
    assert sheet["padding"] == "24px" and sheet["border-radius"] == "16px"
    assert sheet["border"] == "2px solid var(--edge)" and sheet["background"] == "var(--bg)"
    assert "display" not in sheet and "position" not in sheet, "a closed dialog must stay closed"


def test_the_backdrop_is_the_text_colour_at_45_percent_and_nothing_else() -> None:
    assert judge_declared("dialog::backdrop") == {"background": "var(--fg)", "opacity": ".45"}


def test_the_title_and_the_rows_have_the_sizes_of_the_brief() -> None:
    title = judge_declared("#about-title")
    assert (title["font-size"], title["font-weight"]) == ("28px", "700")
    row = judge_declared(".about-row p")
    assert (row["font-size"], row["font-weight"]) == ("20px", "600")
    gloss = judge_declared(".about-row .gloss")
    assert (gloss["font-size"], gloss["color"]) == ("16px", "var(--muted)")


def test_the_probe_button_is_56_px_and_the_close_button_48_px_at_least() -> None:
    assert _px(judge_declared("#about-probe")["min-height"]) == 56
    close = judge_declared("#about-close").get("min-height") or declared("button")["min-height"]
    assert _px(close) == 48


# ---- the colours ----


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_every_colour_pair_reads_at_4_5_to_1_in_both_themes(theme: str) -> None:
    tokens = _theme(theme)
    sheet = judge_declared(SHEET)
    fill = _colour(tokens, sheet["background"])
    edge = _colour(tokens, sheet["border"])
    button = declared("button")
    trigger_fill = _colour(tokens, judge_declared(OPEN)["background"])
    pairs = {
        "dialog text": (_colour(tokens, "var(--fg)"), fill),
        "gloss": (_colour(tokens, judge_declared(".about-row .gloss")["color"]), fill),
        "dialog edge": (edge, fill),
        "trigger glyph": (_colour(tokens, button["color"]), trigger_fill),
        "trigger edge": (_colour(tokens, button["border"]), trigger_fill),
    }
    for name, (front, back) in pairs.items():
        assert contrast(front, back) >= TEXT_FLOOR, (
            f"{theme}: {name} is {contrast(front, back):.2f} to 1"
        )


# ---- the picker and the actions row (lane R7-5b1) ----

PICK = "#about-samples"


def test_the_probe_and_close_buttons_stand_side_by_side_in_a_two_column_grid_with_a_token_gap() -> (
    None
):
    row = judge_declared(".about-actions")
    assert row["display"] == "grid"
    assert row["grid-template-columns"] == "repeat(2, minmax(0, 1fr))"
    assert re.fullmatch(r"var\(--s\d\)", row["gap"]), row["gap"]


def test_the_summary_is_a_48_px_target_with_the_pointer_the_row_type_scale_and_its_marker() -> None:
    summary = judge_declared(f"{PICK} > summary")
    assert _px(summary["min-height"]) == 48 and summary["cursor"] == "pointer"
    assert (summary["font-size"], summary["font-weight"]) == ("20px", "600")
    assert "display" not in summary and "list-style" not in summary, "the marker stays"
    assert "marker" not in strip_comments(judge_text()), "no rule hides or restyles the marker"
    assert declared(".gloss")["font-size"] == "16px", "its gloss is the base 16 px --muted line"


def test_the_sample_list_is_a_plain_three_column_grid_with_a_gap() -> None:
    items = judge_declared(f"{PICK} ul")
    assert items["list-style"] == "none" and items["padding"] == "0" and items["margin"] == "0"
    assert items["display"] == "grid"
    assert items["grid-template-columns"] == "repeat(3, minmax(0, 1fr))"
    assert re.fullmatch(r"var\(--s\d\)", items["gap"]), items["gap"]


def test_the_sample_buttons_are_full_width_56_px_and_set_the_hindi_at_18_px_600() -> None:
    button = judge_declared(f"{PICK} button")
    assert button["width"] == "100%" and _px(button["min-height"]) == 56
    assert (button["font-size"], button["font-weight"]) == ("18px", "600")


def test_the_picker_rules_declare_no_colour_so_the_pinned_pairs_are_the_only_ones() -> None:
    for selector in (
        f"{PICK} > summary",
        f"{PICK}[open] > summary",
        f"{PICK} ul",
        f"{PICK} button",
        PICK,
    ):
        rule = judge_declared(selector)
        assert rule, f"{selector} has no rule"
        assert not {"color", "background", "border", "border-color"} & set(rule), selector


def test_the_closed_summary_adds_no_space_below_it() -> None:
    assert "margin-bottom" not in judge_declared(f"{PICK} > summary")
    assert _px(judge_declared(f"{PICK}[open] > summary")["margin-bottom"]) > 0


def test_the_three_story_buttons_are_the_same_height_each_item_stretches_and_its_button_fills_it() -> (
    None
):
    item, button = judge_declared(f"{PICK} li"), judge_declared(f"{PICK} button")
    assert item["display"] == "grid", "the item is a grid whose one cell the button fills"
    assert button["height"] == "100%", "the button is as tall as its stretched item"
