"""The golden corpus runner: one JSON file is one spoken sentence and what the domain must make of it.

A case file is written from the spoken fiction, never from program output. `run_case` runs the real
extractor (report mode) or the real reply reader (reply mode) at the fixed `NOW` and returns every
way the answer differs from the file, so one run shows all the problems of a case at once.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from app.domain.beneficiaries import load_roster
from app.domain.confirm import interpret_reply
from app.domain.correct import apply_command
from app.domain.extract import extract, verify_quotes
from app.domain.normalize import WordConf
from app.domain.schema import BP, FIELD_NAMES, Beneficiary, Temp, VisitRecord
from tests.support.clock import NOW

GOLDEN_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "golden"
CASE_GLOB = "[0-9][0-9][0-9]-*.json"

_MODES = ("report", "reply")
_COMMON_KEYS = {"id", "mode", "visit_type", "transcript", "gloss", "conf", "selected_id"}
_REPORT_KEYS = _COMMON_KEYS | {
    "expect",
    "uncertain",
    "null",
    "red",
    "check",
    "negated",
    "present",
    "symptoms_uncertain",
    "empty",
}
_REPLY_KEYS = _COMMON_KEYS | {"prev_transcript", "expect_command", "added"}
_REQUIRED_KEYS = {"id", "mode", "visit_type", "transcript", "gloss"}
_COMMAND_KEYS = {"kind", "ask", "changed"}


@dataclass(frozen=True)
class CaseResult:
    failures: list[str]  # [] means pass


def load_cases() -> list[dict[str, Any]]:
    """Every case file, UTF-8, sorted by name, each with its file stem as `_stem`."""
    cases: list[dict[str, Any]] = []
    for path in sorted(GOLDEN_DIR.glob(CASE_GLOB)):
        case = json.loads(path.read_text(encoding="utf-8"))
        cases.append({**case, "_stem": path.stem})
    return cases


# --- comparing values ----------------------------------------------------------------------------


def plain(value: Any) -> Any:
    """A record value as plain JSON data, the way a case file writes it."""
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, BP):
        return [value.sys, value.dia]
    if isinstance(value, Temp):
        return [value.value, value.unit]
    if isinstance(value, Beneficiary):
        return value.id
    if hasattr(value, "value") and not isinstance(value, bool | int | float | str):
        return value.value  # an enum member
    return value


def _same(got: Any, want: Any) -> bool:
    if isinstance(got, Sequence) and not isinstance(got, str):
        return (
            isinstance(want, Sequence)
            and not isinstance(want, str)
            and len(got) == len(want)
            and all(_same(g, w) for g, w in zip(got, want, strict=True))
        )
    numeric = (int, float)
    if (
        isinstance(got, numeric)
        and isinstance(want, numeric)
        and not isinstance(got, bool)
        and not isinstance(want, bool)
    ):
        return math.isclose(got, want, abs_tol=1e-9)
    return bool(got == want)


def _changed_plain(changed: Mapping[str, Any]) -> dict[str, Any]:
    return {name: plain(value) for name, value in changed.items()}


# --- the shape of a case file --------------------------------------------------------------------


def _shape_failures(case: Mapping[str, Any]) -> list[str]:
    stem = case.get("_stem")
    failures: list[str] = []
    if case.get("id") != stem:
        failures.append(f"id {case.get('id')!r} is not the file name {stem!r}")
    mode = case.get("mode")
    if mode not in _MODES:
        return [*failures, f"mode {mode!r} is neither report nor reply"]
    missing = sorted(_REQUIRED_KEYS - set(case))
    if missing:
        failures.append(f"missing keys: {', '.join(missing)}")
    allowed = (_REPORT_KEYS if mode == "report" else _REPLY_KEYS) | {"_stem"}
    unknown = sorted(set(case) - allowed)
    if unknown:
        failures.append(f"unknown keys for a {mode} case: {', '.join(unknown)}")
    if mode == "reply":
        if "prev_transcript" not in case or "expect_command" not in case:
            failures.append("a reply case needs prev_transcript and expect_command")
        else:
            bad = sorted(set(case["expect_command"]) - _COMMAND_KEYS)
            if bad:
                failures.append(f"unknown expect_command keys: {', '.join(bad)}")
    return failures


# --- invariants that hold for every case ---------------------------------------------------------


def _quote_failures(record: VisitRecord) -> list[str]:
    failures = [f"quote of {name} is not in the transcript" for name in verify_quotes(record)]
    parts = [("symptom", s.id, s.source_quote) for s in record.symptoms]
    parts += [("danger sign", f.code, f.source_quote) for f in record.danger_signs]
    for kind, name, quote in parts:
        if quote is not None and quote not in record.transcript:
            failures.append(f"quote of {kind} {name} is not in the transcript")
    return failures


def _word_conf(case: Mapping[str, Any]) -> list[WordConf] | None:
    conf = case.get("conf")
    if conf is None:
        return None
    return [WordConf(w=item["w"], c=item["c"]) for item in conf]


def _record_of(text: str, case: Mapping[str, Any], word_conf: list[WordConf] | None) -> VisitRecord:
    return extract(
        text,
        NOW,
        case["visit_type"],
        load_roster(),
        word_conf,
        case.get("selected_id"),
    )


# --- report cases --------------------------------------------------------------------------------


def _field(record: VisitRecord, name: str) -> Any:
    if name not in FIELD_NAMES:
        raise KeyError(name)
    return getattr(record, name)


def _field_failures(record: VisitRecord, case: Mapping[str, Any]) -> list[str]:
    failures: list[str] = []
    uncertain = set(case.get("uncertain", ()))
    for name, want in case.get("expect", {}).items():
        fld = _field(record, name)
        if fld.value is None:
            failures.append(f"{name}: expected {want!r}, got nothing")
            continue
        got = plain(fld.value)
        if not _same(got, want):
            failures.append(f"{name}: expected {want!r}, got {got!r}")
        if name not in uncertain and fld.uncertain:
            failures.append(f"{name}: expected a certain value, got an uncertain one")
    for name in case.get("null", ()):
        got = plain(_field(record, name).value)
        if got is not None:
            failures.append(f"{name}: expected nothing, got {got!r}")
    for name in sorted(uncertain):
        if not _field(record, name).uncertain:
            failures.append(f"{name}: expected uncertain, got certain")
    return failures


def _code_set_failures(record: VisitRecord, case: Mapping[str, Any]) -> list[str]:
    failures: list[str] = []
    for level in ("red", "check"):
        got = {flag.code for flag in record.danger_signs if flag.level == level}
        want = set(case.get(level, ()))
        if got != want:
            failures.append(f"{level}: expected {sorted(want)}, got {sorted(got)}")
    return failures


def _symptom_failures(record: VisitRecord, case: Mapping[str, Any]) -> list[str]:
    views = {
        "negated": {s.id for s in record.symptoms if s.negated},
        "present": {s.id for s in record.symptoms if not s.negated and not s.uncertain},
        "symptoms_uncertain": {s.id for s in record.symptoms if s.uncertain},
    }
    failures: list[str] = []
    for key, got in views.items():
        if key in case and got != set(case[key]):
            failures.append(f"{key}: expected {sorted(case[key])}, got {sorted(got)}")
    return failures


def _run_report(case: Mapping[str, Any]) -> list[str]:
    record = _record_of(case["transcript"], case, _word_conf(case))
    failures = _quote_failures(record)
    failures += _field_failures(record, case)
    failures += _code_set_failures(record, case)
    failures += _symptom_failures(record, case)
    if "empty" in case and record.is_empty != case["empty"]:
        failures.append(f"empty: expected {case['empty']}, got {record.is_empty}")
    return failures


# --- reply cases ---------------------------------------------------------------------------------


def _command_failures(command: Any, want: Mapping[str, Any]) -> list[str]:
    failures: list[str] = []
    if command.kind.value != want.get("kind"):
        failures.append(f"command: expected {want.get('kind')!r}, got {command.kind.value!r}")
    if "ask" in want:
        got_ask = command.ask.value if command.ask is not None else None
        if got_ask != want["ask"]:
            failures.append(f"ask: expected {want['ask']!r}, got {got_ask!r}")
    if "changed" in want:
        got = _changed_plain(command.changed)
        wanted = want["changed"]
        if set(got) != set(wanted) or not all(_same(got[name], wanted[name]) for name in got):
            failures.append(f"changed: expected {want['changed']!r}, got {got!r}")
    return failures


def _run_reply(case: Mapping[str, Any]) -> list[str]:
    word_conf = _word_conf(case)
    previous = _record_of(case["prev_transcript"], case, None)
    command = interpret_reply(
        case["transcript"],
        previous,
        allow_confirm=True,
        word_conf=word_conf,
        roster=load_roster(),
    )
    failures = _command_failures(command, case["expect_command"])
    added = {flag.code for flag in command.added_flags}
    want_added = set(case.get("added", ()))
    if added != want_added:
        failures.append(f"added: expected {sorted(want_added)}, got {sorted(added)}")
    if command.kind.value == "patch":
        after = apply_command(previous, command)
        failures += [f"after the patch, {text}" for text in _quote_failures(after)]
        if verify_quotes(after) != []:
            failures.append("after the patch, verify_quotes is not empty")
    return failures


def run_case(case: dict[str, Any]) -> CaseResult:
    """Run one case; `failures` lists every difference from the file ([] means it passes)."""
    failures = _shape_failures(case)
    if failures:
        return CaseResult(failures)
    runner = _run_report if case["mode"] == "report" else _run_reply
    return CaseResult(runner(case))
