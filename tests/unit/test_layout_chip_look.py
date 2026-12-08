"""A check-level chip in the danger banner looks different from a red chip, without any change of text.

ui.js writes `data-level` on each chip; the style sheet draws a check with a dashed outline and a decorative
question mark (the same mark the unsure rows use). A red chip, and the banner itself, keep the look they
had: a solid outline in the dark red (`--danger-ink`, which the redesign uses for the banner's text and the
chip's outline, so both read at 10:1 on the pink body) and the banner's 3 px red border. The question mark
is generated content, written with an empty alternative text so a screen reader does not say it.
"""

from __future__ import annotations

from tests.helpers.page_markup import declared, style_rules

CHECK = '#danger-chips li[data-level="check"]'
GLYPH = f"{CHECK}::before"


def test_a_check_chip_has_a_dashed_outline() -> None:
    assert declared(CHECK).get("border-style") == "dashed"


def test_a_check_chip_carries_a_decorative_question_mark() -> None:
    rule = declared(GLYPH)
    assert rule.get("content", "").startswith('"?"')
    assert rule.get("content", "").endswith('/ ""'), "the glyph has an empty alternative text"
    assert rule.get("border-radius") == "50%"


def test_a_red_chip_keeps_its_look() -> None:
    chip = declared("#danger-chips li")
    assert chip.get("border") == "2px solid var(--danger-ink)"
    assert chip.get("color") == "var(--danger-ink)", "the outline follows the text colour"
    assert chip.get("border-radius") == "999px"
    assert chip.get("background") == "var(--bg)"
    assert "border-style" not in chip
    selectors = [s for _, group, _ in style_rules() for s in group]
    assert "#danger-chips li::before" not in selectors, "only a check chip gets the glyph"
    assert not [s for s in selectors if 'li[data-level="red"]' in s], (
        "a red chip is the plain chip, styled by absence"
    )


def test_the_banner_keeps_its_own_rules() -> None:
    banner = declared("#danger-banner")
    assert banner.get("border") == "3px solid var(--danger-edge)"
    assert banner.get("color") == "var(--danger-ink)", (
        "the text is the dark red, 10:1 on the pink body"
    )
    assert banner.get("background") == "var(--danger-bg)"
    assert declared('#danger-banner[data-level="check"]').get("border-color") == (
        "var(--amber-border)"
    )
