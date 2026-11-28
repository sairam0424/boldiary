"""The sha256 pin of the sealed set is read: a file with the pinned name must be the pinned file.

Every file here is synthetic (a made-up set in a temporary folder and a pin written for it); the
real sealed set and its real pin are never opened.
"""

import hashlib
import json
from pathlib import Path

import pytest
from scripts import eval_docs, eval_nlu
from scripts.eval import main as eval_main
from scripts.evalkit import results
from scripts.evalkit.pin import SealedPinError, check_if_pinned, check_set, read_pin

MARKER = "PLACEHOLDERWORD"
NAME = "nlu-sealed-synthetic-v9.json"
SHA = "0123456789abcdef0123456789abcdef01234567"


def _cases(count=2):
    return [
        {
            "id": f"PIN-{i:03d}",
            "text": f"alpha {MARKER} {i}",
            "visit_type": "antenatal",
            "target": "none",
            "mentions": [],
        }
        for i in range(count)
    ]


def _set_file(folder: Path, name=NAME, count=2) -> Path:
    path = folder / name
    path.write_text(json.dumps({"version": 1, "cases": _cases(count)}), encoding="utf-8")
    return path


def _pin_file(folder: Path, set_path: Path, cases=2, name=None, digest=None) -> Path:
    digest = digest or hashlib.sha256(set_path.read_bytes()).hexdigest()
    pin = folder / "pin.sha256"
    pin.write_text(
        f"{digest}  {name or set_path.name}\ncases: {cases}\nlocation: elsewhere\nrule: scored once\n",
        encoding="utf-8",
    )
    return pin


@pytest.fixture
def pinned(tmp_path):
    """A synthetic sealed set, a pin written for it and the module constant pointed at that pin."""
    folder = tmp_path / "vault"
    folder.mkdir()
    path = _set_file(folder)
    return path, _pin_file(tmp_path, path)


@pytest.fixture
def pointed_at(pinned, monkeypatch):
    monkeypatch.setattr(eval_nlu, "PIN_FILE", pinned[1])
    return pinned[0]


def _tamper(path: Path) -> None:
    body = json.loads(path.read_text(encoding="utf-8"))
    body["cases"][0]["text"] += " changed"
    path.write_text(json.dumps(body), encoding="utf-8")


# --- reading and checking ------------------------------------------------------------------------


def test_the_pin_file_is_read_as_sha256sum_text_with_a_case_count(pinned):
    path, pin_file = pinned
    pin = read_pin(pin_file)
    assert pin.name == NAME and pin.cases == 2
    assert pin.digest == hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_committed_pin_file_parses_without_opening_the_set():
    from scripts.evalkit.pin import PIN_FILE

    pin = read_pin(PIN_FILE)
    assert pin.name == "nlu-sealed-v1.json" and len(pin.digest) == 64 and pin.cases == 324


def test_a_matching_file_passes_and_the_note_holds_a_digest_and_a_count_only(pinned):
    path, pin_file = pinned
    note = check_set(path, read_pin(pin_file))
    assert note.startswith("sha256 ") and "2 cases" in note
    assert MARKER not in note and NAME not in note


def test_a_changed_file_is_refused_with_a_clear_message_and_no_sentence(pinned):
    path, pin_file = pinned
    _tamper(path)
    with pytest.raises(SealedPinError) as caught:
        check_set(path, read_pin(pin_file))
    message = str(caught.value)
    assert "does not match the pin" in message and "sha256" in message
    assert MARKER not in message and "PIN-000" not in message


def test_a_file_with_the_right_digest_but_another_case_count_is_refused(tmp_path):
    path = _set_file(tmp_path, count=3)
    pin = read_pin(_pin_file(tmp_path, path, cases=324))
    with pytest.raises(SealedPinError, match="3 cases, the pin says 324"):
        check_set(path, pin)


def test_a_file_that_is_not_a_case_set_is_refused_not_crashed(tmp_path):
    path = tmp_path / NAME
    path.write_text("not json at all", encoding="utf-8")
    pin = read_pin(_pin_file(tmp_path, path, cases=2))
    with pytest.raises(SealedPinError, match="not a case set"):
        check_set(path, pin)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "no digest here\ncases: 3\n",
        "abc  name.json\ncases: 3\n",
        "0" * 64 + "  x.json\ncases: many\n",
    ],
)
def test_an_unusable_pin_file_is_refused(tmp_path, text):
    pin_file = tmp_path / "pin.sha256"
    pin_file.write_text(text, encoding="utf-8")
    with pytest.raises(SealedPinError):
        read_pin(pin_file)


def test_a_missing_pin_file_is_refused_when_the_check_is_asked_for(tmp_path):
    with pytest.raises(SealedPinError, match="cannot read the pin"):
        read_pin(tmp_path / "nothing.sha256")


# --- the scoring path: a file with the pinned name must be the pinned file -------------------------


def test_load_set_accepts_the_pinned_file(pointed_at):
    data, cases, _ = eval_nlu.load_set(pointed_at)
    assert len(cases) == 2 and data["version"] == 1


def test_load_set_refuses_a_changed_file_with_the_pinned_name(pointed_at):
    _tamper(pointed_at)
    with pytest.raises(SealedPinError):
        eval_nlu.load_set(pointed_at)


def test_load_set_does_not_check_a_file_whose_name_is_not_pinned(pointed_at, tmp_path):
    other = _set_file(tmp_path, name="nlu-sealed-other.json", count=5)
    assert len(eval_nlu.load_set(other)[1]) == 5


def test_load_set_does_not_need_a_pin_file_for_an_unpinned_name(monkeypatch, tmp_path):
    monkeypatch.setattr(eval_nlu, "PIN_FILE", tmp_path / "nothing.sha256")
    other = _set_file(tmp_path, name="nlu-sealed-other.json")
    assert len(eval_nlu.load_set(other)[1]) == 2


def test_check_if_pinned_says_nothing_for_an_unpinned_name(pinned, tmp_path):
    other = _set_file(tmp_path, name="nlu-dev.json")
    assert check_if_pinned(other, pinned[1]) is None
    assert check_if_pinned(pinned[0], pinned[1]) is not None


def test_eval_nlu_prints_the_pin_note_for_a_pinned_sealed_set(pointed_at, capsys):
    assert eval_nlu.main(["--set", str(pointed_at)]) == 0
    shown = capsys.readouterr()
    assert "pin: sha256 " in shown.out and "2 cases" in shown.out
    for forbidden in (MARKER, "PIN-000", str(pointed_at)):
        assert forbidden not in shown.out + shown.err


def test_eval_nlu_refuses_a_changed_pinned_set_and_scores_nothing(pointed_at, capsys):
    _tamper(pointed_at)
    assert eval_nlu.main(["--set", str(pointed_at)]) == 2
    shown = capsys.readouterr()
    assert shown.out == "" and "refusing" in shown.err and "does not match the pin" in shown.err
    for forbidden in (MARKER, "PIN-000", str(pointed_at)):
        assert forbidden not in shown.err


def test_the_sealed_command_of_the_orchestrator_refuses_a_changed_pinned_set(pointed_at, capsys):
    _tamper(pointed_at)
    assert eval_main(["--sealed", str(pointed_at)], git_sha=lambda: SHA) == 2
    shown = capsys.readouterr()
    assert "cannot score the sealed set" in shown.err and MARKER not in shown.out + shown.err


def test_the_sealed_command_of_the_orchestrator_scores_the_pinned_set(pointed_at, capsys):
    assert eval_main(["--sealed", str(pointed_at)], git_sha=lambda: SHA) == 0
    assert "aggregate rates only" in capsys.readouterr().out


# --- the snapshot step ---------------------------------------------------------------------------


def _sealed_run(tmp_path) -> Path:
    from scripts.evalkit.results import rate_metric, run_document

    run = run_document(
        suite="nlu",
        set_name="sealed",
        git_sha="a" * 40,
        created="",
        metrics=[rate_metric("nlu.sealed.red_present_strict", "red", 3, 4, "higher")],
        failures=[],
        sealed=True,
    )
    path = tmp_path / "sealed-run.json"
    results.write_json(path, run)
    return path


def _snapshot(tmp_path, pin_file, set_path, out=None):
    argv = [
        "snapshot",
        "--sealed",
        str(_sealed_run(tmp_path)),
        "--out",
        str(out or tmp_path / "s.json"),
    ]
    return [*argv, "--sealed-set", str(set_path), "--pin", str(pin_file)]


def test_the_snapshot_accepts_the_pinned_sealed_set(pinned, tmp_path, capsys):
    path, pin_file = pinned
    out = tmp_path / "snap.json"
    assert eval_docs.main(_snapshot(tmp_path, pin_file, path, out)) == 0
    assert out.exists() and "sha256" in capsys.readouterr().out


def test_the_snapshot_refuses_a_changed_sealed_set_and_writes_nothing(pinned, tmp_path, capsys):
    path, pin_file = pinned
    _tamper(path)
    out = tmp_path / "snap.json"
    assert eval_docs.main(_snapshot(tmp_path, pin_file, path, out)) == 2
    shown = capsys.readouterr()
    assert not out.exists()
    assert "does not match the pin" in shown.err and MARKER not in shown.out + shown.err


def test_the_snapshot_refuses_a_sealed_set_when_the_pin_cannot_be_read(pinned, tmp_path, capsys):
    path, _ = pinned
    out = tmp_path / "snap.json"
    assert eval_docs.main(_snapshot(tmp_path, tmp_path / "nothing.sha256", path, out)) == 2
    assert not out.exists() and "cannot read the pin" in capsys.readouterr().err


def test_the_snapshot_without_the_option_behaves_as_before(tmp_path, capsys):
    out = tmp_path / "snap.json"
    argv = ["snapshot", "--sealed", str(_sealed_run(tmp_path)), "--out", str(out)]
    assert eval_docs.main(argv) == 0 and out.exists()
