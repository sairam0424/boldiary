"""Borders at 3 to 1, line height 1.5, the BP number and the saved quote, read from the style sheet as data.

Borders that identify a card or a control use `--edge`, which is at least 3 to 1 on the white card and on the
page; `--line` keeps its value. Devanagari text has a line height of at least 1.5. The BP number is 32 px. The
saved row's quote is plain ink; red belongs to the chip beside it. The browser checks are
tests/e2e/test_ui_edge_contrast.py and tests/e2e/test_ui_saved_row_colours.py.
"""

from __future__ import annotations

import re

from tests.helpers.page_markup import declared, style_rules

EDGE_BORDERS = (
    "#workbench",
    "#record-rows > div",
    "#readback-text",
    "#household-list li button",
    "#saved-list li",
    "#status-zone",
)
DEVANAGARI_TEXT = (
    "h1",
    "#mic-button",
    ".danger-head strong",
    "#household-list li button > :nth-child(1)",
    "#household-list li button > :nth-child(2)",
    "#record-rows dd:not([class])",
)
MIN_LINE_HEIGHT = 1.5
MIN_EDGE_CONTRAST = 3.0


def _root_colours() -> dict[str, str]:
    return {
        name: re.sub(r"\s*/\*.*", "", value).strip().upper()
        for name, value in declared(":root").items()
        if re.fullmatch(r"#[0-9A-Fa-f]{6}\s*(/\*.*)?", value)
    }


def _luminance(colour: str) -> float:
    red, green, blue = (int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5))
    linear = [
        c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in (red, green, blue)
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(one: str, other: str) -> float:
    high, low = sorted((_luminance(one), _luminance(other)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def test_the_edge_token_is_3_to_1_on_the_white_card_and_on_the_page_and_the_line_is_unchanged() -> (
    None
):
    tokens = _root_colours()
    assert _contrast(tokens["--edge"], tokens["--bg"]) >= MIN_EDGE_CONTRAST
    assert _contrast(tokens["--edge"], tokens["--canvas"]) >= MIN_EDGE_CONTRAST
    assert tokens["--line"] == "#D0D0D0", "--line is pinned and does not change"


def test_cards_rows_household_buttons_and_the_status_strip_are_bordered_in_the_edge_colour() -> (
    None
):
    for selector in EDGE_BORDERS:
        border = declared(selector).get("border", "")
        assert border == "1px solid var(--edge)", f"{selector}: {border}"


def test_the_bar_the_typed_box_the_inputs_and_the_buttons_keep_the_edge_colour() -> None:
    assert declared("#decision-bar").get("border-top") == "2px solid var(--edge)"
    assert declared("#typed-input").get("border") == "2px solid var(--edge)"
    assert declared("#numeric-fix input").get("border") == "2px solid var(--edge)"
    assert declared("button").get("border") == "2px solid var(--edge)"


def test_nothing_that_identifies_a_card_or_a_control_is_bordered_in_the_pale_line() -> None:
    allowed = {
        "button:disabled",
        "#saved-list .saved-quote",
    }  # a disabled control; a dotted divider
    for _, selectors, body in style_rules():
        if any(selector in allowed for selector in selectors):
            continue
        for name, value in body.items():
            if name.startswith("border") and "var(--line)" in value:
                raise AssertionError(f"{selectors}: {name}: {value}")


def test_devanagari_text_has_a_line_height_of_at_least_one_and_a_half() -> None:
    for selector in DEVANAGARI_TEXT:
        line_height = float(declared(selector)["line-height"])
        assert line_height >= MIN_LINE_HEIGHT, f"{selector}: {line_height}"


def test_the_bp_number_is_32px_and_a_missing_bp_keeps_its_28px_words() -> None:
    assert declared('#record-bp:not([data-value=""]) dd:not([class])').get("font-size") == "32px"
    assert declared('#record-bp[data-status="amber"] dd:not([class])').get("font-size") == "28px"


def test_the_saved_quote_is_plain_ink_and_the_chip_beside_it_is_the_red() -> None:
    assert declared("#saved-list .saved-quote").get("color") == "var(--fg)"
    assert declared('.chip[data-kind="danger"]').get("color") == "var(--danger-ink)"
