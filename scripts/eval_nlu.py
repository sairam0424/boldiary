"""Report the held-out danger-sign set against the real extractor (report-only).

Usage: python scripts/eval_nlu.py [--set PATH] [--family maternal|newborn|child] [--quiet-failures]
                                  [--json PATH] [--allow-validation-detail]

No server and no Docker: each case goes through `app.domain.extract.extract` at the fixed test
clock, with the case's visit type, exactly as the golden runner does for a report case. The tables
count what the set expects (see scripts/evalkit/nlu.py) and then every miss, false alarm and
unexpected outcome is printed with its Hindi text. Exit 0 whatever the numbers (a miss is a
finding); exit 2 when the set cannot be read. `--json PATH` also writes the run in the shared
result schema (scripts/evalkit/results.py) and changes nothing that is printed.

A sealed set (scripts/evalkit/nlu_export.py `is_sealed_set`) is reported at the aggregate level
only: the failures are never listed, the per-sign tables 5 and 6 are left out, and neither the path,
a case id, a sentence nor a sign code is printed (also in an error message); for rates alone use
`scripts/eval.py --sealed`. A file with the pinned sealed name is refused unless it is the pinned
file (scripts/evalkit/pin.py). A validation set is written to `--json` at the same aggregate level
unless `--allow-validation-detail` says otherwise; what is printed does not change.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.beneficiaries import load_roster
from app.domain.extract import extract
from app.domain.schema import RosterEntry
from scripts.evalkit.nlu import (
    FAMILIES,
    FINDING_KINDS,
    OUTCOMES,
    Case,
    CaseResult,
    Count,
    Flag,
    absent_false_alarms,
    extra_alarms,
    family_of,
    findings,
    negation_flips,
    normal_false_alarms,
    outcome_distribution,
    parse_cases,
    present_recall,
    score_cases,
    sign_grid,
    sign_levels,
)
from scripts.evalkit.nlu_export import Scored, is_sealed_set, run_document
from scripts.evalkit.pin import PIN_FILE, SealedPinError, check_if_pinned
from scripts.evalkit.results import write_json
from scripts.evalkit.stats import format_rate, zero_miss_lower_bound
from tests.support.clock import NOW

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SET = ROOT / "fixtures" / "eval" / "nlu-heldout.json"
SIGNS_FILE = ROOT / "app" / "domain" / "data" / "danger_signs.json"
LIMITS = "fictional, AI-authored, AI-labelled, no human review yet"
MIN_CASES_FOR_95 = 59  # a clean run needs this many cases for a one-sided 95% bound of 95%
_VISIT_FAMILY = {"antenatal": "maternal", "newborn": "newborn", "child": "child"}


def extract_flags(case: Case, roster: Sequence[RosterEntry]) -> tuple[Flag, ...]:
    """The danger flags the real extractor raises for a case (the golden runner's report call)."""
    record = extract(case.text, NOW, case.visit_type, roster, None, None)
    return tuple(Flag(f.code, f.level, f.source_quote) for f in record.danger_signs)


def in_family(case: Case, family: str) -> bool:
    """A case belongs to the family of any sign it lists; a normal case to its visit type's."""
    if case.mentions:
        return any(family_of(m.sign) == family for m in case.mentions)
    return _VISIT_FAMILY.get(case.visit_type) == family


def _rate(count: Count) -> str:
    return format_rate(count.hits, count.total)


def _sum(counts: Iterable[Count]) -> Count:
    items = list(counts)
    return Count(sum(c.hits for c in items), sum(c.total for c in items))


def _table(title: str, header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    grid = [list(header), *map(list, rows)]
    widths = [max(len(row[i]) for row in grid) for i in range(len(header))]

    def line(row: Sequence[str]) -> str:
        return "  ".join(
            cell.ljust(width) for cell, width in zip(row, widths, strict=True)
        ).rstrip()

    return [title, line(header), "  ".join("-" * w for w in widths), *map(line, rows), ""]


def table_families(results: Sequence[CaseResult], families: Sequence[str]) -> list[str]:
    rows: list[list[str]] = []
    for family in families:
        got = present_recall(results, family=family)
        rows.append([family, "strict (raised at the sign's level)", _rate(got.strict)])
        rows.append(["", "any flag", _rate(got.any_flag)])
    return _table("Table 1. Present recall by family", ["family", "measure", "K of N"], rows)


def table_levels(results: Sequence[CaseResult]) -> list[str]:
    rows: list[list[str]] = []
    for level, other in (("red", "check"), ("check", "red")):
        got = present_recall(results, level=level)
        rows.append([level, f"strict (raised as {level})", _rate(got.strict)])
        rows.append(["", "any flag", _rate(got.any_flag)])
        rows.append(["", f"raised only as {other}", _rate(got.other_level)])
    title = "Table 2. Present recall by level (red and check are never pooled)"
    return _table(title, ["level", "measure", "K of N"], rows)


def table_statuses(results: Sequence[CaseResult]) -> list[str]:
    rows: list[list[str]] = []
    for status in ("past", "hypothetical"):
        dist = outcome_distribution(results, status)
        rows += [[status if o == OUTCOMES[0] else "", o, _rate(dist[o])] for o in OUTCOMES]
    title = "Table 3. Past and hypothetical: where each landed (designed outcome: check)"
    return _table(title, ["status", "landed as", "K of N"], rows)


def table_false_alarms(results: Sequence[CaseResult]) -> list[str]:
    rows = [
        ["absent mention, sign raised at any level", _rate(absent_false_alarms(results))],
        ["case also raised a sign it does not list (extra alarm)", _rate(extra_alarms(results))],
        ["normal case with any flag at all", _rate(normal_false_alarms(results))],
    ]
    return _table("Table 4. False alarms", ["kind", "K of N"], rows)


def table_flips(results: Sequence[CaseResult], codes: Sequence[str]) -> list[str]:
    flips = negation_flips(results)
    grid = {row.code: row for row in sign_grid(results, codes)}
    rows = [
        [c, f"{grid[c].present} x {grid[c].absent}", _rate(flips[c])] for c in codes if c in flips
    ]
    rows.append(["all signs", "", _rate(_sum(flips.values()))])
    title = (
        "Table 5. Negation flip pairs (right: present case raised the sign, absent case did not)"
    )
    return _table(title, ["sign", "present x absent", "pairs right, K of N"], rows)


def table_grid(results: Sequence[CaseResult], codes: Sequence[str]) -> list[str]:
    header = ["sign", "present", "absent", "past", "hypothetical", "misses", "false alarms"]
    grid = sign_grid(results, codes)
    counts = ("present", "absent", "past", "hypothetical", "misses", "false_alarms")
    rows = [[r.code, *(str(getattr(r, name)) for name in counts)] for r in grid]
    sums = [str(sum(int(row[i]) for row in rows)) for i in range(1, len(header))]
    title = "Table 6. Per-sign grid (misses: present but not raised at the sign's level)"
    return _table(title, header, [*rows, ["all", *sums]])


def bound_lines(results: Sequence[CaseResult], families: Sequence[str]) -> list[str]:
    lines = [
        "Zero-miss bounds (one-sided 95% lower bound on the true rate when nothing was missed)"
    ]
    for family in families:
        strict = present_recall(results, family=family).strict
        if strict.total == 0:
            lines.append(f"{family}: no present cases, no bound")
        elif strict.hits < strict.total:
            raised = f"{strict.hits} of {strict.total} raised at the sign's level"
            lines.append(f"{family}: has misses ({raised}), so no zero-miss bound applies")
        else:
            bound = 100 * zero_miss_lower_bound(strict.total)
            verdict = (
                f"N={strict.total} is below {MIN_CASES_FOR_95}, so a clean run does not reach 95%"
                if strict.total < MIN_CASES_FOR_95
                else f"N={strict.total} is at least {MIN_CASES_FOR_95}"
            )
            lines.append(
                f"{family}: all {strict.total} present cases raised at the sign's level; "
                f"lower bound {bound:.1f}%; {verdict}"
            )
    return [*lines, ""]


def failure_lines(
    results: Sequence[CaseResult], quiet: bool, reason: str = "--quiet-failures"
) -> list[str]:
    found = findings(results)
    title = "Misses, false alarms and unexpected outcomes"
    if quiet:
        return [title, f"{len(found)} entries, not listed ({reason})"]
    per_kind = Counter(f.kind for f in found)
    lines = [title, f"{len(found)} entries, every one listed below"]
    lines += [f"  {kind}: {per_kind[kind]}" for kind in FINDING_KINDS if per_kind[kind]]
    for item in found:
        lines += ["", f"[{item.kind}] {item.case.id} {item.case.visit_type}"]
        lines += [f"  text: {item.case.text}", f"  expected: {item.expected}", f"  got: {item.got}"]
    return lines


def header_lines(
    path: Path | str, version: object, scored: int, total: int, family: str | None
) -> list[str]:
    scope = f"family: {family}" if family else "all families"
    return [
        "BolDiary held-out danger-sign check (report-only: it never changes the app or the set)",
        f"set: {path}, version {version}, {total} cases",
        f"cases scored: {scored} of {total} ({scope})",
        f"run: app.domain.extract.extract at {NOW.isoformat(timespec='minutes')}, each case's own "
        "visit type, report mode, no word confidences",
        f"limits: {LIMITS}; a guideline-conformance check against public guidance, "
        "not evidence of safety in use",
        "families: maternal = ANC_* and PNC_*, newborn = NB_*, child = CH_*",
        "every rate is K of N with a 95% Wilson interval; with few cases the interval is wide",
        "",
    ]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Report the held-out danger-sign set.")
    parser.add_argument("--set", default=str(DEFAULT_SET), help="the set file (default: held-out)")
    parser.add_argument("--family", choices=FAMILIES, help="score only the cases of one family")
    parser.add_argument(
        "--quiet-failures", action="store_true", help="count the failures, do not list them"
    )
    parser.add_argument(
        "--json", metavar="PATH", help="also write the machine-readable run document here"
    )
    parser.add_argument(
        "--allow-validation-detail",
        action="store_true",
        help="with --json, give a validation set the detail of an ordinary set (ids, signs, paths)",
    )
    return parser


def load_set(path: Path) -> tuple[dict[str, Any], list[Case], dict[str, str]]:
    """The parsed set file, its cases and the sign levels; raises on an unusable set.

    A file with the pinned sealed name must be the pinned file (`SealedPinError` otherwise)."""
    check_if_pinned(path, PIN_FILE)
    data = json.loads(path.read_text(encoding="utf-8"))
    cases = parse_cases(data)
    levels = sign_levels(json.loads(SIGNS_FILE.read_text(encoding="utf-8")))
    unknown = sorted({m.sign for c in cases for m in c.mentions} - set(levels))
    if unknown:
        raise ValueError(f"sign codes not in the sign table: {', '.join(unknown)}")
    if len({c.id for c in cases}) != len(cases):
        raise ValueError("case ids are not unique")
    return data, cases, levels


def score_loaded(cases: Sequence[Case], levels: Mapping[str, str], family: str | None) -> Scored:
    """Run the real extractor on the chosen cases and score them against the set."""
    chosen = [c for c in cases if family is None or in_family(c, family)]
    results = score_cases(chosen, {c.id: extract_flags(c, load_roster()) for c in chosen}, levels)
    families = (family,) if family else FAMILIES
    codes = [code for code in levels if family is None or family_of(code) == family]
    return Scored(chosen, results, families, codes)


def _looks_sealed(path: Path) -> bool:
    """Sealed by place, name or marker, judged without trusting the file to be a valid set."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = None
    return is_sealed_set(path, data if isinstance(data, dict) else {})


def _unreadable(path: Path, error: Exception) -> str:
    """The message for a set that cannot be read; for a sealed one it names no case and no sign."""
    if _looks_sealed(path):
        return f"eval_nlu: cannot read the sealed set ({type(error).__name__})"
    return f"eval_nlu: cannot read {path}: {error!r}"


def _sealed_notes(pin_note: str | None) -> list[str]:
    notes = [
        "sealed set: aggregate tables only; the failures, the per-sign tables 5 and 6, the path "
        "and every id and sentence are not printed (scripts/eval.py --sealed prints rates only)"
    ]
    return [*notes, f"pin: {pin_note}"] if pin_note else notes


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    path = Path(args.set)
    try:
        data, cases, levels = load_set(path)
    except SealedPinError as error:
        print(f"eval_nlu: refusing to score {path.name}: {error}", file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError) as error:
        print(_unreadable(path, error), file=sys.stderr)
        return 2
    sealed = is_sealed_set(path, data)
    scored = score_loaded(cases, levels, args.family)
    chosen, results, families, codes = scored
    shown = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
    lines = header_lines(
        "sealed set (path not shown)" if sealed else shown,
        data.get("version", "?"),
        len(chosen),
        len(cases),
        args.family,
    )
    if sealed:
        lines = [*lines[:-1], *_sealed_notes(check_if_pinned(path, PIN_FILE)), ""]
    tables = [
        table_families(results, families),
        table_levels(results),
        table_statuses(results),
        table_false_alarms(results),
        *([] if sealed else [table_flips(results, codes), table_grid(results, codes)]),
        bound_lines(results, families),
    ]
    for table in tables:
        lines += table
    quiet, reason = (True, "sealed set") if sealed else (args.quiet_failures, "--quiet-failures")
    print("\n".join([*lines, *failure_lines(results, quiet, reason)]))
    try:
        if args.json:
            document = run_document(
                scored, path, data, args.family, validation_detail=args.allow_validation_detail
            )
            write_json(Path(args.json), document)
    except OSError as error:
        print(f"eval_nlu: cannot write {args.json}: {error!r}", file=sys.stderr)
        return 2
    return 0


def _utf8_stdout() -> None:
    """The text is Hindi: write UTF-8 whatever the shell's locale says."""
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8")


if __name__ == "__main__":
    _utf8_stdout()
    raise SystemExit(main())
