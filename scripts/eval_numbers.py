"""Run the number and date exactness grid on the real extractor: no server, no Docker.

Usage: python -m scripts.eval_numbers [--family bp,hb] [--limit N] [--jobs N] [--json PATH]
                                                                          (make eval-numbers)

It builds spoken Hindi sentences whose value is known by construction
(`scripts.evalkit.numbers_grid`), runs `app.domain.extract.extract` on each at the fixed clock of
the tests, and prints one row per family (K of N exact, with a 95% Wilson interval), the same for
the negative controls (a number word that is not the vital must leave the field empty), what the
grid leaves out by design, and up to 15 sample failures per group. The grid only reports: it
fixes nothing. Exit 0 whatever the numbers (a grid with failures is a finding, not a crash); exit 2
for a bad option. `--json PATH` also writes the run in the shared result schema and changes nothing
that is printed.
"""

from __future__ import annotations

import argparse
import math
import os
import sys
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from app.domain.beneficiaries import load_roster
from app.domain.extract import extract
from scripts.evalkit.numbers_controls import control_cases
from scripts.evalkit.numbers_export import run_document as export_document
from scripts.evalkit.numbers_grid import FAMILIES, NOT_COVERED, Case, positive_cases, sample
from scripts.evalkit.results import write_json
from scripts.evalkit.stats import format_rate
from tests.support.clock import NOW
from tests.support.golden import plain

MAX_FAILURES_SHOWN = 15
CHUNK = 500  # cases per task handed to a worker process
MAX_JOBS = 6
PARALLEL_MIN_CASES = 3000  # below this a run is faster in one process
FLOAT_TOLERANCE = 1e-9  # the tolerance of the golden runner
NAME_WIDTH = 24


@dataclass(frozen=True)
class Failure:
    case: Case
    got: str


@dataclass(frozen=True)
class GroupResult:
    total: int
    hits: int
    failures: tuple[Failure, ...]
    variants: dict[str, tuple[int, int]]  # phrasing or control class -> (hits, total)


@dataclass(frozen=True)
class Options:
    families: tuple[str, ...]
    limit: int | None
    jobs: int | None
    json_path: str | None = None


# --- running and comparing -----------------------------------------------------------------------


def same_value(got: Any, want: Any) -> bool:
    """Exact equality, with numbers compared to the tolerance of the golden runner."""
    if isinstance(got, list | tuple):
        return (
            isinstance(want, list | tuple)
            and len(got) == len(want)
            and all(same_value(g, w) for g, w in zip(got, want, strict=True))
        )
    if isinstance(got, bool) or isinstance(want, bool):
        return got is want
    if isinstance(got, int | float) and isinstance(want, int | float):
        return math.isclose(got, want, abs_tol=FLOAT_TOLERANCE)
    return bool(got == want)


def check(case: Case, record: Any) -> str | None:
    """None when the record is what the case expects, else what the field held instead."""
    fld = getattr(record, case.field)
    got = plain(fld.value)
    if got is None:
        return None if case.control else f"nothing, uncertain={fld.uncertain}"
    if not case.control and same_value(got, case.expected) and fld.uncertain == case.uncertain:
        return None
    return f"{got!r} uncertain={fld.uncertain}"


@cache
def _roster() -> Any:
    return load_roster()


def _run_chunk(cases: list[Case]) -> list[str | None]:
    roster = _roster()
    return [
        check(case, extract(case.text, NOW, case.visit_type, roster, None, None)) for case in cases
    ]


def _outcomes(cases: Sequence[Case], jobs: int) -> list[str | None]:
    if jobs <= 1 or not cases:
        return _run_chunk(list(cases))
    chunks = [list(cases[start : start + CHUNK]) for start in range(0, len(cases), CHUNK)]
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        return [got for part in pool.map(_run_chunk, chunks) for got in part]


def _result(cases: Sequence[Case], outcomes: Sequence[str | None]) -> GroupResult:
    failures = tuple(
        Failure(case, got) for case, got in zip(cases, outcomes, strict=True) if got is not None
    )
    totals = Counter(case.variant for case in cases)
    misses = Counter(failure.case.variant for failure in failures)
    variants = {name: (totals[name] - misses[name], totals[name]) for name in totals}
    return GroupResult(len(cases), len(cases) - len(failures), failures, variants)


def evaluate(cases: Sequence[Case], jobs: int = 1) -> GroupResult:
    """Run the extractor on every case and count the exact ones."""
    return _result(cases, _outcomes(cases, jobs))


def evaluate_many(groups: Mapping[str, Sequence[Case]], jobs: int = 1) -> dict[str, GroupResult]:
    """`evaluate` for several groups at once, so worker processes start only once."""
    outcomes = iter(_outcomes([case for cases in groups.values() for case in cases], jobs))
    return {name: _result(cases, [next(outcomes) for _ in cases]) for name, cases in groups.items()}


# --- the report ----------------------------------------------------------------------------------


def format_failure(failure: Failure) -> str:
    case = failure.case
    want = "nothing" if case.control else f"{case.expected!r} uncertain={case.uncertain}"
    return f"  [{case.variant}] {case.text} | expected {want} | got {failure.got}"


def _row(name: str, total: int, hits: int) -> str:
    return f"{name:<{NAME_WIDTH}}{total:>8}  {format_rate(hits, total)}"


def _table(title: str, results: Mapping[str, GroupResult], what: str) -> list[str]:
    lines = ["", title, f"{'family':<{NAME_WIDTH}}{'N':>8}  K of N {what}, 95% Wilson interval"]
    for family, result in results.items():
        lines.append(_row(family, result.total, result.hits))
        lines += [_row(f"  {name}", n, k) for name, (k, n) in result.variants.items()]
    return lines


def _failure_lines(label: str, result: GroupResult) -> list[str]:
    if not result.failures:
        return []
    shown = sample(result.failures, MAX_FAILURES_SHOWN)
    lines = [f"{label}: {len(result.failures)} failures of {result.total}, {len(shown)} shown"]
    lines += [format_failure(failure) for failure in shown]
    if len(result.failures) > len(shown):
        lines.append(f"  ... and {len(result.failures) - len(shown)} more")
    return lines


def _header(options: Options, jobs: int) -> list[str]:
    run = (
        "the full grid"
        if options.limit is None
        else f"a sample of at most {options.limit} cases per group (NOT the full grid)"
    )
    clock = NOW.strftime("%Y-%m-%d %H:%M")
    return [
        "BolDiary number and date exactness grid (text only, no server, no Docker)",
        f"run: {run}; families: {', '.join(options.families)}; worker processes: {jobs}",
        f"extractor: app.domain.extract.extract, fixed clock {clock} IST, visit type antenatal"
        " (newborn for age)",
        "number words: tests/support/hindi_numbers.py, independent of app/domain/numerals.py",
        "exact: the field's value and its uncertain flag must both match; K of N per family",
    ]


def render(
    options: Options,
    jobs: int,
    positives: Mapping[str, GroupResult],
    controls: Mapping[str, GroupResult],
) -> str:
    lines = _header(options, jobs)
    lines += _table("POSITIVE GRID (generated sentences, expected value known)", positives, "exact")
    lines += _table(
        "NEGATIVE CONTROLS (a number word that is not the vital; the field must stay empty)",
        controls,
        "correct-null",
    )
    lines += ["", "NOT COVERED BY DESIGN"]
    lines += [f"  - {name}: {reason}" for name, reason in NOT_COVERED]
    failing = [
        *_failure_lines_of("positive", positives),
        *_failure_lines_of("control", controls),
    ]
    lines += ["", "FAILURES" if failing else "FAILURES: none", *failing]
    return "\n".join(lines)


def _failure_lines_of(kind: str, results: Mapping[str, GroupResult]) -> list[str]:
    return [
        line
        for family, result in results.items()
        for line in _failure_lines(f"{family} {kind}", result)
    ]


# --- the command line ----------------------------------------------------------------------------


def _parse(argv: Sequence[str] | None) -> Options:
    parser = argparse.ArgumentParser(
        prog="python -m scripts.eval_numbers",
        description="Number and date exactness grid on the real extractor (text only).",
    )
    parser.add_argument(
        "--family", default=",".join(FAMILIES), help=f"any of: {', '.join(FAMILIES)}"
    )
    parser.add_argument(
        "--limit", type=int, help="at most this many cases per group, evenly spread"
    )
    parser.add_argument("--jobs", type=int, help="worker processes (default: automatic)")
    parser.add_argument("--json", metavar="PATH", help="also write the run document here")
    args = parser.parse_args(argv)
    families = tuple(name for name in args.family.split(",") if name)
    unknown = [name for name in families if name not in FAMILIES]
    if unknown or not families:
        parser.error(
            f"unknown family {unknown or args.family!r}; choose from {', '.join(FAMILIES)}"
        )
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be at least 1")
    if args.jobs is not None and args.jobs < 1:
        parser.error("--jobs must be at least 1")
    return Options(families, args.limit, args.jobs, args.json)


def _default_jobs(total: int) -> int:
    return 1 if total < PARALLEL_MIN_CASES else max(1, min(MAX_JOBS, os.cpu_count() or 1))


def run_groups(options: Options) -> tuple[int, dict[str, GroupResult], dict[str, GroupResult]]:
    """Run the wanted grid; the worker count used, the positive and the control results."""
    today = NOW.date()
    groups: dict[str, list[Case]] = {}
    for family in options.families:
        groups[f"pos:{family}"] = sample(positive_cases(family, today), options.limit)
        groups[f"neg:{family}"] = sample(control_cases(family), options.limit)
    total = sum(len(cases) for cases in groups.values())
    jobs = options.jobs or _default_jobs(total)
    print(f"running {total} cases on {jobs} process(es) ...", file=sys.stderr, flush=True)
    started = time.monotonic()
    results = evaluate_many(groups, jobs)
    print(f"done in {time.monotonic() - started:.1f} s", file=sys.stderr, flush=True)
    positives = {family: results[f"pos:{family}"] for family in options.families}
    controls = {family: results[f"neg:{family}"] for family in options.families}
    return jobs, positives, controls


def run_document(options: Options, created: str = "") -> dict[str, Any]:
    """Run the grid and return its run document (the orchestrator's entry point)."""
    _, positives, controls = run_groups(options)
    return export_document(positives, controls, options.limit, created)


def main(argv: Sequence[str] | None = None) -> int:
    options = _parse(argv)
    jobs, positives, controls = run_groups(options)
    print(render(options, jobs, positives, controls))
    if options.json_path:
        try:
            write_json(Path(options.json_path), export_document(positives, controls, options.limit))
        except OSError as error:
            print(f"eval_numbers: cannot write {options.json_path}: {error!r}", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
