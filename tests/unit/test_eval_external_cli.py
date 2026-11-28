"""`scripts/eval_external.py` end to end on a tiny fake dataset: no socket, no real FLEURS data.

The opener and the stream runner are injected; the fake dataset is three silent clips and three
sentences that are golden blood-pressure cases.
"""

import hashlib
import io
import json
import tarfile
import urllib.error
import wave
from email.message import Message
from pathlib import Path
from typing import Any

import pytest
from scripts.eval_external import BUSY_TRIES, main

REVISION = "c" * 40
BASE = f"https://huggingface.co/datasets/x/y/resolve/{REVISION}/data/hi_in"
SAID = {
    "a.wav": "बीपी एक सौ बीस बटा अस्सी है",
    "b.wav": "बीपी 120 बटा 80",
    "c.wav": "बीपी एक सौ बीस बटा अस्सी है",
}


def wav_bytes(seconds: float) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(16000)
        writer.writeframes(bytes(int(16000 * seconds) * 2))
    return buffer.getvalue()


def make_archive() -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for number, clip in enumerate(SAID, start=1):
            data = wav_bytes(number / 2)
            info = tarfile.TarInfo(f"test/{clip}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def make_tsv() -> bytes:
    rows = [
        f"{n}\t{clip}\t{text}\t{text}\ttok\t8000\tMALE\n"
        for n, (clip, text) in enumerate(SAID.items())
    ]
    return "".join(rows).encode("utf-8")


class World:
    """The fake dataset, its manifest on disk, and an opener that serves it and counts calls."""

    def __init__(self, tmp_path: Path) -> None:
        self.served = {f"{BASE}/audio/test.tar.gz": make_archive(), f"{BASE}/test.tsv": make_tsv()}
        files = [
            {
                "name": name,
                "url": f"{BASE}/{name}",
                "bytes": len(self.served[f"{BASE}/{name}"]),
                "sha256": hashlib.sha256(self.served[f"{BASE}/{name}"]).hexdigest(),
            }
            for name in ("audio/test.tar.gz", "test.tsv")
        ]
        manifest = {
            "dataset": "x/y",
            "config": "hi_in",
            "split": "test",
            "revision": REVISION,
            "license_note": "fake",
            "files": files,
            "clip_ids": sorted(SAID),
            "clip_count": len(SAID),
        }
        self.manifest = tmp_path / "manifest.json"
        self.manifest.write_text(json.dumps(manifest), encoding="utf-8")
        self.cache = tmp_path / "cache" / "fleurs"
        self.calls: list[str] = []
        self.offline = False

    def opener(self, url: str) -> io.BytesIO:
        self.calls.append(url)
        if self.offline:
            raise urllib.error.URLError("no route to host")
        return io.BytesIO(self.served[url])

    def args(self) -> list[str]:
        return ["--manifest", str(self.manifest), "--cache", str(self.cache)]

    def fetch(self) -> int:
        return main(["fetch", *self.args()], opener=self.opener)


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def test_fetch_downloads_verifies_extracts_and_skips_what_is_already_verified(world, capsys):
    assert world.fetch() == 0
    assert len(world.calls) == 2
    assert sorted(path.name for path in (world.cache / "test").iterdir()) == sorted(SAID)
    assert sorted(path.name for path in world.cache.iterdir()) == [
        "clips.txt",
        "test",
        "test.tar.gz",
        "test.tsv",
    ]
    assert world.cache.stat().st_mode & 0o777 == 0o700
    assert (world.cache / "clips.txt").read_text("utf-8").split() == sorted(SAID)
    capsys.readouterr()
    assert world.fetch() == 0
    assert len(world.calls) == 2  # nothing downloaded the second time
    assert "already verified" in capsys.readouterr().err


def test_fetch_replaces_a_cached_file_that_no_longer_matches(world):
    assert world.fetch() == 0
    archive = world.cache / "test.tar.gz"
    archive.write_bytes(archive.read_bytes()[:-1] + b"X")
    assert world.fetch() == 0
    assert (
        len(world.calls) == 3 and archive.read_bytes() == world.served[f"{BASE}/audio/test.tar.gz"]
    )


def test_fetch_refuses_a_download_that_differs_from_the_manifest(world, capsys):
    world.served[f"{BASE}/test.tsv"] = make_tsv() + b"x"
    assert world.fetch() == 1
    assert "test.tsv" in capsys.readouterr().err
    assert not (world.cache / "test.tsv").exists() and not (world.cache / "test.tsv.part").exists()


def test_fetch_offline_exits_2_with_a_clear_message(world, capsys):
    world.offline = True
    assert world.fetch() == 2
    err = capsys.readouterr().err
    assert "offline" in err and "no route to host" in err
    assert not list(world.cache.glob("*.part"))


def test_a_manifest_error_exits_1_for_both_commands(world, tmp_path, capsys):
    world.manifest.write_text('{"dataset": "x"}', encoding="utf-8")
    assert world.fetch() == 1 and "missing field" in capsys.readouterr().err
    assert main(["run", *world.args()]) == 1


# --- run -----------------------------------------------------------------------------------------


def heard(text: str, reason: str = "silence") -> dict[str, Any]:
    return {
        "ready": {"max_turn_s": 60},
        "turn_end": {"text": text, "reason": reason},
        "error": None,
    }


def runner_for(plan: dict[str, Any]) -> Any:
    def run(url: str, path: str, **_: Any) -> Any:
        outcome = plan[Path(path).name]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    return run


def run_main(
    world: World, plan: dict[str, Any], *extra: str, sleeps: list[float] | None = None
) -> int:
    waits = [] if sleeps is None else sleeps
    return main(
        ["run", *world.args(), *extra],
        runner=runner_for(plan),
        ready=lambda base: (True, "ok"),
        sleep=waits.append,
    )


def test_run_without_the_cache_exits_2_and_names_the_fetch_command(world, capsys):
    assert run_main(world, {}) == 2
    assert "make eval-external-fetch" in capsys.readouterr().err


def test_run_against_an_unreachable_stack_exits_2(world, capsys):
    assert world.fetch() == 0
    capsys.readouterr()

    def refused(base: str) -> tuple[bool, str]:
        raise ConnectionRefusedError("connection refused")

    assert main(["run", *world.args(), "--url", "http://stack.invalid"], ready=refused) == 2
    err = capsys.readouterr().err
    assert "cannot reach http://stack.invalid" in err and "connection refused" in err


def _readyz_answers(monkeypatch: pytest.MonkeyPatch, outcome: bytes | Exception) -> None:
    """Make the real ``stack.readyz`` see ``outcome`` for ``GET /readyz``, without any socket."""

    def urlopen(url: str, timeout: float | None = None) -> io.BytesIO:
        assert url.endswith("/readyz")
        if isinstance(outcome, Exception):
            raise outcome
        return io.BytesIO(outcome)

    monkeypatch.setattr("urllib.request.urlopen", urlopen)


def _http_503() -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        "http://stack.invalid/readyz", 503, "unavailable", Message(), None
    )


@pytest.mark.parametrize(
    ("answer", "needle"),
    [
        (b'{"ready": false, "components": {}}', "server not ready"),  # the stack, not ready
        (_http_503(), "server not ready: HTTP 503"),  # the stack, still starting
        (b"<html><body>Welcome to nginx</body></html>", "not like the stack"),  # not the stack
        (b"", "not like the stack"),  # a 200 with no body
        (b"\xff\xfe\x00", "not like the stack"),  # a 200 that is not even text
        (b'["not", "an", "object"]', "not like the stack"),  # JSON, but not the stack's object
    ],
)
def test_run_exits_2_whatever_answers_readyz_instead_of_the_stack(
    world, capsys, monkeypatch, answer, needle
):
    assert world.fetch() == 0
    capsys.readouterr()
    _readyz_answers(monkeypatch, answer)
    assert main(["run", *world.args(), "--url", "http://stack.invalid"]) == 2
    err = capsys.readouterr().err
    assert needle in err


def test_run_counts_scored_cut_and_failed_clips_separately(world, capsys):
    assert world.fetch() == 0
    capsys.readouterr()
    plan = {
        "a.wav": heard(SAID["a.wav"]),
        "b.wav": heard("", "no_speech"),
        "c.wav": heard("बीपी", "max_turn"),
    }
    assert run_main(world, plan) == 0
    out = capsys.readouterr().out
    assert "clips: 3 selected; 2 scored; 1 cut at the turn limit; 0 refused or failed" in out
    assert "empty hypothesis: 1 of 2 scored clips" in out
    assert "turn ends: max_turn 1, no_speech 1, silence 1" in out
    assert "cut at the turn limit: c.wav" in out
    for text in ("CC-BY-4.0", "CC BY-SA 4.0", "not ASHA speech", "not noisy field audio", REVISION):
        assert text in out
    assert "not comparable with the vendor's IITM or MUCS" in out
    assert "all scored clips" in out and "all clips, the cut ones included" in out
    assert "median" in out and "90th percentile" in out
    assert SAID["a.wav"] not in out  # the reference text is never printed


def test_run_reports_refused_clips_by_reason_and_never_scores_them_as_zero(world, capsys):
    assert world.fetch() == 0
    capsys.readouterr()
    busy = {"turn_end": None, "error": {"code": "busy"}}
    plan = {"a.wav": heard(SAID["a.wav"]), "b.wav": busy, "c.wav": OSError("connection reset")}
    sleeps: list[float] = []
    assert run_main(world, plan, sleeps=sleeps) == 0
    out = capsys.readouterr().out
    assert "clips: 3 selected; 1 scored; 0 cut at the turn limit; 2 refused or failed" in out
    assert "b.wav (busy)" in out and "c.wav (OSError: connection reset)" in out
    assert len(sleeps) == BUSY_TRIES - 1  # busy is retried a fixed number of times, then reported


def test_a_run_where_no_clip_is_scored_prints_n_a_not_a_perfect_score(world, capsys):
    assert world.fetch() == 0
    capsys.readouterr()
    busy = {"turn_end": None, "error": {"code": "busy"}}
    assert run_main(world, {clip: busy for clip in SAID}) == 0
    out = capsys.readouterr().out
    assert "clips: 3 selected; 0 scored; 0 cut at the turn limit; 3 refused or failed" in out
    assert "n/a" in out and "0.000" not in out
    assert "a.wav (busy)" in out and "c.wav (busy)" in out


def test_a_busy_server_that_frees_up_is_scored(world, capsys):
    assert world.fetch() == 0
    capsys.readouterr()
    answers = iter([{"turn_end": None, "error": {"code": "busy"}}, heard(SAID["a.wav"])])
    sleeps: list[float] = []
    code = main(
        ["run", *world.args(), "--limit", "1"],
        runner=lambda url, path, **_: next(answers),
        ready=lambda base: (True, "ok"),
        sleep=sleeps.append,
    )
    assert code == 0 and len(sleeps) == 1
    assert "clips: 1 selected; 1 scored" in capsys.readouterr().out


def test_run_limit_and_sample_select_clips_in_a_fixed_order(world, capsys):
    assert world.fetch() == 0
    seen: list[str] = []

    def runner(url: str, path: str, **_: Any) -> Any:
        seen.append(Path(path).name)
        return heard("")

    def ok(base: str) -> tuple[bool, str]:
        return True, "ok"

    assert main(["run", *world.args(), "--limit", "2"], runner=runner, ready=ok) == 0
    assert seen == ["a.wav", "b.wav"]
    seen.clear()
    assert (
        main(["run", *world.args(), "--sample", "2", "--seed", "5"], runner=runner, ready=ok) == 0
    )
    first = list(seen)
    seen.clear()
    assert (
        main(["run", *world.args(), "--sample", "2", "--seed", "5"], runner=runner, ready=ok) == 0
    )
    assert seen == first and len(first) == 2
    capsys.readouterr()
    with pytest.raises(SystemExit):
        main(["run", *world.args(), "--limit", "2", "--sample", "2"], runner=runner, ready=ok)


def test_run_exits_1_when_the_cached_tsv_no_longer_matches_the_manifest(world, capsys):
    assert world.fetch() == 0
    (world.cache / "test.tsv").write_bytes(make_tsv() + b"x")
    capsys.readouterr()
    assert run_main(world, {}) == 1
    assert "test.tsv" in capsys.readouterr().err
    assert not (world.cache / "test.tsv").exists()
