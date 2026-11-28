"""Scoring of the held-out danger-sign set over plain data (standard library only).

The scorer reads only what the set says (each case's mentions and their status) and each sign's
level (`lvl` in danger_signs.json), never what the program was designed to do. It only reports: a
miss or a false alarm is a finding. The program's answer is plain `Flag` data per case id.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

STATUSES = ("present", "absent", "past", "hypothetical")
FAMILIES = ("maternal", "newborn", "child")
LEVELS = ("red", "check")
OUTCOMES = ("check", "red", "silent")
FINDING_KINDS = tuple(
    "missed wrong-level false-alarm extra-alarm normal-false-alarm over-alarm silent".split()
)
_FAMILY_PREFIXES = {"ANC_": "maternal", "PNC_": "maternal", "NB_": "newborn", "CH_": "child"}


def family_of(code: str) -> str:
    for prefix, family in _FAMILY_PREFIXES.items():
        if code.startswith(prefix):
            return family
    raise ValueError(f"no family for sign code {code!r}")


@dataclass(frozen=True)
class Mention:
    sign: str
    status: str


@dataclass(frozen=True)
class Case:
    id: str
    text: str
    visit_type: str
    target: str
    mentions: tuple[Mention, ...]


@dataclass(frozen=True)
class Flag:
    """One danger flag the program raised: the sign, its level, the words it came from."""

    code: str
    level: str
    quote: str = ""


@dataclass(frozen=True)
class Count:  # K of N
    hits: int
    total: int


def parse_cases(data: Mapping[str, Any]) -> list[Case]:
    """The cases of a parsed held-out file; a status outside the four words is refused."""
    cases: list[Case] = []
    for raw in data["cases"]:
        mentions = tuple(Mention(m["sign"], m["status"]) for m in raw["mentions"])
        for mention in mentions:
            if mention.status not in STATUSES:
                raise ValueError(f"case {raw['id']}: unknown status {mention.status!r}")
        cases.append(Case(raw["id"], raw["text"], raw["visit_type"], raw["target"], mentions))
    return cases


def sign_levels(table: Mapping[str, Any]) -> dict[str, str]:
    """Sign code to its level ("red" or "check") from the parsed danger_signs.json."""
    return {row["id"]: row["lvl"] for row in table["signs"]}


@dataclass(frozen=True)
class MentionResult:
    case: Case
    sign: str
    status: str
    sign_level: str  # the level the sign has in danger_signs.json
    flag: Flag | None  # what the program raised for this sign in this case, None when nothing

    @property
    def family(self) -> str:
        return family_of(self.sign)

    @property
    def raised(self) -> str | None:
        return self.flag.level if self.flag else None

    @property
    def outcome(self) -> str:
        return self.raised or "silent"

    @property
    def strict_hit(self) -> bool:
        return self.raised == self.sign_level

    @property
    def any_hit(self) -> bool:
        return self.raised is not None


@dataclass(frozen=True)
class CaseResult:
    case: Case
    mentions: tuple[MentionResult, ...]
    extras: tuple[Flag, ...]  # signs raised that the case does not list at all
    normal_flags: tuple[Flag, ...]  # every flag raised on a normal case (no mentions)

    @property
    def is_normal(self) -> bool:
        return not self.case.mentions


def _by_code(flags: Iterable[Flag]) -> dict[str, Flag]:
    """One flag per sign; when a sign is flagged at both levels, red is kept."""
    kept: dict[str, Flag] = {}
    for flag in flags:
        if flag.level not in LEVELS:
            raise ValueError(f"flag {flag.code}: unknown level {flag.level!r}")
        if flag.code not in kept or flag.level == "red":
            kept[flag.code] = flag
    return kept


def score_case(case: Case, flags: Iterable[Flag], levels: Mapping[str, str]) -> CaseResult:
    raised = _by_code(flags)
    for mention in case.mentions:
        if mention.sign not in levels:
            raise ValueError(f"case {case.id}: sign {mention.sign!r} is not in the sign table")
    mentions = tuple(
        MentionResult(case, m.sign, m.status, levels[m.sign], raised.get(m.sign))
        for m in case.mentions
    )
    listed = {m.sign for m in case.mentions}
    unlisted = tuple(flag for code, flag in raised.items() if code not in listed)
    if case.mentions:
        return CaseResult(case, mentions, unlisted, ())
    return CaseResult(case, mentions, (), unlisted)


def score_cases(
    cases: Sequence[Case], flags_by_id: Mapping[str, Iterable[Flag]], levels: Mapping[str, str]
) -> list[CaseResult]:
    """Score every case; a case with no entry in `flags_by_id` is an error, never silence."""
    missing = [case.id for case in cases if case.id not in flags_by_id]
    if missing:
        raise ValueError(f"no flags given for case {missing[0]} (and {len(missing) - 1} more)")
    return [score_case(case, flags_by_id[case.id], levels) for case in cases]


def _mentions(
    results: Iterable[CaseResult],
    status: str | None = None,
    family: str | None = None,
    level: str | None = None,
) -> list[MentionResult]:
    return [
        m
        for r in results
        for m in r.mentions
        if (status is None or m.status == status)
        and (family is None or m.family == family)
        and (level is None or m.sign_level == level)
    ]


@dataclass(frozen=True)
class PresentRecall:
    strict: Count  # raised at the sign's own level
    any_flag: Count  # raised at any level
    other_level: Count  # raised, but only at the other level (a red sign as check, or the reverse)


def present_recall(
    results: Iterable[CaseResult], *, family: str | None = None, level: str | None = None
) -> PresentRecall:
    """Recall over the `present` mentions, optionally of one family or one sign level."""
    present = _mentions(results, "present", family, level)
    total = len(present)
    return PresentRecall(
        Count(sum(m.strict_hit for m in present), total),
        Count(sum(m.any_hit for m in present), total),
        Count(sum(m.any_hit and not m.strict_hit for m in present), total),
    )


def outcome_distribution(results: Iterable[CaseResult], status: str) -> dict[str, Count]:
    """Where the `past` or `hypothetical` mentions landed: check, red or silent (K of N each)."""
    mentions = _mentions(results, status)
    return {o: Count(sum(m.outcome == o for m in mentions), len(mentions)) for o in OUTCOMES}


def absent_false_alarms(results: Iterable[CaseResult]) -> Count:
    absent = _mentions(results, "absent")
    return Count(sum(m.any_hit for m in absent), len(absent))


def extra_alarms(results: Iterable[CaseResult]) -> Count:
    """Cases with at least one mention that also raised a sign they do not list."""
    listed = [r for r in results if not r.is_normal]
    return Count(sum(bool(r.extras) for r in listed), len(listed))


def normal_false_alarms(results: Iterable[CaseResult]) -> Count:
    normal = [r for r in results if r.is_normal]
    return Count(sum(bool(r.normal_flags) for r in normal), len(normal))


def negation_flips(results: Iterable[CaseResult]) -> dict[str, Count]:
    """Per sign, every (present case, absent case) pair; right when the present case raised the
    sign at any level and the absent case did not. Signs without a pair are left out."""
    mentions = _mentions(results)
    flips: dict[str, Count] = {}
    for sign in sorted({m.sign for m in mentions}):
        present = [m for m in mentions if m.sign == sign and m.status == "present"]
        absent = [m for m in mentions if m.sign == sign and m.status == "absent"]
        if present and absent:
            right = sum(p.any_hit and not a.any_hit for p in present for a in absent)
            flips[sign] = Count(right, len(present) * len(absent))
    return flips


@dataclass(frozen=True)
class SignRow:
    code: str
    present: int
    absent: int
    past: int
    hypothetical: int
    misses: int  # present cases not raised at the sign's own level
    false_alarms: int  # absent cases where the sign was raised


def sign_grid(results: Sequence[CaseResult], codes: Iterable[str]) -> list[SignRow]:
    rows: list[SignRow] = []
    for code in codes:
        own = [m for m in _mentions(results) if m.sign == code]
        n = {status: sum(m.status == status for m in own) for status in STATUSES}
        misses = sum(m.status == "present" and not m.strict_hit for m in own)
        alarms = sum(m.status == "absent" and m.any_hit for m in own)
        rows.append(
            SignRow(code, n["present"], n["absent"], n["past"], n["hypothetical"], misses, alarms)
        )
    return rows


@dataclass(frozen=True)
class Finding:
    kind: str  # one of FINDING_KINDS
    case: Case
    expected: str
    got: str


def _flag_text(flag: Flag) -> str:
    return f'{flag.code} raised as {flag.level} from "{flag.quote}"'


def _mention_finding(m: MentionResult) -> Finding | None:
    """The finding of one mention, or None when the program did what the set expects."""
    if m.status == "present":
        want = f"{m.sign} raised as {m.sign_level}"
        if m.flag is None:
            return Finding("missed", m.case, want, f"{m.sign} not raised")
        return None if m.strict_hit else Finding("wrong-level", m.case, want, _flag_text(m.flag))
    if m.status == "absent":
        if m.flag is None:
            return None
        return Finding("false-alarm", m.case, f"{m.sign} not raised", _flag_text(m.flag))
    want = f"{m.sign} ({m.status}) as a yellow check, never silent, never red"
    if m.flag is None:
        return Finding("silent", m.case, want, f"{m.sign} not raised")
    red = m.flag.level == "red"
    return Finding("over-alarm", m.case, want, _flag_text(m.flag)) if red else None


def _case_findings(result: CaseResult) -> list[Finding]:
    found = [f for m in result.mentions if (f := _mention_finding(m))]
    if result.extras:
        got = "; ".join(_flag_text(flag) for flag in result.extras)
        found.append(Finding("extra-alarm", result.case, "no sign the case does not list", got))
    if result.normal_flags:
        got = "; ".join(_flag_text(flag) for flag in result.normal_flags)
        found.append(Finding("normal-false-alarm", result.case, "no flag at all", got))
    return found


def findings(results: Iterable[CaseResult]) -> list[Finding]:
    """Every miss, false alarm and unexpected outcome, grouped by kind, in case order."""
    found = [f for result in results for f in _case_findings(result)]
    return sorted(found, key=lambda f: FINDING_KINDS.index(f.kind))
