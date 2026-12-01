"""A pair of numbers does not wrap, and the room kept for the pinned bar is its real height, read from the style sheet.

A pair of numbers ("150 / 100") and the preview in the BP panel do not wrap. The room a scrolled-to control keeps
for the pinned bar (`--bar-h`) is the larger of its start value and the bar's real height, which ui.js writes to
`--bar-live`. The browser checks are tests/e2e/test_ui_orphan_wraps.py and tests/e2e/test_ui_focus_not_hidden.py.
"""

from __future__ import annotations

import re

from tests.helpers.page_markup import declared


def test_a_pair_of_numbers_and_the_preview_do_not_wrap() -> None:
    assert declared(".nobr").get("white-space") == "nowrap"
    assert declared("#numeric-fix .numfix-preview output").get("white-space") == "nowrap"


def test_the_room_kept_for_the_pinned_bar_is_never_less_than_the_bar_really_is() -> None:
    for media in (
        None,
        "@media (min-width: 600px)",
        "@media (max-height: 560px) and (min-width: 600px)",
    ):
        value = declared(":root", media).get("--bar-h", "")
        assert re.fullmatch(r"max\(\d+px, var\(--bar-live, 0px\)\)", value), (media, value)
    for selector in ("#record-rows > div", "#record-rows .row-fix"):
        assert "var(--bar-h)" in declared(selector).get("scroll-margin-bottom", ""), selector
