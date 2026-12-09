"""The open-items line stacks its English under its Hindi on a phone under 375 px (lane R76b).

Why: since the label of an open BP reads "बीपी दर्ज नहीं हुआ" the one-row line (icon, words, English, chevron)
needs about 300 to 343 px, more than the 274 px that `styles.css` budgeted for "1 बात जाँचनी है". Under 375 px
the Hindi words wrapped to a second row, the pill was 74 px high instead of 48, the pinned bar grew from 141 to
about 167 px and covered the lowest line of the BP row (the room `focusRecord` keeps is 142 + 10 px). The
judge layer therefore ends with one `@media (max-width: 374px)` block that puts the English word under the Hindi
words, the way Save does, so the line needs about 165 px and cannot wrap at any phone width. From 375 px up
nothing changes.

Lane R77a: the Hindi line used to sit flush against the dashed top border (block padding 0, so the top of the
shirorekha touched it at 320 x 568 and 360 x 640). The pill now keeps 3 px of clearance above the Hindi line and
the same room comes out of the English line (line-height 1.1 instead of 1.3), so the pill (48.0 px) and the pinned
bar do not grow.

The arithmetic below is read from the style sheets (nothing is measured): it is a model, not a browser. The
browser checks are the five e2e cases of the first batch (`test_ui_idle_fit.py`, `test_ui_state_notices.py`,
`test_ui_layout_missing_first.py`), which the owner's muted batch re-runs after this commit.
"""

from __future__ import annotations

import re

from tests.helpers.judge_sheet import (
    JUDGE_CSS,
    judge_declared,
    judge_rules,
    judge_text,
    strip_comments,
)
from tests.helpers.page_markup import declared

PHONE = "@media (max-width: 374px)"
SHORT_PHONE = "@media (max-width: 599px) and (max-height: 640px)"
OPEN = "#open-items"
JUDGE_BYTES_MAX = 6_144
PILL_MAX_PX = 56  # the limit of tests/e2e/test_ui_idle_fit.py for the open-items line
PILL_MIN_PX = 48  # the touch floor (--target)
BAR_MAX_PX = 142  # the room `--bar-h` keeps for the pinned bar on a phone up to 640 px tall
CLEARANCE_MIN_PX = 3  # lane R77a: the room between the dashed top border and the Hindi line
# lane R76b: the pill was 2 x 2 px border + 0 padding + 18 px x 1.3 words + 16 px x 1.3 English
PILL_BEFORE_PX = 48.2
BAR_BEFORE_PX = 141.0  # lane R76b: the plain pinned bar at 320 x 568 with that pill (modelled)
EPSILON_PX = 0.01


def _px(value: str) -> float:
    """A length of the style sheets in px: a number with or without `px`, or one `var(--token)` of `:root`."""
    token = re.fullmatch(r"var\((--[\w-]+)\)", value.strip())
    if token:
        return _px(declared(":root")[token.group(1)])
    found = re.fullmatch(r"(-?\d+(?:\.\d+)?)(?:px)?", value.strip())
    assert found, f"not a plain length: {value!r}"
    return float(found.group(1))


def _phone_rules() -> list[tuple[list[str], dict[str, str]]]:
    return [(selectors, body) for media, selectors, body in judge_rules() if media == PHONE]


def _phone_padding_block() -> tuple[float, float]:
    """(top, bottom) block padding of the stacked pill. The inline padding of styles.css is never touched."""
    body = judge_declared(OPEN, PHONE)
    assert "padding" not in body, "the shorthand would reset the inline padding of styles.css"
    assert not {"padding-inline", "padding-left", "padding-right"} & set(body), body
    if "padding-block" in body:
        assert not {"padding-top", "padding-bottom"} & set(body), body
        sides = body["padding-block"].split()
        assert len(sides) in (1, 2), sides
        return _px(sides[0]), _px(sides[-1])
    return _px(body["padding-top"]), _px(body["padding-bottom"])


def _stacked_pill_px() -> float:
    """The open-items line under 375 px: borders, the block padding, the words line, the English line."""
    base = declared(OPEN)
    border = _px(base["border"].split()[0])
    top, bottom = _phone_padding_block()
    words = _px(base["font-size"]) * float(judge_declared(f"{OPEN} > span", PHONE)["line-height"])
    english_line = _px(declared(".gloss")["font-size"]) * float(
        judge_declared(f"{OPEN} > .gloss", PHONE)["line-height"]
    )
    return max(_px(base["min-height"]), 2 * border + top + bottom + words + english_line)


def _plain_bar_px() -> float:
    """The plain pinned bar at 320 x 568: border, two paddings, the gap, the open-items pill and Save."""
    bar = declared("#decision-bar")
    return (
        _px(bar["border-top"].split()[0])
        + 2 * _px(declared("#decision-bar", SHORT_PHONE)["padding-block"])
        + _px(bar["gap"])
        + _stacked_pill_px()
        + _save_px()
    )


def _save_px() -> float:
    """Save on a phone up to 640 px tall: two stacked lines in a padded, bordered button of at least 56 px."""
    button = declared("button")
    padding_block = _px(button["padding"].split()[0])
    border = _px(button["border"].split()[0])
    words = _px(button["font-size"]) * float(button["line-height"])
    english = declared(".gloss")
    english_line = _px(english["font-size"]) * float(english["line-height"])
    floor = _px(declared("#confirm-button", SHORT_PHONE)["min-height"])
    return max(floor, 2 * padding_block + 2 * border + words + english_line)


# ---- (a) one block, under 375 px, nothing else ----


def test_exactly_one_374_px_block_exists_and_it_holds_only_open_items_rules() -> None:
    assert strip_comments(judge_text()).count(PHONE) == 1
    rules = _phone_rules()
    assert rules, "the block holds no rule"
    assert all(
        s == OPEN or s.startswith((f"{OPEN} ", f"{OPEN}::")) for sel, _ in rules for s in sel
    ), rules


def test_from_375_px_up_the_sheet_does_not_touch_the_open_items_line() -> None:
    elsewhere = [
        (media, selectors)
        for media, selectors, _ in judge_rules()
        if media != PHONE and any(s.startswith(OPEN) for s in selectors)
    ]
    assert elsewhere == [], elsewhere


# ---- (b) the stacked layout ----


def test_the_english_word_goes_under_the_hindi_words_in_the_second_row_of_the_middle_column() -> (
    None
):
    gloss = judge_declared(f"{OPEN} > .gloss", PHONE)
    assert (gloss["grid-column"], gloss["grid-row"]) == ("2", "2")
    assert gloss["margin-inline-start"] == "0", "the gap to the words was for the one-row line"
    words = judge_declared(f"{OPEN} > span", PHONE)
    assert words["line-height"] == "1.3" and words["text-align"] == "start"


def test_the_icon_and_the_chevron_span_both_rows_and_the_columns_are_icon_words_chevron() -> None:
    assert judge_declared(OPEN, PHONE)["grid-template-columns"] == "auto minmax(0, 1fr) auto"
    assert judge_declared(f"{OPEN}::before", PHONE)["grid-row"] == "1 / span 2"
    chevron = judge_declared(f"{OPEN}::after", PHONE)
    assert (chevron["grid-column"], chevron["grid-row"]) == ("3", "1 / span 2")


def test_neither_language_is_hidden_and_the_icons_keep_their_masks() -> None:
    hiding = {
        "display": {"none"},
        "visibility": {"hidden", "collapse"},
        "opacity": {"0"},
        "font-size": {"0", "0px"},
        "clip-path": {"inset(50%)"},
    }
    for _, body in _phone_rules():
        for name, value in body.items():
            assert value not in hiding.get(name, set()), (name, value)
        assert not {"--icon", "mask", "-webkit-mask", "width", "height", "position"} & set(body), (
            body
        )


# ---- (c) the room: the pill and the pinned bar ----


def test_the_stacked_pill_is_at_least_the_touch_floor_and_at_most_the_limit_of_the_idle_fit_test() -> (
    None
):
    assert "min-height" not in judge_declared(OPEN, PHONE), (
        "the 48 px floor of styles.css must stay"
    )
    assert _px(declared(OPEN)["min-height"]) >= PILL_MIN_PX
    assert PILL_MIN_PX <= _stacked_pill_px() <= PILL_MAX_PX, _stacked_pill_px()


def test_the_pinned_bar_at_320_by_568_stays_inside_the_room_the_scroll_margin_keeps() -> None:
    plain = _plain_bar_px()
    kept = re.fullmatch(
        r"max\((\d+)px, var\(--bar-live, 0px\)\)", declared(":root", SHORT_PHONE)["--bar-h"]
    )
    assert kept, declared(":root", SHORT_PHONE)
    assert plain <= BAR_MAX_PX, plain
    assert plain <= float(kept.group(1)), (plain, kept.group(1))


# ---- (c2) lane R77a: the clearance above the Hindi line ----


def test_the_hindi_line_keeps_at_least_3_px_of_clearance_under_the_dashed_top_border() -> None:
    top, _ = _phone_padding_block()
    assert top >= CLEARANCE_MIN_PX, top


def test_the_clearance_comes_out_of_the_english_line_so_the_pill_and_the_bar_do_not_grow() -> None:
    gloss = float(judge_declared(f"{OPEN} > .gloss", PHONE)["line-height"])
    assert 1.0 <= gloss < float(declared(".gloss")["line-height"]), (
        "the English line is the one that gives the room, and never gets shorter than its own font size"
    )
    assert _stacked_pill_px() <= PILL_BEFORE_PX + EPSILON_PX, _stacked_pill_px()
    assert _plain_bar_px() <= BAR_BEFORE_PX + EPSILON_PX, _plain_bar_px()


def test_the_phone_block_never_touches_the_inline_padding_of_the_line() -> None:
    body = judge_declared(OPEN, PHONE)
    assert "padding" not in body
    assert not {"padding-inline", "padding-left", "padding-right"} & set(body), body


# ---- (d) the file ----


def test_the_judge_sheet_stays_inside_its_byte_cap() -> None:
    assert JUDGE_CSS.stat().st_size <= JUDGE_BYTES_MAX
