"""Speech in, record out: measure the running stack with scripted synthetic speech and controls.

Usage: python scripts/eval_speech.py [--url URL] [--seed N] [--only A,B] [--limit N] [--json PATH]

For each scripted utterance and condition the app's own voice says the script (``POST /api/tts``),
the audio is degraded, streamed through ``/ws/stt`` and the transcript goes to
``POST /api/extract``. Two controls bracket the table: ``text-only`` (no audio, the extractor's
ceiling) and ``silence`` (the floor, which must fail). Exit 0 whatever the numbers; exit 1 when the
corpus is invalid; exit 2 when the server cannot be reached or is not ready. Only the running
stack is spoken to: nothing is started, stopped or rebuilt. `--json PATH` also writes the run in
the shared result schema and changes nothing that is printed.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import zlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import real_clips
from scripts.evalkit.audio import (
    SILENCE_SECONDS,
    add_white_noise,
    band_limit_phone,
    mix_competing,
    silence,
)
from scripts.evalkit.corpus import (
    CORPUS_PATH,
    CorpusError,
    Utterance,
    golden_expectations,
    load_corpus,
    read_golden,
)
from scripts.evalkit.metrics import Outcome, Summary, summarise
from scripts.evalkit.report import real_voice_line, render_report
from scripts.evalkit.results import write_json
from scripts.evalkit.speech_export import run_document
from scripts.evalkit.stack import (
    Heard,
    extract_fields,
    readyz,
    speak,
    transcribe,
    transcribe_file,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_URL = "http://localhost:3000"
DEFAULT_SEED = 20261128
NOISE_SNR_DB = {"noise20": 20.0, "noise10": 10.0, "noise5": 5.0}
BABBLE_SNR_DB = {"babble10": 10.0, "babble5": 5.0}
CONDITIONS = (
    *("clean", "noise20", "noise10", "noise5", "phone", "babble10", "babble5"),
    *("text-only", "silence", "real-voice"),
)


def condition_audio(name: str, clean: bytes, rival: bytes, noise_seed: int) -> bytes:
    """``clean`` degraded as condition ``name`` says (``rival`` is the competing voice)."""
    if name == "clean":
        return clean
    if name in NOISE_SNR_DB:
        return add_white_noise(clean, NOISE_SNR_DB[name], noise_seed)
    if name == "phone":
        return band_limit_phone(clean)
    if name in BABBLE_SNR_DB:
        return mix_competing(clean, rival, BABBLE_SNR_DB[name])
    if name == "silence":
        return silence(SILENCE_SECONDS)
    raise ValueError(f"no audio for condition {name!r}")


@dataclass(frozen=True)
class Bench:
    base: str
    seed: int
    corpus: Sequence[Utterance]  # the whole corpus: the competing voice is picked from it
    workdir: Path

    @property
    def ws(self) -> str:
        return real_clips.ws_url(self.base)


def _heard(bench: Bench, index: int, utterance: Utterance, name: str) -> Heard:
    """What the stack heard for one utterance in condition ``name``, and whether it failed."""
    if name == "text-only":
        return Heard(utterance.text, False)
    rival = b""
    if name in BABBLE_SNR_DB:  # a different sentence: half a corpus further on
        other = bench.corpus[(index + len(bench.corpus) // 2) % len(bench.corpus)]
        rival = speak(bench.base, other.text)
    noise_seed = zlib.crc32(f"{bench.seed}:{utterance.id}:{name}".encode())
    pcm = condition_audio(name, speak(bench.base, utterance.text), rival, noise_seed)
    return transcribe(bench.ws, pcm, bench.workdir)


def _extract(base: str, heard: Sequence[Any], visit_type: str | None) -> Any:
    """The fields of one heard text. The other hypotheses of its turn (the third value of a heard
    turn, when there is one) go to the extract call only when there are any, so a turn with none is
    asked exactly as it always was."""
    text = heard[0]
    alternatives = heard[2] if len(heard) > 2 else ()
    if alternatives:
        return extract_fields(base, text, visit_type, alternatives=alternatives)
    return extract_fields(base, text, visit_type)


def _tally(
    bench: Bench, utterances: Sequence[Utterance], heard: Sequence[Sequence[Any]]
) -> tuple[Summary, int]:
    outcomes = []
    for utterance, one in zip(utterances, heard, strict=True):
        bp, uncertain, red = _extract(bench.base, one, utterance.visit_type)
        outcomes.append(
            Outcome(utterance.text, one[0], utterance.bp, utterance.red, bp, uncertain, red)
        )
    return summarise(outcomes, bench.seed), sum(one[1] for one in heard)


def run_condition(bench: Bench, name: str, utterances: Sequence[Utterance]) -> tuple[Summary, int]:
    """The tally of condition ``name`` over ``utterances`` and how many streams failed."""
    print(f"[{name}] {len(utterances)} utterances", file=sys.stderr, flush=True)
    heard = [_heard(bench, i, u, name) for i, u in enumerate(utterances)]
    return _tally(bench, utterances, heard)


# --- real recordings -----------------------------------------------------------------------------


@dataclass(frozen=True)
class RealClip:
    utterance: Utterance  # the manifest ref, with the expectations of its golden case
    path: Path


def real_voice_clips(
    manifest: Sequence[Mapping[str, Any]], root: Path
) -> tuple[list[RealClip], int, list[tuple[str, str]]]:
    """The recorded clips that can be measured, the manifest size, and (id, problem) of the rest."""
    clips: list[RealClip] = []
    skipped: list[tuple[str, str]] = []
    for entry in manifest:
        path = root / entry["file"]
        problem = real_clips.clip_problem(path)
        if problem == "missing":
            continue
        if problem is not None:
            skipped.append((entry["id"], problem))
            continue
        case = read_golden(entry["golden"])
        bp, red = golden_expectations(case)
        spoken = Utterance(entry["id"], entry["ref"], case.get("visit_type"), bp, red)
        clips.append(RealClip(spoken, path))
    return clips, len(manifest), skipped


def run_real_voice(bench: Bench, clips: Sequence[RealClip]) -> tuple[Summary, int]:
    """The tally of the recorded clips, streamed as they are (no TTS, no added condition)."""
    print(f"[real-voice] {len(clips)} clips", file=sys.stderr, flush=True)
    heard = [transcribe_file(bench.ws, clip.path) for clip in clips]
    return _tally(bench, [clip.utterance for clip in clips], heard)


# --- command line --------------------------------------------------------------------------------


def _conditions(text: str) -> list[str]:
    names = [part.strip() for part in text.split(",") if part.strip()]
    unknown = [name for name in names if name not in CONDITIONS]
    if unknown or not names:
        raise argparse.ArgumentTypeError(f"unknown condition {unknown}; choose from {CONDITIONS}")
    return names


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Speech-in, record-out benchmark with controls.")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--only", type=_conditions, default=None, metavar="CONDITION[,..]")
    parser.add_argument("--limit", type=_positive, default=None, metavar="N")
    parser.add_argument("--json", default=None, metavar="PATH", help="also write the run document")
    return parser.parse_args(argv)


def _run(
    bench: Bench, name: str, used: Sequence[Utterance], clips: Sequence[RealClip]
) -> tuple[Summary, int]:
    if name == "real-voice":
        return run_real_voice(bench, clips)
    return run_condition(bench, name, used)


@dataclass(frozen=True)
class BenchmarkRun:
    """The tallies of one benchmark run, before they are rendered or exported."""

    rows: list[tuple[str, Summary]]
    stream_errors: int
    corpus_size: int
    real_line: str


def run_rows(base: str, args: argparse.Namespace, corpus: Sequence[Utterance]) -> BenchmarkRun:
    """Every wanted condition in table order, tallied."""
    manifest = json.loads((ROOT / "fixtures" / "real" / "manifest.json").read_text("utf-8"))
    clips, total, skipped = real_voice_clips(manifest["clips"], ROOT)
    chosen = [name for name in CONDITIONS if args.only is None or name in args.only]
    wanted = [name for name in chosen if name != "real-voice" or clips]  # no clips, no row
    used = list(corpus[: args.limit])
    with tempfile.TemporaryDirectory(prefix="bd-eval-") as workdir:
        bench = Bench(base, args.seed, corpus, Path(workdir))
        results = [(name, *_run(bench, name, used, clips)) for name in wanted]
    return BenchmarkRun(
        rows=[(name, summary) for name, summary, _ in results],
        stream_errors=sum(failed for _, _, failed in results),
        corpus_size=len(used),
        real_line=real_voice_line(len(clips), total, skipped),
    )


def render_run(args: argparse.Namespace, run: BenchmarkRun) -> str:
    """The report text of a tallied run."""
    return render_report(
        url=args.url,
        seed=args.seed,
        corpus_size=run.corpus_size,
        rows=run.rows,
        real_line=run.real_line,
        stream_errors=run.stream_errors,
    )


def run_benchmark(base: str, args: argparse.Namespace, corpus: Sequence[Utterance]) -> str:
    """Every wanted condition in table order, rendered as the report text."""
    return render_run(args, run_rows(base, args, corpus))


def export_document(run: BenchmarkRun, seed: int, created: str = "") -> dict[str, Any]:
    """The run document of a tallied run (see scripts/evalkit/speech_export.py)."""
    return run_document(
        run.rows,
        corpus_size=run.corpus_size,
        seed=seed,
        stream_errors=run.stream_errors,
        created=created,
    )


def speech_document(
    url: str, created: str = "", *, seed: int = DEFAULT_SEED, corpus_path: Path = CORPUS_PATH
) -> dict[str, Any]:
    """Run the whole benchmark against `url` and return its run document (the orchestrator's
    entry point); raises when the corpus is invalid or the server cannot be reached or is not
    ready."""
    corpus = load_corpus(corpus_path)
    base = url.rstrip("/")
    ready, detail = readyz(base)
    if not ready:
        raise RuntimeError(f"server not ready: {detail}")
    args = argparse.Namespace(url=url, seed=seed, only=None, limit=None)
    return export_document(run_rows(base, args, corpus), seed, created)


def main(argv: Sequence[str], *, corpus_path: Path = CORPUS_PATH) -> int:
    args = parse_args(argv)
    try:
        corpus = load_corpus(corpus_path)
    except CorpusError as exc:
        print(f"invalid corpus: {exc}", file=sys.stderr)
        return 1
    base = args.url.rstrip("/")
    try:
        ready, detail = readyz(base)
        if not ready:
            print(f"server not ready: {detail}", file=sys.stderr)
            return 2
        run = run_rows(base, args, corpus)
        print(render_run(args, run))
    except OSError as exc:
        print(f"cannot reach {args.url}: {exc}", file=sys.stderr)
        return 2
    if args.json:
        try:
            write_json(Path(args.json), export_document(run, args.seed))
        except OSError as exc:
            print(f"cannot write {args.json}: {exc}", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
