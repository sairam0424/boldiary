"""Applying one spoken command to a visit record.

A correction builds a new record: only the named fields change (and are marked as corrections),
the signs heard in the reply are added and never removed, and the reply is appended to the
transcript so every quote still points into it. One check is not a heard sign: the high blood
pressure "check" derived from a blood-pressure number follows the number, so when she corrects the
number the check is worked out again from the new one and may go; no spoken sign is ever removed.
Pure functions.
"""

from __future__ import annotations

from typing import Any

from app.domain.confirm import Command, CommandKind
from app.domain.danger import DECIDING_ORIGINS, bp_flag
from app.domain.extract import to_danger_flag
from app.domain.schema import FIELD_NAMES, DangerFlag, Fld, VisitRecord

_BP_RULE_CODE = "ANC_HIGH_BP"  # raised by a number rule, so it follows the blood pressure


def _correction_of(fld: Fld[Any]) -> Fld[Any]:
    """A spoken correction keeps its words. A value with none (a person taken from the household
    card, a default) was not said, so it keeps its origin and needs no quote."""
    if not fld.source_quote:
        return fld
    return Fld(
        value=fld.value,
        source_quote=fld.source_quote,
        uncertain=fld.uncertain,
        origin="correction",
    )


def _union(old: tuple[DangerFlag, ...], added: tuple[DangerFlag, ...]) -> tuple[DangerFlag, ...]:
    """`old` plus the flags of `added` with a new code; a red flag replaces a check of its code."""
    flags = list(old)
    for flag in added:
        at = next((i for i, f in enumerate(flags) if f.code == flag.code), None)
        if at is None:
            flags.append(flag)
        elif flags[at].level == "check" and flag.level == "red":
            flags[at] = flag
    return tuple(flags)


def _deciding_type(record: VisitRecord) -> str | None:
    """The visit type that limits the signs: one from a button or a card. A type the ASHA only
    spoke ("पोषण आहार") never narrows them, so the high-BP check stays for any visit."""
    kind = record.visit_type
    if kind.value is None or kind.origin not in DECIDING_ORIGINS:
        return None
    return kind.value.value


def _refresh_bp_flag(
    flags: tuple[DangerFlag, ...], bp: Fld[Any], record: VisitRecord
) -> tuple[DangerFlag, ...]:
    kept = [flag for flag in flags if flag.code != _BP_RULE_CODE]
    if bp.value is not None and bp.source_quote is not None:
        hit = bp_flag(bp.value.sys, bp.value.dia, bp.source_quote, _deciding_type(record))
        if hit is not None:
            kept.append(to_danger_flag(hit))
    return tuple(kept)


def _check_only_named_changed(
    old: VisitRecord, new: VisitRecord, named: set[str], bp_changed: bool
) -> None:
    for name in FIELD_NAMES:
        if name not in named and getattr(new, name) != getattr(old, name):
            raise ValueError(f"field {name} changed but was not named")
    kept = {f.code for f in old.danger_signs} - ({_BP_RULE_CODE} if bp_changed else set())
    if not kept <= {f.code for f in new.danger_signs}:
        raise ValueError("a spoken danger sign was removed")


def apply_command(record: VisitRecord, command: Command) -> VisitRecord:
    """The record after `command`. A confirm, a stop, an ignore, or a question that heard no danger
    sign leaves it as it is."""
    if command.kind is not CommandKind.PATCH and not command.added_flags:
        return record
    unknown = sorted(set(command.patch) - set(FIELD_NAMES))
    if unknown:
        raise ValueError(f"not a record field: {', '.join(unknown)}")
    patched = {name: _correction_of(fld) for name, fld in command.patch.items()}
    flags = _union(record.danger_signs, command.added_flags)
    if "bp" in patched:
        flags = _refresh_bp_flag(flags, patched["bp"], record)
    updated = record.model_copy(
        update={
            **patched,
            "danger_signs": flags,
            "transcript": f"{record.transcript}\n{command.text}",
        }
    )
    _check_only_named_changed(record, updated, set(patched), "bp" in patched)
    return updated


def missing_required(record: VisitRecord) -> tuple[str, ...]:
    """The required fields still empty: a visit saves with only these two."""
    return tuple(
        name for name in ("beneficiary", "visit_type") if getattr(record, name).value is None
    )
