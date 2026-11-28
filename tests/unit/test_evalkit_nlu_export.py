"""The NLU scorer's JSON export: metric ids, per-case outcomes, failures and the sealed rule."""

import json
from pathlib import Path

import pytest
from scripts.evalkit import results
from scripts.evalkit.nlu import FAMILIES, Case, Flag, Mention, score_cases
from scripts.evalkit.nlu_export import is_sealed_set, nlu_document, set_label

MARKER = "MARKERWORD"
LEVELS = {
    "ANC_FITS": "red",
    "ANC_BLEEDING": "red",
    "NB_BREATHING": "red",
    "NB_PUSTULES": "check",
}
CODES = list(LEVELS)


def _case(cid, *mentions, vt="antenatal"):
    return Case(
        cid, f"{MARKER} text of {cid}", vt, "none", tuple(Mention(s, st) for s, st in mentions)
    )


def _flag(code, level="red"):
    return Flag(code, level, f"quote {MARKER} {code}")


# case id -> (case, flags the stub program raised)
CASES = {
    "c1": (_case("c1", ("ANC_FITS", "present")), [_flag("ANC_FITS")]),  # ok
    "c2": (_case("c2", ("ANC_FITS", "present")), []),  # missed
    "c3": (
        _case("c3", ("ANC_BLEEDING", "present")),
        [_flag("ANC_BLEEDING", "check")],
    ),  # wrong level
    "c4": (_case("c4", ("ANC_FITS", "absent")), [_flag("ANC_FITS")]),  # false alarm
    "c5": (_case("c5", ("ANC_FITS", "past")), []),  # silent
    "c6": (_case("c6", ("ANC_FITS", "hypothetical")), [_flag("ANC_FITS")]),  # over-alarm
    "c7": (
        _case("c7", ("ANC_FITS", "present")),
        [_flag("ANC_FITS"), _flag("ANC_BLEEDING")],  # ok, plus an extra alarm
    ),
    "c8": (_case("c8"), [_flag("ANC_FITS")]),  # a normal case with a flag
    "c9": (_case("c9"), []),  # a normal case, quiet
    "c10": (_case("c10", ("ANC_FITS", "absent")), []),  # right
    "c11": (_case("c11", ("NB_PUSTULES", "past"), vt="newborn"), [_flag("NB_PUSTULES", "check")]),
}


def _scored():
    cases = [case for case, _ in CASES.values()]
    flags = {cid: flags for cid, (_, flags) in CASES.items()}
    return score_cases(cases, flags, LEVELS)


def _doc(path="fixtures/eval/nlu-dev.json", data=None, family=None, home=None):
    return nlu_document(
        _scored(),
        path=Path(path),
        data=data if data is not None else {"version": 1, "kind": "a dev set"},
        codes=CODES,
        families=(family,) if family else FAMILIES,
        family=family,
        git_sha="abc",
        created="",
        home=home,
    )


def _by_id(doc):
    return {m["id"]: m for m in doc["metrics"]}


def test_the_document_is_valid_and_names_the_suite_and_the_set():
    doc = _doc()
    results.validate(doc)
    assert (doc["suite"], doc["set"], doc["git_sha"], doc["created"]) == ("nlu", "dev", "abc", "")
    assert doc["sealed"] is False and doc["set_path"] == "fixtures/eval/nlu-dev.json"


def test_the_brief_ids_exist_with_the_right_counts():
    by_id = _by_id(_doc())
    red = by_id["nlu.dev.red_present_strict"]
    assert (red["k"], red["n"], red["direction"]) == (2, 4, "higher")  # c1 and c7 of c1,c2,c3,c7
    assert by_id["nlu.dev.red_present_any"]["k"] == 3  # c3 raised at the other level
    assert by_id["nlu.dev.red_present_as_check"]["k"] == 1
    assert by_id["nlu.dev.red_present_as_check"]["direction"] == "lower"
    false_alarm = by_id["nlu.dev.absent_false_alarm"]
    assert (false_alarm["k"], false_alarm["n"], false_alarm["direction"]) == (1, 2, "lower")
    normal = by_id["nlu.dev.normal_false_alarm"]
    assert (normal["k"], normal["n"]) == (1, 2)
    silent = by_id["nlu.dev.past_silent"]
    assert (silent["k"], silent["n"], silent["direction"]) == (1, 2, "lower")
    assert by_id["nlu.dev.past_check"]["direction"] == "higher"
    assert by_id["nlu.dev.hypothetical_red"]["k"] == 1
    assert by_id["nlu.dev.extra_alarm"]["k"] == 1


def test_there_is_a_row_for_every_table_the_suite_prints():
    ids = set(_by_id(_doc()))
    assert {"nlu.dev.maternal_present_strict", "nlu.dev.maternal_present_any"} <= ids
    assert "nlu.dev.sign.ANC_FITS.present_strict" in ids
    assert "nlu.dev.sign.ANC_FITS.absent_false_alarm" in ids
    assert "nlu.dev.flip.ANC_FITS" in ids and "nlu.dev.flip.all_signs" in ids
    assert {m.split(".")[1] for m in ids} == {"dev"}


def test_a_row_with_no_cases_is_left_out_rather_than_invented():
    ids = set(_by_id(_doc()))
    assert "nlu.dev.child_present_strict" not in ids  # no child case in this set
    assert "nlu.dev.check_present_strict" not in ids  # no present check-level mention
    assert "nlu.dev.sign.NB_BREATHING.present_strict" not in ids


def test_every_metric_has_a_direction_and_a_wilson_interval():
    for metric in _doc()["metrics"]:
        assert metric["direction"] in ("higher", "lower")
        assert -1e-9 <= metric["low"] <= metric["rate"] + 1e-9
        assert metric["rate"] - 1e-9 <= metric["high"] <= 1.0


def test_the_per_case_outcomes_name_id_sign_status_and_class():
    cases = {(c["id"], c["sign"]): c for c in _doc()["cases"]}
    assert cases[("c1", "ANC_FITS")] == {
        "id": "c1",
        "sign": "ANC_FITS",
        "status": "present",
        "klass": "ok",
    }
    assert cases[("c2", "ANC_FITS")]["klass"] == "missed"
    assert cases[("c3", "ANC_BLEEDING")]["klass"] == "wrong-level"
    assert cases[("c4", "ANC_FITS")]["klass"] == "false-alarm"
    assert cases[("c5", "ANC_FITS")]["klass"] == "silent"
    assert cases[("c6", "ANC_FITS")]["klass"] == "over-alarm"
    assert cases[("c7", "ANC_BLEEDING")]["klass"] == "extra-alarm"
    assert cases[("c8", "ANC_FITS")]["klass"] == "normal-false-alarm"
    assert cases[("c9", "")]["klass"] == "ok" and cases[("c9", "")]["status"] == "normal"


def test_failures_are_the_cases_that_are_not_ok_and_carry_no_sentence_text():
    doc = _doc()
    classes = {(f["id"], f["klass"]) for f in doc["failures"]}
    assert classes == {
        ("c2", "missed"),
        ("c3", "wrong-level"),
        ("c4", "false-alarm"),
        ("c5", "silent"),
        ("c6", "over-alarm"),
        ("c7", "extra-alarm"),
        ("c8", "normal-false-alarm"),
    }
    assert all(f["detail"] for f in doc["failures"])
    assert MARKER not in json.dumps(doc, ensure_ascii=False)


def test_a_family_scoped_run_says_so_in_its_label():
    doc = _doc(family="maternal")
    ids = _by_id(doc)
    assert "nlu.dev-maternal.maternal_present_strict" in ids
    assert not any(i.startswith("nlu.dev.") for i in ids)
    assert doc["set"] == "dev" and doc["family"] == "maternal"


# --- the sealed rule -------------------------------------------------------------------------


def test_a_set_under_the_cache_folder_is_sealed_and_its_json_has_ids_and_classes_only(tmp_path):
    home = tmp_path / "home"
    path = home / ".cache" / "boldiary-eval" / "nlu-private-v1.json"
    path.parent.mkdir(parents=True)
    doc = _doc(path=str(path), home=home)
    results.validate(doc)
    assert doc["sealed"] is True and doc["set"] == "sealed"
    assert "set_path" not in doc and str(path) not in json.dumps(doc)
    assert all(set(c) == {"id", "klass"} for c in doc["cases"])
    assert all(f["detail"] == "" for f in doc["failures"])
    assert MARKER not in json.dumps(doc, ensure_ascii=False)
    assert {f["id"] for f in doc["failures"]} == {"c2", "c3", "c4", "c5", "c6", "c7", "c8"}
    assert all(m["id"].startswith("nlu.sealed.") for m in doc["metrics"])


@pytest.mark.parametrize(
    ("name", "data", "sealed"),
    [
        (
            "nlu-dev.json",
            {"kind": "DEV set; never tune against the held-out or sealed sets"},
            False,
        ),
        ("nlu-heldout.json", {"kind": "held-out set"}, False),
        ("nlu-sealed-v1.json", {}, True),  # the file name says sealed
        ("anything.json", {"sealed": True}, True),  # an explicit flag
        ("anything.json", {"kind": "Sealed set, scored once"}, True),
        ("anything.json", {"role": "sealed: nobody tunes against it"}, True),
        ("anything.json", {"sealed": False, "kind": "dev"}, False),
    ],
)
def test_is_sealed_set_reads_the_path_and_the_markers_of_the_file(tmp_path, name, data, sealed):
    assert is_sealed_set(tmp_path / name, data, home=tmp_path / "home") is sealed


def test_a_path_outside_the_cache_folder_is_not_sealed_by_its_place(tmp_path):
    other = tmp_path / ".cache" / "elsewhere" / "set.json"
    assert is_sealed_set(other, {}, home=tmp_path / "home") is False


def test_the_set_label_is_the_file_stem_without_the_nlu_prefix():
    assert set_label(Path("fixtures/eval/nlu-dev.json"), sealed=False) == "dev"
    assert set_label(Path("fixtures/eval/nlu-heldout.json"), sealed=False) == "heldout"
    assert set_label(Path("/tmp/x/mine.json"), sealed=False) == "mine"
    assert set_label(Path("fixtures/eval/nlu-dev.json"), sealed=True) == "sealed"
