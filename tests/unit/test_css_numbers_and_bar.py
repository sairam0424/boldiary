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
