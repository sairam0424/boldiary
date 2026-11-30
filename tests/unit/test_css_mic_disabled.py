"""A disabled mic button must not look ready.

`#mic-button` (specificity 1,0,0) sets the green text and border and beats `button:disabled`
(0,1,1), so a disabled mic used to look like the ready one while the engine loaded. The page
needs a rule of its own for the disabled mic, placed after the `#mic-button` rule and before the
pressed rule (which has the same specificity as the new one and must keep winning).
"""

from __future__ import annotations

import re
from pathlib import Path

CSS = Path(__file__).resolve().parents[2] / "app" / "static" / "styles.css"
RULE = re.compile(r"(?P<selector>[^{}]+)\{(?P<body>[^{}]*)\}")


def _rules() -> list[tuple[str, dict[str, str]]]:
    """Every rule in file order as (selector, declarations), those inside @media too; comments dropped."""
    text = re.sub(r"/\*.*?\*/", "", CSS.read_text(encoding="utf-8"), flags=re.S)
    found = []
    for match in RULE.finditer(text):
        selector = " ".join(match["selector"].split())
        if selector.startswith("@"):
            continue
        body = {}
        for declaration in match["body"].split(";"):
            name, _, value = declaration.partition(":")
            if value.strip():
                body[name.strip()] = value.strip()
        found.append((selector, body))
    return found


def _index(selector: str) -> int:
    selectors = [s for s, _ in _rules()]
    assert selector in selectors, f"{selector} has no rule of its own"
    return selectors.index(selector)


def test_the_disabled_mic_has_its_own_muted_rule() -> None:
    body = dict(_rules())["#mic-button:disabled"]
    assert body.get("color") == "var(--muted)"
    assert body.get("border-color") == "var(--line)"


def test_the_disabled_mic_rule_comes_after_the_mic_rule_and_before_the_pressed_rule() -> None:
    disabled = _index("#mic-button:disabled")
    assert _index("#mic-button") < disabled
    assert disabled < _index('#mic-button[aria-pressed="true"]')


def test_the_ready_mic_keeps_its_green() -> None:
    body = dict(_rules())["#mic-button"]
    assert body.get("color") == "var(--ok)"
    assert body.get("border-color") == "var(--ok)"
