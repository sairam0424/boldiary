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
from scripts import eval_docs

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
        r"\bscreening\b|\bscreened\b"
        r"|\bscreens? (?!(?:shows?|lists?|displays?)\b)(?:\w+ ){0,2}(?:for|patients?|women|mothers?|children)\b",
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
    ("compliant", r"\bcompl(?:y|ies|ied|ying|iant|iance)\b"),
    ("unaided", r"\bunaided\b"),
    ("medical device", r"\bmedical device\b"),
    ("hindi diagnose", "निदान|डायग्नो"),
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
    ("percentage", "Recall 38/40 and accuracy 99%."),
    ("percentage", "| row | 38/40 | 95.0% |"),
    ("percentage", "Recall 38/40 (99%)."),
    ("percentage", "Recall 38/40 (95% CI 10.0-20.0%)."),
    ("percentage", "(95% CI 83.5-98.6%) with no count."),
    ("percentage", "Cuts paperwork by 40 percent. Ninety per cent of them."),
    ("compliant", "It complies with the DPDP Act. It complied. Complying is hard."),
    ("screen", "It screens pregnant women for anaemia."),
    ("hindi diagnose", "डायग्नोसिस"),
    ("percentage", "<!-- eval: K -->87%<!-- /eval -->"),
)
MALFORMED = (  # each is refused by `eval_docs apply`, with a known key or not
    "<!-- eval: nlu.dev.made_up -->x<!-- /eval -->",
    "<!-- eval:nlu.dev.red_present_strict -->x",
    "<!-- eval:nlu.dev.made_up -->x\n<!-- /eval -->",
    "x <!-- /eval -->",
    "<!-- eval:a -->1<!-- eval:b -->2<!-- /eval -->",
)
GOOD = (
    "It never diagnoses. The banner is not a diagnosis. It is not clinically validated.",
    "The real main screen shows the transcript on the screen.",
    "Recall 38/40 (95% CI 83.5-98.6%) on the held-out set.",
    "<!-- eval:nlu.heldout.red_present_strict -->69/112 (95% CI 52.4-70.1%)<!-- /eval -->",
    "Every rate is K of N with its 95% Wilson interval, never a bare percentage.",
    "Its authors publish a word error rate of 20.89% on the IITM challenge set.",
    "It highlights words she said that match a reference list, for her to review.",
    "The screen shows the women of the household. The main screens are listed in the README.",
    "Recall 38/40 (95.0%) and 0/5 (95% CI 0.0-43.4%). Percentages are never bare.",
)
PERCENT = re.compile(r"\d[\d.,]*\s?%|\bper[ -]?cent\b", re.I)
CONFIDENCE = re.compile(r"\b95%(?= (?:CI|Wilson|interval|confidence))")
MARKER = eval_docs.MARKER  # only a well-formed marker exempts its text
ALLOWED_FORMS = re.compile("|".join(map(re.escape, ALLOWED)), re.IGNORECASE)
NUM = r"\d+(?:\.\d+)?"
# The only percentages that may stand: the rate of the K/N just before them, `K/N (R%)`, or its
# interval, `K/N (95% CI LOW-HIGH%)`. Anywhere else a percentage is bare, even next to a K/N.
RATE_OF = re.compile(
    rf"(?P<k>\d+)/(?P<n>\d+) \((?:95% CI (?P<lo>{NUM})-(?P<hi>{NUM})|(?P<rate>{NUM}))%\)"
)


def _rate_of_its_count(match: re.Match[str]) -> str:
    """A blank when the percentages of `K/N (..%)` are K/N's own rate or interval, else the text."""
    total = int(match["n"])
    point = 100 * int(match["k"]) / total if total else -1.0
    if match["rate"] is not None:
        return " " if abs(float(match["rate"]) - point) <= 0.5 else match[0]
    inside = float(match["lo"]) - 0.05 <= point <= float(match["hi"]) + 0.05
    return " " if inside else match[0]


def violations(text: str) -> list[tuple[str, str]]:
    """(rule, excerpt) for every forbidden phrase and bare percentage of `text`."""
    found: list[tuple[str, str]] = []
    for paragraph in re.split(r"\n\s*\n", text):
        flat = ALLOWED_FORMS.sub(" ", " ".join(paragraph.split()))
        found += [(name, m.group(0)) for name, rule in RULES for m in re.finditer(rule, flat, re.I)]
    for line in text.splitlines():
        plain = CONFIDENCE.sub(" ", RATE_OF.sub(_rate_of_its_count, MARKER.sub(" ", line)))
        for figure in THIRD_PARTY:
            plain = plain.replace(figure, " ")
        if PERCENT.search(plain):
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


@pytest.mark.parametrize("text", MALFORMED)
def test_a_malformed_marker_is_refused_not_left_alone(text: str) -> None:
    snapshot = eval_docs.load(ROOT / "docs" / "eval-snapshot.json")
    with pytest.raises(eval_docs.SnapshotError, match="malformed marker"):
        eval_docs.apply_text(text, snapshot)
