"""The orchestrator `scripts/eval.py`: merged document, ordering and failed suites (fake runners)."""

import pytest
from scripts import eval as engine
from scripts.eval import DEFAULT_NLU_SETS, main
from scripts.evalkit import results
from scripts.evalkit.results import failure, rate_metric, run_document
from tests.support.eval_fakes import SHA, Fakes, fake_run, run_main


def test_the_default_run_is_the_nlu_dev_and_held_out_sets_and_the_number_grid(tmp_path, capsys):
    fakes = Fakes()
    code, out, shown = run_main(tmp_path, [], fakes, capsys)
    assert code == 0
    assert [c[0] for c in fakes.calls] == ["nlu", "nlu", "numbers"]
    assert [c[1] for c in fakes.calls[:2]] == ["nlu-dev.json", "nlu-heldout.json"]
    assert [p.name for p in DEFAULT_NLU_SETS] == ["nlu-dev.json", "nlu-heldout.json"]
    doc = results.read_json(out)
    assert [(r["suite"], r["set"]) for r in doc["runs"]] == [
        ("nlu", "dev"),
        ("nlu", "heldout"),
        ("numbers", "grid"),
    ]
    assert doc["partial"] is False and doc["failed"] == []
    assert shown.out.strip() != ""


def test_the_orchestrator_stamps_every_run_with_its_own_sha_and_the_given_time(tmp_path, capsys):
    out = tmp_path / "latest.json"
    fakes = Fakes()
    argv = ["--created", "2026-11-28T10:00", "--out", str(out)]
    assert main(argv, runners=fakes.runners(), git_sha=lambda: SHA) == 0
    doc = results.read_json(out)
    assert doc["git_sha"] == SHA and doc["created"] == "2026-11-28T10:00"
    assert {r["git_sha"] for r in doc["runs"]} == {SHA}
    assert {r["created"] for r in doc["runs"]} == {"2026-11-28T10:00"}


def test_the_created_time_defaults_to_empty_and_the_file_is_the_same_every_time(tmp_path, capsys):
    first, second = tmp_path / "a.json", tmp_path / "b.json"
    for target in (first, second):
        main(["--out", str(target)], runners=Fakes().runners(), git_sha=lambda: SHA)
    assert first.read_bytes() == second.read_bytes()
    assert results.read_json(first)["created"] == ""


def test_nlu_set_replaces_the_defaults_and_can_be_repeated(tmp_path, capsys):
    fakes = Fakes()
    argv = ["--suites", "nlu", "--nlu-set", "/x/nlu-mine.json", "--nlu-set", "/x/nlu-other.json"]
    code, out, _ = run_main(tmp_path, argv, fakes, capsys)
    assert code == 0 and fakes.calls == [("nlu", "nlu-mine.json"), ("nlu", "nlu-other.json")]
    assert [r["set"] for r in results.read_json(out)["runs"]] == ["mine", "other"]


def test_speech_is_opt_in_and_gets_the_url(tmp_path, capsys):
    fakes = Fakes()
    argv = ["--suites", "nlu,numbers,speech", "--url", "http://localhost:3000", "--jobs", "3"]
    code, out, _ = run_main(tmp_path, argv, fakes, capsys)
    assert code == 0
    assert ("speech", "http://localhost:3000") in fakes.calls and ("numbers", 3) in fakes.calls
    assert [r["suite"] for r in results.read_json(out)["runs"]][-1] == "speech"


def test_a_suite_left_out_does_not_run(tmp_path, capsys):
    fakes = Fakes()
    code, out, _ = run_main(tmp_path, ["--suites", "numbers"], fakes, capsys)
    assert code == 0 and fakes.calls == [("numbers", None)]


def test_a_failed_suite_gives_exit_2_a_partial_marker_and_keeps_the_others(tmp_path, capsys):
    fakes = Fakes(fail={"speech"})
    code, out, shown = run_main(tmp_path, ["--suites", "nlu,speech"], fakes, capsys)
    assert code == 2
    doc = results.read_json(out)
    assert doc["partial"] is True and results.is_partial(doc)
    assert [f["suite"] for f in doc["failed"]] == ["speech"]
    assert "cannot reach the stack" in doc["failed"][0]["reason"]
    assert len(doc["runs"]) == 2  # both nlu sets still ran
    assert "FAILED" in shown.out and "speech" in shown.out


def test_every_requested_suite_is_tried_even_when_the_first_fails(tmp_path, capsys):
    fakes = Fakes(fail={"nlu"})
    code, out, _ = run_main(tmp_path, [], fakes, capsys)
    assert code == 2 and ("numbers", None) in fakes.calls
    doc = results.read_json(out)
    assert len(doc["failed"]) == 2 and [r["suite"] for r in doc["runs"]] == ["numbers"]


def test_a_runner_that_returns_a_malformed_document_counts_as_failed(tmp_path, capsys):
    class Bad(Fakes):
        def numbers(self, jobs):
            doc = fake_run("numbers", "grid", "bp")
            doc["metrics"][0]["direction"] = "sideways"
            return doc

    code, out, _ = run_main(tmp_path, ["--suites", "numbers"], Bad(), capsys)
    assert code == 2
    assert "direction" in results.read_json(out)["failed"][0]["reason"]


def test_two_sets_with_one_label_are_refused_not_merged(tmp_path, capsys):
    fakes = Fakes()
    argv = ["--suites", "nlu", "--nlu-set", "/a/nlu-dev.json", "--nlu-set", "/b/nlu-dev.json"]
    code, out, shown = run_main(tmp_path, argv, fakes, capsys)
    assert code == 2 and "repeated" in shown.err


def test_an_unknown_suite_is_a_usage_error():
    with pytest.raises(SystemExit) as stop:
        main(["--suites", "nlu,telepathy"], runners=Fakes().runners(), git_sha=lambda: SHA)
    assert stop.value.code == 2


def test_the_summary_fits_one_page_and_shows_the_headline_rates(tmp_path, capsys):
    _, _, shown = run_main(tmp_path, [], Fakes(), capsys)
    lines = shown.out.splitlines()
    assert 5 <= len(lines) <= 45
    assert "nlu.dev.red_present_strict" in shown.out and "3/4" in shown.out
    assert str(tmp_path / "results" / "latest.json") in shown.out


def test_the_exit_code_is_0_whatever_the_numbers(tmp_path, capsys):
    class Terrible(Fakes):
        def nlu(self, path, sealed=False):
            return run_document(
                suite="nlu",
                set_name="dev",
                git_sha="x",
                created="",
                metrics=[rate_metric("nlu.dev.red_present_strict", "bad", 0, 50, "higher")],
                failures=[failure("D1", "missed", "x")],
            )

    code, _, _ = run_main(
        tmp_path, ["--suites", "nlu", "--nlu-set", "/x/nlu-dev.json"], Terrible(), capsys
    )
    assert code == 0


def test_the_default_runners_cover_the_three_suites():
    runners = engine.default_runners()
    assert callable(runners.nlu) and callable(runners.numbers) and callable(runners.speech)
