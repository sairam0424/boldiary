"""Danger signs heard only in an alternative hearing: a yellow check, never silence, never red.

The speech engine gives a turn's best hearing and a few others (N-best). The record, the transcript
and every flag come from the best hearing alone and are never changed. Each other hearing is read
with the same detection and the same visit-type scoping as the best one (the extractor for a first
report, `interpret_reply` for a reply), and every danger sign it flags that the best hearing did not
flag is ADDED as a yellow check with the reason `alternative_hearing`:

* never red, even when the alternative reads the sign as red, and never a change to a sign the best
  hearing flagged (it keeps its level; nothing is removed or lowered);
* a denial stays a denial: an alternative that keeps the negation flags nothing, so it adds nothing;
  one that drops it reads the sign as present, and the doubt is shown as a check;
* the blood-pressure check follows the number of the best hearing, so it is never taken from an
  alternative;
* the order is that of the alternatives, then that of the detection, one check per sign code.

Pure functions; an empty list of alternatives returns its first argument as it came.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from datetime import datetime
from functools import cache

from app.domain.confirm import Command, CommandKind, interpret_reply
from app.domain.danger import FlagHit, Reason, load_signs
from app.domain.extract import extract, to_danger_flag
from app.domain.normalize import normalize
from app.domain.schema import DangerFlag, RosterEntry, VisitRecord, VisitType

MAX_ALTERNATIVES = 4  # alternatives read for one turn: the API takes no more
ALTERNATIVE_HEARING: Reason = "alternative_hearing"
# A confirm, a stop and an ignored reply say nothing about the visit: no alternative adds to them.
_CONTROLS = frozenset({CommandKind.CONFIRM, CommandKind.STOP_TTS, CommandKind.IGNORE})


@cache
def _rule_only_codes() -> frozenset[str]:
    """The signs raised by a number rule alone (the high blood pressure)."""
    return frozenset(sign.id for sign in load_signs().signs if sign.rule is not None)


def _distinct(alternatives: Sequence[str], top: str) -> list[str]:
    """The first `MAX_ALTERNATIVES` alternatives that say something other than `top`, once each."""
    seen = {normalize(top)}
    chosen: list[str] = []
    for alternative in alternatives[:MAX_ALTERNATIVES]:
        key = normalize(alternative)
        if key and key not in seen:
            seen.add(key)
            chosen.append(alternative)
    return chosen


def _as_check(flag: DangerFlag) -> DangerFlag:
    hit = FlagHit(flag.code, "check", flag.source_quote, flag.sources, ALTERNATIVE_HEARING)
    return to_danger_flag(hit)


def _new_checks(
    known: Collection[str], heard: Iterable[Sequence[DangerFlag]]
) -> tuple[DangerFlag, ...]:
    """A yellow check for each sign code of `heard` (the flags of each alternative) that is not in
    `known` and not a number-rule sign, in the order met."""
    skip = {*known, *_rule_only_codes()}
    checks: list[DangerFlag] = []
    for flags in heard:
        for flag in flags:
            if flag.code not in skip:
                skip.add(flag.code)
                checks.append(_as_check(flag))
    return tuple(checks)


def add_alternative_checks(
    record: VisitRecord,
    alternatives: Sequence[str],
    now: datetime,
    *,
    visit_type: VisitType | str | None = None,
    roster: Sequence[RosterEntry] = (),
    selected_id: str | None = None,
) -> VisitRecord:
    """`record` (the extraction of the best hearing) with a yellow check added for each sign only
    an alternative flagged. `visit_type`, `roster` and `selected_id` are the ones `record` was
    extracted with, so an alternative is scoped as the best hearing was."""
    chosen = _distinct(alternatives, record.transcript)
    heard = (
        extract(
            alternative, now, visit_type=visit_type, roster=roster, selected_id=selected_id
        ).danger_signs
        for alternative in chosen
    )
    checks = _new_checks({flag.code for flag in record.danger_signs}, heard)
    if not checks:
        return record
    return record.model_copy(update={"danger_signs": (*record.danger_signs, *checks)})


def add_alternative_checks_to_reply(
    command: Command,
    record: VisitRecord,
    alternatives: Sequence[str],
    *,
    roster: Sequence[RosterEntry] = (),
) -> Command:
    """`command` (the meaning of the best hearing of a reply to `record`) with a yellow check added
    to its `added_flags` for each sign only an alternative flagged and `record` does not have."""
    if command.kind in _CONTROLS:
        return command
    chosen = _distinct(alternatives, command.text)
    heard = (
        interpret_reply(alternative, record, allow_confirm=False, roster=roster).added_flags
        for alternative in chosen
    )
    known = {flag.code for flag in (*record.danger_signs, *command.added_flags)}
    checks = _new_checks(known, heard)
    if not checks:
        return command
    return command.model_copy(update={"added_flags": (*command.added_flags, *checks)})
