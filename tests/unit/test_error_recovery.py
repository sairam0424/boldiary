"""An error notice shows the way on, and nothing beside it says all clear.

Each fault notice has one next-step button that stands right after it in the markup: "लिखकर बताइए" after the
banner (the typed box works without the microphone and without the engine) and the save label after the card's
alert (the same action as the Save button). The buttons are shown by the notice's own attributes, never by a
script, so they cannot outlive it, and a notice that only warns (tone warn), a toast and the offline line have
none. Both are in the notice colours, never red or amber, and at least 48 px each way. While a fault notice
is up, the ready dot of the status strip is drawn as a grey outline: ui.js writes data-fault on the body, the
style sheet reads it. No new Hindi: both buttons use words the page already has.
"""

from __future__ import annotations

import json
import re

from tests.helpers.page_markup import STATIC, declared, index_html, parse_page, style_rules

HI = json.loads((STATIC / "i18n" / "hi.json").read_text(encoding="utf-8"))
UI_JS = (STATIC / "modules" / "ui.js").read_text(encoding="utf-8")
APP_JS = (STATIC / "app.js").read_text(encoding="utf-8")
PAIRS = (
    ("error-banner", "error-action"),
    ("card-alert", "save-retry"),
)
BUTTON_SPAN_SMALL = re.compile(
    r'<span(?: [^>]*)?>(?P<hindi>[^<]+)</span><small class="gloss" lang="en">(?P<gloss>[^<]+)</small>'
)


def _words(element_id: str) -> tuple[str, str]:
    """The Hindi and the English gloss written in the button, as the page has them."""
    found = re.search(rf'<button id="{element_id}"[^>]*>(.*?)</button>', index_html(), re.S)
    assert found is not None, f"no <button id={element_id}> in index.html"
    parts = BUTTON_SPAN_SMALL.fullmatch(found.group(1))
    assert parts is not None, f"#{element_id} is not <span>Hindi</span><small gloss>English</small>"
    return parts.group("hindi"), parts.group("gloss")


def _rules_naming(*ids: str) -> list[tuple[str | None, list[str], dict[str, str]]]:
    return [
        rule
        for rule in style_rules()
        if any(f"#{element_id}" in selector for selector in rule[1] for element_id in ids)
    ]


# ---- the markup ----


def test_each_next_step_button_is_the_element_right_after_its_notice() -> None:
    page = parse_page()
    for notice_id, button_id in PAIRS:
        notice = page.by_id(notice_id)
        button = page.by_id(button_id)
        assert button.tag == "button" and button.attrs.get("type") == "button", button_id
        assert button.attrs.get("data-testid") == button_id
        assert notice.parent is not None and button.parent is notice.parent
        siblings = notice.parent.children
        assert siblings[siblings.index(notice) + 1] is button, (
            f"#{button_id} must follow #{notice_id}"
        )


def test_the_buttons_are_not_hidden_by_the_hidden_attribute() -> None:
    """The notice decides (see the style sheet); a `hidden` here would have to be taken off by a script."""
    page = parse_page()
    for _, button_id in PAIRS:
        assert "hidden" not in page.by_id(button_id).attrs, button_id
        assert "disabled" not in page.by_id(button_id).attrs, button_id


def test_the_typing_button_says_what_the_typed_box_says() -> None:
    hindi, gloss = _words("error-action")
    assert hindi == HI["typed.label"]
    assert gloss == HI["typed.label_gloss"]


def test_the_save_again_button_says_what_the_save_button_says() -> None:
    assert _words("save-retry") == _words("confirm-button")
    assert _words("save-retry")[0] == HI["confirm.button"]


def test_the_buttons_have_no_dictionary_key_of_their_own() -> None:
    """A second element with the key of the typed label would double its words in the static-text check."""
    page = parse_page()
    for _, button_id in PAIRS:
        assert not any("data-i18n" in e.attrs for e in page.by_id(button_id).walk()), button_id


def test_the_notices_keep_their_roles_and_start_hidden() -> None:
    page = parse_page()
    for notice_id, _ in PAIRS:
        assert page.by_id(notice_id).attrs.get("role") == "alert"
        assert "hidden" in page.by_id(notice_id).attrs


# ---- the style sheet: shown with the notice, in its colours, a full target ----


def test_each_button_is_off_until_its_notice_is_shown_in_tone_error() -> None:
    for notice_id, button_id in PAIRS:
        assert declared(f"#{button_id}").get("display") == "none", button_id
        shown = f'#{notice_id}[data-tone="error"]:not([hidden]) + #{button_id}'
        rules = [r for r in style_rules() if r[0] is None and shown in r[1]]
        assert len(rules) == 1, shown
        assert rules[0][2].get("display") in ("inline-grid", "grid", "inline-flex", "flex"), shown


def test_no_other_rule_shows_a_next_step_button() -> None:
    """Every rule that gives one of them a display other than none is one of the two above."""
    named_button = re.compile(r"#(?:error-action|save-retry)(?![\w-])")
    for _, selectors, body in style_rules():
        buttons = [s for s in selectors if named_button.search(s) and "::" not in s]
        if not buttons or body.get("display", "none") == "none":
            continue
        assert all('[data-tone="error"]:not([hidden]) + #' in s for s in buttons), selectors


def test_the_buttons_are_never_red_or_amber_and_use_the_notice_edge() -> None:
    for _, selectors, body in _rules_naming("error-action", "save-retry"):
        used = " ".join(body.values())
        assert "--danger" not in used and "--amber" not in used, (selectors, body)
    for _, button_id in PAIRS:
        rule = declared(f"#{button_id}")
        assert rule.get("border-color") == "var(--notice-edge)", button_id
        assert rule.get("color") == "var(--notice-fg)", button_id


def test_the_buttons_keep_the_full_48px_target() -> None:
    assert declared("button").get("min-height") == "var(--target)"
    assert declared(":root").get("--target") == "48px"
    for _, button_id in PAIRS:
        rule = declared(f"#{button_id}")
        assert rule.get("min-height", "var(--target)") == "var(--target)", button_id
        assert rule.get("min-width", "var(--target)") == "var(--target)", button_id


def test_each_button_has_an_icon_so_it_is_not_a_bare_word() -> None:
    icon_rule = next(
        r
        for r in style_rules()
        if r[0] is None and r[2].get("-webkit-mask", "").startswith("var(--icon)")
    )
    for _, button_id in PAIRS:
        assert f"#{button_id}::before" in icon_rule[1], button_id
        assert declared(f"#{button_id}").get("--icon", "").startswith("var(--i-"), button_id


# ---- no false all-clear ----


def test_the_ready_dot_turns_into_a_grey_outline_while_a_fault_is_up() -> None:
    rules = [
        r
        for r in style_rules()
        if r[0] is None
        and any(
            s.startswith('body[data-fault="true"]') and "#status" in s and s.endswith("::before")
            for s in r[1]
        )
    ]
    assert len(rules) == 1, "one rule says what the dot is while a fault is up"
    body = rules[0][2]
    assert body.get("background") == "transparent", "an outline, not a filled dot"
    assert "var(--edge)" in body.get("border", ""), "grey, the colour of the pill's own outline"
    assert "--ok" not in " ".join(body.values()), "no green in the fault look"
    selector = rules[0][1][0]
    for state in ("error", "mic-blocked", "no-speech"):
        assert f':not([data-state="{state}"])' in selector, (
            "a pill already drawn in the notice colours is left alone"
        )


def test_ui_writes_the_attribute_the_style_sheet_reads() -> None:
    assert re.search(r"document\.body\.dataset\.fault\s*=", UI_JS)
    for function in ("showError", "showCardAlert"):
        body = re.search(rf"export function {function}\b.*?\n}}\n", UI_JS, re.S)
        assert body is not None and "syncFault()" in body.group(0), function


def test_app_binds_both_buttons_to_the_actions_the_notices_point_to() -> None:
    assert re.search(
        r'\$\("error-action"\)\.addEventListener\("click",\s*ui\.focusTypedBox\)', APP_JS
    )
    assert re.search(r'\$\("save-retry"\)\.addEventListener\("click",\s*onConfirmClick\)', APP_JS)
