"""`scripts/eval_nlu.py` end to end on the real held-out file (it needs only the extractor)."""

import contextlib
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from app.domain.beneficiaries import load_roster
from scripts.eval_nlu import bound_lines, extract_flags, main
from scripts.evalkit.nlu import Case, Flag, Mention, parse_cases, score_cases
from tests.support.golden import _record_of

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "eval_nlu.py"
HELDOUT = ROOT / "fixtures" / "eval" / "nlu-heldout.json"
TITLES = (
    "Table 1. Present recall by family",
    "Table 2. Present recall by level",
    "Table 3. Past and hypothetical",
    "Table 4. False alarms",
    "Table 5. Negation flip pairs",
    "Table 6. Per-sign grid",
)
LIMITS_SENTENCE = "fictional, AI-authored, AI-labelled, no human review yet"


def run(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(list(argv))
    return code, out.getvalue()


@pytest.fixture(scope="module")
def full_run() -> tuple[int, str]:
    return run()


def _heldout() -> dict:
    return json.loads(HELDOUT.read_text(encoding="utf-8"))


def _one_case_set(tmp_path: Path, mentions: list[dict]) -> tuple[Path, str]:
    """A set of one case: the text of a normal held-out case, labelled with `mentions`."""
    base = next(
        c for c in _heldout()["cases"] if not c["mentions"] and c["visit_type"] == "antenatal"
    )
    case = {**base, "id": "T001", "target": "none", "mentions": mentions}
    path = tmp_path / "set.json"
    path.write_text(
        json.dumps({"version": 1, "cases": [case]}, ensure_ascii=False), encoding="utf-8"
    )
    return path, base["text"]


def test_the_default_run_exits_0_and_prints_every_table_title(full_run):
    code, text = full_run
    assert code == 0
    for title in TITLES:
        assert title in text


def test_the_header_says_what_was_run_and_the_limits_in_one_honest_sentence(full_run):
    _, text = full_run
    head = text.split("Table 1.")[0]
    assert "280" in head and "nlu-heldout.json" in head and "report-only" in head
    assert LIMITS_SENTENCE in head


def test_every_rate_is_a_k_of_n_with_an_interval(full_run):
    _, text = full_run
    assert "(95% CI" in text
    table_1 = text.split("Table 1.")[1].split("Table 2.")[0]
    assert table_1.count("(95% CI") == 6


def test_every_finding_is_printed_with_its_id_visit_type_and_the_hindi_text_of_its_case(full_run):
    _, text = full_run
    texts = {c["id"]: c for c in _heldout()["cases"]}
    lines = text.splitlines()
    heads = [i for i, line in enumerate(lines) if line.startswith("[")]
    announced = next(line for line in lines if "entries, every one listed below" in line)
    assert int(announced.split()[0]) == len(heads) > 0
    for i in heads:
        _, case_id, visit_type = lines[i].split()
        case = texts[case_id]
        assert visit_type == case["visit_type"]
        assert lines[i + 1] == f"  text: {case['text']}"
        assert lines[i + 2].startswith("  expected: ") and lines[i + 3].startswith("  got: ")


def test_zero_miss_bounds_are_printed_and_say_plainly_when_n_is_below_59(full_run):
    _, text = full_run
    section = text.split("Zero-miss bounds")[1].split("Misses, false alarms")[0]
    for family in ("maternal", "newborn", "child"):
        assert family in section
    assert "below 59" in section or "has misses" in section


def _all_raised(count: int) -> list:
    mention = (Mention("CH_LETHARGIC", "present"),)
    cases = [Case(f"c{i}", "t", "child", "CH_LETHARGIC", mention) for i in range(count)]
    return score_cases(
        cases, {c.id: [Flag("CH_LETHARGIC", "red")] for c in cases}, {"CH_LETHARGIC": "red"}
    )


def test_a_family_with_no_miss_gets_its_bound_and_a_plain_warning_when_n_is_below_59():
    text = "\n".join(bound_lines(_all_raised(19), ("child",)))
    assert "all 19 present cases raised" in text and "lower bound 85.4%" in text
    assert "N=19 is below 59" in text


def test_a_family_with_59_clean_cases_reaches_95_percent_and_is_not_warned():
    text = "\n".join(bound_lines(_all_raised(59), ("child",)))
    assert "lower bound 95.0%" in text and "below" not in text


def test_a_family_with_a_miss_or_no_present_case_gets_no_bound():
    missed = score_cases(
        [Case("c1", "t", "child", "CH_LETHARGIC", (Mention("CH_LETHARGIC", "present"),))],
        {"c1": []},
        {"CH_LETHARGIC": "red"},
    )
    assert "has misses (0 of 1" in "\n".join(bound_lines(missed, ("child",)))
    assert "no present cases" in "\n".join(bound_lines(missed, ("newborn",)))


def test_quiet_failures_keeps_the_tables_and_drops_the_listing():
    code, listed = run("--family", "child")
    quiet_code, quiet = run("--family", "child", "--quiet-failures")
    assert code == quiet_code == 0
    for title in TITLES:
        assert title in quiet
    assert [line for line in listed.splitlines() if line.startswith("[")]
    assert not [line for line in quiet.splitlines() if line.startswith("[")]
    assert "not listed" in quiet


def test_the_family_option_scores_only_that_family(full_run):
    code, text = run("--family", "child")
    assert code == 0
    child_cases = [c for c in _heldout()["cases"] if c["visit_type"] == "child"]
    assert f"{len(child_cases)} of 280" in text
    table_1 = text.split("Table 1.")[1].split("Table 2.")[0]
    assert "child" in table_1 and "maternal" not in table_1 and "newborn" not in table_1


def test_an_unknown_family_is_refused_by_the_parser():
    with pytest.raises(SystemExit) as stopped:
        main(["--family", "elderly"])
    assert stopped.value.code == 2


def test_a_missing_set_file_exits_2_with_a_message(tmp_path, capsys):
    assert main(["--set", str(tmp_path / "nope.json")]) == 2
    assert "nope.json" in capsys.readouterr().err


def test_the_set_option_scores_another_file_and_a_miss_does_not_change_the_exit_code(tmp_path):
    path, text = _one_case_set(tmp_path, [{"sign": "ANC_FITS", "status": "present"}])
    code, out = run("--set", str(path))
    assert code == 0
    assert "1 of 1" in out and "[missed] T001" in out and text in out


def test_the_extractor_is_called_the_way_the_golden_runner_calls_it():
    roster = load_roster()
    for case in parse_cases(_heldout())[:40]:
        record = _record_of(case.text, {"visit_type": case.visit_type}, None)
        want = [(f.code, f.level, f.source_quote) for f in record.danger_signs]
        assert [(f.code, f.level, f.quote) for f in extract_flags(case, roster)] == want, case.id


def test_the_script_runs_from_another_directory_and_prints_hindi_even_if_the_shell_says_ascii(
    tmp_path,
):
    path, text = _one_case_set(tmp_path, [{"sign": "ANC_FITS", "status": "present"}])
    env = {**os.environ, "PYTHONIOENCODING": "ascii"}
    done = subprocess.run(
        [sys.executable, str(SCRIPT), "--set", str(path)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        timeout=50,
        check=False,
    )
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    assert text in done.stdout.decode("utf-8")
