"""The evaluation page as text: its static prose, its tables as data and the cell format.

`render(snapshot)` is a pure function of the snapshot dictionary (see scripts/eval_docs.py): one
snapshot always gives one page, and every number on it is a cell read from the snapshot. The prose
holds no number except the 95 of the confidence level and the two years of the related work.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

STATUS_TEXT = {"draft": "DRAFT: final numbers pending", "final": "final"}
SEALED_MARK = "SEALED_COMMIT"  # in TEXT["measured"]: where the commit of the sealed run goes
AFTER_SEALED = (
    "the later commits changed only the speech path (`app/voice/stt.py` and its tests), not the "
    "text-only extraction this set measures"
)
FAMILIES = ("maternal", "newborn", "child")
PAST = ("past", "hypothetical")
NUMBER_FAMILIES = (("bp", "blood pressure"), ("weight", "weight"), ("hb", "haemoglobin"))
NUMBER_FAMILIES += (("temperature", "temperature"), ("dates", "dates"), ("age", "age"))
CONDITIONS = (("clean", "clean"), ("noise20", "`noise20`"), ("noise10", "`noise10`"))
CONDITIONS += (("noise5", "`noise5`"), ("phone", "phone line"), ("babble10", "`babble10`"))
CONDITIONS += (("babble5", "`babble5`"), ("text_only", "text only (ceiling)"))
CONDITIONS += (("silence", "silence (floor, must fail)"), ("real_voice", "recorded clips"))
SPEECH_COLUMNS = (("wer", "WER (lower is better)"),)
SPEECH_COLUMNS += (("number_words", "utterances with every number word kept"),)
SPEECH_COLUMNS += (("bp_exact", "BP exact"),)
SPEECH_COLUMNS += (("red_recall", "utterances with every expected red sign raised as red"),)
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
All patient and visit data in it is fictional.

It highlights words she said that match a keyword list the builder wrote and shows them in a
banner for her to review. The builder wrote the list; its file names NHM and WHO documents as
sources, but it has not been checked against them line by line, and no clinician has checked it.
The list is marked as needing clinician review. The app does
not assess the patient and never diagnoses. No banner is not proof of safety: a sign she did not
mention, or one the speech engine did not catch in any of its hearings, may give no banner. A sign
found only in one of the engine's other hearings gives a yellow check, not a red banner, and that
check can be for a sign she did not say.
""",
    "measured": """## How it is measured

Each test set has one role, and the role decides what its numbers can mean.

- DEV set: written for tuning, and filtered like the held-out set below (only sentences the
  labellers agreed on were kept). The rules were adjusted against it, so its numbers show the
  effect of tuning and say little about text the app has not seen.
- Held-out set: Hindi test sentences written by AI agents that were told the sign names and
  meanings from the public NHM and WHO lists but never saw the app, its trigger words or its
  rules. The labels are the author's. Two other agents each saw only the text and labelled it
  blind, and a sentence was kept only where the author's labels and both labellers' labels agreed
  on the signs that were present, past or hypothetical (an extra sign said to be absent did not
  count against it). Sentences where they disagreed were dropped, and the number dropped is not
  recorded in the set's file. Keeping only agreed sentences probably favours clear-cut wording; by
  how much was not measured. The set was first scored at the baseline, before the fixes that its
  failures then guided (the baseline commit is named at the top of this page), and is burned: a
  later score on it is not unseen text.
- Validation set: meant to decide which changes are merged. A set that is scored again and again
  to accept or reject changes is selected on, so its score is not a figure for unseen text.
- Sealed set: kept outside the repository. It is meant to be scored once, at the end, by the
  orchestrating agent and never read by an agent that made fixes; the repository holds only its
  pin (a hash and a case count), so how many times it was run cannot be checked here. Only its
  aggregate counts appear on this page. SEALED_COMMIT
- Golden cases: conformance tests written together with the rules. They carry no evidence about
  unseen speech.
- Number and date grid: generated from an independent Hindi number-word table and phrasing frames
  copied from golden cases, with each expected value known by construction. It checks composition
  and the pair and unit logic, not spellings a real recogniser produces, so it is a composition
  check only.
- Speech: the app's own synthetic voice (Piper) reads a script and the real speech path (Vosk, then
  the extractor) hears it. The voice is not a real speaker. Most of the script is golden cases, the
  extractor's own conformance tests, and every utterance behind the red recall column is one of
  them; the rest are authored blood-pressure and weight sentences with no red sign. The text-only
  row is the same script with no audio, so the gap in each audio row is speech loss on text the
  rules were written around, not evidence about unseen wording. Each speech cell is one run.
- FLEURS Hindi: read speech by native speakers of sentences from the FLoRes translation
  benchmark, which are taken from Wikipedia. These are real human recordings, made in quiet or
  noisy surroundings that the dataset keeps as they are. It is not ASHA speech.
- Private blood-pressure holdout: meant to be sentences drawn from the number grid with a seed
  kept from the people who change the rules, spoken by the same synthetic voice through the real
  speech path. Only two hand-entered aggregate counts exist, and the run is not reproducible from
  this repository.
- The recogniser's other guesses: two pairs of hand-entered counts from a speech run outside this
  repository, with no commit, script or result file recorded here.

Every rate is K of N with its 95% Wilson interval, never a bare percentage. A word or character
error rate is errors per reference unit over the whole corpus, with a seeded bootstrap interval
over utterances. Rows labelled red sign or check-level sign count only signs of that level, so red
and check results get separate rows. The family rows, the past, hypothetical and absent rows, and
the rows that say raised at any level combine red-level and check-level signs or outcomes. In the
held-out and DEV sets, which are in the repository, every check-level sign said is the single sign
NB_PUSTULES (skin pustules, count unknown), so the check-level rows are evidence about that one
sign.
""",
    "results": """## Results

Each cell is K of N with its 95% Wilson interval, or a measure with its interval. `pending` means
the figure is not in the snapshot yet. A higher number is better unless the row or the table's note
says otherwise.

In the danger-sign tables N counts sign mentions, and one sentence can hold more than one. The rows
"a sign raised that the case does not list" and "routine sentence: a flag raised" count cases
instead: each case is one sentence.
""",
    "limits": """## What these numbers do not show

- No clinical validity: the danger-sign list and the test labels have had no clinician review.
- No field accuracy: nothing here says how the app does with a real ASHA in a real home.
- No real ASHA speech and no field noise: the speech table uses one synthetic voice (Piper
  hi_IN-priyamvada-medium), and the noise in its noise rows is added by a program. The voice and
  the noise condition of the private blood-pressure holdout are not recorded in this repository, so
  nothing here says whether that audio was clean or noisy. The FLEURS Hindi rows are real
  recordings of native speakers reading sentences aloud, made in quiet or noisy surroundings the
  dataset does not control. They are not ASHA speech and not field audio.
- The development and held-out test text is AI-authored and AI-labelled (the provenance block of
  each file says so), and only sentences the labellers agreed on were kept, which probably favours
  clear-cut wording. Who wrote and labelled the validation and sealed sets is not recorded in the
  repository. No set has had native-speaker or clinician review yet. Authors and labellers of the
  development and held-out sets are the same model family, so shared blind spots are possible and
  agreement is not proof.
- Each speech cell is one run. On one test clip (followup_corrected) the recogniser gave different
  partial and final text on two identical runs, and the synthetic voice adds random noise to every
  take, so a figure can move between runs. The intervals count the utterances only and do not
  include that, and no repeat run of the speech suite on one build is recorded, so how far a
  figure moves is not measured.
- The validation set decided which changes were merged, so its score is not unseen. Only the
  sealed set is meant as a figure for text nobody tuned against, and its commit is given under
  How it is measured.
- The private blood-pressure holdout and the counts for the recogniser's other guesses are
  hand-entered: no commit, script or result file for them is in this repository.
- An alternative hearing can add a yellow check for a sign she did not say: the other hearings
  are guesses of the speech engine, and the extractor reads them like the best one.
- The counts are small and the intervals wide: read the interval, not the point. Each interval
  treats the counted items as independent: sign mentions or cases in the danger-sign tables (a
  sentence can hold more than one mention), renderings in the recogniser's-guesses table, and
  utterances in the speech counts. It does not include run-to-run variation.
- The danger-sign sets are typed text, not speech; the speech rows other than FLEURS use one
  synthetic voice; the result files do not record which machine or operating system produced
  them.
""",
    "reproduce": """## How to reproduce

```sh
make eval                 # the nlu and numbers suites -> eval/results/latest.json
make eval-gate            # compare with eval/baseline.json
make stack-up             # the live stack, then:
make eval-full            # adds the speech suite
make eval-external-fetch  # FLEURS Hindi, once
make eval-external ARGS="--json eval/results/external.json"
sh scripts/py python scripts/eval_docs.py snapshot --offline eval/results/latest.json \\
  --baseline eval/baseline.json --external eval/results/external.json \\
  [--validation FILE] [--sealed FILE] [--note KEY=K/N ...] --created LABEL --status final
make eval-docs            # render this page, refresh the marked numbers in README.md and the deck
sh scripts/build_deck.sh  # rebuild the deck PDF
```

A validation or sealed set is scored with `scripts/eval.py --suites nlu --nlu-set PATH --out FILE`
and passed to the snapshot as `--validation FILE` or `--sealed FILE`. Only its aggregate metrics are
kept: no sentence, no case id and no per-sign row.

These steps rebuild the DEV, held-out, number-grid, speech and FLEURS rows. They cannot rebuild the
validation and sealed columns, the private blood-pressure holdout, the counts for the recogniser's
other guesses or the recorded-clips row from the repository alone. The validation file and the
sealed set are not in it (only the sealed set's pin is), the two hand-entered tables are typed in
with `--note KEY=K/N`, and the recorded clips are kept out of git, so that row stays pending.
""",
    "policy": """## The claims policy

This page, the README and the deck follow one policy. `tests/unit/test_claims_policy.py` fails on a
forbidden phrase in any of them, and `tests/unit/test_eval_docs.py` fails when this page differs
from what the snapshot renders.

BolDiary says: it turns an ASHA's spoken visit note into a draft record she reviews and corrects;
it is a hackathon prototype, not clinically validated, for demonstration, not for patient care; it
highlights words she said that match a keyword list the builder wrote, for her to review; measured
facts, each as K of N with its interval, with the test conditions and the limits; design facts
(offline, no keys, read-back and confirm, frozen test sets, a statistical gate).

BolDiary does not say, anywhere: that it is accurate, sensitive, safe or validated for clinical use;
any figure for hours or minutes gained or for productivity; that people succeeded with no one to
help them or that low literacy is no barrier; that it copes with background noise (the noise rows
are for comparison and show losses); that it names, rates or acts on a medical condition (it
highlights words and the worker decides); any conclusion about its regulatory status; that it meets
a data-protection, ICMR or WHO requirement; that it is the first of its kind (ASHABot, CHI 2025, a
WhatsApp question-answering bot with Hindi text and speech used with ASHAs in Rajasthan, and
FormBharo, arXiv, August 2026, a Hindi voice agent that fills a structured form over a phone call,
piloted with ARMMAN, exist); or any percentage without its K of N and its set.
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
        "Sealed: meant to be unseen at the time of scoring and scored once at the end, so it is "
        "meant as the figure for text nobody tuned against; the repository holds only its pin and "
        "cannot show that this held (how often it was run and who wrote and labelled it are not "
        "recorded), so read this column as the author's report. Validation: its aggregate scores "
        "decide which changes are merged, so it is scored again and again and is not a figure for "
        "unseen text; read it as a check on tuning. Aggregate counts only: no sentence, no case "
        "id and no per-sign row is kept for either."
    ),
    "grid": (
        "Exact: the grid's sentences read as expected. Control: look-alike sentences that must "
        "read as nothing. The grid is built from an independent number-word table and "
        "golden-case phrasing frames, not from the app's numeral code, but it holds only the "
        "spellings that table lists, so passing says the pieces compose and says nothing about "
        "real speech."
    ),
    "speech": (
        "The synthetic voice through the real speech path. The silence row is the floor (a "
        "harness that cannot fail is worthless); the text-only row is the ceiling (no audio). "
        "Most of the script is golden cases, the extractor's own conformance tests, and every "
        "utterance behind the red-sign column is one of them, so the gap between an audio row and "
        "the text-only row is speech loss on text the rules were written around, not evidence "
        "about unseen wording. Every column except WER counts utterances; WER counts reference "
        "words, with its interval bootstrapped over utterances. Number words kept counts "
        "utterances in which every number word was kept in order, and the red-sign column counts "
        "utterances in which every expected red-level sign was raised as red. Each cell is one "
        "run; the intervals count the utterances only, not run-to-run variation. Conditions: "
        "`noiseN` is computer-made white noise N dB below the speech level. `babbleN` is the "
        "same synthetic voice saying a different test sentence, N dB below: one voice over "
        "itself, not several people talking. Phone line is a band limit like a telephone's (low "
        "and high pitches cut, then sampled at a lower rate and brought back), with no phone "
        "codec, packet loss or line noise. The noise and babble rows are for comparison with each "
        "other and show losses; the phone-line row is not distinguishable from clean in this run "
        "(the intervals overlap in every column). "
        "The recorded-clips row is for real recordings of the builder's own voice "
        "(`scripts/record_fixture.sh`); they are kept out of git on purpose and none is in the "
        "repository, so that row stays pending."
    ),
    "holdout": (
        "Hand-entered counts from a private blood-pressure speech check run outside this "
        "repository. No commit, script, seed or result file is recorded here, so the two cells "
        "cannot be reproduced or checked from the repository: read them as the author's report, "
        "not as a measurement the repository backs. Which two builds Before and After are, and "
        "the voice and noise used, are not recorded here."
    ),
    "nbest": (
        "Hand-entered counts, like the table above: no commit, script or result file for them is "
        "recorded in this repository, so they cannot be reproduced from it. The same synthetic "
        "test sentences were spoken in seven conditions (clean, phone line, three noise levels, "
        "two babble levels; the speech table's note says what each is, and how this run made "
        "them is not recorded) and every rendering is counted, so N counts renderings, not "
        "independent utterances, and the intervals are too narrow. The same renderings are in "
        "both columns, so the columns are paired; no paired test was run, so read the difference "
        "as indicative only. A sign that only a lower-ranked guess contains is shown as a yellow "
        "check, never as red, so the rows count a flag of any level. The rows with no red-level "
        "sign are not all routine: some of those sentences, such as high blood pressure "
        "readings, are meant to raise a yellow check, so they are not a false-alarm rate. The "
        "pooled figures mix clean speech with heavily degraded audio, and this page makes no "
        "claim about noise."
    ),
    "fleurs": (
        "Read speech by native speakers of sentences from the FLoRes translation benchmark "
        "(taken from Wikipedia), recorded in quiet or noisy surroundings that the dataset keeps "
        "as they are: real human voices, not ASHA speech and not field audio. `wer` and `cer` "
        "are word and character error rates over all scored clips. Digits in the reference "
        "count as written, so they can never match spoken number words and inflate those "
        "rates; `wer_no_digit` and `cer_no_digit` use only the scored clips whose reference has "
        "no digit, and are the cleaner figures. `clips_cut` counts clips the server stopped at "
        "its turn limit (they are left out of the main rates), `clips_failed` counts clips it "
        "refused or whose stream broke, and `clips_empty` counts scored clips with an empty "
        "hypothesis, which misses every reference word. For these three and for the error "
        "rates, lower is better. `clips_scored` is the share of the selected clips that were "
        "scored, and higher is better. The Vosk authors' published figures are for other test "
        "sets and are not comparable."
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
    guesses = [
        ["red-level sign said: flagged at any level", "nbest.red_any_top", "nbest.red_any_alts"],
        [
            "no red-level sign said: any flag raised (neither higher nor lower is better: it mixes "
            "meant yellow checks with flags for signs not said)",
            "nbest.routine_top",
            "nbest.routine_alts",
        ],
    ]
    return [
        _nlu("Held-out set (burned by its first use)", "heldout", held),
        _nlu("DEV set (tuned on)", "dev", dev),
        _nlu("Validation (merge gate) and sealed (final check) sets", "sealed", unseen),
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
        (
            "The recogniser's other guesses (hand-entered counts)",
            NOTES["nbest"],
            ["Measure", "Without the other guesses", "With the other guesses"],
            guesses,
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


def _commits_of(snap: Mapping[str, Any], source: str) -> str:
    """The commits (short, in backticks) a source of the snapshot was measured at, or ''."""
    shas = {m["git_sha"][:8] for m in snap["metrics"] if m["source"] == source and m["git_sha"]}
    return ", ".join(f"`{sha}`" for sha in sorted(shas))


def _sealed_commit(snap: Mapping[str, Any]) -> str:
    """The sentence that names the commit the sealed set was scored at, from the snapshot."""
    sealed, offline = _commits_of(snap, "sealed"), _commits_of(snap, "offline")
    if not sealed:
        return "It is not in this snapshot yet."
    text = f"It was scored at commit {sealed}."
    if offline and offline != sealed:
        text += f" That is not the commit of the offline results ({offline}): {AFTER_SEALED}."
    return text


def render(snap: Mapping[str, Any]) -> str:
    """The whole page, from the snapshot alone."""
    index = {m["id"]: m for m in snap["metrics"]}
    commits = sorted({(m["source"], m["git_sha"][:8]) for m in snap["metrics"] if m["git_sha"]})
    shown = ", ".join(f"{source} `{sha}`" for source, sha in commits) or "none yet"
    lines = ["# BolDiary evaluation", ""]
    lines += [f"**{STATUS_TEXT['draft']}.**", ""] if snap["status"] == "draft" else []
    lines += [f"Snapshot label: `{snap['created']}`. Commits of the results: {shown}.", ""]
    measured = TEXT["measured"].replace(SEALED_MARK, _sealed_commit(snap))
    lines += [TEXT["is"], measured, TEXT["results"]]
    for table in tables():
        lines += _table_lines(table, index)
    external = [m for m in snap["metrics"] if m["source"] == "external"]
    lines += ["### FLEURS Hindi, read speech", "", NOTES["fleurs"], ""]
    lines += [f"- `{m['id']}`: {cell(m)}" for m in external] or ["- pending"]
    return "\n".join([*lines, "", TEXT["limits"], TEXT["reproduce"], TEXT["policy"]]) + "\n"
