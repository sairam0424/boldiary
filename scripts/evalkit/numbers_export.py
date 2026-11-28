"""The number and date grid's machine-readable export: one metric per row the report prints.

Ids are `numbers.<family>` and `numbers.<family>.<phrasing>` for the positive grid, and
`numbers.control.<family>` and `numbers.control.<family>.<class>` for the negative controls (a
hyphen in a name becomes an underscore). Every one is a K of N where higher is better. The
failures kept are the first sample the report shows, at most 15 per group, evenly spread.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Protocol

from scripts.evalkit import results, runinfo
from scripts.evalkit.numbers_grid import sample

MAX_FAILURES_PER_GROUP = 15
_ROOT_ID = "numbers"


class _Case(Protocol):
    @property
    def variant(self) -> str: ...
    @property
    def text(self) -> str: ...
    @property
    def control(self) -> bool: ...
    @property
    def expected(self) -> Any: ...
    @property
    def uncertain(self) -> bool: ...


class _Failure(Protocol):
    @property
    def case(self) -> _Case: ...
    @property
    def got(self) -> str: ...


class _Group(Protocol):
    @property
    def total(self) -> int: ...
    @property
    def hits(self) -> int: ...
    @property
    def failures(self) -> Sequence[_Failure]: ...
    @property
    def variants(self) -> Mapping[str, tuple[int, int]]: ...


def _slug(name: str) -> str:
    return name.replace("-", "_")


def _group_metrics(base: str, label: str, what: str, group: _Group) -> list[dict[str, Any]]:
    rows = [(base, label, group.hits, group.total)]
    rows += [
        (f"{base}.{_slug(name)}", f"{label} / {name}", hits, total)
        for name, (hits, total) in group.variants.items()
    ]
    return [
        results.rate_metric(metric_id, f"{text}: {what}", hits, total, "higher")
        for metric_id, text, hits, total in rows
        if total > 0
    ]


def _failure_detail(failure: _Failure) -> str:
    case = failure.case
    want = "nothing" if case.control else f"{case.expected!r} uncertain={case.uncertain}"
    return f"{case.text} | expected {want} | got {failure.got}"


def _group_failures(family: str, kind: str, group: _Group) -> list[dict[str, str]]:
    shown = sample(list(group.failures), MAX_FAILURES_PER_GROUP)
    return [
        results.failure(f"{family}:{kind}:{index}", f"{kind}:{f.case.variant}", _failure_detail(f))
        for index, f in enumerate(shown, start=1)
    ]


def numbers_document(
    positives: Mapping[str, _Group],
    controls: Mapping[str, _Group],
    *,
    limit: int | None,
    git_sha: str,
    created: str,
) -> dict[str, Any]:
    """The run document of one grid run (`limit` is set when only a sample of it was run)."""
    found: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    for family, group in positives.items():
        found += _group_metrics(f"{_ROOT_ID}.{family}", family, "exact", group)
        failures += _group_failures(family, "positive", group)
    for family, group in controls.items():
        base = f"{_ROOT_ID}.control.{family}"
        found += _group_metrics(base, f"{family} control", "correct-null", group)
        failures += _group_failures(family, "control", group)
    return results.run_document(
        suite="numbers",
        set_name="grid" if limit is None else f"grid-sample-{limit}",
        git_sha=git_sha,
        created=created,
        metrics=found,
        failures=failures,
        limit=limit,
    )


def run_document(
    positives: Mapping[str, _Group],
    controls: Mapping[str, _Group],
    limit: int | None,
    created: str = "",
) -> dict[str, Any]:
    """`numbers_document` stamped with the commit of this checkout."""
    sha = runinfo.git_sha()
    return numbers_document(positives, controls, limit=limit, git_sha=sha, created=created)
