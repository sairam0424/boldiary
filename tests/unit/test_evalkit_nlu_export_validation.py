"""A validation set is exported at the sealed level: aggregates, ids and classes, no detail.

The validation set decides which changes are merged, so its results file must not tell a lane which
sign failed in which case. Only an explicit, named override lifts the rule.
"""

import json
from pathlib import Path

import pytest
from scripts import eval_nlu
from scripts.eval import main as eval_main
from scripts.evalkit import results
from scripts.evalkit.nlu import FAMILIES, Case, Flag, Mention, score_cases
from scripts.evalkit.nlu_export import is_sealed_set, is_validation_set, nlu_document, set_label

MARKER = "PLACEHOLDERWORD"
LEVELS = {"ANC_FITS": "red", "ANC_BLEEDING": "red", "NB_PUSTULES": "check"}
SHA = "0123456789abcdef0123456789abcdef01234567"


def _case(case_id, *mentions, visit_type="antenatal"):
    made = tuple(Mention(sign, status) for sign, status in mentions)
    return Case(case_id, f"{MARKER} text of {case_id}", visit_type, "none", made)


def _scored():
    cases = {
        "v1": (_case("v1", ("ANC_FITS", "present")), [Flag("ANC_FITS", "red", "q")]),  # ok
        "v2": (_case("v2", ("ANC_FITS", "present")), []),  # missed
        "v3": (_case("v3", ("ANC_BLEEDING", "absent")), [Flag("ANC_BLEEDING", "red", "q")]),
        "v4": (_case("v4"), []),  # a normal case, quiet
    }
    flags = {cid: list(raised) for cid, (_, raised) in cases.items()}
    return score_cases([case for case, _ in cases.values()], flags, LEVELS)


def _doc(path, data=None, **kwargs):
    return nlu_document(
        _scored(),
        path=Path(path),
        data=data if data is not None else {"version": 1},
        codes=list(LEVELS),
        families=FAMILIES,
        family=None,
        git_sha="abc",
        created="",
        **kwargs,
    )


def _ids(doc):
    return {m["id"] for m in doc["metrics"]}


def _assert_aggregate_level(doc, shown_path):
    results.validate(doc)
    text = json.dumps(doc, ensure_ascii=False)
    assert "set_path" not in doc and shown_path not in text and MARKER not in text
    assert all(set(c) == {"id", "klass"} for c in doc["cases"])
    assert doc["failures"] and all(f["detail"] == "" for f in doc["failures"])
    assert not [i for i in _ids(doc) if ".sign." in i or ".flip." in i]
    assert {"red_present_strict", "absent_false_alarm"} <= {i.split(".", 2)[2] for i in _ids(doc)}
    assert "ANC_FITS" not in text and "ANC_BLEEDING" not in text


# --- which sets are validation sets -------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "data", "validation"),
    [
        ("nlu-validation-x.json", {}, True),  # the file name says so
        ("NLU-VALIDATION.json", {}, True),
        ("anything.json", {"validation": True}, True),  # an explicit flag
        ("anything.json", {"kind": "Validation set, decides merges"}, True),
        ("anything.json", {"role": "validation: nobody tunes against it"}, True),
        ("anything.json", {"validation": False, "kind": "dev"}, False),
        (
            "nlu-dev.json",
            {"kind": "DEV set; never tune against the held-out or validation sets"},
            False,
        ),
        ("nlu-heldout.json", {"kind": "held-out set"}, False),
        ("nlu-sealed-v1.json", {}, False),  # a sealed set is not a validation set
    ],
)
def test_is_validation_set_reads_the_name_and_the_markers_of_the_file(name, data, validation):
    assert is_validation_set(Path("/somewhere") / name, data) is validation


def test_a_validation_folder_alone_does_not_make_a_set_a_validation_set():
    assert is_validation_set(Path("/validation/nlu-dev.json"), {}) is False


def test_the_sealed_rule_is_not_changed_by_the_word_validation():
    assert is_sealed_set(Path("nlu-validation-x.json"), {}, home=Path("/nowhere")) is False


def test_the_label_of_a_validation_set_is_validation():
    assert (
        set_label(Path("/x/nlu-validation-v2.json"), sealed=False, validation=True) == "validation"
    )
    assert set_label(Path("/x/nlu-sealed-v1.json"), sealed=True, validation=True) == "sealed"
    assert set_label(Path("/x/nlu-dev.json"), sealed=False) == "dev"


# --- the export of a validation set -------------------------------------------------------------


def test_a_validation_named_set_is_exported_at_the_aggregate_level():
    doc = _doc("/private/place/nlu-validation-x.json")
    _assert_aggregate_level(doc, "/private/place")
    assert doc["set"] == "validation" and doc["sealed"] is False
    assert all(i.startswith("nlu.validation.") for i in _ids(doc))
    assert {f["id"] for f in doc["failures"]} == {"v2", "v3"}


@pytest.mark.parametrize(
    "data",
    [
        {"validation": True},
        {"kind": "Validation set"},
        {"role": "validation: decides merges"},
    ],
)
def test_a_marker_in_a_file_with_an_ordinary_name_is_enough(data):
    doc = _doc("/private/place/private-set.json", data=data)
    _assert_aggregate_level(doc, "/private/place")
    assert doc["set"] == "validation"


def test_the_named_override_gives_a_validation_set_the_detail_of_an_ordinary_set():
    doc = _doc("/work/nlu-validation-x.json", validation_detail=True)
    results.validate(doc)
    assert doc["set"] == "validation" and doc["set_path"] == "/work/nlu-validation-x.json"
    assert {"sign", "status"} <= set(next(c for c in doc["cases"] if c["id"] == "v2"))
    assert any(f["detail"] for f in doc["failures"])
    assert any(".sign." in i for i in _ids(doc))


def test_the_override_never_lifts_the_sealed_rule():
    doc = _doc("/work/nlu-sealed-validation.json", validation_detail=True)
    _assert_aggregate_level(doc, "/work")
    assert doc["sealed"] is True and doc["set"] == "sealed"


def test_an_ordinary_set_is_exported_as_before_whatever_the_override_says():
    plain = _doc("fixtures/eval/nlu-dev.json", data={"version": 1, "kind": "a dev set"})
    forced = _doc(
        "fixtures/eval/nlu-dev.json",
        data={"version": 1, "kind": "a dev set"},
        validation_detail=True,
    )
    assert plain == forced
    assert plain["set"] == "dev" and plain["set_path"] == "fixtures/eval/nlu-dev.json"
    assert {"sign", "status"} <= set(plain["cases"][0])
    assert any(".sign." in i for i in _ids(plain))


# --- the sealed level itself drops the per-sign rows --------------------------------------------


def test_a_sealed_export_holds_no_per_sign_row():
    doc = _doc("/work/nlu-sealed-x.json")
    _assert_aggregate_level(doc, "/work")
    assert doc["sealed"] is True


# --- through the two commands that write the file -----------------------------------------------


def _cases_json():
    return [
        {
            "id": "V-001",
            "text": f"alpha beta {MARKER}",
            "visit_type": "antenatal",
            "target": "ANC_FEVER",
            "mentions": [{"sign": "ANC_FEVER", "status": "present"}],
        },
        {
            "id": "V-002",
            "text": f"gamma {MARKER}",
            "visit_type": "newborn",
            "target": "none",
            "mentions": [],
        },
    ]


def _validation_file(tmp_path, name="nlu-validation-synthetic.json"):
    path = tmp_path / name
    path.write_text(json.dumps({"version": 1, "cases": _cases_json()}), encoding="utf-8")
    return path


def test_eval_nlu_json_of_a_validation_set_is_aggregate_only(tmp_path, capsys):
    path = _validation_file(tmp_path)
    target = tmp_path / "run.json"
    assert eval_nlu.main(["--set", str(path), "--json", str(target), "--quiet-failures"]) == 0
    doc = results.read_json(target)
    text = target.read_text(encoding="utf-8")
    assert doc["set"] == "validation" and "set_path" not in doc
    assert all(set(c) == {"id", "klass"} for c in doc["cases"])
    assert MARKER not in text and str(path) not in text and "ANC_FEVER" not in text


def test_eval_nlu_override_flag_writes_the_detail(tmp_path, capsys):
    path = _validation_file(tmp_path)
    target = tmp_path / "run.json"
    argv = ["--set", str(path), "--json", str(target), "--quiet-failures"]
    assert eval_nlu.main([*argv, "--allow-validation-detail"]) == 0
    doc = results.read_json(target)
    assert doc["set_path"].endswith("nlu-validation-synthetic.json")
    assert any("sign" in c for c in doc["cases"])


def test_the_documented_eval_command_writes_an_aggregate_run_for_a_validation_set(tmp_path, capsys):
    path = _validation_file(tmp_path)
    out = tmp_path / "latest.json"
    argv = ["--suites", "nlu", "--nlu-set", str(path), "--out", str(out)]
    assert eval_main(argv, git_sha=lambda: SHA) == 0
    doc = results.read_json(out)
    (run,) = doc["runs"]
    text = out.read_text(encoding="utf-8")
    assert run["set"] == "validation" and "set_path" not in run
    assert all(set(c) == {"id", "klass"} for c in run["cases"])
    assert all(f["detail"] == "" for f in run["failures"])
    assert MARKER not in text and str(tmp_path) not in text and "ANC_FEVER" not in text
    assert not [m["id"] for m in run["metrics"] if ".sign." in m["id"] or ".flip." in m["id"]]
