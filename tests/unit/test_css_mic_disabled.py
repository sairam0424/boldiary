"""A disabled mic button must not look ready.

The mic is an orb drawn by `#mic-button::before` (green when ready) with its label under it, and the
button itself has no border. `#mic-button` (specificity 1,0,0) and `#mic-button::before` (1,0,1) set the
ready look and beat `button:disabled`, so a disabled mic used to look like the ready one while the engine
loaded. The page needs rules of its own for the disabled mic: the label goes muted on the button, the orb
goes grey on `::before`, placed after the ready orb rule and before the pressed orb rule (which has the
same specificity as the new one and must keep winning).
"""

from __future__ import annotations

import re
from pathlib import Path

CSS = Path(__file__).resolve().parents[2] / "app" / "static" / "styles.css"
RULE = re.compile(r"(?P<selector>[^{}]+)\{(?P<body>[^{}]*)\}")
ORB = "#mic-button::before"
DISABLED_ORB = "#mic-button:disabled::before"
PRESSED_ORB = '#mic-button[aria-pressed="true"]::before'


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
    rules = dict(_rules())
    assert rules["#mic-button:disabled"].get("color") == "var(--muted)"
    assert rules[DISABLED_ORB].get("background") == "var(--line)"


def test_the_disabled_mic_rule_comes_after_the_mic_rule_and_before_the_pressed_rule() -> None:
    disabled = _index(DISABLED_ORB)
    assert _index(ORB) < disabled
    assert disabled < _index(PRESSED_ORB)


def test_the_ready_mic_keeps_its_green() -> None:
    orb = dict(_rules())[ORB]
    assert orb.get("background") == "var(--ok)"
    assert "var(--ok)" in orb.get("box-shadow", ""), "the ring round the orb is green too"
