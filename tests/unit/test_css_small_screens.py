"""The offline notice, the BP row's header and the BP sheet on a small screen, read from the style sheet as data.

Below 600 px the offline notice has a slot of its own under the title (22 px, so that the band between the
title and the card is no more than 40 px while the line is online; the notice hangs over the gap and the blank
top of the card when it shows), and from 600 px it floats beside the title. On a narrow phone the source of the BP row takes the line under the heard
words and the BP button stays on the header line. In a short wide window (a phone on its side) the BP sheet is
one strip, so the banner above it stays in view. The browser checks are tests/e2e/test_ui_notice_clear.py and
tests/e2e/test_ui_layout_missing_first.py.
"""

from __future__ import annotations

import re

from tests.helpers.page_markup import STATIC, declared

PHONE = "@media (max-width: 599px)"
NARROW = "@media (max-width: 379px)"
SHORT_LANDSCAPE = "@media (max-height: 560px) and (min-width: 600px) and (max-width: 999px)"


BAND_PX = 40  # the blank band between the title and the card while the line is online (R3-4)
MAIN_GAP_PX = 16  # the grid gap of the page, between the title's row and the card
ROW_GAP_PX = 4  # --s1, between the title and the slot


def test_the_offline_notice_has_a_slot_below_600px_and_floats_beside_the_title_above() -> None:
    assert declared("#net-banner").get("position") == "absolute"
    notice = declared("#net-banner", PHONE)
    assert notice.get("position") == "relative", (
        "it takes no room of its own: it hangs over the slot's end"
    )
    assert int(notice.get("z-index", "0")) >= 1, "and is drawn over what follows"
    topbar = declared("#topbar", PHONE)
    assert topbar.get("display") == "grid"
    match = re.fullmatch(r"auto (\d+)px", topbar.get("grid-template-rows", ""))
    assert match, topbar.get("grid-template-rows")
    assert topbar.get("row-gap") == "var(--s1)", (
        "the notice keeps 4 px from the last line of the title"
    )
    assert int(match.group(1)) + ROW_GAP_PX + MAIN_GAP_PX <= BAND_PX, (
        "a dead band between the title and the card"
    )
    assert "left" not in notice, "the notice is not placed over the title"


def test_on_a_narrow_phone_the_source_of_the_bp_row_takes_the_line_under_the_heard_words() -> None:
    source = declared("#record-bp .source", NARROW)
    assert source.get("grid-column") == "1 / -1"
    assert int(source["grid-row"]) > int(declared("#record-rows .quote")["grid-row"])
    assert "grid-row" not in declared("#record-rows .row-fix", NARROW), (
        "the BP button stays on the header line, above its value"
    )


def test_the_bp_sheet_is_a_strip_under_the_banner_in_a_short_wide_window() -> None:
    sheet = declared("#numeric-fix", SHORT_LANDSCAPE)
    assert sheet.get("left") == "0" and sheet.get("transform") == "none"
    assert declared("#numeric-fix .numfix-actions", SHORT_LANDSCAPE).get("grid-column") == "2"
    assert declared("#numeric-fix .numfix-fields", SHORT_LANDSCAPE).get("grid-column") == "1"


PHONE_600_TALL = "@media (max-width: 599px) and (max-height: 600px)"
PHONE_640_TALL = "@media (max-width: 599px) and (max-height: 640px)"
BANNER_TITLE_FLOOR_PX = 28  # the banner's title is never smaller than this (AC6)
PHONE_BAR_PX = 141  # the pinned bar of a phone no taller than 640 px


def test_a_short_phone_tightens_the_banner_and_keeps_its_title_at_its_floor() -> None:
    title = declared(".danger-head strong", PHONE_600_TALL)
    assert int(title["font-size"].removesuffix("px")) >= BANNER_TITLE_FLOOR_PX
    assert declared(".danger-head", PHONE_600_TALL).get("padding-block") == "var(--s2)"
    assert "line-height" not in title, "a Devanagari title keeps its 1.5 line height"
    assert declared(".danger-body", PHONE_600_TALL) == {}, (
        "the body keeps its padding: the banner keeps at least the area of the plain page's (260 px tall at 320 px)"
    )


def test_the_room_kept_for_the_bar_of_a_phone_no_taller_than_640px_is_the_bar() -> None:
    value = declared(":root", PHONE_640_TALL).get("--bar-h", "")
    match = re.fullmatch(r"max\((\d+)px, var\(--bar-live, 0px\)\)", value)
    assert match, value
    assert int(match.group(1)) >= PHONE_BAR_PX, "the start value is less than the bar's real height"


def test_the_confirmation_of_a_save_stands_in_the_flow_and_a_hint_keeps_its_place_at_the_top() -> (
    None
):
    saved = declared('#toast[data-tone="ok"]')
    assert saved.get("position") == "static", "a confirmation is no layer over the page"
    assert saved.get("transform") == "none" and saved.get("max-width") == "none"
    assert declared("#toast").get("top") == "var(--s3)", "a plain toast keeps its place at the top"
    assert "data-place" not in (STATIC / "styles.css").read_text(encoding="utf-8"), (
        "a failed save has no toast"
    )
