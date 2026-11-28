"""The speech benchmark's corpus: scripted utterances (text only) and what each should yield.

``fixtures/eval/speech-corpus.json`` lists two parts. ``golden`` entries only name an existing
golden case: its transcript and expectations are read from ``fixtures/golden/<id>.json`` at load
time and never copied. ``authored`` entries are spoken blood pressure and weight sentences whose
expected values are known by construction. Nothing here is audio and nothing is a real patient.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CORPUS_PATH = ROOT / "fixtures" / "eval" / "speech-corpus.json"
GOLDEN_DIR = ROOT / "fixtures" / "golden"

FAMILIES = ("antenatal", "newborn", "child")
MIN_WORDS, MAX_WORDS = 3, 25
_DIGIT = re.compile("[0-9०-९]")  # an ASCII or a Devanagari digit
_HEARING = re.compile(r"hear|engine", re.IGNORECASE)  # also finds heard and misheard


class CorpusError(Exception):
    """The corpus file is unusable; the message says why."""


@dataclass(frozen=True)
class Utterance:
    """One scripted sentence and what a correct reading of it contains."""

    id: str
    text: str
    visit_type: str | None
    bp: tuple[int, int] | None
    red: frozenset[str]
    weight_kg: float | None = None


def selection_problems(case: Mapping[str, Any]) -> list[str]:
    """Why a golden case is outside the selection rule ([] when it is inside)."""
    problems: list[str] = []
    if case.get("mode") != "report":
        problems.append(f"mode is {case.get('mode')!r}, need report")
    text = str(case.get("transcript", ""))
    if _DIGIT.search(text):
        problems.append("the transcript holds a digit")
    words = len(text.split())
    if not MIN_WORDS <= words <= MAX_WORDS:
        problems.append(f"{words} words, need {MIN_WORDS} to {MAX_WORDS} words")
    if "prev_transcript" in case:
        problems.append("it has a prev_transcript")
    if _HEARING.search(str(case.get("gloss", ""))):
        problems.append("the gloss is about hearing or the engine")
    if case.get("visit_type") not in FAMILIES:
        problems.append(f"visit type {case.get('visit_type')!r} is not one of {FAMILIES}")
    return problems


def read_golden(case_id: str, golden_dir: Path = GOLDEN_DIR) -> dict[str, Any]:
    """The golden case file ``case_id``."""
    try:
        case: dict[str, Any] = json.loads((golden_dir / f"{case_id}.json").read_text("utf-8"))
    except (OSError, ValueError) as exc:
        raise CorpusError(f"golden case {case_id} cannot be read: {exc}") from exc
    return case


def golden_expectations(case: Mapping[str, Any]) -> tuple[tuple[int, int] | None, frozenset[str]]:
    """The expected blood pressure (``expect.bp``) and red codes (``red``) of a golden case."""
    pair = case.get("expect", {}).get("bp")
    return (None if pair is None else (pair[0], pair[1])), frozenset(case.get("red", ()))


def _golden_utterance(entry: Any, golden_dir: Path) -> Utterance:
    if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
        raise CorpusError(f"a golden entry needs an id: {entry!r}")
    case = read_golden(entry["id"], golden_dir)
    problems = selection_problems(case)
    if problems:
        raise CorpusError(f"golden {entry['id']} is outside the selection rule: {problems}")
    bp, red = golden_expectations(case)
    return Utterance(entry["id"], case["transcript"], case["visit_type"], bp, red)


def _authored_utterance(entry: Any) -> Utterance:
    if not isinstance(entry, dict):
        raise CorpusError(f"an authored entry must be an object: {entry!r}")
    ident, text, visit_type = entry.get("id"), entry.get("text"), entry.get("visit_type")
    if not (isinstance(ident, str) and isinstance(text, str) and text.strip()):
        raise CorpusError(f"an authored entry needs an id and text: {entry!r}")
    if visit_type not in FAMILIES:
        raise CorpusError(f"authored {ident}: visit_type must be one of {FAMILIES}")
    pair = entry.get("bp")
    if pair is not None and not (isinstance(pair, list) and len(pair) == 2):
        raise CorpusError(f"authored {ident}: bp must be null or [systolic, diastolic]")
    bp = None if pair is None else (int(pair[0]), int(pair[1]))
    weight = entry.get("weight_kg")
    return Utterance(ident, text, visit_type, bp, frozenset(entry.get("red", ())), weight)


def _repeated(values: Sequence[str]) -> list[str]:
    return sorted(value for value, count in Counter(values).items() if count > 1)


def load_corpus(path: Path = CORPUS_PATH, golden_dir: Path = GOLDEN_DIR) -> list[Utterance]:
    """Every utterance, golden entries first; raises ``CorpusError`` when the file is unusable."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        entries = [*raw["golden"], *raw["authored"]]
        golden_count = len(raw["golden"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise CorpusError(f"{path} cannot be read as a corpus: {exc!r}") from exc
    corpus = [_golden_utterance(entry, golden_dir) for entry in entries[:golden_count]]
    corpus += [_authored_utterance(entry) for entry in entries[golden_count:]]
    for label, values in (("ids", [u.id for u in corpus]), ("texts", [u.text for u in corpus])):
        if repeated := _repeated(values):
            raise CorpusError(f"repeated {label}: {repeated}")
    if not corpus:
        raise CorpusError("the corpus is empty")
    return corpus
