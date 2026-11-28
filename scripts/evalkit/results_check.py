"""The validator of the result schema (version 1): every problem of a document, by field name.

A document is a run (one suite, one set) or a merged one (``runs``, ``partial``, ``failed``); see
``scripts.evalkit.results`` for the shapes. Standard library only.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

SCHEMA_VERSION = 1
DIRECTIONS = ("higher", "lower")
RATE_TOLERANCE = 1e-9
_FAILURE_KEYS = ("id", "klass", "detail")


class SchemaError(ValueError):
    """A result document is malformed; the message names every field that is wrong."""


def metrics_of(doc: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Every metric of a run document, or of all runs of a merged one, in document order."""
    if "runs" in doc:
        return [m for run in doc["runs"] for m in run.get("metrics", [])]
    return list(doc.get("metrics", []))


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def _is_count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _interval_problems(where: str, metric: Mapping[str, Any]) -> list[str]:
    found = [
        f"{where}.{name}: {metric[name]!r} is not a number"
        for name in ("low", "high")
        if name in metric and not _is_number(metric[name])
    ]
    found += [f"{where}.{name}: missing" for name in ("low", "high") if name not in metric]
    if not found and metric["low"] > metric["high"]:
        found.append(f"{where}.low: {metric['low']} is above high {metric['high']}")
    return found


def _rate_problems(where: str, metric: Mapping[str, Any]) -> list[str]:
    raw_hits: Any = metric.get("k")
    raw_total: Any = metric.get("n")
    if not (_is_count(raw_hits) and _is_count(raw_total)):
        return [f"{where}.k: k and n must both be integers, got {raw_hits!r} and {raw_total!r}"]
    hits, total = int(raw_hits), int(raw_total)
    if total < 1:
        return [f"{where}.n: {total} is below 1"]
    if hits < 0 or hits > total:
        return [f"{where}.k: {hits} is outside 0..n={total}"]
    rate: Any = metric.get("rate")
    if not _is_number(rate) or abs(float(rate) - hits / total) > RATE_TOLERANCE:
        return [f"{where}.rate: {rate!r} is not k/n = {hits / total}"]
    return []


def _value_problems(where: str, metric: Mapping[str, Any]) -> list[str]:
    found = []
    if not _is_number(metric["value"]):
        found.append(f"{where}.value: {metric['value']!r} is not a number")
    if not _is_count(metric.get("n")) or metric["n"] < 0:
        found.append(f"{where}.n: {metric.get('n')!r} is not a count")
    return found


def _metric_problems(where: str, metric: Any) -> list[str]:
    if not isinstance(metric, dict):
        return [f"{where}: is not an object"]
    found: list[str] = []
    for name in ("id", "label"):
        if not isinstance(metric.get(name), str):
            found.append(f"{where}.{name}: missing or not a string")
    if isinstance(metric.get("id"), str) and not metric["id"]:
        found.append(f"{where}.id: is empty")
    if metric.get("direction") not in DIRECTIONS:
        found.append(f"{where}.direction: {metric.get('direction')!r} is not one of higher, lower")
    found += _interval_problems(where, metric)
    if "k" in metric or "rate" in metric:
        found += _rate_problems(where, metric)
    elif "value" in metric:
        found += _value_problems(where, metric)
    else:
        found.append(f"{where}: needs k, n and rate (a rate) or value and n (a measure)")
    return found


def _repeated_ids(metrics: Iterable[Any]) -> list[str]:
    seen: set[str] = set()
    repeated: list[str] = []
    for metric in metrics:
        ident = metric.get("id") if isinstance(metric, dict) else None
        if isinstance(ident, str) and ident in seen and ident not in repeated:
            repeated.append(ident)
        if isinstance(ident, str):
            seen.add(ident)
    return repeated


def _listed_problems(where: str, items: Any, keys: Sequence[str]) -> list[str]:
    if not isinstance(items, list):
        return [f"{where}: missing or not a list"]
    found: list[str] = []
    for index, item in enumerate(items):
        for key in keys:
            if not isinstance(item, dict) or not isinstance(item.get(key), str):
                found.append(f"{where}[{index}].{key}: missing or not a string")
    return found


def _head_problems(doc: Mapping[str, Any]) -> list[str]:
    found = []
    if doc.get("schema") != SCHEMA_VERSION:
        found.append(f"schema: expected {SCHEMA_VERSION}, got {doc.get('schema')!r}")
    found += [
        f"{key}: missing or not a string"
        for key in ("suite", "set", "git_sha", "created")
        if not isinstance(doc.get(key), str)
    ]
    return found


def _run_problems(doc: Mapping[str, Any]) -> list[str]:
    found = _head_problems(doc)
    metrics = doc.get("metrics")
    if isinstance(metrics, list):
        for index, metric in enumerate(metrics):
            found += _metric_problems(f"metrics[{index}]", metric)
        found += [f"metrics: id {name!r} is repeated" for name in _repeated_ids(metrics)]
    else:
        found.append("metrics: missing or not a list")
    found += _listed_problems("failures", doc.get("failures"), _FAILURE_KEYS)
    return found


def _merged_problems(doc: Mapping[str, Any]) -> list[str]:
    found = _head_problems(doc)
    if not isinstance(doc.get("partial"), bool):
        found.append("partial: missing or not a boolean")
    found += _listed_problems("failed", doc.get("failed"), ("suite", "reason"))
    runs = doc["runs"]
    if not isinstance(runs, list):
        return [*found, "runs: not a list"]
    for index, run in enumerate(runs):
        if not isinstance(run, dict):
            found.append(f"runs[{index}]: is not an object")
            continue
        found += [f"runs[{index}].{text}" for text in _run_problems(run)]
    found += [f"runs: metric id {name!r} is repeated" for name in _repeated_ids(metrics_of(doc))]
    return found


def problems(doc: Any) -> list[str]:
    """Every problem of a run or merged document ([] when it is valid)."""
    if not isinstance(doc, dict):
        return ["document: is not an object"]
    return _merged_problems(doc) if "runs" in doc else _run_problems(doc)


def validate(doc: Any) -> None:
    """Raise ``SchemaError`` naming every wrong field, or return when the document is valid."""
    found = problems(doc)
    if found:
        raise SchemaError("; ".join(found))
