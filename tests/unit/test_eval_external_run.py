"""`scripts/eval_external.py run` on the tiny fake dataset: the stack's answers, clip by clip.

The stream runner and the readiness probe are injected; the fake dataset comes from
``tests/support/fleurs_world.py``. No socket is opened.
"""

import http.client
import io
import urllib.error
from email.message import Message
from pathlib import Path
from typing import Any

import pytest
from scripts.eval_external import BUSY_TRIES, main
from tests.support.fleurs_world import REVISION, SAID, World, make_tsv


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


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
        # a service that does not speak HTTP at all (an SSH banner, an SMTP greeting)
        (http.client.BadStatusLine("SSH-2.0-OpenSSH_9.6"), "not like the stack (BadStatusLine"),
        (http.client.BadStatusLine("220 mail.example ESMTP"), "not like the stack (BadStatusLine"),
        # a /readyz body that ends before its Content-Length says it should
        (http.client.IncompleteRead(b'{"ready": tr', 40), "not like the stack (IncompleteRead"),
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


def test_what_a_foreign_server_sent_is_shown_escaped_on_one_line(world, capsys, monkeypatch):
    assert world.fetch() == 0
    capsys.readouterr()
    _readyz_answers(monkeypatch, http.client.BadStatusLine("SSH-2.0-OpenSSH_9.6\r\n\x1b[31m"))
    assert main(["run", *world.args(), "--url", "http://stack.invalid"]) == 2
    err = capsys.readouterr().err
    assert "SSH-2.0-OpenSSH_9.6" in err
    assert len(err.splitlines()) == 1 and "\r" not in err and "\x1b" not in err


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
