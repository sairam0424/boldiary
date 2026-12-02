"""The failed-save notice in the bar, the confirmation of a save, the one ring, the idle fit and the hero, read from
the style sheet and the markup as data. The browser checks are tests/e2e/test_ui_state_notices.py,
tests/e2e/test_ui_idle_fit.py and tests/e2e/test_ui_one_ring.py.
"""

from __future__ import annotations

import re

from tests.helpers.page_markup import STATIC, declared, parse_page, style_rules

CSS = (STATIC / "styles.css").read_text(encoding="utf-8")
FAILED = '#decision-bar:has(#card-alert[data-tone="error"]:not([hidden]))'
LAPTOP_THAT_IS_SHORT = "@media (min-width: 1000px) and (max-height: 860px)"
ICON_RULE = next(
    rule
    for rule in style_rules()
    if rule[0] is None and rule[2].get("-webkit-mask", "").startswith("var(--icon)")
)


def _tokens(name: str) -> str:
    return declared(":root").get(name, "")


# ---- the failed save in the bar ----


def test_a_failed_save_has_its_own_icon_never_the_info_i_or_the_red_triangle() -> None:
    icon = declared('#card-alert[data-tone="error"]').get("--icon")
    assert icon == "var(--i-alert-circle)"
    assert icon not in (declared("#card-alert").get("--icon"), "var(--i-info)", "var(--i-triangle)")
    assert _tokens("--i-alert-circle").startswith('url("data:image/svg+xml,<svg')
    # the circle holds a bar and a dot (an exclamation), not the info "i" (a dot over a bar)
    assert "M12 7v6M12 16.6h.01" in _tokens("--i-alert-circle")


def test_the_failed_save_notice_is_heavy_in_the_notice_colours_and_never_red_or_amber() -> None:
    for _, selectors, body in style_rules():
        if any(
            selector.startswith(("#card-alert", "#save-retry", "#decision-bar #card-alert"))
            for selector in selectors
        ):
            used = " ".join(body.values())
            assert "--danger" not in used and "--amber" not in used, (selectors, body)
    assert declared("#card-alert").get("border-width") == "3px"
    # the notice is the one slate-blue thing; the retry beside it is the one green button (it has Save's own
    # look, so the bar never shows two different save-like buttons)
    assert declared('#card-alert[data-tone="error"]').get("--icon") == "var(--i-alert-circle)"
    assert declared("#save-retry").get("border-color") == "var(--ok)"
    assert declared("#save-retry").get("background") == "var(--ok)"
    assert declared("#save-retry").get("color") == declared("#confirm-button").get("color")


def test_the_notice_and_its_button_stand_in_the_bar_and_the_open_items_line_gives_way() -> None:
    page = parse_page()
    bar = page.by_id("decision-bar")
    assert [child.attrs.get("id") for child in bar.children][:2] == ["card-alert", "save-retry"]
    assert declared(f"{FAILED} #open-items").get("display") == "none"


def _px(value: str) -> float:
    """A length of the style sheet in px: `6px`, or a `var(--s1)` that the root gives in px."""
    token = re.fullmatch(r"var\((--[\w-]+)\)", value.strip())
    text = _tokens(token.group(1)) if token else value
    assert text.strip().endswith("px"), value
    return float(text.strip().removesuffix("px"))


def test_the_retry_is_one_green_button_the_size_and_type_of_save_and_save_is_put_away() -> None:
    save = declared("#confirm-button")
    retry = declared("#save-retry")
    for name in ("min-height", "font-weight", "border-color", "background", "color"):
        assert retry.get(name) == save.get(name), name
    assert retry.get("min-height") == "72px"
    assert declared("#save-retry::before").get("width") == declared("#confirm-button::before").get(
        "width"
    )
    # where Save changes its height or its layout, the retry follows it (one rule names both)
    for media in (
        "@media (max-width: 599px) and (max-height: 640px)",
        "@media (max-height: 560px) and (min-width: 600px)",
    ):
        assert declared("#save-retry", media) == declared("#confirm-button", media), media
    # while a save has failed the second save-like button is not drawn; its id and its place stay
    hidden = declared('#card-alert[data-tone="error"]:not([hidden]) ~ #confirm-button')
    assert hidden.get("display") == "none"
    assert parse_page().by_id("confirm-button").tag == "button"


def test_from_600px_the_failed_bar_is_one_row_of_the_notice_and_the_one_button() -> None:
    wide = "@media (min-width: 600px)"
    assert declared("#save-retry", wide).get("flex") == "0 0 auto"
    assert declared("#save-retry", wide).get("min-width") == "15rem"
    assert declared("#card-alert", wide).get("flex") == "1 1 18rem"
    assert declared(FAILED, wide).get("flex-wrap") is None, (
        "nothing wraps: the notice and one button fit"
    )
    laptop = declared('#decision-bar #card-alert[data-tone="error"]', "@media (min-width: 800px)")
    assert laptop.get("font-size") == "18px" and laptop.get("padding") == "var(--s2) var(--s3)"


def test_on_a_phone_the_failed_bar_is_the_notice_over_the_one_button_and_140px_at_most() -> None:
    phone = "@media (max-width: 599px)"
    bar = declared(FAILED, phone)
    assert bar.get("display") is None, "the bar stays the column that the plain bar is"
    notice = declared('#decision-bar #card-alert[data-tone="error"]', phone)
    assert notice.get("font-size") == "16px", (
        "the floor of the scorecard, and the sentence is one line"
    )
    assert not declared("#decision-bar #save-retry", phone), (
        "the retry has Save's own size on a phone"
    )
    # the arithmetic of the plain 390x844 phone: border, padding, a one-line notice, the gap, the button
    padding = _px(bar["padding-block"]) * 2
    notice_h = 2 * 3 + _px(notice["padding"].split()[0]) * 2 + 16 * float(notice["line-height"])
    height = 2 + padding + notice_h + _px(bar["gap"]) + _px(declared("#save-retry")["min-height"])
    assert height <= 140, f"a failed bar on a phone is {height:.0f} px"
    # and the arithmetic of the notice in two lines, up to 379 px: the retry is its natural height there
    narrow = "@media (max-width: 379px)"
    tight = declared(FAILED, narrow)
    tight_notice = declared('#decision-bar #card-alert[data-tone="error"]', narrow)
    button = (
        _px(declared("#decision-bar #save-retry", narrow)["padding-block"]) * 2 + 4 + 30 + 16 * 1.3
    )
    two_lines = (
        2
        + _px(tight["padding-block"]) * 2
        + (2 * 3 + _px(tight_notice["padding-block"]) * 2 + 2 * 16 * float(notice["line-height"]))
        + _px(tight["gap"])
        + button
    )
    assert two_lines <= 140, f"a failed bar of two lines at 320 px is {two_lines:.0f} px"


def test_up_to_379px_the_retry_keeps_its_icon_and_its_size_of_type() -> None:
    narrow = "@media (max-width: 379px)"
    assert declared(f"{FAILED} #save-retry::before", narrow).get("display") is None
    assert declared("#decision-bar #save-retry", narrow).get("font-size") is None
    assert declared("#decision-bar #save-retry", narrow).get("padding-block") == "var(--s1)"


# ---- the confirmation of a save ----


def test_the_confirmation_of_a_save_is_a_green_check_in_the_flow() -> None:
    saved = declared('#toast[data-tone="ok"]')
    assert saved.get("--icon") == "var(--i-check-circle)"
    assert saved.get("position") == "static"
    assert "var(--ok" in saved.get("border-color", "") and "--danger" not in " ".join(
        saved.values()
    )
    assert (
        declared("#household-list .chip.flash", None)
        .get("outline", "")
        .startswith("3px solid var(--focus)")
    )


def test_a_hint_at_the_top_leaves_the_households_heading_below_it() -> None:
    rule = declared('body:has(#toast:not([hidden]):not([data-tone="ok"])) #household-list')
    assert rule.get("scroll-margin-top") == "76px"


# ---- one ring ----


def test_a_row_whose_button_has_the_keyboard_focus_shows_the_focus_ring_alone() -> None:
    rule = declared("#record-rows > div.flash:has(:focus-visible)")
    assert rule.get("outline") == "none" and rule.get("animation") == "none"
    ring = declared(":focus-visible")
    assert ring.get("outline") == "3px solid var(--focus)"
    assert declared(":root").get("--focus") == "#0B57D0"


# ---- the fault states do not print twice ----


def test_the_typed_label_is_not_drawn_while_the_typing_button_says_the_same_words() -> None:
    selector = (
        '#capture:has(#error-banner[data-tone="error"]:not([hidden]) + #error-action[data-next="type"])'
        " ~ #typed > label"
    )
    assert declared(selector).get("display") == "none"
    assert parse_page().by_id("typed").children[0].tag == "label", (
        "the label is still in the page for a screen reader"
    )


# ---- idle fit and the hero ----


def test_a_laptop_window_shorter_than_the_plain_page_fits_the_idle_page() -> None:
    saved = declared("#saved-list:has(> #saved-empty:not([hidden]))", LAPTOP_THAT_IS_SHORT)
    assert saved.get("display") == "flex"
    assert (
        declared("main:has(#record-card[hidden])", LAPTOP_THAT_IS_SHORT).get("row-gap")
        == "var(--s2)"
    )
    # the room the 28 px gap above the saved heading takes (8 px of row gap and 20 px of margin) is made by a
    # tighter card, strip and note in that window, not by cutting the note
    assert declared("#saved-list", LAPTOP_THAT_IS_SHORT).get("margin-top") == "20px"
    assert declared("#workbench", LAPTOP_THAT_IS_SHORT).get("gap") == "var(--s3)"


def test_the_two_sentences_of_the_note_share_one_tinted_block_with_no_rule_between_them() -> None:
    note = declared("#honesty")
    assert note.get("display") == "flex" and note.get("flex-wrap") == "wrap"
    assert note.get("background") == "var(--notice-bg)" and note.get("color") == "var(--notice-fg)"
    assert note.get("font-weight") == "400", "regular weight, not bold"
    assert int(note["font-size"].removesuffix("px")) >= 16
    for media, selectors, body in style_rules():
        if any(s.startswith("#honesty p") for s in selectors):
            assert not any("border" in name for name in body), (media, selectors, body)


def test_the_chevron_of_the_open_items_line_is_drawn_at_every_width() -> None:
    for media, selectors, body in style_rules():
        if "#open-items::after" in selectors:
            assert body.get("display") != "none", f"the chevron is switched off in {media}"
    under_350 = "@media (max-width: 349px)"
    assert declared("#open-items", under_350).get("padding-inline") == "var(--s2)"
    assert declared("#open-items::before", under_350).get("margin-inline-end") == "var(--s2)"
    assert declared("#open-items::after", under_350).get("margin-inline-start") == "var(--s1)"


def test_the_orb_has_a_faint_halo_of_two_rings_and_the_disabled_orb_has_none() -> None:
    ready = declared("#mic-button::before").get("box-shadow", "")
    assert "var(--halo-near)" in ready and "var(--halo-far)" in ready
    for name in ("--halo-near", "--halo-far"):
        alpha = float(re.search(r"rgba\(.*,\s*([\d.]+)\)", _tokens(name)).group(1))
        assert alpha <= 0.2, name
    assert "halo" not in declared("#mic-button:disabled::before").get("box-shadow", "")
    assert "halo" not in declared('#mic-button[aria-pressed="true"]::before').get("box-shadow", "")


def test_each_household_row_starts_with_a_house_and_the_open_items_line_ends_in_a_chevron() -> None:
    house = declared("#household-list li button::before")
    assert house.get("--icon") == "var(--i-home)" and house.get("position") == "absolute"
    assert house.get("color") in ("var(--muted)", "var(--edge)"), (
        "a colour of at least 3 to 1 on the row"
    )
    assert declared("#open-items::after").get("--icon") == "var(--i-chevron)"
    for selector in ("#household-list li button::before", "#open-items::after"):
        assert selector in ICON_RULE[1], f"{selector} is not drawn as a mask icon"
