"""`--json PATH` on the three suite commands: additive, and the default stdout stays identical."""

import json
from pathlib import Path

import pytest
from scripts import eval_nlu, eval_numbers, eval_speech
from scripts.evalkit import results

BP_SAYING = "बीपी एक सौ बीस बटा अस्सी है"


def _read(path: Path) -> dict:
    doc = results.read_json(path)
    assert doc["schema"] == 1
    return doc


# --- the danger-sign command -----------------------------------------------------------------

_TINY_CASES = [
    {"id": "T001", "text": "हूँ अं हाँ", "visit_type": "antenatal", "target": "none", "mentions": []},
    {
        "id": "T002",
        "text": "खून नहीं रुक रहा",
        "visit_type": "antenatal",
        "target": "ANC_BLEEDING",
        "mentions": [{"sign": "ANC_BLEEDING", "status": "present"}],
    },
    {
        "id": "T003",
        "text": "बुखार नहीं है",
        "visit_type": "antenatal",
        "target": "ANC_FEVER",
        "mentions": [{"sign": "ANC_FEVER", "status": "absent"}],
    },
]


def _tiny_set(tmp_path, name="nlu-tiny.json", extra=None, cases=None):
    path = tmp_path / name
    body = {"version": 1, **(extra or {}), "cases": cases or _TINY_CASES}
    path.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
    return path


def test_the_nlu_default_output_is_the_same_with_and_without_the_flag(tmp_path, capsys):
    path = _tiny_set(tmp_path)
    assert eval_nlu.main(["--set", str(path)]) == 0
    plain = capsys.readouterr()
    target = tmp_path / "out" / "run.json"
    assert eval_nlu.main(["--set", str(path), "--json", str(target)]) == 0
    flagged = capsys.readouterr()
    assert flagged.out == plain.out and flagged.err == plain.err
    assert str(target) not in flagged.out


def test_the_nlu_flag_writes_a_valid_document_for_the_set(tmp_path, capsys):
    path = _tiny_set(tmp_path)
    target = tmp_path / "run.json"
    assert eval_nlu.main(["--set", str(path), "--json", str(target)]) == 0
    doc = _read(target)
    assert (doc["suite"], doc["set"], doc["sealed"]) == ("nlu", "tiny", False)
    ids = {m["id"] for m in doc["metrics"]}
    assert {"nlu.tiny.normal_false_alarm", "nlu.tiny.absent_false_alarm"} <= ids
    assert {(c["id"], c["klass"]) for c in doc["cases"] if c["id"] == "T001"} == {("T001", "ok")}
    assert doc["git_sha"] == "" or len(doc["git_sha"]) == 40
    assert doc["created"] == ""


def test_the_nlu_flag_works_with_a_family_and_quiet_failures(tmp_path, capsys):
    path = _tiny_set(tmp_path)
    target = tmp_path / "run.json"
    argv = ["--set", str(path), "--family", "maternal", "--quiet-failures"]
    assert eval_nlu.main(argv) == 0
    plain = capsys.readouterr().out
    assert eval_nlu.main([*argv, "--json", str(target)]) == 0
    assert capsys.readouterr().out == plain
    doc = _read(target)
    assert doc["family"] == "maternal"
    assert all(m["id"].startswith("nlu.tiny-maternal.") for m in doc["metrics"])


def test_a_sealed_set_json_holds_no_sentence_and_no_path(tmp_path, capsys):
    marker_cases = [{**_TINY_CASES[1], "id": "SEC-1", "text": "खून नहीं रुक रहा MARKERWORD"}]
    path = _tiny_set(tmp_path, name="nlu-sealed-tiny.json", cases=marker_cases)
    target = tmp_path / "sealed.json"
    assert eval_nlu.main(["--set", str(path), "--json", str(target), "--quiet-failures"]) == 0
    text = target.read_text(encoding="utf-8")
    doc = _read(target)
    assert doc["sealed"] is True and doc["set"] == "sealed" and "set_path" not in doc
    assert "MARKERWORD" not in text and "खून" not in text and str(path) not in text
    assert all(set(c) == {"id", "klass"} for c in doc["cases"])


def test_a_flag_set_in_the_file_marks_the_run_sealed(tmp_path, capsys):
    path = _tiny_set(tmp_path, name="private.json", extra={"sealed": True})
    target = tmp_path / "run.json"
    assert eval_nlu.main(["--set", str(path), "--json", str(target), "--quiet-failures"]) == 0
    assert _read(target)["sealed"] is True


def test_an_unwritable_json_path_is_exit_2_after_the_report(tmp_path, capsys):
    path = _tiny_set(tmp_path)
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    code = eval_nlu.main(["--set", str(path), "--json", str(blocker / "run.json")])
    captured = capsys.readouterr()
    assert code == 2 and "Table 1." in captured.out and "cannot write" in captured.err


# --- the number grid command -----------------------------------------------------------------


def test_the_numbers_default_output_is_the_same_with_and_without_the_flag(tmp_path, capsys):
    argv = ["--family", "weight", "--limit", "2", "--jobs", "1"]
    assert eval_numbers.main(argv) == 0
    plain = capsys.readouterr()
    target = tmp_path / "numbers.json"
    assert eval_numbers.main([*argv, "--json", str(target)]) == 0
    flagged = capsys.readouterr()
    assert flagged.out == plain.out
    assert "cannot" not in flagged.err


def test_the_numbers_flag_writes_a_valid_document_with_a_row_per_family_and_variant(tmp_path):
    target = tmp_path / "numbers.json"
    assert eval_numbers.main(["--family", "weight,age", "--limit", "2", "--json", str(target)]) == 0
    doc = _read(target)
    by_id = {m["id"]: m for m in doc["metrics"]}
    assert doc["suite"] == "numbers" and doc["set"] == "grid-sample-2"
    assert by_id["numbers.weight"]["n"] == 2 and by_id["numbers.control.age"]["n"] == 2
    assert any(i.startswith("numbers.weight.") for i in by_id)
    assert all(m["direction"] == "higher" for m in doc["metrics"])


def test_an_unwritable_numbers_json_path_is_exit_2(tmp_path, capsys):
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    argv = ["--family", "age", "--limit", "1", "--json", str(blocker / "n.json")]
    assert eval_numbers.main(argv) == 2
    assert "cannot write" in capsys.readouterr().err


# --- the speech command (a fake stack: no server, no network) --------------------------------


@pytest.fixture
def fake_stack(monkeypatch):
    """The four calls that reach the stack, answered from memory; nothing else is replaced."""
    monkeypatch.setattr(eval_speech, "readyz", lambda base: (True, "ready"))
    monkeypatch.setattr(eval_speech, "speak", lambda base, text: bytes(3200))
    monkeypatch.setattr(eval_speech, "transcribe", lambda ws, pcm, workdir: (BP_SAYING, False))
    monkeypatch.setattr(
        eval_speech,
        "extract_fields",
        lambda base, text, visit_type: ((120, 80), False, frozenset()),
    )


SPEECH_ARGV = ["--only", "text-only,clean,silence", "--limit", "3"]


def test_the_speech_default_output_is_the_same_with_and_without_the_flag(
    tmp_path, capsys, fake_stack
):
    assert eval_speech.main(SPEECH_ARGV) == 0
    plain = capsys.readouterr()
    target = tmp_path / "speech.json"
    assert eval_speech.main([*SPEECH_ARGV, "--json", str(target)]) == 0
    flagged = capsys.readouterr()
    assert flagged.out == plain.out and flagged.err == plain.err
    assert "speech-in, record-out benchmark" in flagged.out


def test_the_speech_flag_writes_a_valid_document_with_a_row_per_condition(
    tmp_path, capsys, fake_stack
):
    target = tmp_path / "speech.json"
    assert eval_speech.main([*SPEECH_ARGV, "--json", str(target)]) == 0
    doc = _read(target)
    ids = {m["id"] for m in doc["metrics"]}
    assert (doc["suite"], doc["corpus_size"], doc["seed"]) == ("speech", 3, 20261128)
    for condition in ("text_only", "clean", "silence"):
        assert f"speech.{condition}.wer" in ids and f"speech.{condition}.bp_exact" in ids
    assert "speech.clean.false_alarm" in ids  # the first three utterances hold no red sign
    assert "speech.clean.red_recall" not in ids


def test_an_unreachable_server_writes_no_json_and_exits_2(tmp_path, capsys):
    target = tmp_path / "speech.json"
    argv = ["--url", "http://127.0.0.1:9", "--limit", "1", "--json", str(target)]
    assert eval_speech.main(argv) == 2
    assert not target.exists()


def test_the_speech_entry_point_of_the_orchestrator_refuses_a_server_that_is_not_ready(
    monkeypatch,
):
    monkeypatch.setattr(eval_speech, "readyz", lambda base: (False, "HTTP 503"))
    with pytest.raises(RuntimeError, match="not ready"):
        eval_speech.speech_document("http://localhost:3000")


def test_the_speech_entry_point_returns_a_valid_document(fake_stack):
    doc = eval_speech.speech_document("http://localhost:3000", created="t0")
    results.validate(doc)
    assert doc["created"] == "t0" and doc["suite"] == "speech"
    assert doc["corpus_size"] >= 90
