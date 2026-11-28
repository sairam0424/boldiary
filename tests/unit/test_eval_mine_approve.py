"""`scripts/eval_mine.py --approve`: the human's step, guarded by the golden loader's shape check."""

import json

import pytest
from scripts.eval_mine import main
from tests.support.golden import GOLDEN_DIR, _shape_failures
from tests.support.mine_fixtures import (
    TEXTS,
    build_workspace,
    mine,
    read_lines,
)


@pytest.fixture
def workspace(tmp_path):
    return build_workspace(tmp_path)


# --- --approve ---------------------------------------------------------------------------------


def _approve(ws, candidate, golden_id):
    return main(
        [
            *("--approve", candidate, "--golden-id", golden_id),
            *("--candidates-dir", str(ws["candidates"]), "--golden-dir", str(ws["golden"])),
        ]
    )


def test_approve_writes_a_golden_case_the_loader_accepts_and_marks_the_candidate(workspace):
    ws = workspace
    ws["golden"].mkdir()
    assert mine(ws) == 0
    assert _approve(ws, "1-missed", "301-bleeding-not-stopping-dev") == 0
    written = ws["golden"] / "301-bleeding-not-stopping-dev.json"
    case = json.loads(written.read_text(encoding="utf-8"))
    assert case["id"] == "301-bleeding-not-stopping-dev" and case["mode"] == "report"
    assert case["transcript"] == TEXTS["D1"] and case["red"] == ["ANC_BLEEDING"]
    assert _shape_failures({**case, "_stem": written.stem}) == []
    assert written.read_text(encoding="utf-8").endswith("\n")
    proposals = {p["id"]: p for p in read_lines(ws["candidates"] / "1.jsonl")}
    assert proposals["1-missed"]["status"] == "approved"
    assert proposals["1-missed"]["golden_id"] == "301-bleeding-not-stopping-dev"
    assert proposals["1-silent"]["status"] == "proposed"


def test_approve_refuses_a_golden_id_that_exists_and_changes_nothing(workspace, capsys):
    ws = workspace
    ws["golden"].mkdir()
    taken = ws["golden"] / "302-taken.json"
    taken.write_text("{}", encoding="utf-8")
    assert mine(ws) == 0
    capsys.readouterr()
    assert _approve(ws, "1-missed", "302-taken") == 2
    assert "exists" in capsys.readouterr().err
    assert taken.read_text(encoding="utf-8") == "{}"
    assert [p["status"] for p in read_lines(ws["candidates"] / "1.jsonl")] == ["proposed"] * 5


def test_approve_refuses_an_id_of_the_real_golden_folder(workspace, capsys):
    ws = workspace
    assert mine(ws) == 0
    capsys.readouterr()
    existing = sorted(p.stem for p in GOLDEN_DIR.glob("[0-9][0-9][0-9]-*.json"))[0]
    code = main(
        [
            "--approve",
            "1-missed",
            "--golden-id",
            existing,
            "--candidates-dir",
            str(ws["candidates"]),
        ]
    )
    assert code == 2 and "exists" in capsys.readouterr().err


def test_approve_refuses_a_candidate_that_does_not_exist_or_was_already_approved(workspace, capsys):
    ws = workspace
    ws["golden"].mkdir()
    assert mine(ws) == 0
    capsys.readouterr()
    assert _approve(ws, "9-missed", "303-nothing") == 2
    assert "candidate" in capsys.readouterr().err
    assert _approve(ws, "1-missed", "304-first") == 0
    assert _approve(ws, "1-missed", "305-second") == 2
    assert not (ws["golden"] / "305-second.json").exists()


@pytest.mark.parametrize(
    "bad", ["12-short", "abc-name", "401_name", "401-Upper", "401-", "../401-x"]
)
def test_approve_refuses_a_golden_id_that_does_not_fit_the_naming_rule(workspace, capsys, bad):
    ws = workspace
    ws["golden"].mkdir()
    assert mine(ws) == 0
    capsys.readouterr()
    assert _approve(ws, "1-missed", bad) == 2
    assert list(ws["golden"].iterdir()) == []


def test_approve_validates_the_schema_with_the_golden_loader(workspace, capsys):
    ws = workspace
    ws["golden"].mkdir()
    assert mine(ws) == 0
    capsys.readouterr()
    path = ws["candidates"] / "1.jsonl"
    rows = read_lines(path)
    rows[0]["golden"]["surprise"] = True  # a key no golden case may hold
    del rows[1]["golden"]["gloss"]  # a key every golden case must hold
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", "utf-8")
    assert _approve(ws, "1-missed", "306-bad-key") == 2
    assert "unknown keys" in capsys.readouterr().err
    assert _approve(ws, "1-false-alarm", "307-no-gloss") == 2
    assert "missing keys" in capsys.readouterr().err
    assert list(ws["golden"].iterdir()) == []
