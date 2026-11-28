"""The regression gate: interval comparison per metric, exit codes and the deliberate --accept."""

import json

import pytest
from scripts.eval_gate import classify, compare, exit_code, main
from scripts.evalkit import results
from scripts.evalkit.results import (
    merged_document,
    rate_metric,
    run_document,
    value_metric,
)


def _m(metric_id, low, high, direction="higher", value=None):
    middle = (low + high) / 2 if value is None else value
    return value_metric(metric_id, metric_id, middle, low, high, 100, direction)


# --- one metric ------------------------------------------------------------------------------

CLASSIFY = [
    # (direction, base interval, new interval, status)
    ("higher", (0.80, 0.90), (0.85, 0.95), "same"),  # overlapping
    ("higher", (0.80, 0.90), (0.50, 0.70), "regression"),  # disjoint, worse
    ("higher", (0.80, 0.90), (0.92, 0.99), "improvement"),  # disjoint, better
    ("higher", (0.80, 0.90), (0.60, 0.80), "same"),  # touching below: not separated
    ("higher", (0.80, 0.90), (0.90, 0.99), "same"),  # touching above: not separated
    ("higher", (0.80, 0.90), (0.79, 0.7999), "regression"),  # just separated
    ("lower", (0.10, 0.20), (0.15, 0.25), "same"),
    ("lower", (0.10, 0.20), (0.30, 0.40), "regression"),  # disjoint, higher is worse
    ("lower", (0.10, 0.20), (0.01, 0.05), "improvement"),  # disjoint, lower is better
    ("lower", (0.10, 0.20), (0.20, 0.30), "same"),  # touching
    ("lower", (0.10, 0.20), (0.0, 0.10), "same"),  # touching
]


@pytest.mark.parametrize(("direction", "base", "new", "status"), CLASSIFY)
def test_classify_table(direction, base, new, status):
    assert classify(_m("x", *base, direction), _m("x", *new, direction)) == status


def test_the_direction_comes_from_the_baseline():
    base = _m("x", 0.8, 0.9, "higher")
    new = _m("x", 0.1, 0.2, "lower")
    assert classify(base, new) == "regression"


# --- all metrics -----------------------------------------------------------------------------


def test_compare_lists_the_union_of_ids_in_sorted_order_with_the_right_statuses():
    base = [_m("b.same", 0.5, 0.6), _m("a.gone", 0.5, 0.6), _m("c.worse", 0.8, 0.9)]
    new = [_m("c.worse", 0.1, 0.2), _m("b.same", 0.5, 0.6), _m("d.fresh", 0.5, 0.6)]
    rows = compare(base, new)
    assert [(r.id, r.status) for r in rows] == [
        ("a.gone", "missing"),
        ("b.same", "same"),
        ("c.worse", "regression"),
        ("d.fresh", "new"),
    ]
    assert rows[0].new is None and rows[3].base is None


def test_exit_code_is_1_for_a_regression_or_a_missing_metric_and_0_otherwise():
    def code(base, new, partial=False):
        return exit_code(compare(base, new), partial)

    steady = [_m("a", 0.5, 0.6)]
    assert code(steady, steady) == 0
    assert code(steady, [_m("a", 0.9, 0.95)]) == 0  # an improvement never fails
    assert code(steady, steady + [_m("z", 0.1, 0.2)]) == 0  # a new metric is not a regression
    assert code(steady, [_m("a", 0.1, 0.2)]) == 1
    assert code(steady, []) == 1  # a suite that silently vanished
    assert code(steady, steady, partial=True) == 1


# --- the command ------------------------------------------------------------------------------


def _doc(*metrics, partial=False, git_sha="a1"):
    runs = [
        run_document(
            suite="numbers",
            set_name="grid",
            git_sha=git_sha,
            created="",
            metrics=metrics,
            failures=[],
        )
    ]
    failed = [{"suite": "speech", "set": "x", "reason": "down"}] if partial else []
    return merged_document(git_sha=git_sha, created="", runs=runs, failed=failed)


def _files(tmp_path, base_metrics, new_metrics, **kwargs):
    baseline = tmp_path / "baseline.json"
    latest = tmp_path / "latest.json"
    baseline.write_text(results.dumps(_doc(*base_metrics)), encoding="utf-8")
    latest.write_text(results.dumps(_doc(*new_metrics, **kwargs)), encoding="utf-8")
    return ["--baseline", str(baseline), "--results", str(latest)], baseline, latest


def _run(argv, capsys):
    code = main(argv)
    return code, capsys.readouterr().out


BASE = [
    rate_metric("numbers.bp", "bp exact", 95, 100, "higher"),
    rate_metric("nlu.dev.absent_false_alarm", "false alarms", 2, 100, "lower"),
]


def test_equal_results_pass_and_the_table_shows_k_of_n_and_intervals(tmp_path, capsys):
    argv, _, _ = _files(tmp_path, BASE, BASE)
    code, out = _run(argv, capsys)
    assert code == 0
    assert "95/100" in out and "2/100" in out and "numbers.bp" in out
    assert "88.8" in out and "97.8" in out  # the interval of 95/100
    assert out.count("same") >= 2
    assert "regression 0" in out and "missing 0" in out


def test_a_clear_drop_is_a_regression_and_exits_1(tmp_path, capsys):
    worse = [rate_metric("numbers.bp", "bp exact", 40, 100, "higher"), BASE[1]]
    argv, _, _ = _files(tmp_path, BASE, worse)
    code, out = _run(argv, capsys)
    assert code == 1
    assert "regression" in out and "40/100" in out and "95/100" in out


def test_an_improvement_passes(tmp_path, capsys):
    better = [BASE[0], rate_metric("nlu.dev.absent_false_alarm", "false alarms", 0, 400, "lower")]
    argv, _, _ = _files(tmp_path, BASE, better)
    code, out = _run(argv, capsys)
    assert code == 0 and "improvement" in out


def test_a_vanished_metric_fails_and_is_named(tmp_path, capsys):
    argv, _, _ = _files(tmp_path, BASE, BASE[:1])
    code, out = _run(argv, capsys)
    assert code == 1 and "missing" in out and "nlu.dev.absent_false_alarm" in out


def test_a_new_metric_is_listed_and_does_not_fail(tmp_path, capsys):
    extra = rate_metric("numbers.hb", "hb exact", 5, 5, "higher")
    argv, _, _ = _files(tmp_path, BASE, [*BASE, extra])
    code, out = _run(argv, capsys)
    assert code == 0 and "new" in out and "numbers.hb" in out


def test_partial_results_fail_even_when_no_metric_is_missing(tmp_path, capsys):
    argv, _, _ = _files(tmp_path, BASE, BASE, partial=True)
    code, out = _run(argv, capsys)
    assert code == 1 and "partial" in out


def test_changed_only_hides_the_unchanged_rows(tmp_path, capsys):
    worse = [rate_metric("numbers.bp", "bp exact", 40, 100, "higher"), BASE[1]]
    argv, _, _ = _files(tmp_path, BASE, worse)
    code, out = _run([*argv, "--changed-only"], capsys)
    assert code == 1 and "numbers.bp" in out and "nlu.dev.absent_false_alarm" not in out


def test_a_missing_or_invalid_input_is_exit_2_not_a_pass(tmp_path, capsys):
    argv, baseline, latest = _files(tmp_path, BASE, BASE)
    baseline.unlink()
    assert main(argv) == 2
    assert "baseline" in capsys.readouterr().err
    baseline.write_text(results.dumps(_doc(*BASE)), encoding="utf-8")
    latest.write_text('{"schema": 1}', encoding="utf-8")
    assert main(argv) == 2
    latest.unlink()
    assert main(argv) == 2


def test_the_gate_never_writes_the_baseline_by_itself(tmp_path, capsys):
    worse = [rate_metric("numbers.bp", "bp exact", 40, 100, "higher"), BASE[1]]
    argv, baseline, _ = _files(tmp_path, BASE, worse)
    before = baseline.read_text(encoding="utf-8")
    assert main(argv) == 1
    assert baseline.read_text(encoding="utf-8") == before


# --- --accept ---------------------------------------------------------------------------------


def test_accept_is_refused_on_a_partial_run_and_leaves_the_baseline_alone(tmp_path, capsys):
    argv, baseline, _ = _files(tmp_path, BASE, BASE, partial=True)
    before = baseline.read_text(encoding="utf-8")
    assert main([*argv, "--accept"]) == 2
    assert "partial" in capsys.readouterr().err
    assert baseline.read_text(encoding="utf-8") == before


def test_accept_writes_a_sorted_stable_baseline_and_prints_the_diff(tmp_path, capsys):
    shuffled = [BASE[1], BASE[0], rate_metric("a.first", "first", 1, 2, "higher")]
    argv, baseline, _ = _files(tmp_path, BASE, shuffled, git_sha="feed")
    code, out = _run([*argv, "--accept"], capsys)
    assert code == 0
    written = results.read_json(baseline)
    assert [m["id"] for m in written["metrics"]] == sorted(m["id"] for m in shuffled)
    assert written["suite"] == "baseline" and written["git_sha"] == "feed"
    assert written["failures"] == [] and "runs" not in written
    assert "a.first" in out and "new" in out  # the diff names what is added
    first = baseline.read_text(encoding="utf-8")
    assert _run([*argv, "--accept"], capsys)[0] == 0
    assert baseline.read_text(encoding="utf-8") == first  # stable bytes
    assert first.endswith("\n")


def test_accept_works_when_no_baseline_exists_yet(tmp_path, capsys):
    argv, baseline, _ = _files(tmp_path, BASE, BASE)
    baseline.unlink()
    code, out = _run([*argv, "--accept"], capsys)
    assert code == 0 and baseline.exists()
    assert "new" in out and "numbers.bp" in out


def test_after_accept_the_gate_passes_with_every_metric_same(tmp_path, capsys):
    worse = [rate_metric("numbers.bp", "bp exact", 40, 100, "higher"), BASE[1]]
    argv, _, _ = _files(tmp_path, BASE, worse)
    assert main(argv) == 1
    assert main([*argv, "--accept"]) == 0
    capsys.readouterr()
    code, out = _run(argv, capsys)
    assert code == 0 and "regression 0" in out and "same 2" in out


def test_a_hand_edited_results_file_with_a_worse_rate_exits_1(tmp_path, capsys):
    argv, _, latest = _files(tmp_path, BASE, BASE)
    doc = json.loads(latest.read_text(encoding="utf-8"))
    doc["runs"][0]["metrics"][0].update(k=10, rate=0.1, low=0.05, high=0.17)
    latest.write_text(json.dumps(doc), encoding="utf-8")
    assert main(argv) == 1
