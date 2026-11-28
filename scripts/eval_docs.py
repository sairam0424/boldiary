"""Render docs/EVAL.md from docs/eval-snapshot.json and keep the marked numbers in step with it.

Usage: python scripts/eval_docs.py snapshot [--offline P] [--speech P] [--external P]
           [--validation P] [--sealed P] [--sealed-set P [--pin P]] [--baseline P]
           [--note KEY=K/N ...] [--created LABEL] [--status draft|final] [--out P]
       python scripts/eval_docs.py render [--snapshot P] [--out P]
       python scripts/eval_docs.py apply [--snapshot P] FILE...

`snapshot` merges result documents (scripts/evalkit/results.py) into one committed file that holds
metrics only: id, K, N, rate, interval, direction, suite, set and commit. It never copies a
sentence, a case id or a per-sign row, so a sealed or validation run adds its aggregates and
nothing else. `--sealed-set P` is the sealed set file itself: it is checked against the committed
pin (fixtures/eval/nlu-sealed.sha256, or `--pin`) before anything is written, and a file that is
not the pinned one is refused. `render` writes the page (scripts/evalkit/docs_page.py) from that
file alone.
`apply` rewrites the text between `<!-- eval:KEY -->` and `<!-- /eval -->` (KEY is a metric id, a
note or `status`). No number of the page is typed: every one comes from the snapshot. The module
reads no clock and no repository (`--created` is a label the caller gives). Exit 0, or 2 on a bad
input.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.evalkit import results
from scripts.evalkit.docs_page import STATUS_TEXT, cell, known_ids, render
from scripts.evalkit.pin import PIN_FILE, check_set, read_pin
from scripts.evalkit.stats import wilson

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT, EVAL_MD = ROOT / "docs" / "eval-snapshot.json", ROOT / "docs" / "EVAL.md"
SCHEMA, STATUSES = 1, ("draft", "final")
DOC_SOURCES = ("offline", "speech", "external", "validation", "sealed")
SOURCES = (*DOC_SOURCES, "baseline", "note")
HEAD_KEYS = {"schema", "status", "created", "metrics"}
METRIC_KEYS = {"id", "source", "suite", "set", "git_sha", "direction", "k", "n", "rate", "value"}
METRIC_KEYS |= {"low", "high"}
MAX_TEXT, MAX_SPACES = 64, 3  # the longest label a snapshot may hold: an id, never a sentence
PER_SIGN = (".sign.", ".flip.")
MARKER = re.compile(r"<!-- eval:([A-Za-z0-9_.-]+) -->(.*?)<!-- /eval -->")
OPENING, CLOSING = re.compile(r"<!--\s*eval\b"), re.compile(r"<!--\s*/\s*eval\b")
NOTE = re.compile(r"([A-Za-z0-9_.]+)=(\d+)/(\d+)")
DEVANAGARI = re.compile("[\u0900-\u097f]")


class SnapshotError(ValueError):
    """The snapshot, a result document or a marker is not usable; the message says why."""


# --- the snapshot file ---------------------------------------------------------------------------


def _is_num(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def _is_count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _text_problems(where: str, value: Any) -> list[str]:
    if not isinstance(value, str):
        return [f"{where}: missing or not a string"]
    if len(value) > MAX_TEXT or value.count(" ") > MAX_SPACES or DEVANAGARI.search(value):
        return [f"{where}: looks like a sentence, not an id or a label"]
    return []


def _count_problems(where: str, m: Mapping[str, Any]) -> list[str]:
    if not _is_count(m.get("n")):
        return [f"{where}.n: not a count"]
    if "k" not in m:
        return [] if _is_num(m.get("value")) else [f"{where}.value: not a number"]
    hits, total = m["k"], m["n"]
    if not (_is_count(hits) and hits <= total and total > 0 and _is_num(m.get("rate"))):
        return [f"{where}.k: k and rate must fit 0..n with n above zero"]
    return [] if abs(m["rate"] - hits / total) <= 1e-6 else [f"{where}.rate: is not k/n"]


def _metric_problems(where: str, m: Any) -> list[str]:
    if not isinstance(m, dict):
        return [f"{where}: not an object"]
    found = [f"{where}.{key}: unknown field" for key in m if key not in METRIC_KEYS]
    for key in ("id", "suite", "set", "git_sha"):
        found += _text_problems(f"{where}.{key}", m.get(key))
    if m.get("source") not in SOURCES:
        found.append(f"{where}.source: not one of {SOURCES}")
    if "direction" in m and m["direction"] not in results.DIRECTIONS:
        found.append(f"{where}.direction: not one of {results.DIRECTIONS}")
    found += [f"{where}.{key}: not a number" for key in ("low", "high") if not _is_num(m.get(key))]
    return found + _count_problems(where, m)


def problems(snap: Any) -> list[str]:
    """Every problem of a snapshot ([] when valid): unknown fields and sentence-like text too."""
    if not isinstance(snap, dict):
        return ["snapshot: not an object"]
    found = [f"{key}: unknown field" for key in snap if key not in HEAD_KEYS]
    found += [] if snap.get("schema") == SCHEMA else [f"schema: expected {SCHEMA}"]
    found += [] if snap.get("status") in STATUSES else [f"status: not one of {STATUSES}"]
    found += _text_problems("created", snap.get("created"))
    if not isinstance(snap.get("metrics"), list):
        return [*found, "metrics: not a list"]
    ids = [m.get("id") for m in snap["metrics"] if isinstance(m, dict)]
    repeated = sorted({i for i in ids if isinstance(i, str) and ids.count(i) > 1})
    found += [f"metrics: id {name!r} is repeated" for name in repeated]
    for index, metric in enumerate(snap["metrics"]):
        found += _metric_problems(f"metrics[{index}]", metric)
    return found


def dumps(snap: Mapping[str, Any]) -> str:
    """Stable text: one metric per line, sorted by id, ASCII only, one final newline."""
    rows = ",\n".join("    " + json.dumps(m, sort_keys=True) for m in snap["metrics"])
    head = f'  "created": {json.dumps(snap["created"])},\n  "metrics": [\n{rows}\n  ],\n'
    return "{\n" + head + f'  "schema": {SCHEMA},\n  "status": {json.dumps(snap["status"])}\n}}\n'


def load(path: Path) -> dict[str, Any]:
    try:
        snap = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise SnapshotError(f"{path}: not JSON ({error})") from error
    if found := problems(snap):
        raise SnapshotError(f"{path}: " + "; ".join(found))
    return dict(snap)


# --- building it from result documents -----------------------------------------------------------


def _kept(ident: str) -> bool:
    """False for a per-sign row, and for a number-grid row under its family (phrasing, class)."""
    if any(part in ident for part in PER_SIGN):
        return False
    return not ident.startswith("numbers.") or ident.count(".") == (
        2 if ".control." in ident else 1
    )


def _entry(
    source: str, run: Mapping[str, Any], metric: Mapping[str, Any], prefix: str
) -> dict[str, Any]:
    ident, suite, set_name = str(metric["id"]), run["suite"], run["set"]
    if source in ("validation", "sealed") and ident.startswith("nlu."):
        ident, set_name = f"nlu.{source}." + ident.split(".", 2)[2], source
    if source == "baseline":  # its run says only "baseline", "all": the id knows better
        suite, set_name = ident.split(".")[0], ident.split(".")[1] if "nlu." in ident else set_name
    entry = {"id": prefix + ident, "source": source, "suite": suite, "set": set_name}
    entry |= {"git_sha": run["git_sha"], "direction": metric["direction"], "n": metric["n"]}
    entry |= {"low": round(metric["low"], 6), "high": round(metric["high"], 6)}
    if "k" in metric:
        return entry | {"k": metric["k"], "rate": round(metric["rate"], 6)}
    return entry | {"value": round(metric["value"], 6)}


def _entries(source: str, doc: Mapping[str, Any], prefix: str = "") -> Iterator[dict[str, Any]]:
    """The aggregate metrics of a run or merged document; never its cases or failures."""
    if results.is_partial(doc):
        raise SnapshotError(f"{source}: the results are partial (a requested suite failed)")
    for run in doc["runs"] if "runs" in doc else [doc]:
        yield from (_entry(source, run, m, prefix) for m in run["metrics"] if _kept(str(m["id"])))


def note_entry(text: str) -> dict[str, Any]:
    """`KEY=K/N`, a hand-fed aggregate that has no suite yet, as a metric with its interval."""
    match = NOTE.fullmatch(text)
    if match is None or not 0 <= int(match[2]) <= int(match[3]) or int(match[3]) < 1:
        raise SnapshotError(f"note {text!r}: expected KEY=K/N with 0 <= K <= N and N above zero")
    hits, total = int(match[2]), int(match[3])
    low, high = wilson(hits, total)
    entry = {"id": match[1], "source": "note", "suite": "note", "set": "note", "git_sha": ""}
    entry |= {"k": hits, "n": total, "rate": round(hits / total, 6)}
    return entry | {"low": round(low, 6), "high": round(high, 6)}


def build(
    docs: Mapping[str, Mapping[str, Any]],
    baseline: Mapping[str, Any] | None,
    notes: Sequence[str],
    *,
    status: str,
    created: str,
) -> dict[str, Any]:
    """The snapshot of the given documents (by source name), the baseline and the notes."""
    metrics = [m for source, doc in docs.items() for m in _entries(source, doc)]
    metrics += list(_entries("baseline", baseline, "before.")) if baseline else []
    metrics += [note_entry(text) for text in notes]
    snap = {"schema": SCHEMA, "status": status, "created": created}
    snap["metrics"] = sorted(metrics, key=lambda m: m["id"])
    if found := problems(snap):
        raise SnapshotError("; ".join(found))
    return snap


# --- the markers ---------------------------------------------------------------------------------


def apply_text(text: str, snap: Mapping[str, Any]) -> str:
    """`text` with every `<!-- eval:KEY -->..<!-- /eval -->` span set from the snapshot.

    A marker that is not exactly that form (a space after the colon, a span over two lines, a
    missing or stray close, one span inside another) is refused, whatever its KEY."""
    spans = len(MARKER.findall(text))
    if len(OPENING.findall(text)) != spans or len(CLOSING.findall(text)) != spans:
        raise SnapshotError(
            "malformed marker: use `<!-- eval:KEY -->` and `<!-- /eval -->` on one line"
        )
    index = {m["id"]: m for m in snap["metrics"]}

    def value(key: str) -> str:
        if key == "status":
            return STATUS_TEXT[snap["status"]]
        if key in index or key in known_ids():
            return cell(index.get(key))
        raise SnapshotError(f"unknown KEY {key!r}: not a metric, a note or `status`")

    return MARKER.sub(
        lambda match: f"<!-- eval:{match[1]} -->{value(match[1])}<!-- /eval -->", text
    )


# --- the command line ----------------------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Render the evaluation page from its snapshot.")
    sub = parser.add_subparsers(dest="command", required=True)
    snap = sub.add_parser("snapshot", help="merge result documents into the snapshot")
    for name in (*DOC_SOURCES, "baseline"):
        snap.add_argument(f"--{name}", type=Path, metavar="PATH")
    snap.add_argument("--sealed-set", type=Path, metavar="PATH", help="check this file's pin")
    snap.add_argument("--pin", type=Path, default=PIN_FILE, metavar="PATH")
    snap.add_argument("--note", action="append", default=[], metavar="KEY=K/N")
    snap.add_argument("--created", default="", help="a label such as a date; there is no clock")
    snap.add_argument("--status", choices=STATUSES, default="draft")
    snap.add_argument("--out", type=Path, default=SNAPSHOT)
    page = sub.add_parser("render", help="write the page from the snapshot")
    page.add_argument("--out", type=Path, default=EVAL_MD)
    apply = sub.add_parser("apply", help="set the marked numbers of FILE... from the snapshot")
    apply.add_argument("files", nargs="+", type=Path)
    for each in (page, apply):
        each.add_argument("--snapshot", type=Path, default=SNAPSHOT)
    return parser


def _snapshot(args: argparse.Namespace) -> None:
    if args.sealed_set:  # a file that is not the pinned sealed set stops everything, unwritten
        print(f"sealed set pin: {check_set(args.sealed_set, read_pin(args.pin))}")
    docs = {n: results.read_json(getattr(args, n)) for n in DOC_SOURCES if getattr(args, n)}
    base = results.read_json(args.baseline) if args.baseline else None
    snap = build(docs, base, args.note, status=args.status, created=args.created)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(dumps(snap), encoding="utf-8")


def _apply(args: argparse.Namespace) -> None:
    snap = load(args.snapshot)
    old = {path: path.read_bytes().decode("utf-8") for path in args.files}
    new = {path: apply_text(text, snap) for path, text in old.items()}  # all or nothing
    for path in args.files:
        if new[path] != old[path]:
            path.write_bytes(new[path].encode("utf-8"))


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "snapshot":
            _snapshot(args)
        elif args.command == "render":
            args.out.write_text(render(load(args.snapshot)), encoding="utf-8")
        else:
            _apply(args)
    except (OSError, ValueError) as error:  # SnapshotError and SchemaError are ValueErrors
        print(f"eval_docs: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
