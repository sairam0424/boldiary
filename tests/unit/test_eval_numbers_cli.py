"""The number and date grid end to end: the real extractor on generated sentences, no server."""

import re
from dataclasses import replace

import pytest
from scripts import eval_numbers
from scripts.eval_numbers import Failure, evaluate, format_failure, main, same_value
from scripts.evalkit.numbers_grid import FAMILIES, Case

BP_SAYING = "बीपी एक सौ बीस बटा अस्सी है"
GOOD = Case("bp", "plain", BP_SAYING, "bp", [120, 80])
DAYS = Case("dates", "days-after", "तीन दिन बाद फिर आना है", "follow_up_date", "2026-12-01")


def _row(out: str, family: str) -> re.Match[str]:
    found = re.search(rf"^{family}\s+(\d+)\s+(\d+)/(\d+) = ", out, re.MULTILINE)
    assert found, f"no table row for {family}"
    return found


# --- the command line --------------------------------------------------------------------------


def test_a_tiny_run_prints_every_family_both_tables_and_the_left_out_list(capsys):
    assert main(["--limit", "2", "--jobs", "1"]) == 0
    out = capsys.readouterr().out
    for family in FAMILIES:
        assert _row(out, family).group(1) == "2"
    assert "K of N" in out and "95% CI" in out
    assert "NEGATIVE CONTROLS" in out and "correct-null" in out
    assert "NOT COVERED BY DESIGN" in out and "thousands" in out
    assert "independent" in out and "2026-11-28" in out


def test_the_negative_controls_have_a_row_per_family_too(capsys):
    assert main(["--limit", "3", "--jobs", "1"]) == 0
    controls = capsys.readouterr().out.split("NEGATIVE CONTROLS", 1)[1]
    for family in FAMILIES:
        assert _row(controls, family).group(1) == "3"


def test_the_default_run_of_a_tiny_limit_needs_no_worker_processes(capsys):
    assert main(["--family", "weight", "--limit", "2"]) == 0
    assert _row(capsys.readouterr().out, "weight").group(1) == "2"


def test_the_family_option_runs_only_the_named_families(capsys):
    assert main(["--family", "hb,age", "--limit", "3", "--jobs", "1"]) == 0
    out = capsys.readouterr().out
    assert _row(out, "hb") and _row(out, "age")
    assert not re.search(r"^(bp|weight|temperature|dates)\b", out, re.MULTILINE)


@pytest.mark.parametrize("argv", [["--family", "iron"], ["--limit", "0"], ["--jobs", "0"]])
def test_a_bad_option_is_a_usage_error(argv):
    with pytest.raises(SystemExit) as stop:
        main(argv)
    assert stop.value.code == 2


def test_a_grid_with_failures_still_exits_zero_and_lists_them(monkeypatch, capsys):
    wrong = replace(GOOD, expected=[121, 80])
    monkeypatch.setattr(eval_numbers, "positive_cases", lambda family, today: [GOOD, wrong])
    assert main(["--family", "bp", "--limit", "2", "--jobs", "1"]) == 0
    out = capsys.readouterr().out
    assert _row(out, "bp").group(2) == "1"  # one of the two cases is right
    assert "FAILURES" in out
    failure_lines = [line for line in out.splitlines() if BP_SAYING in line and "got" in line]
    assert len(failure_lines) == 1
    assert "[121, 80]" in failure_lines[0] and "[120, 80]" in failure_lines[0]


# --- the harness can fail ----------------------------------------------------------------------


def test_the_right_expectation_passes_and_a_deliberately_wrong_one_fails():
    result = evaluate(
        [GOOD, replace(GOOD, expected=[121, 80]), DAYS, replace(DAYS, expected="2026-12-02")]
    )
    assert (result.hits, result.total) == (2, 4)
    assert [f.case.expected for f in result.failures] == [[121, 80], "2026-12-02"]
    assert [f.got for f in result.failures] == [
        "[120, 80] uncertain=False",
        "'2026-12-01' uncertain=False",
    ]
    assert result.variants == {"plain": (1, 2), "days-after": (1, 2)}


def test_a_wrong_uncertain_flag_is_a_failure_too():
    result = evaluate([replace(GOOD, uncertain=True)])
    assert result.hits == 0 and result.failures[0].got == "[120, 80] uncertain=False"


def test_a_control_that_fires_is_a_failure_and_an_empty_field_passes():
    fires = Case("bp", "children", BP_SAYING, "bp", None, control=True)
    quiet = Case("bp", "children", "घर में तीन बच्चे हैं", "bp", None, control=True)
    result = evaluate([fires, quiet])
    assert (result.hits, result.total) == (1, 2)
    assert result.failures == (Failure(fires, "[120, 80] uncertain=False"),)


def test_a_value_that_is_not_there_is_reported_as_nothing():
    absent = Case("bp", "plain", "घर में तीन बच्चे हैं", "bp", [120, 80])
    assert evaluate([absent]).failures[0].got == "nothing, uncertain=False"


def test_failure_lines_carry_the_input_the_expected_and_the_got_values():
    line = format_failure(Failure(replace(GOOD, expected=[121, 80]), "[120, 80] uncertain=False"))
    assert BP_SAYING in line and "plain" in line
    assert "expected [121, 80]" in line and "got [120, 80] uncertain=False" in line
    quiet = Case("bp", "phone", "फोन नंबर एक", "bp", None, control=True)
    assert "expected nothing" in format_failure(Failure(quiet, "[1, 2] uncertain=False"))


def test_only_fifteen_failures_are_listed_per_family_and_the_rest_are_counted(monkeypatch, capsys):
    wrong = [Case("bp", "plain", f"{BP_SAYING} {n}", "bp", [1, 1]) for n in range(40)]
    monkeypatch.setattr(eval_numbers, "positive_cases", lambda family, today: wrong)
    assert main(["--family", "bp", "--jobs", "1", "--limit", "40"]) == 0
    out = capsys.readouterr().out
    assert len([line for line in out.splitlines() if line.lstrip().startswith("[plain]")]) == 15
    assert "25 more" in out


def test_worker_processes_give_the_same_answers_as_one_process():
    cases = [GOOD, replace(GOOD, expected=[121, 80]), DAYS] * 8
    assert evaluate(cases, jobs=2) == evaluate(cases, jobs=1)


# --- comparing values --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "got, want, same",
    [
        ([120, 80], [120, 80], True),
        ([120, 80], [120.0, 80.0], True),
        ([120, 80], [80, 120], False),
        ([120, 80], [120], False),
        (8.5, 8.5, True),
        (8.5, 8.0, False),
        (65.5, 65.5000000001, True),
        ([101.0, "F"], [101.0, "F"], True),
        ([101.0, "F"], [101.0, "C"], False),
        ("2026-12-01", "2026-12-01", True),
        ("2026-12-01", "2026-12-02", False),
        (True, 1, False),
        (1, True, False),
        (None, 0, False),
    ],
)
def test_same_value_is_exact_apart_from_float_rounding(got, want, same):
    assert same_value(got, want) is same
