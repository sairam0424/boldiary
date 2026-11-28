"""The danger-sign scorer's machine-readable export: metrics, per-case outcomes and failures.

Every row of the six tables `scripts/eval_nlu.py` prints becomes a metric with a stable id,
`nlu.<set>.<name>` (for example `nlu.dev.red_present_strict`, `nlu.dev.absent_false_alarm`,
`nlu.dev.normal_false_alarm`, `nlu.dev.past_silent`); a row with no cases is left out. The export
never holds a sentence of the set, only ids, sign codes, statuses and outcome classes. A set is
sealed when it lives under ~/.cache/boldiary-eval/ or says so (see `is_sealed_set`): its export
keeps ids and classes only, not even its path, and no per-sign row (`sign.*`, `flip.*`). A
validation set (see `is_validation_set`) is exported the same way, so the file that decides which
changes are merged does not say which sign failed in which case; only the named override
`validation_detail` lifts that, and it never lifts the sealed rule.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

from scripts.evalkit import results, runinfo
from scripts.evalkit.nlu import (
    Case,
    CaseResult,
    Count,
    MentionResult,
    absent_false_alarms,
    extra_alarms,
    findings,
    negation_flips,
    normal_false_alarms,
    outcome_distribution,
    present_recall,
    sign_grid,
)

ROOT = Path(__file__).resolve().parents[2]
CACHE_PARTS = (".cache", "boldiary-eval")
HIGHER, LOWER = "higher", "lower"
_LANDED = {"check": HIGHER, "red": LOWER, "silent": LOWER}  # past and hypothetical mentions

Row = tuple[str, str, Count, str]  # id suffix, label, K of N, direction


class Scored(NamedTuple):
    """The cases that were scored (all, or one family's), their results and what they cover."""

    chosen: list[Case]
    results: list[CaseResult]
    families: tuple[str, ...]
    codes: list[str]


def is_sealed_set(path: Path, data: Mapping[str, Any], home: Path | None = None) -> bool:
    """True for a set under ~/.cache/boldiary-eval/, with "sealed" in its file name, or whose
    file says so (`sealed: true`, or a `kind` or `role` that starts with the word)."""
    cache = (home if home is not None else Path.home()).joinpath(*CACHE_PARTS)
    if path.resolve().is_relative_to(cache.resolve()) or "sealed" in path.name.lower():
        return True
    if data.get("sealed") is True:
        return True
    words = (data.get("kind"), data.get("role"))
    return any(isinstance(w, str) and w.strip().lower().startswith("sealed") for w in words)


def is_validation_set(path: Path, data: Mapping[str, Any]) -> bool:
    """True for a set with "validation" in its file name or whose file says so (`validation: true`,
    or a `kind` or `role` that starts with the word). A sealed set is a different thing."""
    if "validation" in path.name.lower() or data.get("validation") is True:
        return True
    words = (data.get("kind"), data.get("role"))
    return any(isinstance(w, str) and w.strip().lower().startswith("validation") for w in words)


def set_label(path: Path, sealed: bool, validation: bool = False) -> str:
    """`dev` for nlu-dev.json, `heldout` for nlu-heldout.json, `sealed` for any sealed set and
    `validation` for any validation set."""
    if sealed:
        return "sealed"
    return "validation" if validation else path.stem.removeprefix("nlu-")


def _present_rows(scored: Sequence[CaseResult], families: Sequence[str]) -> Iterator[Row]:
    for family in families:
        got = present_recall(scored, family=family)
        yield (
            f"{family}_present_strict",
            f"{family} present, raised at its level",
            got.strict,
            HIGHER,
        )
        yield f"{family}_present_any", f"{family} present, any flag", got.any_flag, HIGHER
    for level, other in (("red", "check"), ("check", "red")):
        got = present_recall(scored, level=level)
        yield f"{level}_present_strict", f"{level} present, raised as {level}", got.strict, HIGHER
        yield f"{level}_present_any", f"{level} present, any flag", got.any_flag, HIGHER
        yield (
            f"{level}_present_as_{other}",
            f"{level} present, only as {other}",
            got.other_level,
            LOWER,
        )


def _alarm_rows(scored: Sequence[CaseResult]) -> Iterator[Row]:
    for status in ("past", "hypothetical"):
        for landed, count in outcome_distribution(scored, status).items():
            yield (
                f"{status}_{landed}",
                f"{status} mentions landing as {landed}",
                count,
                _LANDED[landed],
            )
    yield "absent_false_alarm", "absent mention, sign raised", absent_false_alarms(scored), LOWER
    yield "extra_alarm", "case raised a sign it does not list", extra_alarms(scored), LOWER
    yield "normal_false_alarm", "normal case with a flag", normal_false_alarms(scored), LOWER


def _sign_rows(scored: Sequence[CaseResult], codes: Sequence[str]) -> Iterator[Row]:
    flips = negation_flips(scored)
    for code, count in flips.items():
        yield f"flip.{code}", f"{code} present and absent pairs right", count, HIGHER
    every = Count(sum(c.hits for c in flips.values()), sum(c.total for c in flips.values()))
    yield "flip.all_signs", "all signs, pairs right", every, HIGHER
    for row in sign_grid(scored, codes):
        recall = Count(row.present - row.misses, row.present)
        yield f"sign.{row.code}.present_strict", f"{row.code} present, raised", recall, HIGHER
        alarms = Count(row.false_alarms, row.absent)
        yield f"sign.{row.code}.absent_false_alarm", f"{row.code} absent, raised", alarms, LOWER


def metrics(
    scored: Sequence[CaseResult],
    families: Sequence[str],
    codes: Sequence[str],
    label: str,
    per_sign: bool = True,
) -> list[dict[str, Any]]:
    """Every K of N row of the six tables, as metrics with ids `nlu.<label>.<name>`.

    `per_sign=False` leaves out the rows that name a sign (`sign.*` and `flip.*`)."""
    rows = [
        *_present_rows(scored, families),
        *_alarm_rows(scored),
        *(_sign_rows(scored, codes) if per_sign else ()),
    ]
    return [
        results.rate_metric(f"nlu.{label}.{name}", text, count.hits, count.total, direction)
        for name, text, count, direction in rows
        if count.total > 0
    ]


@dataclass(frozen=True)
class Outcome:
    """What the program did for one mention, or one flag the case does not list."""

    id: str
    sign: str
    status: str  # present, absent, past, hypothetical, or unlisted / normal for a stray flag
    klass: str  # ok, or one of the finding kinds of scripts/evalkit/nlu.py
    detail: str  # codes and levels only, never a sentence


def _mention_outcome(m: MentionResult) -> Outcome:
    alone = CaseResult(m.case, (m,), (), ())  # only this mention's finding, if any
    found = findings([alone])
    detail = f"{m.sign} {m.status}: sign level {m.sign_level}, raised {m.raised or 'nothing'}"
    return Outcome(m.case.id, m.sign, m.status, found[0].kind if found else "ok", detail)


def outcomes(scored: Sequence[CaseResult]) -> list[Outcome]:
    """One outcome per mention, per unlisted flag and per quiet normal case, in case order."""
    found: list[Outcome] = []
    for result in scored:
        case_id = result.case.id
        found += [_mention_outcome(m) for m in result.mentions]
        for flag in result.extras:
            detail = f"{flag.code} raised as {flag.level}, the case does not list it"
            found.append(Outcome(case_id, flag.code, "unlisted", "extra-alarm", detail))
        for flag in result.normal_flags:
            detail = f"{flag.code} raised as {flag.level} on a normal case"
            found.append(Outcome(case_id, flag.code, "normal", "normal-false-alarm", detail))
        if result.is_normal and not result.normal_flags:
            found.append(Outcome(case_id, "", "normal", "ok", ""))
    return found


def _case_records(found: Sequence[Outcome], aggregate: bool) -> list[dict[str, str]]:
    if aggregate:
        return [{"id": o.id, "klass": o.klass} for o in found]
    return [{"id": o.id, "sign": o.sign, "status": o.status, "klass": o.klass} for o in found]


def _shown(path: Path) -> str:
    resolved = path.resolve()
    return str(resolved.relative_to(ROOT)) if resolved.is_relative_to(ROOT) else str(path)


def nlu_document(
    scored: Sequence[CaseResult],
    *,
    path: Path,
    data: Mapping[str, Any],
    codes: Sequence[str],
    families: Sequence[str],
    family: str | None,
    git_sha: str,
    created: str,
    home: Path | None = None,
    validation_detail: bool = False,
) -> dict[str, Any]:
    """The run document of one scored set (`family` is set when the run was scoped to one).

    A sealed set, and a validation set unless `validation_detail` is true, is exported at the
    aggregate level: ids and classes, no sign, status or detail, no per-sign metric, no path."""
    sealed = is_sealed_set(path, data, home)
    validation = not sealed and is_validation_set(path, data)
    aggregate = sealed or (validation and not validation_detail)
    label = set_label(path, sealed, validation)
    found = outcomes(scored)
    extra: dict[str, Any] = {
        "sealed": sealed,
        "version": data.get("version"),
        "cases": _case_records(found, aggregate),
    }
    if not aggregate:
        extra["set_path"] = _shown(path)
    if family:
        extra["family"] = family
    return results.run_document(
        suite="nlu",
        set_name=label,
        git_sha=git_sha,
        created=created,
        metrics=metrics(
            scored, families, codes, f"{label}-{family}" if family else label, not aggregate
        ),
        failures=[
            results.failure(o.id, o.klass, "" if aggregate else o.detail)
            for o in found
            if o.klass != "ok"
        ],
        **extra,
    )


def run_document(
    scored: Scored,
    path: Path,
    data: Mapping[str, Any],
    family: str | None,
    created: str = "",
    *,
    validation_detail: bool = False,
) -> dict[str, Any]:
    """`nlu_document` of a `Scored` set, stamped with the commit of this checkout."""
    return nlu_document(
        scored.results,
        path=path,
        data=data,
        codes=scored.codes,
        families=scored.families,
        family=family,
        git_sha=runinfo.git_sha(ROOT),
        created=created,
        validation_detail=validation_detail,
    )
