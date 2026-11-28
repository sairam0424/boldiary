"""Failure mining: one proposal per class from a DEV run, and sealed or held-out input refused."""

import json

import pytest
from scripts.eval_mine import main
from scripts.evalkit import results
from tests.support.golden import GOLDEN_DIR
from tests.support.mine_fixtures import (
    DEV_CASES,
    TEXTS,
    build_workspace,
    dev_file,
    dev_run,
    mine,
    read_lines,
    results_file,
)


@pytest.fixture
def workspace(tmp_path):
    return build_workspace(tmp_path)


# --- mining ------------------------------------------------------------------------------------


def test_one_proposal_per_failure_class_with_up_to_three_example_ids(workspace, capsys):
    assert mine(workspace) == 0
    written = workspace["candidates"] / "1.jsonl"
    proposals = read_lines(written)
    assert [p["klass"] for p in proposals] == [
        "missed",
        "false-alarm",
        "normal-false-alarm",
        "over-alarm",
        "silent",
    ]
    missed = proposals[0]
    assert missed["examples"] == ["D1", "D2", "D3"]  # five failed, three shown
    assert missed["count"] == 5 and missed["status"] == "proposed"
    assert missed["id"] == "1-missed" and missed["source"] == {"set": "dev", "case": "D1"}
    assert str(written) in capsys.readouterr().out


def test_the_golden_skeleton_is_the_dev_case_with_the_expectation_of_its_mentions(workspace):
    assert mine(workspace) == 0
    by_class = {p["klass"]: p["golden"] for p in read_lines(workspace["candidates"] / "1.jsonl")}
    missed = by_class["missed"]
    assert missed["mode"] == "report" and missed["visit_type"] == "antenatal"
    assert missed["transcript"] == TEXTS["D1"] and missed["red"] == ["ANC_BLEEDING"]
    assert "check" not in missed and missed["gloss"]
    assert by_class["silent"]["check"] == ["ANC_FITS"] and "red" not in by_class["silent"]
    assert by_class["over-alarm"]["check"] == ["ANC_FITS"]  # a hypothetical mention: a check
    assert "red" not in by_class["false-alarm"] and "check" not in by_class["false-alarm"]
    assert "red" not in by_class["normal-false-alarm"]
    assert by_class["normal-false-alarm"]["transcript"] == TEXTS["D7"]


def test_a_present_sign_that_is_only_a_check_is_expected_as_a_check(workspace, tmp_path):
    only = dev_run(workspace["dev"], failures=[("D9", "missed")])
    latest = results_file(tmp_path, only, name="other.json")
    assert main(["--results", str(latest), "--candidates-dir", str(workspace["candidates"])]) == 0
    (proposal,) = read_lines(workspace["candidates"] / "1.jsonl")
    assert proposal["golden"]["check"] == ["NB_PUSTULES"] and "red" not in proposal["golden"]
    assert proposal["golden"]["visit_type"] == "newborn"


def test_a_second_run_writes_the_next_numbered_file(workspace):
    assert mine(workspace) == 0 and mine(workspace) == 0
    assert sorted(p.name for p in workspace["candidates"].iterdir()) == ["1.jsonl", "2.jsonl"]
    assert read_lines(workspace["candidates"] / "2.jsonl")[0]["id"] == "2-missed"


def test_mining_never_touches_the_golden_folder(workspace):
    before = sorted(p.name for p in GOLDEN_DIR.iterdir())
    assert mine(workspace) == 0
    assert sorted(p.name for p in GOLDEN_DIR.iterdir()) == before
    assert not workspace["golden"].exists()


def test_a_run_with_no_failures_writes_nothing(workspace, tmp_path, capsys):
    clean = results_file(tmp_path, dev_run(workspace["dev"], failures=[]), name="clean.json")
    assert main(["--results", str(clean), "--candidates-dir", str(workspace["candidates"])]) == 0
    assert not workspace["candidates"].exists()
    assert "no failures" in capsys.readouterr().out


def test_a_single_run_document_is_accepted_as_input(workspace, tmp_path):
    single = tmp_path / "run.json"
    results.write_json(single, dev_run(workspace["dev"]))
    assert main(["--results", str(single), "--candidates-dir", str(workspace["candidates"])]) == 0


# --- sealed and held-out input is refused ------------------------------------------------------


def _refused(ws, latest, capsys):
    code = main(["--results", str(latest), "--candidates-dir", str(ws["candidates"])])
    assert code == 2 and not ws["candidates"].exists()
    return capsys.readouterr().err


def test_a_sealed_run_is_refused(workspace, tmp_path, capsys):
    latest = results_file(
        tmp_path, dev_run(workspace["dev"], set_name="sealed", sealed=True), name="s.json"
    )
    assert "sealed" in _refused(workspace, latest, capsys)


def test_a_sealed_run_next_to_a_dev_run_refuses_the_whole_input(workspace, tmp_path, capsys):
    sealed = dev_run(workspace["dev"], set_name="sealed", sealed=True)
    latest = results_file(tmp_path, dev_run(workspace["dev"]), sealed, name="both.json")
    assert "sealed" in _refused(workspace, latest, capsys)


def test_a_dev_run_whose_set_file_lives_in_the_sealed_cache_is_refused(
    workspace, tmp_path, monkeypatch, capsys
):
    home = tmp_path / "home"
    hidden = home / ".cache" / "boldiary-eval"
    hidden.mkdir(parents=True)
    moved = dev_file(hidden)
    monkeypatch.setenv("HOME", str(home))
    latest = results_file(tmp_path, dev_run(moved), name="cache.json")
    assert "sealed" in _refused(workspace, latest, capsys)


def test_a_dev_run_whose_set_file_says_sealed_is_refused(workspace, tmp_path, capsys):
    path = tmp_path / "sealed-looking.json"
    path.write_text(json.dumps({"sealed": True, "cases": DEV_CASES}), encoding="utf-8")
    latest = results_file(tmp_path, dev_run(path), name="marked.json")
    assert "sealed" in _refused(workspace, latest, capsys)


def test_the_held_out_run_is_not_mined(workspace, tmp_path, capsys):
    latest = results_file(tmp_path, dev_run(workspace["dev"], set_name="heldout"), name="h.json")
    assert "DEV" in _refused(workspace, latest, capsys)


def test_a_results_file_without_a_dev_run_or_that_is_unreadable_is_refused(
    workspace, tmp_path, capsys
):
    latest = results_file(tmp_path, name="empty.json")
    assert "DEV" in _refused(workspace, latest, capsys)
    assert main(["--results", str(tmp_path / "nothing.json")]) == 2
    assert "eval_mine" in capsys.readouterr().err


def test_a_dev_run_whose_set_file_is_gone_is_refused(workspace, tmp_path, capsys):
    latest = results_file(tmp_path, dev_run(tmp_path / "gone.json"), name="gone-run.json")
    assert "set file" in _refused(workspace, latest, capsys)
