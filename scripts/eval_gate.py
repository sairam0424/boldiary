"""The regression gate: compare eval/results/latest.json with the committed eval/baseline.json.

Usage: python scripts/eval_gate.py [--results PATH] [--baseline PATH] [--changed-only]
                                   [--accept [--drop-suites]]

Every metric carries a 95% interval. A metric is a `regression` only when its interval lies wholly
on the worse side of the baseline interval (higher is better: new.high < base.low; lower is better:
new.low > base.high), an `improvement` when it lies wholly on the better side, and `same` when the
intervals touch or overlap. A metric the baseline has and the results lack is `missing` and counts
as a regression: a gate must not pass because a suite silently vanished. A metric only the results
have is `new` and does not fail.

Exit 0 when nothing regressed and nothing is missing; exit 1 on any regression, any missing metric
or a partial results file; exit 2 when a file cannot be read or is not a valid result document.

`--accept` rewrites the baseline from the results and prints what changed. It is a deliberate human
act: the gate never accepts on its own, and it refuses when the results are partial (a requested
suite failed) and when the results hold no metric of a suite the old baseline has (a narrow run
would silently shrink what the gate protects; `--drop-suites` says it is meant). It prints, per
suite, what it kept, dropped and added. Nothing here edits a case, a lexicon or a threshold: the
engine only measures.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.evalkit import results

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RESULTS = ROOT / "eval" / "results" / "latest.json"
DEFAULT_BASELINE = ROOT / "eval" / "baseline.json"
STATUSES = ("same", "improvement", "regression", "new", "missing")
FAILING = ("regression", "missing")


@dataclass(frozen=True)
class Row:
    id: str
    status: str  # one of STATUSES
    base: Mapping[str, Any] | None
    new: Mapping[str, Any] | None


def classify(base: Mapping[str, Any], new: Mapping[str, Any]) -> str:
    """`regression`, `improvement` or `same` for one metric present on both sides."""
    if base["direction"] == "higher":
        worse, better = new["high"] < base["low"], new["low"] > base["high"]
    else:
        worse, better = new["low"] > base["high"], new["high"] < base["low"]
    return "regression" if worse else "improvement" if better else "same"


def compare(base: Sequence[Mapping[str, Any]], new: Sequence[Mapping[str, Any]]) -> list[Row]:
    """One row per metric id of either side, in id order."""
    before = {m["id"]: m for m in base}
    after = {m["id"]: m for m in new}
    rows = []
    for metric_id in sorted(before.keys() | after.keys()):
        old, now = before.get(metric_id), after.get(metric_id)
        if old is None:
            status = "new"
        elif now is None:
            status = "missing"
        else:
            status = classify(old, now)
        rows.append(Row(metric_id, status, old, now))
    return rows


def exit_code(rows: Sequence[Row], partial: bool) -> int:
    """1 when any row regressed or is missing, or the results are partial; else 0."""
    return 1 if partial or any(row.status in FAILING for row in rows) else 0


# --- printing ------------------------------------------------------------------------------------


def cell(metric: Mapping[str, Any] | None) -> str:
    """K of N with its interval for a rate, value with its interval for a measure."""
    if metric is None:
        return "-"
    low, high = metric["low"], metric["high"]
    if "k" in metric:
        return f"{metric['k']}/{metric['n']} ({100 * low:.1f}-{100 * high:.1f}%)"
    return f"{metric['value']:.3f} n={metric['n']} ({low:.3f}-{high:.3f})"


def table_lines(rows: Sequence[Row]) -> list[str]:
    grid = [["status", "metric", "baseline", "now"]]
    grid += [[r.status, r.id, cell(r.base), cell(r.new)] for r in rows]
    widths = [max(len(line[i]) for line in grid) for i in range(4)]
    lines = ["  ".join(c.ljust(w) for c, w in zip(line, widths, strict=True)) for line in grid]
    return [line.rstrip() for line in lines]


def summary_line(rows: Sequence[Row]) -> str:
    counts = Counter(row.status for row in rows)
    return "summary: " + ", ".join(f"{name} {counts[name]}" for name in STATUSES)


def _report(rows: Sequence[Row], changed_only: bool) -> list[str]:
    shown = [r for r in rows if r.status != "same"] if changed_only else list(rows)
    lines = table_lines(shown) if shown else ["(every metric is the same)"]
    return [*lines, "", summary_line(rows)]


# --- the baseline --------------------------------------------------------------------------------


def baseline_document(doc: Mapping[str, Any]) -> dict[str, Any]:
    """The baseline written from a results document: its metrics, sorted by id, nothing else."""
    metrics = sorted(results.metrics_of(doc), key=lambda m: str(m["id"]))
    return results.run_document(
        suite="baseline",
        set_name="all",
        git_sha=doc["git_sha"],
        created=doc["created"],
        metrics=metrics,
        failures=[],
    )


def _partial_reason(doc: Mapping[str, Any]) -> str:
    failed = ", ".join(str(item.get("suite")) for item in doc.get("failed", [])) or "not stated"
    return f"the results are partial (failed suites: {failed})"


@dataclass(frozen=True)
class SuiteChange:
    """What a new baseline does to one suite (the first part of a metric id) of the old one."""

    suite: str
    kept: int
    dropped: int
    added: int

    @property
    def vanished(self) -> bool:
        """The old baseline had metrics of this suite and the new results have none."""
        return self.kept == 0 and self.dropped > 0

    def line(self) -> str:
        if self.vanished:
            return f"suite {self.suite}: DROPPED, {_metrics(self.dropped)} of the old baseline"
        if self.kept == 0 and self.dropped == 0:
            return f"suite {self.suite}: NEW, {_metrics(self.added)}"
        return f"suite {self.suite}: {self.kept} kept, {self.dropped} dropped, {self.added} new"


def _metrics(count: int) -> str:
    return f"{count} metric" + ("" if count == 1 else "s")


def suite_changes(
    old: Sequence[Mapping[str, Any]], new: Sequence[Mapping[str, Any]]
) -> list[SuiteChange]:
    """One change per suite of either side, in name order."""
    before = {str(m["id"]) for m in old}
    after = {str(m["id"]) for m in new}
    suites = sorted({i.split(".", 1)[0] for i in before | after})
    return [
        SuiteChange(
            suite,
            kept=len({i for i in before & after if i.split(".", 1)[0] == suite}),
            dropped=len({i for i in before - after if i.split(".", 1)[0] == suite}),
            added=len({i for i in after - before if i.split(".", 1)[0] == suite}),
        )
        for suite in suites
    ]


def _refuse_dropped(changes: Sequence[SuiteChange], gone: Collection[str]) -> None:
    word = "suite" if len(gone) == 1 else "suites"
    print(
        f"eval_gate: refusing --accept: the results hold no metric of the {word} "
        f"{', '.join(sorted(gone))} that the old baseline holds; a narrow run would shrink what "
        "the gate protects. Run the full suites, or add --drop-suites to drop them on purpose.",
        file=sys.stderr,
    )
    print("\n".join(change.line() for change in changes), file=sys.stderr)


def _accept(doc: Mapping[str, Any], base_path: Path, drop_suites: bool = False) -> int:
    if results.is_partial(doc):
        print(f"eval_gate: refusing --accept: {_partial_reason(doc)}", file=sys.stderr)
        return 2
    try:
        old = results.metrics_of(results.read_json(base_path)) if base_path.exists() else []
    except (OSError, results.SchemaError) as error:
        print(f"eval_gate: cannot read the old baseline {base_path}: {error}", file=sys.stderr)
        return 2
    changes = suite_changes(old, results.metrics_of(doc))
    gone = [change.suite for change in changes if change.vanished]
    if gone and not drop_suites:
        _refuse_dropped(changes, gone)
        return 2
    results.write_json(base_path, baseline_document(doc))
    rows = compare(old, results.metrics_of(doc))
    print(f"baseline written to {base_path}: {len(rows)} metrics; what changed:")
    print("\n".join(_report(rows, changed_only=True)))
    print("\n".join(["", *(change.line() for change in changes)]))
    return 0


# --- the command line ----------------------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Compare eval results with the baseline.")
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    parser.add_argument("--changed-only", action="store_true", help="hide the same rows")
    parser.add_argument("--accept", action="store_true", help="rewrite the baseline (human act)")
    parser.add_argument(
        "--drop-suites",
        action="store_true",
        help="with --accept, allow a suite of the old baseline to be missing from the results",
    )
    return parser


def _read(path: Path, what: str) -> dict[str, Any] | None:
    try:
        return results.read_json(path)
    except (OSError, results.SchemaError) as error:
        print(f"eval_gate: cannot use the {what} {path}: {error}", file=sys.stderr)
        return None


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    latest = _read(args.results, "results")
    if latest is None:
        return 2
    if args.accept:
        return _accept(latest, args.baseline, args.drop_suites)
    baseline = _read(args.baseline, "baseline (create it once with make eval-accept)")
    if baseline is None:
        return 2
    rows = compare(results.metrics_of(baseline), results.metrics_of(latest))
    partial = results.is_partial(latest)
    print("\n".join(_report(rows, args.changed_only)))
    if partial:
        print(f"gate: FAIL, {_partial_reason(latest)}")
    code = exit_code(rows, partial)
    print(
        "gate: PASS"
        if code == 0
        else "gate: FAIL (a regression, a missing metric or a partial run)"
    )
    return code


if __name__ == "__main__":
    sys.exit(main())
