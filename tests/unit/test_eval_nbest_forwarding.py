"""The speech evaluation forwards the alternatives of a turn to the extract call, so it measures the
shipped path; a turn with none is asked exactly as before. No server and no network."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from scripts import eval_speech, wsflow
from scripts.evalkit import stack

BP_SAYING = "बीपी एक सौ बीस बटा अस्सी है"
ALTS = ("बीबी एक सौ बीस बटा अस्सी है", "बीपी एक सौ बीस बटा नब्बे है")


def turn(**fields: Any) -> dict[str, Any]:
    return {"ready": None, "partials": [], "finals": [], "error": None, "turn_end": fields}


# --- wsflow ------------------------------------------------------------------------------------


def test_the_alts_of_a_turn_end_are_read_as_a_list_of_strings() -> None:
    result = turn(t="turn_end", text="क", reason="silence", alts=["ख", "ग"])
    assert wsflow.turn_alts(result) == ["ख", "ग"]


@pytest.mark.parametrize(
    "result",
    [
        {"turn_end": None, "error": None},
        {"turn_end": {"t": "turn_end", "text": "क", "reason": "silence"}},
        {"turn_end": {"alts": None}},
        {"turn_end": {"alts": "ख"}},
        {"turn_end": {"alts": {"a": "ख"}}},
        {"turn_end": {"alts": []}},
        {},
    ],
)
def test_no_alts_is_an_empty_list(result: dict[str, Any]) -> None:
    assert wsflow.turn_alts(result) == []


def test_only_the_strings_of_the_alts_are_kept() -> None:
    assert wsflow.turn_alts({"turn_end": {"alts": ["ख", 3, None, "", "ग"]}}) == ["ख", "ग"]


def test_the_turn_end_message_still_carries_its_alts_whole_through_run_clip() -> None:
    out = {"ready": None, "partials": [], "finals": [], "turn_end": None, "error": None}
    wsflow._take(out, {"t": "turn_end", "text": "क", "reason": "silence", "alts": ["ख"]})
    assert out["turn_end"]["alts"] == ["ख"]


# --- the stack calls ---------------------------------------------------------------------------


def fake_answer(**fields: Any) -> dict[str, Any]:
    return {"record": {"bp": {"value": None, "uncertain": False}}, "red": [], **fields}


def test_extract_fields_sends_the_alternatives_when_there_are_some(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent: list[tuple[str, dict[str, Any]]] = []

    def post(url: str, body: dict[str, Any]) -> dict[str, Any]:
        sent.append((url, dict(body)))
        return fake_answer()

    monkeypatch.setattr(stack, "post_json", post)
    stack.extract_fields("http://x", BP_SAYING, "antenatal", alternatives=ALTS)
    assert sent == [
        (
            "http://x/api/extract",
            {"text": BP_SAYING, "visit_type": "antenatal", "alternatives": list(ALTS)},
        )
    ]


@pytest.mark.parametrize("alternatives", [(), [], None])
def test_extract_fields_without_alternatives_sends_the_same_body_as_before(
    monkeypatch: pytest.MonkeyPatch, alternatives: Any
) -> None:
    sent: list[dict[str, Any]] = []

    def post(url: str, body: dict[str, Any]) -> dict[str, Any]:
        sent.append(dict(body))
        return fake_answer()

    monkeypatch.setattr(stack, "post_json", post)
    stack.extract_fields("http://x", BP_SAYING, None, alternatives=alternatives)
    stack.extract_fields("http://x", BP_SAYING, None)
    assert sent == [{"text": BP_SAYING}, {"text": BP_SAYING}]


def test_an_empty_text_is_still_not_sent_even_with_alternatives(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(stack, "post_json", lambda url, body: pytest.fail("no call expected"))
    assert stack.extract_fields("http://x", "  ", None, alternatives=ALTS) == (
        None,
        False,
        frozenset(),
    )


def test_a_transcribed_file_carries_the_alts_of_its_turn(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result = turn(t="turn_end", text=BP_SAYING, reason="silence", alts=list(ALTS))
    monkeypatch.setattr(stack.wsflow, "run_clip", lambda ws, path: result)
    heard = stack.transcribe_file("ws://x", tmp_path / "a.wav")
    assert (heard.text, heard.failed, heard.alts) == (BP_SAYING, False, ALTS)


def test_a_server_that_sends_no_alts_gives_a_turn_with_none(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result = turn(t="turn_end", text=BP_SAYING, reason="silence")
    monkeypatch.setattr(stack.wsflow, "run_clip", lambda ws, path: result)
    heard = stack.transcribe_file("ws://x", tmp_path / "a.wav")
    assert tuple(heard) == (BP_SAYING, False, ())


def test_a_failed_stream_is_an_empty_failed_turn(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def broken(ws: str, path: str) -> dict[str, Any]:
        raise TimeoutError("no turn_end")

    monkeypatch.setattr(stack.wsflow, "run_clip", broken)
    heard = stack.transcribe_file("ws://x", tmp_path / "a.wav")
    assert tuple(heard) == ("", True, ())


# --- the benchmark -----------------------------------------------------------------------------


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[tuple[tuple[Any, ...], dict[str, Any]]]:
    """The calls the benchmark makes to ``extract_fields``; the rest of the stack is answered."""
    seen: list[tuple[tuple[Any, ...], dict[str, Any]]] = []

    def extract_fields(*args: Any, **kwargs: Any):
        seen.append((args, kwargs))
        return (120, 80), False, frozenset()

    monkeypatch.setattr(eval_speech, "readyz", lambda base: (True, "ready"))
    monkeypatch.setattr(eval_speech, "speak", lambda base, text: bytes(3200))
    monkeypatch.setattr(eval_speech, "extract_fields", extract_fields)
    return seen


def run_clean(capsys: pytest.CaptureFixture[str]) -> str:
    assert eval_speech.main(["--only", "clean", "--limit", "2"]) == 0
    return capsys.readouterr().out


def test_the_benchmark_forwards_the_alts_of_each_turn(
    monkeypatch: pytest.MonkeyPatch,
    calls: list[tuple[tuple[Any, ...], dict[str, Any]]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        eval_speech, "transcribe", lambda ws, pcm, workdir: stack.Heard(BP_SAYING, False, ALTS)
    )
    run_clean(capsys)
    assert len(calls) == 2
    for args, kwargs in calls:
        assert args[1] == BP_SAYING
        assert kwargs == {"alternatives": ALTS}


def test_a_turn_with_no_alts_is_asked_exactly_as_before(
    monkeypatch: pytest.MonkeyPatch,
    calls: list[tuple[tuple[Any, ...], dict[str, Any]]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        eval_speech, "transcribe", lambda ws, pcm, workdir: stack.Heard(BP_SAYING, False)
    )
    run_clean(capsys)
    assert len(calls) == 2 and all(len(args) == 3 and not kwargs for args, kwargs in calls)


def test_a_two_value_answer_of_the_old_transcribe_still_works(
    monkeypatch: pytest.MonkeyPatch,
    calls: list[tuple[tuple[Any, ...], dict[str, Any]]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(eval_speech, "transcribe", lambda ws, pcm, workdir: (BP_SAYING, False))
    out = run_clean(capsys)
    assert "speech-in, record-out benchmark" in out
    assert len(calls) == 2 and all(len(args) == 3 and not kwargs for args, kwargs in calls)


def test_the_report_is_the_same_with_and_without_alternatives(
    monkeypatch: pytest.MonkeyPatch,
    calls: list[tuple[tuple[Any, ...], dict[str, Any]]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(eval_speech, "transcribe", lambda ws, pcm, workdir: (BP_SAYING, False))
    plain = run_clean(capsys)
    monkeypatch.setattr(
        eval_speech, "transcribe", lambda ws, pcm, workdir: stack.Heard(BP_SAYING, False, ALTS)
    )
    assert run_clean(capsys) == plain


def test_a_failed_stream_is_still_counted(
    monkeypatch: pytest.MonkeyPatch,
    calls: list[tuple[tuple[Any, ...], dict[str, Any]]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(eval_speech, "transcribe", lambda ws, pcm, workdir: stack.Heard("", True))
    out = run_clean(capsys)
    assert "speech-stream errors (counted as empty transcripts): 2" in out
