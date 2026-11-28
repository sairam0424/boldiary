"""The eval engine's one command: run the suites, write one JSON, print one page (make eval).

Usage: python scripts/eval.py [--suites nlu,numbers[,speech]] [--nlu-set PATH ...] [--out PATH]
                              [--created TEXT] [--jobs N] [--url URL]
       python scripts/eval.py --sealed PATH

By default it runs the danger-sign scorer once per set (the DEV set, then the frozen held-out
set) and the number and date grid, and writes eval/results/latest.json: one merged document that
holds every run in the shared schema (scripts/evalkit/results.py). The speech suite needs the live
stack and is opt in (`--suites nlu,numbers,speech`, make eval-full). The commit comes from
`git rev-parse HEAD` and the time only from `--created` (default empty), so a run of the same tree
writes the same bytes.

Exit 0 whatever the numbers (a miss is a finding); exit 2 when a requested suite cannot run, in
which case the document is still written with `partial: true` and the gate and `--accept` refuse
it. `--sealed PATH` scores one sealed set and prints aggregate rates only: no sentence, no case id,
no sign code, no path; it writes nothing. The engine measures; it never tunes a case, a lexicon
or a threshold.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.eval_gate import cell
from scripts.evalkit import results, runinfo

ROOT = Path(__file__).resolve().parents[1]
SUITES = ("nlu", "numbers", "speech")
DEFAULT_SUITES = ("nlu", "numbers")
DEFAULT_NLU_SETS = (
    ROOT / "fixtures" / "eval" / "nlu-dev.json",
    ROOT / "fixtures" / "eval" / "nlu-heldout.json",
)
DEFAULT_OUT = ROOT / "eval" / "results" / "latest.json"
DEFAULT_URL = "http://localhost:3000"
NLU_HEADLINE = (
    *("red_present_strict", "check_present_strict", "red_present_as_check"),
    *("absent_false_alarm", "normal_false_alarm", "past_silent", "hypothetical_silent"),
)
SPEECH_HEADLINE = (("clean", "noise10", "text_only"), ("wer", "bp_exact", "red_recall"))
_PER_SIGN = (".sign.", ".flip.")  # rows that name a sign: never printed for a sealed set


@dataclass(frozen=True)
class Runners:
    """How each suite is run; the real ones import their suite on first use."""

    nlu: Callable[[Path, bool], dict[str, Any]]  # a set file, scored as sealed? -> a run document
    numbers: Callable[[int | None], dict[str, Any]]  # worker processes -> a run document
    speech: Callable[[str], dict[str, Any]]  # the stack's URL -> a run document


def _run_nlu(path: Path, sealed: bool) -> dict[str, Any]:
    from scripts import eval_nlu
    from scripts.evalkit.nlu_export import run_document

    data, cases, levels = eval_nlu.load_set(path)
    marked = {**data, "sealed": True} if sealed else data  # `--sealed` forces the sealed rule
    return run_document(eval_nlu.score_loaded(cases, levels, None), path, marked, None)


def _run_numbers(jobs: int | None) -> dict[str, Any]:
    from scripts import eval_numbers
    from scripts.evalkit.numbers_grid import FAMILIES

    return eval_numbers.run_document(eval_numbers.Options(FAMILIES, None, jobs))


def _run_speech(url: str) -> dict[str, Any]:
    from scripts import eval_speech

    return eval_speech.speech_document(url)


def default_runners() -> Runners:
    return Runners(nlu=_run_nlu, numbers=_run_numbers, speech=_run_speech)


# --- running -------------------------------------------------------------------------------------


def _label(path: Path) -> str:
    return path.stem.removeprefix("nlu-")


def _tasks(args: argparse.Namespace, runners: Runners) -> list[tuple[str, str, Callable[[], Any]]]:
    tasks: list[tuple[str, str, Callable[[], Any]]] = []
    if "nlu" in args.suites:
        sets = args.nlu_sets or DEFAULT_NLU_SETS
        tasks += [("nlu", _label(path), partial(runners.nlu, path, False)) for path in sets]
    if "numbers" in args.suites:
        tasks.append(("numbers", "grid", partial(runners.numbers, args.jobs)))
    if "speech" in args.suites:
        tasks.append(("speech", "speech-corpus", partial(runners.speech, args.url)))
    return tasks


def run_suites(
    args: argparse.Namespace, runners: Runners, sha: str
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Every requested run, stamped with `sha` and `--created`, and the suites that failed."""
    runs: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    for suite, set_name, call in _tasks(args, runners):
        try:
            doc = {**call(), "git_sha": sha, "created": args.created}
            results.validate(doc)
        except Exception as error:
            reason = f"{type(error).__name__}: {error}"
            failed.append({"suite": suite, "set": set_name, "reason": reason})
        else:
            runs.append(doc)
    return runs, failed


# --- printing ------------------------------------------------------------------------------------


def headline(run: dict[str, Any]) -> list[dict[str, Any]]:
    """The few metrics of a run worth a line on the summary page."""
    metrics = run["metrics"]
    if run["suite"] == "nlu":
        return [m for m in metrics if m["id"].split(".", 2)[2] in NLU_HEADLINE]
    if run["suite"] == "numbers":  # the family rows, not the phrasing rows under them
        return [m for m in metrics if m["id"].count(".") == (2 if ".control." in m["id"] else 1)]
    conditions, names = SPEECH_HEADLINE
    parts = [(m, m["id"].split(".", 2)) for m in metrics]
    return [m for m, (_, condition, name) in parts if condition in conditions and name in names]


def _rows(metrics: Sequence[dict[str, Any]]) -> list[str]:
    width = max((len(m["id"]) for m in metrics), default=0)
    return [f"  {m['id'].ljust(width)}  {cell(m)}" for m in metrics]


def summary_lines(doc: dict[str, Any], out: Path) -> list[str]:
    state = "PARTIAL, a requested suite failed" if doc["partial"] else "complete"
    lines = [f"BolDiary eval: {state}; git {doc['git_sha'][:8] or 'unknown'}", f"written: {out}"]
    for run in doc["runs"]:
        counts = f"{len(run['metrics'])} metrics, {len(run['failures'])} failures"
        lines += ["", f"{run['suite']} {run['set']}: {counts}", *_rows(headline(run))]
    for item in doc["failed"]:
        lines += ["", f"FAILED {item['suite']} ({item['set']}): {item['reason']}"]
    return lines


def sealed_lines(doc: dict[str, Any]) -> list[str]:
    """Aggregate rates only: no case id, no sentence, no per-sign row, no path."""
    kept = [m for m in doc["metrics"] if not any(part in m["id"] for part in _PER_SIGN)]
    return ["BolDiary sealed set: aggregate rates only, K of N with a 95% interval", *_rows(kept)]


# --- the command line ----------------------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the eval suites and write one JSON.")
    parser.add_argument("--suites", default=",".join(DEFAULT_SUITES), help=f"any of {SUITES}")
    parser.add_argument("--nlu-set", dest="nlu_sets", action="append", type=Path, metavar="PATH")
    parser.add_argument(
        "--sealed", type=Path, metavar="PATH", help="score a sealed set, print rates"
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--created", default="", help="a timestamp to record (default: empty)")
    parser.add_argument("--jobs", type=int, help="worker processes for the number grid")
    parser.add_argument("--url", default=DEFAULT_URL, help="the live stack, for the speech suite")
    return parser


def _sealed(path: Path, runners: Runners) -> int:
    """Score one sealed set; every message here is free of sentences and ids on purpose."""
    try:
        doc = runners.nlu(path, True)
        results.validate(doc)
    except Exception as error:
        print(f"eval: cannot score the sealed set ({type(error).__name__})", file=sys.stderr)
        return 2
    print("\n".join(sealed_lines(doc)))
    return 0


def main(
    argv: Sequence[str] | None = None,
    *,
    runners: Runners | None = None,
    git_sha: Callable[[], str] = runinfo.git_sha,
) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    args.suites = tuple(name for name in args.suites.split(",") if name)
    unknown = [name for name in args.suites if name not in SUITES]
    if unknown or not args.suites:
        parser.error(f"unknown suite {unknown or args.suites!r}; choose from {', '.join(SUITES)}")
    runners = runners or default_runners()
    if args.sealed is not None:
        return _sealed(args.sealed, runners)
    sha = git_sha()
    runs, failed = run_suites(args, runners, sha)
    doc = results.merged_document(git_sha=sha, created=args.created, runs=runs, failed=failed)
    try:
        results.write_json(args.out, doc)
    except (OSError, results.SchemaError) as error:
        print(f"eval: cannot write {args.out}: {error}", file=sys.stderr)
        return 2
    print("\n".join(summary_lines(doc, args.out)))
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
