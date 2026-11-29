"""The evaluation page as text: its static prose, its tables as data and the cell format.

`render(snapshot)` is a pure function of the snapshot dictionary (see scripts/eval_docs.py): one
snapshot always gives one page, and every number on it is a cell read from the snapshot. The prose
holds no number except the 95 of the confidence level and the two years of the related work.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

STATUS_TEXT = {"draft": "DRAFT: final numbers pending", "final": "final"}
FAMILIES = ("maternal", "newborn", "child")
PAST = ("past", "hypothetical")
NUMBER_FAMILIES = (("bp", "blood pressure"), ("weight", "weight"), ("hb", "haemoglobin"))
NUMBER_FAMILIES += (("temperature", "temperature"), ("dates", "dates"), ("age", "age"))
CONDITIONS = (("clean", "clean"), ("noise20", "`noise20`"), ("noise10", "`noise10`"))
CONDITIONS += (("noise5", "`noise5`"), ("phone", "phone line"), ("babble10", "`babble10`"))
CONDITIONS += (("babble5", "`babble5`"), ("text_only", "text only (ceiling)"))
CONDITIONS += (("silence", "silence (floor, must fail)"), ("real_voice", "recorded clips"))
SPEECH_COLUMNS = (("wer", "WER (lower is better)"), ("number_words", "number words kept"))
SPEECH_COLUMNS += (("bp_exact", "BP exact"), ("red_recall", "red recall"))
SPEECH_COLUMNS += (("false_alarm", "red raised, no red sign (lower is better)"),)
NLU_ROWS = (
    ("red_present_strict", "red sign said: raised as red"),
    ("red_present_any", "red sign said: raised at any level"),
    ("red_present_as_check", "red sign said: raised only as check (lower is better)"),
    *((f"{f}_present_strict", f"{f} signs said: raised at their level") for f in FAMILIES),
    *((f"{f}_present_any", f"{f} signs said: raised at any level") for f in FAMILIES),
    ("check_present_strict", "check-level sign said: raised as check"),
    ("check_present_any", "check-level sign said: raised at any level"),
    ("check_present_as_red", "check-level sign said: raised only as red (lower is better)"),
    ("absent_false_alarm", "sign said to be absent: raised anyway (lower is better)"),
    ("normal_false_alarm", "routine sentence: a flag raised (lower is better)"),
    ("extra_alarm", "a sign raised that the case does not list (lower is better)"),
    *((f"{s}_check", f"{s} mention: raised as check, the designed outcome") for s in PAST),
    *((f"{s}_red", f"{s} mention: raised as red, an over-alarm (lower is better)") for s in PAST),
    *((f"{s}_silent", f"{s} mention: nothing raised (lower is better)") for s in PAST),
)
TEXT = {
    "is": """## What BolDiary is, and what it is not

BolDiary turns an ASHA's spoken Hindi visit note into a draft record that she reviews and corrects.
It is a hackathon prototype, not clinically validated, for demonstration, not for patient care.
All data in it is fictional.

It highlights words she said that match a reference list of NHM and WHO danger signs and shows
them in a banner for her to review. The list is marked as needing clinician review. The app does
not assess the patient and never diagnoses. No banner is not proof of safety: a word she did not
say, or a word the speech engine misheard, gives no banner.
""",
    "measured": """## How it is measured

Each test set has one role, and the role decides what its numbers can mean.

- DEV set: written for tuning. The rules were adjusted against it, so its numbers show the effect
  of tuning and say little about text the app has not seen.
- Held-out set: Hindi test sentences written by AI agents that were told the sign names and
  meanings from the public NHM and WHO lists but never saw the app, its trigger words or its
  rules, and labelled blind by other agents. It was scored once before any fix and is burned: its
  failures guided later work, so a later score on it is not unseen text.
- Validation set: meant to decide which changes are merged.
- Sealed set: kept outside the repository, meant to be scored once at the end by people who have
  not read it. Only its aggregate counts appear on this page.
- Golden cases: conformance tests written together with the rules. They carry no evidence about
  unseen speech.
- Number and date grid: generated from the same rules it checks, so it is a composition check only.
- Speech: the app's own synthetic voice (Piper) reads a script and the real speech path (Vosk, then
  the extractor) hears it. The voice is not a real speaker.
- FLEURS Hindi: read news-style speech by volunteers. It is not ASHA speech.
- Private blood-pressure holdout: sentences drawn from the number grid with a seed meant to be
  kept from the people who change the rules, spoken by the same synthetic voice through the real
  speech path. Only aggregate counts are kept.

Every rate is K of N with its 95% Wilson interval, never a bare percentage. A word or character
error rate is errors per reference unit over the whole corpus, with a seeded bootstrap interval
over utterances. Red and check levels are never pooled.
""",
    "results": """## Results

Each cell is K of N with its 95% Wilson interval, or a measure with its interval. `pending` means
the figure is not in the snapshot yet. A higher number is better unless the row says otherwise.
""",
    "limits": """## What these numbers do not show

- No clinical validity: the danger-sign list and the test labels have had no clinician review.
- No field accuracy: nothing here says how the app does with a real ASHA in a real home.
- No real ASHA speech and no real noise: every audio row is one synthetic voice, and the noise is
  added by a program.
- The test text is AI-authored and AI-labelled, with no native-speaker or clinician review yet.
  Authors and labellers are the same model family, so shared blind spots are possible and
  agreement is not proof.
- The counts are small and the intervals wide: read the interval, not the point.
- The danger-sign sets are typed text, not speech; the speech rows use one synthetic voice; every
  number comes from one machine.
""",
    "reproduce": """## How to reproduce

```sh
make eval                 # the nlu and numbers suites -> eval/results/latest.json
make eval-gate            # compare with eval/baseline.json
make stack-up             # the live stack, then:
make eval-full            # adds the speech suite
make eval-external-fetch  # FLEURS Hindi, once; then: make eval-external
sh scripts/py python scripts/eval_docs.py snapshot --offline eval/results/latest.json \\
  --baseline eval/baseline.json --created LABEL --status final
make eval-docs            # render this page, refresh the marked numbers in README.md and the deck
sh scripts/build_deck.sh  # rebuild the deck PDF
```

A validation or sealed set is scored with `scripts/eval.py --suites nlu --nlu-set PATH --out FILE`
and passed to the snapshot as `--validation FILE` or `--sealed FILE`. Only its aggregate metrics are
kept: no sentence, no case id and no per-sign row.
""",
    "policy": """## The claims policy

This page, the README and the deck follow one policy. `tests/unit/test_claims_policy.py` fails on a
forbidden phrase in any of them, and `tests/unit/test_eval_docs.py` fails when this page differs
from what the snapshot renders.

BolDiary says: it turns an ASHA's spoken visit note into a draft record she reviews and corrects;
it is a hackathon prototype, not clinically validated, for demonstration, not for patient care; it
highlights words she said that match a reference list of danger signs, for her to review; measured
facts, each as K of N with its interval, with the test conditions and the limits; design facts
(offline, no keys, read-back and confirm, frozen test sets, a statistical gate).

BolDiary does not say, anywhere: that it is accurate, sensitive, safe or validated for clinical use;
any figure for hours or minutes gained or for productivity; that people succeeded with no one to
help them or that low literacy is no barrier; that it copes with background noise (the noise rows
are for comparison and show losses); that it names, rates or acts on a medical condition (it
highlights words and the worker decides); any conclusion about its regulatory status; that it meets
a data-protection, ICMR or WHO requirement; that it is the first of its kind (ASHABot, CHI 2025, a
WhatsApp question-answering bot used with ASHAs in Rajasthan, and FormBharo, arXiv, August 2026, LLM
form filling with ARMMAN, exist); or any percentage without its K of N and its set.
""",
}
NOTES = {
    "heldout": (
        "Scored before the fixes (the baseline) and again now. Its first use burned the set, so "
        "Now is not a measurement on unseen text: it shows what the same sentences give after "
        "the fixes."
    ),
    "dev": (
        "The rules were tuned against this set: read it as the effect of tuning, not as evidence "
        "about unseen text."
    ),
    "sealed": (
        "Meant to be unseen at the time of scoring. Aggregate counts only: no sentence, no case "
        "id and no per-sign row is kept."
    ),
    "grid": (
        "Exact: the grid's sentences read as expected. Control: look-alike sentences that must "
        "read as nothing. The grid is generated from the rules it checks, so passing says the "
        "pieces compose and says nothing about real speech."
    ),
    "speech": (
        "The synthetic voice through the real speech path. The silence row is the floor (a "
        "harness that cannot fail is worthless); the text-only row is the ceiling (no audio). "
        "The noise, phone and babble rows are for comparison with each other and show losses. "
        "The recorded-clips row is for real recordings of the builder's own voice "
        "(`scripts/record_fixture.sh`); they are kept out of git on purpose and none is in the "
        "repository, so that row stays pending."
    ),
    "holdout": "Scored before and after the changes to blood-pressure and number-word reading.",
    "fleurs": (
        "Read news-style speech, not ASHA speech and not field audio. Error rates, lower is "
        "better. The Vosk authors' published figures are for other test sets and are not "
        "comparable."
    ),
}
Table = tuple[str, str, Sequence[str], list[list[str]]]  # heading, note, header cells, rows of ids


def _nlu(heading: str, note: str, columns: Sequence[tuple[str, str]]) -> Table:
    rows = [[label, *(prefix + name for _, prefix in columns)] for name, label in NLU_ROWS]
    return heading, NOTES[note], ["Measure", *(head for head, _ in columns)], rows


def tables() -> list[Table]:
    """Every table of the page as data: each row is a label and the snapshot ids of its cells."""
    held = [("Before", "before.nlu.heldout."), ("Now", "nlu.heldout.")]
    dev = [("Before", "before.nlu.dev."), ("Now", "nlu.dev.")]
    unseen = [("Validation", "nlu.validation."), ("Sealed", "nlu.sealed.")]
    grid = [[label, f"numbers.{key}", f"numbers.control.{key}"] for key, label in NUMBER_FAMILIES]
    speech_head = ["Condition", *(head for _, head in SPEECH_COLUMNS)]
    speech = [
        [label, *(f"speech.{key}.{column}" for column, _ in SPEECH_COLUMNS)]
        for key, label in CONDITIONS
    ]
    holdout = [["blood pressure read exactly", "bp_holdout.before", "bp_holdout.after"]]
    return [
        _nlu("Held-out set (burned by its first use)", "heldout", held),
        _nlu("DEV set (tuned on)", "dev", dev),
        _nlu("Validation and sealed sets", "sealed", unseen),
        (
            "Numbers and dates, the grid",
            NOTES["grid"],
            ["Family", "Exact", "Control (correctly nothing)"],
            grid,
        ),
        ("Speech through the real path", NOTES["speech"], speech_head, speech),
        (
            "Private blood-pressure speech holdout",
            NOTES["holdout"],
            ["Measure", "Before", "After"],
            holdout,
        ),
    ]


def known_ids() -> set[str]:
    """Every metric id a table asks for: a marker may name one even when its data is pending."""
    return {key for _, _, _, rows in tables() for row in rows for key in row[1:]}


def cell(m: Mapping[str, Any] | None) -> str:
    """K/N with its 95% Wilson interval, a measure with its interval, or `pending`."""
    if m is None:
        return "pending"
    if "k" in m:
        return f"{m['k']}/{m['n']} (95% CI {100 * m['low']:.1f}-{100 * m['high']:.1f}%)"
    return f"{m['value']:.3f} (95% CI {m['low']:.3f}-{m['high']:.3f}, {m['n']} reference units)"


def _table_lines(table: Table, index: Mapping[str, Mapping[str, Any]]) -> list[str]:
    heading, note, header, rows = table
    grid = [[row[0], *(cell(index.get(key)) for key in row[1:])] for row in rows]
    lines = [f"### {heading}", "", note, "", "| " + " | ".join(header) + " |"]
    lines += ["|" + "---|" * len(header)] + ["| " + " | ".join(row) + " |" for row in grid]
    return [*lines, ""]


def render(snap: Mapping[str, Any]) -> str:
    """The whole page, from the snapshot alone."""
    index = {m["id"]: m for m in snap["metrics"]}
    commits = sorted({(m["source"], m["git_sha"][:8]) for m in snap["metrics"] if m["git_sha"]})
    shown = ", ".join(f"{source} `{sha}`" for source, sha in commits) or "none yet"
    lines = ["# BolDiary evaluation", ""]
    lines += [f"**{STATUS_TEXT['draft']}.**", ""] if snap["status"] == "draft" else []
    lines += [f"Snapshot label: `{snap['created']}`. Commits of the results: {shown}.", ""]
    lines += [TEXT["is"], TEXT["measured"], TEXT["results"]]
    for table in tables():
        lines += _table_lines(table, index)
    external = [m for m in snap["metrics"] if m["source"] == "external"]
    lines += ["### FLEURS Hindi, read news-style speech", "", NOTES["fleurs"], ""]
    lines += [f"- `{m['id']}`: {cell(m)}" for m in external] or ["- pending"]
    return "\n".join([*lines, "", TEXT["limits"], TEXT["reproduce"], TEXT["policy"]]) + "\n"
