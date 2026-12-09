"""The dark-mode switch: its markup, its 48 px icon, its place in the top bar, read from the page and the sheet.

One button, `#theme-toggle`, at the right end of the top bar from 600 px and in the title row of a phone, left
of the mute icon. It is an icon (a moon in light, a sun in dark) and its words are only for screen readers: the
name is fixed ("डार्क मोड", Dark mode) and `aria-pressed` says whether dark is on. The place is checked by
arithmetic from the style sheet and the advance widths of the real font files (a measurement in a browser is
tests/e2e/test_ui_theme.py, which is written in lane R6 and run later with the sound off).
"""

from __future__ import annotations

import json
import re

import pytest
from fontTools.ttLib import TTFont

from tests.helpers.page_markup import STATIC, declared, parse_page, style_rules

HI = json.loads((STATIC / "i18n" / "hi.json").read_text(encoding="utf-8"))
INDEX = (STATIC / "index.html").read_text(encoding="utf-8")
PHONE = "@media (max-width: 599px)"
TABLET = "@media (min-width: 600px)"
FONT_FILES = {400: "Hind-Regular", 500: "Hind-Medium", 600: "Hind-SemiBold", 700: "Hind-Bold"}
TITLE_CLEARANCE_PX = 8  # between the controls, and between the title and the first of them
AIR_BESIDE_TITLE_PX = 16  # what tests/e2e/test_ui_notice_clear.py asks of the notice
PAGE_MAX_PX = 1200  # main { max-width: 75rem }


# ---- the markup ----


def test_the_switch_is_one_button_in_the_top_bar_between_the_title_and_the_notice() -> None:
    page = parse_page()
    toggle = page.by_id("theme-toggle")
    assert toggle.tag == "button" and toggle.attrs.get("type") == "button"
    assert toggle.attrs.get("data-testid") == "theme-toggle"
    assert toggle.parent is page.by_id("topbar")
    order = [child.attrs.get("id") or child.tag for child in page.by_id("topbar").children]
    assert order == ["h1", "steps-top", "theme-toggle", "net-banner", "about-open"], order


def test_the_switch_says_whether_dark_is_on_and_its_name_never_changes() -> None:
    toggle = parse_page().by_id("theme-toggle")
    assert toggle.attrs.get("aria-pressed") == "false", "light is the default"
    assert "aria-label" not in toggle.attrs and "title" not in toggle.attrs, (
        "its words are its name"
    )
    assert [c.tag for c in toggle.children] == ["span", "small"]
    span, gloss = toggle.children
    assert span.attrs.get("data-i18n") == "theme.toggle"
    assert gloss.attrs.get("class") == "gloss" and gloss.attrs.get("lang") == "en"


def test_the_words_are_one_new_key_and_the_page_writes_them_as_the_dictionary_does() -> None:
    assert HI["theme.toggle"] == "डार्क मोड"
    assert (
        '<span data-i18n="theme.toggle">डार्क मोड</span><small class="gloss" lang="en">Dark mode</small>'
        in INDEX
    )


# ---- the box and the icon ----


def test_the_switch_is_a_48_px_square_with_the_words_taken_out_of_the_flow() -> None:
    assert declared(":root")["--target"] == "48px"
    assert declared("button").get("min-height") == "var(--target)"
    own = declared("#theme-toggle")
    assert own.get("width") == "var(--target)", (
        "48 px wide, and at least 48 px tall by the button rule"
    )
    assert own.get("padding") == "0"
    hidden = declared("#theme-toggle > *")
    assert hidden.get("position") == "absolute" and hidden.get("left") == "-9999px"
    assert hidden.get("width") == "1px" and hidden.get("height") == "1px"
    assert hidden.get("clip-path") == "inset(50%)", "present for a screen reader, not drawn"


def test_the_icon_is_a_moon_in_light_and_a_sun_while_dark_is_on() -> None:
    assert declared("#theme-toggle").get("--icon") == "var(--i-moon)"
    assert declared('#theme-toggle[aria-pressed="true"]').get("--icon") == "var(--i-sun)"
    drawn = [body for _, selectors, body in style_rules() if "#theme-toggle::before" in selectors]
    assert any("mask" in body for body in drawn), "the icon is a mask, like the others"
    assert declared("#theme-toggle::before").get("margin") == "0"
    for name in ("--i-moon", "--i-sun"):
        assert declared(":root")[name].startswith('url("data:image/svg+xml,'), name


# ---- the place ----


def test_from_600px_it_is_at_the_right_end_and_the_header_does_not_grow() -> None:
    assert declared("#theme-toggle").get("margin-left") == "auto"
    assert (
        declared("#topbar").get("display") == "flex"
        and declared("#topbar").get("min-height") == "56px"
    )
    for media in (
        "@media (max-height: 560px) and (min-width: 600px)",
        "@media (min-width: 1000px) and (max-height: 860px)",
    ):
        assert declared("#topbar", media).get("min-height") == "48px", media


def test_on_a_phone_the_switch_and_the_mute_icon_are_two_columns_of_the_title_row() -> None:
    topbar = declared("#topbar", PHONE)
    assert topbar.get("grid-template-columns") == "minmax(0, 1fr) auto auto"
    assert topbar.get("column-gap") == "var(--s2)", "8 px between the controls"
    theme, mute = (
        declared("#topbar > #theme-toggle", PHONE),
        declared("#topbar > #mute-toggle", PHONE),
    )
    assert (theme.get("grid-column"), mute.get("grid-column")) == ("2", "3"), "theme, then mute"
    assert theme.get("grid-row") == mute.get("grid-row") == "1"
    assert theme.get("margin-top") == mute.get("margin-top"), "the two sit on one line"
    assert int(theme["z-index"]) >= int(declared("#net-banner", PHONE)["z-index"]), (
        "never under the notice"
    )
    assert declared("#topbar h1", PHONE).get("grid-column") == "1 / -1", "the title is not squeezed"
    assert declared("#net-banner", PHONE).get("grid-column") == "1 / -1"


def _width(weight: int, size: float, text: str) -> float:
    """The advance width of `text` in the real Hind file (no shaping: the text has no conjunct or reordering)."""
    font = TTFont(STATIC / "fonts" / f"{FONT_FILES[weight]}.woff2")
    cmap, hmtx = font.getBestCmap(), font["hmtx"]
    return sum(hmtx[cmap[ord(c)]][0] for c in text) * size / font["head"].unitsPerEm


def _px(value: str) -> float:
    assert value.endswith("px"), value
    return float(value.removesuffix("px"))


def _title_parts() -> tuple[float, float, float]:
    """(first line: logo, gap, name; stacked: logo, gap, the English line; beside: logo, gap, name, gap, English).

    The title is as wide as its widest line: the first of the two stacked lines below 1000 px, and on a laptop
    under 860 px tall the English line stands beside the name (one row).
    """
    h1 = declared("h1")
    logo = _px(declared("#topbar h1::before")["width"])
    gap = _px(declared(":root")["--s3"])
    assert h1["column-gap"] == "var(--s3)"
    name = _width(int(h1["font-weight"]), _px(h1["font-size"]), HI["app.name"])
    found = re.search(r'<h1>.*?<small class="gloss" lang="en">([^<]*)</small></h1>', INDEX)
    assert found
    gloss = declared(".gloss")
    english = _width(int(gloss["font-weight"]), _px(gloss["font-size"]), found.group(1))
    return logo + gap + name, logo + gap + max(name, english), logo + gap + name + gap + english


def test_at_320_the_first_line_of_the_title_does_not_touch_the_two_icons() -> None:
    first_line, _, _ = _title_parts()
    width = 320 - 2 * _px(declared(":root")["--gutter"])  # the top bar
    target, gap = _px(declared(":root")["--target"]), _px(declared(":root")["--s2"])
    theme_left = width - target - gap - target
    assert first_line + TITLE_CLEARANCE_PX <= theme_left, (
        f"the first line of the title ends at {first_line:.0f} px, the theme icon starts at {theme_left:.0f} px"
    )


def _notice_widest() -> float:
    """The notice on one line: its words, the icon and the gap before it, the padding and the border."""
    notice = declared("#net-banner")
    text = _width(int(notice["font-weight"]), _px(notice["font-size"]), HI["net.offline"])
    icon = 1.25 * _px(notice["font-size"])  # the icon rule: width 1.25em
    gap = _px(declared(":root")["--s2"])
    assert notice["padding"] == "var(--s2) var(--s3)" and notice["gap"] == "var(--s2)"
    return text + icon + gap + 2 * _px(declared(":root")["--s3"]) + 2 * 2


def test_from_600px_the_offline_notice_stands_left_of_the_switch_and_keeps_its_air_from_the_title() -> (
    None
):
    notice = declared("#net-banner", TABLET)
    right = _px(notice["right"])
    target, gap = _px(declared(":root")["--target"]), _px(declared(":root")["--s2"])
    assert right >= target + gap, "the notice ends 8 px before the switch begins"
    reserve = re.fullmatch(r"min\(calc\(100% - (\d+)px\), 30rem\)", notice["max-width"])
    assert reserve, notice["max-width"]
    _, stacked, beside = _title_parts()
    widest = _notice_widest()
    worst = float("inf")
    for viewport in range(600, 1441):
        gutter = 32 if viewport >= 1440 else 24
        top_bar = min(viewport, PAGE_MAX_PX) - 2 * gutter
        width = min(widest, top_bar - right, top_bar - float(reserve.group(1)), 30 * 16)
        left = top_bar - right - width
        worst = min(worst, left - (beside if viewport >= 1000 else stacked))
    assert worst >= AIR_BESIDE_TITLE_PX, (
        f"the notice is {worst:.1f} px from the title at its worst width"
    )


def test_the_old_tablet_only_override_of_the_notice_width_is_gone() -> None:
    sizes = [
        media
        for media, selectors, body in style_rules()
        if "#net-banner" in selectors and "max-width" in body
    ]
    assert sizes == [TABLET], sizes


@pytest.mark.parametrize("media", [PHONE])
def test_the_phone_notice_slot_is_not_touched_by_the_new_column(media: str) -> None:
    topbar = declared("#topbar", media)
    assert topbar.get("grid-template-rows", "").startswith("auto ")
    assert topbar.get("row-gap") == "var(--s1)"
