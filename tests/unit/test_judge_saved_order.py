"""The saved records stand above the status band (lane R7, R7-2).

The last frame of a demo is a save: the confirmation, the household's green chip and the new record in the
list of saved visits. The list used to be the last block of the page, below the status pills, the engine lines
and the honesty note, so at 1280x720 the saved record was under the fold (15 px of it showed). It now stands
directly before the status band. `main` is a one-column grid (two columns from 800 px) in which these blocks
span the width, so moving the markup is the whole change, and the page is as tall as it was: the same blocks and
the same gaps, in another order.
"""

from __future__ import annotations

from tests.helpers.page_markup import declared, parse_page

MAIN_ORDER = [
    "topbar",
    "danger-banner",
    "record-card",
    "workbench",
    "household-list",
    "saved-list",
    "status-zone",
    "honesty",
]
SPLIT = "@media (min-width: 800px)"


def _main_children() -> list[str]:
    page = parse_page()
    main = next(e for e in page.elements if e.tag == "main")
    return [child.attrs.get("id") or child.tag for child in main.children]


def test_the_blocks_of_the_page_are_in_this_order() -> None:
    assert _main_children() == MAIN_ORDER


def test_the_saved_list_is_directly_before_the_status_band_and_after_the_households() -> None:
    page = parse_page()
    order = [
        page.position(name) for name in ("household-list", "saved-list", "status-zone", "honesty")
    ]
    assert order == sorted(order)
    children = _main_children()
    assert children.index("status-zone") == children.index("saved-list") + 1
    assert children.index("saved-list") == children.index("household-list") + 1


def test_the_saved_list_has_the_same_children_as_before() -> None:
    page = parse_page()
    saved = page.by_id("saved-list")
    assert [c.attrs.get("id") or c.tag for c in saved.children] == ["h2", "saved-empty", "ul"]
    assert saved.parent is page.by_id("topbar").parent, "still a direct block of main"


def test_it_still_spans_the_whole_width_and_the_toast_stays_with_the_households() -> None:
    assert declared("main > #saved-list", SPLIT).get("grid-column") == "1 / -1"
    page = parse_page()
    assert page.by_id("toast").parent is page.by_id("household-list")


def test_the_page_has_the_same_blocks_so_it_is_as_tall_as_it_was() -> None:
    """A grid lays its rows out one after the other, with one gap between two: the order changes no sum."""
    assert sorted(_main_children()) == sorted(MAIN_ORDER)
    assert declared("#saved-list").get("margin-top") == "var(--s3)", "its margin goes with it"
