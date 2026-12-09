"""The markup of the judge layer (lane R7): the four-step strip, twice, and the place of the saved list.

The strip tells a stranger what the product does in five seconds: Speak, Check, Change, Save. It is plain HTML
(no script) in two places, drawn only from 1100 px up: in the top bar while nothing is being checked, and at the
right end of the record card's heading row while a draft is open (the top bar is out of view then, because the
page is scrolled to the banner). It is for the eye, so a screen reader skips it (`aria-hidden`). Its look and
its states are pinned in test_css_judge_layer.py.
"""

from __future__ import annotations

import json
import re

import pytest

from tests.helpers.page_markup import STATIC, Page, index_html, parse_page

HI = json.loads((STATIC / "i18n" / "hi.json").read_text(encoding="utf-8"))
HTML = index_html()

STEPS = [
    ("step.speak", "बोलिए", "Speak"),
    ("step.check", "जाँचिए", "Check"),
    ("step.change", "बदलिए", "Change"),
    ("step.save", "सेव कीजिए", "Save"),
]
STRIP_IDS = ["steps-top", "steps-card"]
ITEM = re.compile(
    r'<li><span class="n">(\d)</span><span data-i18n="(step\.\w+)">([^<]*)</span>'
    r'<small class="gloss" lang="en">([^<]*)</small></li>'
)
FOCUSABLE = {"a", "button", "input", "select", "textarea", "summary", "dialog"}


def _strip_html(strip_id: str) -> str:
    found = re.search(
        rf'<ol class="steps" id="{strip_id}" aria-hidden="true">(.*?)</ol>', HTML, re.S
    )
    assert found, f"#{strip_id} is missing or is not written as the contract says"
    return found[1]


def _children_ids(page: Page, parent_id: str) -> list[str]:
    return [c.attrs.get("id") or c.tag for c in page.by_id(parent_id).children]


# ---- the words ----


@pytest.mark.parametrize(("key", "hindi", "english"), STEPS)
def test_each_step_word_is_a_key_of_the_dictionary_with_the_words_of_the_brief(
    key: str, hindi: str, english: str
) -> None:
    assert HI[key] == hindi
    assert re.fullmatch(r"[A-Za-z]+", english)


def test_the_four_words_reuse_words_that_are_already_on_the_screen() -> None:
    assert HI["mic.start"].startswith(HI["step.speak"][:3]), "बोल, the start of बोलकर बताइए"
    assert "जाँचिए" in HI["field.unsure"] and HI["step.check"] in HI["field.unsure"]
    assert HI["correct.button"] == "एक बात बदलिए" and "बदलिए" in HI["step.change"]
    assert HI["step.save"] in HI["confirm.button"], "सेव कीजिए is the end of the Save button"


# ---- the two strips ----


def test_there_are_exactly_two_ordered_lists_and_both_are_strips() -> None:
    lists = [e for e in parse_page().elements if e.tag == "ol"]
    assert [e.attrs.get("id") for e in lists] == STRIP_IDS
    for strip in lists:
        assert strip.attrs.get("class") == "steps"
        assert strip.attrs.get("aria-hidden") == "true", "for the eye: a screen reader skips it"
        assert "data-testid" not in strip.attrs, (
            "a data-testid must equal the id (test_static_assets)"
        )
        assert [c.tag for c in strip.children] == ["li"] * 4


@pytest.mark.parametrize("strip_id", STRIP_IDS)
def test_each_strip_is_four_numbered_words_with_an_english_word_under_each(strip_id: str) -> None:
    items = ITEM.findall(_strip_html(strip_id))
    assert len(items) == 4, items
    for (number, key, text, gloss), (want_key, hindi, english), n in zip(
        items, STEPS, "1234", strict=True
    ):
        assert (number, key, text, gloss) == (n, want_key, hindi, english)
        assert not re.search("[ऀ-ॿ]", gloss), "the gloss line is English only"


def test_the_two_strips_hold_the_same_words() -> None:
    assert ITEM.findall(_strip_html("steps-top")) == ITEM.findall(_strip_html("steps-card"))


@pytest.mark.parametrize("strip_id", STRIP_IDS)
def test_a_strip_has_nothing_to_tab_to_and_no_script(strip_id: str) -> None:
    strip = parse_page().by_id(strip_id)
    for element in strip.walk():
        assert element.tag not in FOCUSABLE, element.tag
        assert "tabindex" not in element.attrs and "role" not in element.attrs
        assert not any(name.startswith("on") for name in element.attrs)


# ---- where they stand ----


def test_the_top_strip_is_in_the_top_bar_between_the_title_and_the_switch() -> None:
    page = parse_page()
    assert page.by_id("steps-top").parent is page.by_id("topbar")
    assert _children_ids(page, "topbar") == [
        "h1",
        "steps-top",
        "theme-toggle",
        "net-banner",
        "about-open",
    ]


def test_the_card_strip_is_the_first_child_of_the_record_card_before_its_heading() -> None:
    page = parse_page()
    assert page.by_id("steps-card").parent is page.by_id("record-card")
    assert _children_ids(page, "record-card")[:2] == ["steps-card", "record-heading"]


def test_the_strips_add_no_other_id_and_the_ids_stay_unique() -> None:
    ids = [e.attrs["id"] for e in parse_page().elements if e.attrs.get("id")]
    assert len(ids) == len(set(ids))
    assert {"steps-top", "steps-card"} <= set(ids)
