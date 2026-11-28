"""The sealed rule of `scripts/eval.py --sealed` and its real wiring on a tiny set."""

import json

from scripts.eval import main
from scripts.evalkit import results
from scripts.evalkit.results import failure, rate_metric
from tests.support.eval_fakes import MARKER, SHA, Fakes, fake_run


# --- the sealed rule -------------------------------------------------------------------------


def _sealed_file(tmp_path, cases):
    path = tmp_path / "nlu-sealed-fake.json"
    path.write_text(
        json.dumps({"version": 1, "cases": cases}, ensure_ascii=False), encoding="utf-8"
    )
    return path


def _case(case_id, text, mentions, visit_type="antenatal"):
    return {
        "id": case_id,
        "text": text,
        "visit_type": visit_type,
        "target": "none",
        "mentions": mentions,
    }


def test_a_sealed_run_prints_aggregate_rates_only_no_sentence_and_no_id(tmp_path, capsys):
    cases = [
        _case(
            "ZZ-SEC-001", f"खून नहीं रुक रहा {MARKER}", [{"sign": "ANC_BLEEDING", "status": "present"}]
        ),
        _case("ZZ-SEC-002", f"बुखार नहीं है {MARKER}", [{"sign": "ANC_FEVER", "status": "absent"}]),
        _case("ZZ-SEC-003", f"हूँ अं हाँ {MARKER}", []),
    ]
    path = _sealed_file(tmp_path, cases)
    out = tmp_path / "latest.json"
    code = main(["--sealed", str(path), "--out", str(out)], git_sha=lambda: SHA)
    shown = capsys.readouterr()
    text = shown.out + shown.err
    assert code == 0
    assert "K of N" in text or "/" in text
    for forbidden in (MARKER, "ZZ-SEC", "खून", "बुखार", "ANC_", str(path), path.name):
        assert forbidden not in text, forbidden
    assert not out.exists()  # a sealed score never goes into the gate's results
    assert "red_present_strict" in text or "red present" in text


def test_a_sealed_run_never_prints_what_a_runner_returned_beyond_the_aggregates(tmp_path, capsys):
    class Leaky(Fakes):
        def nlu(self, path, sealed=False):
            doc = fake_run(
                "nlu",
                "sealed",
                "red_present_strict",
                sealed=True,
                failures=[failure("ZZ-SEC-009", "missed", f"{MARKER} sentence")],
            )
            doc["metrics"].append(
                rate_metric("nlu.sealed.sign.ANC_FITS.present_strict", "per sign", 1, 2, "higher")
            )
            doc["metrics"].append(
                rate_metric("nlu.sealed.flip.ANC_FITS", "per sign", 1, 2, "higher")
            )
            doc["cases"] = [{"id": "ZZ-SEC-009", "klass": "missed"}]
            return doc

    code = main(["--sealed", "/x/anything.json"], runners=Leaky().runners(), git_sha=lambda: SHA)
    shown = capsys.readouterr()
    assert code == 0
    for forbidden in (MARKER, "ZZ-SEC", "ANC_FITS", "per sign"):
        assert forbidden not in shown.out + shown.err, forbidden
    assert "red_present_strict" in shown.out


def test_a_sealed_set_that_cannot_be_scored_is_exit_2_with_a_message_that_names_no_case(
    tmp_path, capsys
):
    bad = _case("ZZ-BAD-001", f"{MARKER} text", [{"sign": "ANC_BLEEDING", "status": "maybe"}])
    path = _sealed_file(tmp_path, [bad])
    code = main(["--sealed", str(path)], git_sha=lambda: SHA)
    shown = capsys.readouterr()
    assert code == 2
    assert "ZZ-BAD" not in shown.out + shown.err and MARKER not in shown.out + shown.err


def test_a_missing_sealed_file_is_exit_2(tmp_path, capsys):
    assert main(["--sealed", str(tmp_path / "nothing.json")], git_sha=lambda: SHA) == 2
    assert "sealed" in capsys.readouterr().err


# --- the real wiring on a tiny set -----------------------------------------------------------


def test_the_real_nlu_runner_scores_a_tiny_set_into_the_merged_document(tmp_path, capsys):
    path = tmp_path / "nlu-tiny.json"
    cases = [
        _case("T001", "हूँ अं हाँ", []),
        _case("T002", "खून नहीं रुक रहा", [{"sign": "ANC_BLEEDING", "status": "present"}]),
    ]
    path.write_text(
        json.dumps({"version": 1, "cases": cases}, ensure_ascii=False), encoding="utf-8"
    )
    out = tmp_path / "latest.json"
    argv = ["--suites", "nlu", "--nlu-set", str(path), "--out", str(out)]
    assert main(argv, git_sha=lambda: SHA) == 0
    doc = results.read_json(out)
    (run,) = doc["runs"]
    assert (run["suite"], run["set"], run["git_sha"]) == ("nlu", "tiny", SHA)
    assert {m["id"] for m in run["metrics"]} >= {"nlu.tiny.red_present_strict"}
