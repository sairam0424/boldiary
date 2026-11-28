"""`eval_gate.py --accept` never drops a suite of the old baseline unless it is told to."""

from scripts import eval_gate
from scripts.evalkit import results
from scripts.evalkit.results import merged_document, rate_metric, run_document

OLD = [
    rate_metric("nlu.dev.absent_false_alarm", "false alarms", 2, 100, "lower"),
    rate_metric("nlu.dev.red_present_strict", "red", 90, 100, "higher"),
    rate_metric("numbers.bp", "bp exact", 95, 100, "higher"),
    rate_metric("numbers.age", "age exact", 40, 50, "higher"),
    rate_metric("speech.clean.red_recall", "red recall", 7, 9, "higher"),
]
NLU_ONLY = OLD[:2]


def _doc(*metrics):
    run = run_document(
        suite="eval", set_name="x", git_sha="a1", created="", metrics=metrics, failures=[]
    )
    return merged_document(git_sha="a1", created="", runs=[run], failed=[])


def _files(tmp_path, old, new):
    baseline, latest = tmp_path / "baseline.json", tmp_path / "latest.json"
    baseline.write_text(results.dumps(_doc(*old)), encoding="utf-8")
    latest.write_text(results.dumps(_doc(*new)), encoding="utf-8")
    return ["--baseline", str(baseline), "--results", str(latest), "--accept"], baseline


def _ids(path):
    return [m["id"] for m in results.read_json(path)["metrics"]]


def test_accept_refuses_to_drop_a_suite_and_leaves_the_baseline_alone(tmp_path, capsys):
    argv, baseline = _files(tmp_path, OLD, NLU_ONLY)
    before = baseline.read_text(encoding="utf-8")
    assert eval_gate.main(argv) == 2
    shown = capsys.readouterr()
    assert baseline.read_text(encoding="utf-8") == before
    assert "refusing --accept" in shown.err
    assert "the suites numbers, speech" in shown.err  # both dropped suites are named, nlu is not
    assert "--drop-suites" in shown.err  # and so is the way to do it on purpose


def test_the_refusal_prints_what_it_would_have_kept_and_dropped(tmp_path, capsys):
    argv, _ = _files(tmp_path, OLD, NLU_ONLY)
    assert eval_gate.main(argv) == 2
    err = capsys.readouterr().err
    assert "suite nlu: 2 kept, 0 dropped, 0 new" in err
    assert "suite numbers: DROPPED, 2 metrics of the old baseline" in err
    assert "suite speech: DROPPED, 1 metric of the old baseline" in err


def test_accept_drops_the_suites_only_with_the_explicit_flag_and_says_so(tmp_path, capsys):
    argv, baseline = _files(tmp_path, OLD, NLU_ONLY)
    assert eval_gate.main([*argv, "--drop-suites"]) == 0
    shown = capsys.readouterr()
    assert _ids(baseline) == sorted(m["id"] for m in NLU_ONLY)
    assert "suite numbers: DROPPED, 2 metrics of the old baseline" in shown.out
    assert "suite speech: DROPPED, 1 metric of the old baseline" in shown.out
    assert "suite nlu: 2 kept, 0 dropped, 0 new" in shown.out


def test_accept_of_a_full_run_prints_every_suite_and_needs_no_flag(tmp_path, capsys):
    newer = [*OLD, rate_metric("external.fleurs.hits", "fleurs", 3, 4, "higher")]
    argv, baseline = _files(tmp_path, OLD, newer)
    assert eval_gate.main(argv) == 0
    out = capsys.readouterr().out
    assert "suite nlu: 2 kept, 0 dropped, 0 new" in out
    assert "suite numbers: 2 kept, 0 dropped, 0 new" in out
    assert "suite external: NEW, 1 metric" in out
    assert len(_ids(baseline)) == 6


def test_a_metric_that_vanishes_inside_a_kept_suite_is_counted_in_the_output(tmp_path, capsys):
    narrower = [OLD[0], *OLD[2:]]  # the red row of the nlu suite is gone, the suite is not
    argv, baseline = _files(tmp_path, OLD, narrower)
    assert eval_gate.main(argv) == 0
    out = capsys.readouterr().out
    assert "suite nlu: 1 kept, 1 dropped, 0 new" in out
    assert "nlu.dev.red_present_strict" not in _ids(baseline)


def test_a_partial_run_is_still_refused_first(tmp_path, capsys):
    argv, baseline = _files(tmp_path, OLD, OLD)
    latest = tmp_path / "latest.json"
    partial = merged_document(
        git_sha="a1",
        created="",
        runs=[],
        failed=[{"suite": "speech", "set": "x", "reason": "down"}],
    )
    latest.write_text(results.dumps(partial), encoding="utf-8")
    assert eval_gate.main(argv) == 2
    assert "partial" in capsys.readouterr().err


def test_the_first_baseline_has_nothing_to_drop(tmp_path, capsys):
    argv, baseline = _files(tmp_path, OLD, NLU_ONLY)
    baseline.unlink()
    assert eval_gate.main(argv) == 0
    assert _ids(baseline) == sorted(m["id"] for m in NLU_ONLY)
    assert "DROPPED" not in capsys.readouterr().out


def test_the_plain_gate_run_is_unchanged_by_the_new_flag(tmp_path, capsys):
    argv, baseline = _files(tmp_path, OLD, NLU_ONLY)
    gate_argv = [a for a in argv if a != "--accept"]
    before = baseline.read_text(encoding="utf-8")
    assert eval_gate.main(gate_argv) == 1  # the vanished suites still fail the gate
    out = capsys.readouterr().out
    assert "missing 3" in out and "suite " not in out
    assert baseline.read_text(encoding="utf-8") == before
