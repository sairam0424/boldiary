"""Failure mining: propose new golden cases from the failures of a DEV run (make eval-mine).

Usage: python scripts/eval_mine.py [--results PATH] [--candidates-dir DIR]
       python scripts/eval_mine.py --approve ID --golden-id NNN-name [--candidates-dir DIR]
                                   [--golden-dir DIR]

Reads the per-case failures of the DEV set's NLU run in eval/results/latest.json and writes the
next eval/candidates/<n>.jsonl: one proposal per failure class (missed, false-alarm, ...), each
with up to three example case ids, a suggested golden skeleton (mode, visit_type, the transcript
from the DEV file, the expectation derived from the case's mentions) and `status: "proposed"`.
Only the DEV set is mined: a sealed run, a sealed set file, and the held-out run are refused.

Nothing here writes a golden case on its own. `--approve ID --golden-id NNN-name` is the human's
step: it validates the skeleton with the golden loader's own shape check, refuses an id that
exists, and only then writes fixtures/golden/<NNN-name>.json and marks the proposal approved. The
engine proposes; a person decides.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.evalkit import results
from scripts.evalkit.nlu import FINDING_KINDS, Case, parse_cases, sign_levels
from scripts.evalkit.nlu_export import is_sealed_set
from tests.support.golden import GOLDEN_DIR
from tests.support.golden import _shape_failures as golden_shape_failures

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RESULTS = ROOT / "eval" / "results" / "latest.json"
DEFAULT_CANDIDATES = ROOT / "eval" / "candidates"
SIGNS_FILE = ROOT / "app" / "domain" / "data" / "danger_signs.json"
MAX_EXAMPLES = 3
GOLDEN_ID = re.compile(
    r"[0-9]{3}-[a-z0-9]+(?:-[a-z0-9]+)*"
)  # the runner globs [0-9][0-9][0-9]-*.json


class Refusal(Exception):
    """The request is refused; the message says why."""


# --- reading the run -----------------------------------------------------------------------------


def dev_run(doc: Mapping[str, Any]) -> dict[str, Any]:
    """The DEV set's NLU run of a results document; sealed input is refused outright."""
    runs = list(doc["runs"]) if "runs" in doc else [doc]
    if any(results.is_sealed(run) or run.get("set") == "sealed" for run in runs):
        raise Refusal("sealed input: a sealed run is never mined")
    found = [run for run in runs if run.get("suite") == "nlu" and run.get("set") == "dev"]
    if not found:
        raise Refusal("no DEV run of the NLU suite in the results (only the DEV set is mined)")
    return dict(found[0])


def dev_cases(run: Mapping[str, Any]) -> tuple[dict[str, Case], dict[str, str]]:
    """The cases of the run's DEV set file by id, and the sign levels."""
    shown = run.get("set_path")
    path = Path(shown) if isinstance(shown, str) else None
    if path is None:
        raise Refusal("the DEV run does not name its set file")
    path = path if path.is_absolute() else ROOT / path
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise Refusal(f"cannot read the DEV set file {path}: {error}") from error
    if is_sealed_set(path, data):
        raise Refusal(f"sealed input: {path} is a sealed set")
    levels = sign_levels(json.loads(SIGNS_FILE.read_text(encoding="utf-8")))
    return {case.id: case for case in parse_cases(data)}, levels


def failing_ids_by_class(run: Mapping[str, Any]) -> dict[str, list[str]]:
    """Failing case ids per class, classes in the scorer's order, ids in document order."""
    found: dict[str, list[str]] = {}
    for item in run["failures"]:
        ids = found.setdefault(item["klass"], [])
        if item["id"] not in ids:
            ids.append(item["id"])
    order = {kind: place for place, kind in enumerate(FINDING_KINDS)}
    return dict(sorted(found.items(), key=lambda pair: (order.get(pair[0], len(order)), pair[0])))


# --- the proposals -------------------------------------------------------------------------------


def expectation(case: Case, levels: Mapping[str, str]) -> dict[str, list[str]]:
    """The golden `red` and `check` lists a case's mentions call for (absent: nothing raised)."""
    red: set[str] = set()
    check: set[str] = set()
    for mention in case.mentions:
        if mention.status == "present" and levels[mention.sign] == "red":
            red.add(mention.sign)
        elif mention.status in ("present", "past", "hypothetical"):
            check.add(mention.sign)
    return {name: sorted(codes) for name, codes in (("red", red), ("check", check)) if codes}


def skeleton(case: Case, klass: str, levels: Mapping[str, str]) -> dict[str, Any]:
    """A golden case (without its id) for `case`, as the scorer's set labelled it."""
    said = ", ".join(f"{m.sign} {m.status}" for m in case.mentions) or "a normal case"
    return {
        "mode": "report",
        "visit_type": case.visit_type,
        "transcript": case.text,
        "gloss": f"proposed from DEV case {case.id} ({klass}): {said}",
        **expectation(case, levels),
    }


def proposals(run: Mapping[str, Any], number: int) -> list[dict[str, Any]]:
    cases, levels = dev_cases(run)
    found = []
    for klass, ids in failing_ids_by_class(run).items():
        unknown = [i for i in ids if i not in cases]
        if unknown:
            raise Refusal(f"case {unknown[0]} is not in the DEV set file: the results are stale")
        found.append(
            {
                "id": f"{number}-{klass}",
                "status": "proposed",
                "klass": klass,
                "count": len(ids),
                "examples": ids[:MAX_EXAMPLES],
                "source": {"set": "dev", "case": ids[0]},
                "golden": skeleton(cases[ids[0]], klass, levels),
            }
        )
    return found


def _dumps(rows: Sequence[Mapping[str, Any]]) -> str:
    return "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows)


def _numbered(directory: Path) -> list[Path]:
    files = [p for p in directory.glob("*.jsonl") if p.stem.isdigit()] if directory.is_dir() else []
    return sorted(files, key=lambda p: int(p.stem))


def mine(results_path: Path, directory: Path) -> int:
    try:
        run = dev_run(results.read_json(results_path))
    except (OSError, results.SchemaError) as error:
        raise Refusal(f"cannot use {results_path}: {error}") from error
    existing = _numbered(directory)
    number = int(existing[-1].stem) + 1 if existing else 1
    found = proposals(run, number)
    if not found:
        print("eval_mine: no failures in the DEV run, nothing to propose")
        return 0
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{number}.jsonl"
    target.write_text(_dumps(found), encoding="utf-8")
    summary = ", ".join(f"{p['klass']} {p['count']}" for p in found)
    print(f"eval_mine: wrote {target}: {len(found)} proposals ({summary})")
    print("review them, then: make eval-mine ARGS='--approve ID --golden-id NNN-name'")
    return 0


# --- the human's step ----------------------------------------------------------------------------


def _find(directory: Path, candidate_id: str) -> tuple[Path, list[dict[str, Any]], int]:
    for path in _numbered(directory):
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
        for index, row in enumerate(rows):
            if row.get("id") == candidate_id:
                return path, rows, index
    raise Refusal(f"no candidate {candidate_id!r} under {directory}")


def approve(candidate_id: str, golden_id: str, directory: Path, golden_dir: Path) -> int:
    """Write the golden case of a proposal after the loader's shape check; never overwrite."""
    if not GOLDEN_ID.fullmatch(golden_id):
        raise Refusal(f"golden id {golden_id!r} must look like 301-short-name (lower case)")
    target = golden_dir / f"{golden_id}.json"
    if target.exists():
        raise Refusal(f"golden case {golden_id} already exists: {target}")
    path, rows, index = _find(directory, candidate_id)
    if rows[index].get("status") != "proposed":
        raise Refusal(f"candidate {candidate_id} is already {rows[index].get('status')}")
    case = {"id": golden_id, **rows[index]["golden"]}
    problems = golden_shape_failures({**case, "_stem": golden_id})
    if problems:
        raise Refusal(f"the golden loader refuses the case: {'; '.join(problems)}")
    golden_dir.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(case, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rows[index] = {**rows[index], "status": "approved", "golden_id": golden_id}
    path.write_text(_dumps(rows), encoding="utf-8")
    print(f"eval_mine: wrote {target} from candidate {candidate_id}; run make golden to see it")
    return 0


# --- the command line ----------------------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Propose golden cases from DEV failures.")
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--candidates-dir", type=Path, default=DEFAULT_CANDIDATES)
    parser.add_argument("--approve", metavar="ID", help="write the golden case of a proposal")
    parser.add_argument("--golden-id", metavar="NNN-name", help="the new golden case's id")
    parser.add_argument("--golden-dir", type=Path, default=GOLDEN_DIR)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if bool(args.approve) != bool(args.golden_id):
        parser.error("--approve and --golden-id go together")
    try:
        if args.approve:
            return approve(args.approve, args.golden_id, args.candidates_dir, args.golden_dir)
        return mine(args.results, args.candidates_dir)
    except Refusal as refusal:
        print(f"eval_mine: refused: {refusal}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
