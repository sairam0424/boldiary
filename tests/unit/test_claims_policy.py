"""The claims policy: no forbidden phrase and no bare percentage in README.md, the deck, docs/EVAL.md
and any video script under docs/.

The words below are a closed list. Where a negated form is allowed it is named in ALLOWED and
nowhere else; there is no other escape. The scanner is itself tested with a bad and a good example
for every rule, so a rule that stops matching fails here and not silently.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CORE = ("README.md", "docs/deck/deck.md", "docs/EVAL.md")
SCRIPT_SUFFIXES = {".md", ".txt", ".srt", ".vtt"}
# The only negated forms that may appear, with the rule they would otherwise trip.
ALLOWED = ("never diagnoses", "not a diagnosis", "not clinically validated")
# Figures the Vosk authors publish for the IITM and MUCS challenge sets: quoted, not measured here.
THIRD_PARTY = ("20.89%", "24.72%")
RULES = (
    ("diagnose", r"\bdiagnos\w*"),
    (
        "screen",
        r"\bscreening\b|\bscreened\b|\bscreens? (?:for|patients?|women|mothers?|children)\b",
    ),
    ("triage", r"\btriag\w*"),
    ("monitor", r"\bmonitor\w*"),
    ("alert", r"\balert\w*"),
    ("clinically validated", r"\bclinically validated\b"),
    ("time saved", r"\bsav(?:e|es|ed|ing) (?:\w+ )?time\b|\btime[- ]sav\w*"),
    (
        "noise",
        r"\bworks? (?:well )?in noise\b|\bnoise[- ]robust\w*|\brobust (?:to|against) noise\b",
    ),
    ("compliant", r"\bcomplian(?:t|ce)\b"),
    ("unaided", r"\bunaided\b"),
    ("medical device", r"\bmedical device\b"),
    ("hindi diagnose", "निदान"),
    ("hindi screening", "स्क्रीनिंग"),
    ("hindi alert", "अलर्ट|चेतावनी|सतर्क"),
)
BAD = (
    ("diagnose", "The app diagnoses anaemia."),
    ("screen", "It helps screen women for anaemia, a screening tool."),
    ("triage", "It can triage patients."),
    ("monitor", "It monitors the mother."),
    ("alert", "The danger-sign alert follows."),
    ("clinically validated", "It is clinically validated."),
    ("time saved", "It saves time. Time saved is large. A time-saving app."),
    ("noise", "It works in noise. It is noise robust. It is noise-robust."),
    ("compliant", "It is compliant with the law, in compliance with it."),
    ("unaided", "Unaided success was high."),
    ("medical device", "It is not a medical device."),
    ("hindi diagnose", "निदान"),
    ("hindi screening", "स्क्रीनिंग"),
    ("hindi alert", "अलर्ट"),
    ("hindi alert", "चेतावनी"),
    ("percentage", "Recall is 95%."),
    ("percentage", "| row | 38 of 40 | 95.0% |"),
)
GOOD = (
    "It never diagnoses. The banner is not a diagnosis. It is not clinically validated.",
    "The real main screen shows the transcript on the screen.",
    "Recall 38/40 (95% CI 83.5-98.6%) on the held-out set.",
    "<!-- eval:nlu.heldout.red_present_strict -->69/112 (95% CI 52.4-70.1%)<!-- /eval -->",
    "Every rate is K of N with its 95% Wilson interval, never a bare percentage.",
    "Its authors publish a word error rate of 20.89% on the IITM challenge set.",
    "It highlights words she said that match a reference list, for her to review.",
)
PERCENT = re.compile(r"\d[\d.,]*\s?%")
CONFIDENCE = re.compile(r"\b95%(?= (?:CI|Wilson|interval|confidence))")
MARKER = re.compile(r"<!-- eval:[^>]*-->.*?<!-- /eval -->")
ALLOWED_FORMS = re.compile("|".join(map(re.escape, ALLOWED)), re.IGNORECASE)


def violations(text: str) -> list[tuple[str, str]]:
    """(rule, excerpt) for every forbidden phrase and bare percentage of `text`."""
    found: list[tuple[str, str]] = []
    for paragraph in re.split(r"\n\s*\n", text):
        flat = ALLOWED_FORMS.sub(" ", " ".join(paragraph.split()))
        found += [(name, m.group(0)) for name, rule in RULES for m in re.finditer(rule, flat, re.I)]
    for line in text.splitlines():
        plain = CONFIDENCE.sub(" ", MARKER.sub(" ", line))
        for figure in THIRD_PARTY:
            plain = plain.replace(figure, " ")
        if PERCENT.search(plain) and not re.search(r"\d+/\d+", plain):
            found.append(("percentage", line.strip()))
    return found


def policy_files() -> list[str]:
    scripts = [p for p in (ROOT / "docs").rglob("*") if p.suffix in SCRIPT_SUFFIXES]
    extra = [p.relative_to(ROOT).as_posix() for p in scripts if "video" in p.name.lower()]
    extra += [p.relative_to(ROOT).as_posix() for p in scripts if "docs/demo/" in p.as_posix()]
    return [*CORE, *sorted(set(extra))]


@pytest.mark.parametrize("name", policy_files())
def test_the_published_text_has_no_forbidden_phrase_and_no_bare_percentage(name: str) -> None:
    found = violations((ROOT / name).read_text(encoding="utf-8"))
    assert found == [], f"{name}: {found}"


@pytest.mark.parametrize(("rule", "text"), BAD)
def test_the_scanner_catches_every_forbidden_phrase(rule: str, text: str) -> None:
    assert rule in {name for name, _ in violations(text)}


@pytest.mark.parametrize("text", GOOD)
def test_the_scanner_accepts_the_negated_forms_and_ordinary_words(text: str) -> None:
    assert violations(text) == []


def test_every_rule_has_a_bad_example_and_the_allow_list_stays_small() -> None:
    assert {name for name, _ in RULES} | {"percentage"} == {name for name, _ in BAD}
    assert len(ALLOWED) <= 3 and len(THIRD_PARTY) <= 2


def test_an_allowed_form_covers_only_its_own_words() -> None:
    assert violations("It never diagnoses, but it diagnoses anaemia.") == [
        ("diagnose", "diagnoses")
    ]
    assert violations("Not clinically validated, then clinically validated.") != []
    assert violations("She says it is 95% sure.") != []
