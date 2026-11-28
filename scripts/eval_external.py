"""An external sanity set: the FLEURS Hindi test clips, fetched by script and never committed.

Usage:
    python scripts/eval_external.py fetch [--manifest FILE] [--cache DIR]
    python scripts/eval_external.py run [--url URL] [--limit N | --sample N] [--seed S]
                                        [--json PATH]

``fetch`` downloads the pinned archive and transcripts into a private cache under the home directory
(a ``.part`` file, then a rename, after a size and sha256 check) and extracts the clips safely.
``run`` streams every clip through ``/ws/stt`` of the running stack (the FLEURS files hold 32-bit
float samples, so each is converted to 16-bit PCM first) and prints the corpus WER and CER.
``--json PATH`` also writes the run in the shared result schema (counts and rates only: no clip id,
no transcript) and changes nothing that is printed.
Exit 0 whatever the numbers; 1 for a manifest or checksum error; 2 when the network, the stack or
the cache is not there, or when the document cannot be written. Nothing is started, stopped or
rebuilt; the stack is only spoken to.
"""

from __future__ import annotations

import argparse
import http.client
import struct
import sys
import time
import urllib.error
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from websockets.exceptions import WebSocketException

from scripts import real_clips, wsflow
from scripts.evalkit.audio import write_wav
from scripts.evalkit.external import (
    ARCHIVE_NAME,
    CACHE_PATH,
    MANIFEST_PATH,
    TSV_NAME,
    FileSpec,
    Manifest,
    ManifestError,
    Opener,
    choose_clips,
    download,
    ensure_private_dir,
    extract_clips,
    load_manifest,
    matches,
    open_url,
    parse_tsv,
    verify_or_discard,
)
from scripts.evalkit.external_audio import BYTES_PER_SECOND, read_pcm16
from scripts.evalkit.external_export import run_document
from scripts.evalkit.external_score import (
    FAILED,
    ClipRun,
    Row,
    build_rows,
    format_report,
    read_outcome,
)
from scripts.evalkit.results import write_json
from scripts.evalkit.stack import readyz

DEFAULT_URL = "http://localhost:3000"
DEFAULT_SEED = 20261128
BUSY_TRIES = 6  # another session may hold the stack: wait and try again a fixed number of times
BUSY_WAIT_S = 5.0
CLIP_TIMEOUT_S = 180.0
PROGRESS_EVERY = 25
FETCH_COMMAND = "make eval-external-fetch"
NETWORK_ERRORS = (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException)

Runner = Callable[..., Mapping[str, Any]]
Ready = Callable[[str], tuple[bool, str]]


def say(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


# --- fetch ---------------------------------------------------------------------------------------


def fetch_file(spec: FileSpec, target: Path, opener: Opener) -> None:
    if matches(target, spec):
        say(f"{spec.name}: already verified (sha256 {spec.sha256})")
        return
    if target.exists():
        say(f"{spec.name}: the cached file does not match the manifest; downloading again")
        target.unlink()
    say(f"{spec.name}: downloading {spec.bytes} bytes")
    download(spec, target, opener, say)
    say(f"{spec.name}: sha256 {spec.sha256} verified")


def extract_all(manifest: Manifest, cache: Path) -> None:
    clips, record = cache / "test", cache / "clips.txt"
    ensure_private_dir(clips)
    if record.is_file() and all((clips / clip).is_file() for clip in manifest.clip_ids):
        say(f"{len(manifest.clip_ids)} clips already extracted")
        return
    report = extract_clips(
        cache / Path(ARCHIVE_NAME).name, clips, allowed=frozenset(manifest.clip_ids)
    )
    if set(report.names) != set(manifest.clip_ids):
        raise ManifestError(
            f"the archive holds {len(report.names)} of the {len(manifest.clip_ids)} clips the "
            "manifest names"
        )
    record.write_text("\n".join(sorted(report.names)) + "\n", encoding="utf-8")
    say(f"extracted {len(report.names)} clips; skipped {len(report.rejected)} other members")
    for name, why in report.rejected[:5]:
        say(f"  skipped {name}: {why}")


def fetch(manifest: Manifest, cache: Path, opener: Opener) -> int:
    try:
        ensure_private_dir(cache)
        for spec in manifest.files:
            fetch_file(spec, cache / Path(spec.name).name, opener)
    except NETWORK_ERRORS as exc:
        say(f"cannot download (offline or the server is unreachable): {exc}")
        return 2
    except OSError as exc:
        say(f"cannot write to the cache {cache}: {exc}")
        return 2
    extract_all(manifest, cache)
    parse_tsv((cache / TSV_NAME).read_text(encoding="utf-8"), manifest.clip_ids)
    say(f"ready: {len(manifest.clip_ids)} clips and their transcripts are in {cache}")
    return 0


# --- run -----------------------------------------------------------------------------------------


def stream_clip(
    runner: Runner, ws: str, path: Path, work: Path, sleep: Callable[[float], None]
) -> tuple[ClipRun, float | None]:
    """One clip through the stack, and the turn limit the server announced (None if it did not).

    The clip is converted to 16-bit PCM in ``work`` first (wsflow reads only that), under the same
    file name, and the converted copy is removed again.
    """
    clip = path.name
    try:
        pcm = read_pcm16(path)
    except (OSError, ValueError, OverflowError, struct.error) as exc:
        return ClipRun(clip, None, FAILED, "", f"audio: {exc}"), None
    seconds, streamable = len(pcm) / BYTES_PER_SECOND, work / clip
    write_wav(streamable, pcm)
    try:
        for attempt in range(1, BUSY_TRIES + 1):
            try:
                result = runner(ws, str(streamable), timeout_s=CLIP_TIMEOUT_S)
            except (OSError, WebSocketException, ValueError, EOFError) as exc:
                return ClipRun(clip, seconds, FAILED, "", f"{type(exc).__name__}: {exc}"), None
            status, heard, reason = read_outcome(result)
            if status == FAILED and reason == "busy" and attempt < BUSY_TRIES:
                sleep(BUSY_WAIT_S)
                continue
            limit = (result.get("ready") or {}).get("max_turn_s")
            return ClipRun(clip, seconds, status, heard, reason), limit
        raise AssertionError("unreachable: the last attempt always returns")
    finally:
        streamable.unlink(missing_ok=True)


def run(
    manifest: Manifest,
    args: argparse.Namespace,
    runner: Runner,
    ready: Ready,
    sleep: Callable[[float], None],
) -> int:
    cache = Path(args.cache)
    ids = choose_clips(manifest.clip_ids, limit=args.limit, sample=args.sample, seed=args.seed)
    tsv = cache / Path(TSV_NAME).name
    if not tsv.is_file() or not all((cache / "test" / clip).is_file() for clip in ids):
        say(f"the FLEURS cache is missing or incomplete; fetch it first with: {FETCH_COMMAND}")
        return 2
    verify_or_discard(tsv, manifest.file(TSV_NAME))
    refs = parse_tsv(tsv.read_text(encoding="utf-8"), manifest.clip_ids)
    base = args.url.rstrip("/")
    try:
        is_ready, detail = ready(base)
    except OSError as exc:
        say(f"cannot reach {args.url}: {exc}")
        return 2
    except (ValueError, AttributeError, http.client.HTTPException) as exc:
        # readyz decodes the body as a JSON object: another server's page is not one; a service
        # that does not speak HTTP (an SSH banner) or cuts the body short raises HTTPException.
        # What another server sent is shown escaped (repr), never raw, on a single line.
        shown = f"{type(exc).__name__}: {str(exc)!r}"
        say(f"{args.url} answered /readyz, but not like the stack ({shown})")
        return 2
    if not is_ready:
        say(f"server not ready: {detail}")
        return 2
    started, ws, work = time.monotonic(), real_clips.ws_url(base), cache / "stream"
    ensure_private_dir(work)
    runs: list[ClipRun] = []
    limits: list[float] = []
    for done, clip in enumerate(ids, start=1):
        clip_run, limit = stream_clip(runner, ws, cache / "test" / clip, work, sleep)
        runs.append(clip_run)
        limits += [] if limit is None else [limit]
        if done % PROGRESS_EVERY == 0 or done == len(ids):
            say(f"[run] {done}/{len(ids)} clips")
    rows = build_rows(refs, runs, args.seed)
    print(format_report(manifest, args.url, limits[0] if limits else None, runs, rows))
    minutes, seconds = divmod(round(time.monotonic() - started), 60)
    say(f"run time: {minutes} min {seconds} s")
    if args.json:
        return write_document(Path(args.json), manifest, runs, rows, args.seed)
    return 0


def write_document(
    path: Path, manifest: Manifest, runs: Sequence[ClipRun], rows: Sequence[Row], seed: int
) -> int:
    """Write the run document to ``path`` (exit code 0), or say why that failed (exit code 2)."""
    try:
        write_json(path, run_document(manifest, runs, rows, seed=seed))
    except OSError as exc:
        say(f"cannot write {path}: {exc}")
        return 2
    return 0


# --- command line --------------------------------------------------------------------------------


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="FLEURS Hindi external sanity set.")
    commands = parser.add_subparsers(dest="command", required=True)
    fetch_parser = commands.add_parser("fetch", help="download, verify and extract the clips")
    run_parser = commands.add_parser("run", help="stream the clips through the running stack")
    for sub in (fetch_parser, run_parser):
        sub.add_argument("--manifest", default=str(MANIFEST_PATH))
        sub.add_argument("--cache", default=str(CACHE_PATH))
    run_parser.add_argument("--url", default=DEFAULT_URL)
    choice = run_parser.add_mutually_exclusive_group()
    choice.add_argument("--limit", type=_positive, default=None, metavar="N")
    choice.add_argument("--sample", type=_positive, default=None, metavar="N")
    run_parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    run_parser.add_argument(
        "--json", default=None, metavar="PATH", help="also write the run document"
    )
    return parser.parse_args(argv)


def main(
    argv: Sequence[str],
    *,
    opener: Opener = open_url,
    runner: Runner = wsflow.run_clip,
    ready: Ready = readyz,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    args = parse_args(argv)
    try:
        manifest = load_manifest(Path(args.manifest))
        if args.command == "fetch":
            return fetch(manifest, Path(args.cache), opener)
        return run(manifest, args, runner, ready, sleep)
    except ManifestError as exc:
        say(f"manifest or checksum error: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
