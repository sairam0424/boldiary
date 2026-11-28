"""The shared result schema of the eval engine (version 1), its builders and its validator.

One run of one suite is one document:

    {schema: 1, suite, set, git_sha, created, metrics: [...], failures: [...]}

A rate metric is a K of N count with its Wilson interval:
{id, label, k, n, rate, low, high, direction}. A measure that is not a K of N rate (a word error
rate) is {id, label, value, low, high, n, direction}. ``direction`` says which way is better. A
failure is {id, klass, detail}. Extra keys (``sealed``, ``set_path``, ``cases``) are allowed.

The orchestrator joins the runs into one merged document {schema, suite: "eval", set: "all",
git_sha, created, partial, failed: [{suite, set, reason}], runs: [...]}. This module reads no
clock and no repository: ``created`` and ``git_sha`` are always given by the caller.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, cast

from scripts.evalkit.results_check import (
    DIRECTIONS,
    SCHEMA_VERSION,
    SchemaError,
    metrics_of,
    problems,
    validate,
)
from scripts.evalkit.stats import wilson

MERGED_SUITE = "eval"

__all__ = [
    "DIRECTIONS",
    "SCHEMA_VERSION",
    "SchemaError",
    "dumps",
    "failure",
    "is_partial",
    "is_sealed",
    "merged_document",
    "metrics_of",
    "problems",
    "rate_metric",
    "read_json",
    "run_document",
    "validate",
    "value_metric",
    "write_json",
]


def rate_metric(
    metric_id: str, label: str, hits: int, total: int, direction: str
) -> dict[str, Any]:
    """A K of N metric with its 95% Wilson interval; ``total`` must be above zero."""
    low, high = wilson(hits, total)
    return {
        "id": metric_id,
        "label": label,
        "k": hits,
        "n": total,
        "rate": hits / total,
        "low": low,
        "high": high,
        "direction": direction,
    }


def value_metric(
    metric_id: str, label: str, value: float, low: float, high: float, n: int, direction: str
) -> dict[str, Any]:
    """A measure that is not a K of N rate, with the interval the suite computed for it."""
    return {
        "id": metric_id,
        "label": label,
        "value": value,
        "low": low,
        "high": high,
        "n": n,
        "direction": direction,
    }


def failure(case_id: str, klass: str, detail: str = "") -> dict[str, str]:
    return {"id": case_id, "klass": klass, "detail": detail}


def run_document(
    *,
    suite: str,
    set_name: str,
    git_sha: str,
    created: str,
    metrics: Sequence[Mapping[str, Any]],
    failures: Sequence[Mapping[str, Any]],
    **extra: Any,
) -> dict[str, Any]:
    return {
        "schema": SCHEMA_VERSION,
        "suite": suite,
        "set": set_name,
        "git_sha": git_sha,
        "created": created,
        "metrics": [dict(m) for m in metrics],
        "failures": [dict(f) for f in failures],
        **extra,
    }


def merged_document(
    *,
    git_sha: str,
    created: str,
    runs: Sequence[Mapping[str, Any]],
    failed: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """The runs of one orchestrator call; ``partial`` is true when any requested suite failed."""
    return {
        "schema": SCHEMA_VERSION,
        "suite": MERGED_SUITE,
        "set": "all",
        "git_sha": git_sha,
        "created": created,
        "partial": bool(failed),
        "failed": [dict(item) for item in failed],
        "runs": [dict(run) for run in runs],
    }


# --- reading a document --------------------------------------------------------------------------


def is_partial(doc: Mapping[str, Any]) -> bool:
    """True when a requested suite failed or the document does not say it is complete."""
    return "runs" in doc and bool(doc.get("partial", True) or doc.get("failed"))


def is_sealed(doc: Mapping[str, Any]) -> bool:
    return doc.get("sealed") is True


# --- files ---------------------------------------------------------------------------------------


def dumps(doc: Mapping[str, Any]) -> str:
    """Stable text: sorted keys, two-space indent, UTF-8 characters kept, one final newline."""
    return json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def write_json(path: Path, doc: Mapping[str, Any]) -> None:
    """Validate and write ``doc``, creating the folder when needed."""
    validate(doc)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dumps(doc), encoding="utf-8")


def read_json(path: Path) -> dict[str, Any]:
    """The validated document in ``path``; ``OSError`` when the file cannot be read."""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise SchemaError(f"{path}: not JSON ({error})") from error
    validate(doc)
    return cast(dict[str, Any], doc)
