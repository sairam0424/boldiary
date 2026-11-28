"""`scripts/eval_nlu.py` on a sealed set: the printed report holds aggregate rates and nothing else.

The sealed rule used to cover only the JSON export. These tests score tiny synthetic sets (made-up
English placeholder text) WITHOUT `--quiet-failures` and look at everything that reaches stdout and
stderr.
"""

import json
from pathlib import Path

import pytest
from scripts import eval_nlu
from scripts.evalkit.nlu import Flag

MARKER = "PLACEHOLDERWORD"
QUOTE = "QUOTEWORD"
IDS = ("ZQ-SEC-001", "ZQ-SEC-002", "ZQ-SEC-003")
SIGN_CODES = ("ANC_BLEEDING", "ANC_FEVER", "NB_BREATHING")


def _case(case_id, text, visit_type, mentions):
    return {
        "id": case_id,
        "text": text,
        "visit_type": visit_type,
        "target": "none",
        "mentions": mentions,
    }


def _cases():
    return [
        _case(
            IDS[0],
            f"alpha beta {MARKER} one",
            "antenatal",
            [{"sign": "ANC_BLEEDING", "status": "present"}],
        ),
        _case(
            IDS[1],
            f"gamma delta {MARKER} two",
            "antenatal",
            [{"sign": "ANC_FEVER", "status": "absent"}],
        ),
        _case(IDS[2], f"epsilon {MARKER} three", "newborn", []),
    ]


def _write(tmp_path: Path, name: str, extra=None, cases=None) -> Path:
    path = tmp_path / name
    body = {"version": 1, **(extra or {}), "cases": cases or _cases()}
    path.write_text(json.dumps(body), encoding="utf-8")
    return path


def _run(capsys, *argv: str) -> tuple[int, str]:
    code = eval_nlu.main(list(argv))
    shown = capsys.readouterr()
    return code, shown.out + shown.err


def _assert_nothing_of_the_set(text: str, path: Path) -> None:
    for forbidden in (MARKER, QUOTE, *IDS, *SIGN_CODES, str(path), path.name):
        assert forbidden not in text, forbidden


@pytest.fixture
def raises_every_sign_with_a_quote(monkeypatch):
    """The extractor raises a flag with a quote for every case: every kind of line has a source."""

    def flags(case, roster):
        return (Flag("ANC_BLEEDING", "check", f"quote {QUOTE}"),)

    monkeypatch.setattr(eval_nlu, "extract_flags", flags)


# --- the control: an ordinary set still prints everything ---------------------------------------


def test_an_ordinary_set_still_prints_its_failures_with_ids_texts_and_quotes(
    tmp_path, capsys, raises_every_sign_with_a_quote
):
    path = _write(tmp_path, "nlu-plain.json")
    code, text = _run(capsys, "--set", str(path))
    assert code == 0
    for expected in (MARKER, QUOTE, IDS[0], "ANC_BLEEDING", "Table 5.", "Table 6."):
        assert expected in text, expected


# --- a sealed set -------------------------------------------------------------------------------


def test_a_sealed_name_prints_no_sentence_no_id_no_sign_code_and_no_quote(
    tmp_path, capsys, raises_every_sign_with_a_quote
):
    path = _write(tmp_path, "nlu-sealed-synthetic.json")
    code, text = _run(capsys, "--set", str(path))
    assert code == 0
    _assert_nothing_of_the_set(text, path)


def test_a_sealed_set_is_quiet_with_the_real_extractor_too(tmp_path, capsys):
    path = _write(tmp_path, "nlu-sealed-synthetic.json")
    code, text = _run(capsys, "--set", str(path))
    assert code == 0
    _assert_nothing_of_the_set(text, path)


@pytest.mark.parametrize(
    "extra",
    [{"sealed": True}, {"kind": "Sealed set, scored once"}, {"role": "sealed: nobody tunes"}],
)
def test_a_sealed_marker_in_the_file_is_as_quiet_as_a_sealed_name(
    tmp_path, capsys, raises_every_sign_with_a_quote, extra
):
    path = _write(tmp_path, "private.json", extra=extra)
    code, text = _run(capsys, "--set", str(path))
    assert code == 0
    _assert_nothing_of_the_set(text, path)


def test_a_sealed_set_under_the_cache_folder_is_quiet(
    tmp_path, capsys, monkeypatch, raises_every_sign_with_a_quote
):
    monkeypatch.setenv("HOME", str(tmp_path))
    folder = tmp_path / ".cache" / "boldiary-eval"
    folder.mkdir(parents=True)
    path = _write(folder, "private-set.json")
    code, text = _run(capsys, "--set", str(path))
    assert code == 0
    _assert_nothing_of_the_set(text, path)


def test_a_sealed_report_still_prints_the_aggregate_tables_and_says_what_it_left_out(
    tmp_path, capsys, raises_every_sign_with_a_quote
):
    path = _write(tmp_path, "nlu-sealed-synthetic.json")
    code, text = _run(capsys, "--set", str(path))
    assert code == 0
    for title in ("Table 1.", "Table 2.", "Table 3.", "Table 4.", "Zero-miss bounds"):
        assert title in text, title
    assert "(95% CI" in text
    for title in ("Table 5.", "Table 6."):
        assert title not in text, title
    assert "sealed set" in text and "scripts/eval.py --sealed" in text
    assert "not listed" in text and "entries" in text


def test_a_sealed_run_with_the_json_flag_prints_the_same_and_writes_no_sentence(
    tmp_path, capsys, raises_every_sign_with_a_quote
):
    path = _write(tmp_path, "nlu-sealed-synthetic.json")
    _, plain = _run(capsys, "--set", str(path))
    target = tmp_path / "sealed.json"
    code, flagged = _run(capsys, "--set", str(path), "--json", str(target))
    assert code == 0 and flagged == plain
    assert MARKER not in target.read_text(encoding="utf-8")


def test_a_sealed_set_that_cannot_be_read_names_no_case_and_no_sign(tmp_path, capsys):
    bad = _case("ZQ-BAD-001", f"{MARKER} text", "antenatal", [{"sign": "ANC_FEVER", "status": "x"}])
    path = _write(tmp_path, "nlu-sealed-synthetic.json", cases=[bad])
    code, text = _run(capsys, "--set", str(path))
    assert code == 2 and "sealed" in text
    for forbidden in (MARKER, "ZQ-BAD", "ANC_FEVER", str(path)):
        assert forbidden not in text, forbidden


def test_a_sealed_set_with_an_unknown_sign_code_names_no_code(tmp_path, capsys):
    odd = _case(
        "ZQ-ODD-001",
        f"{MARKER} text",
        "antenatal",
        [{"sign": "ZZ_NOT_A_SIGN", "status": "present"}],
    )
    path = _write(tmp_path, "nlu-sealed-synthetic.json", cases=[odd])
    code, text = _run(capsys, "--set", str(path))
    assert code == 2
    for forbidden in (MARKER, "ZQ-ODD", "ZZ_NOT_A_SIGN", str(path)):
        assert forbidden not in text, forbidden


def test_an_ordinary_set_that_cannot_be_read_still_says_why_and_where(tmp_path, capsys):
    bad = _case("ZQ-BAD-001", "text", "antenatal", [{"sign": "ANC_FEVER", "status": "x"}])
    path = _write(tmp_path, "nlu-plain.json", cases=[bad])
    code, text = _run(capsys, "--set", str(path))
    assert code == 2 and "ZQ-BAD-001" in text and str(path) in text
