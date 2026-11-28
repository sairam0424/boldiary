"""The shared result schema (version 1): builders, the validator and the stable JSON text."""

import copy
import json

import pytest
from scripts.evalkit import results
from scripts.evalkit.results import (
    SchemaError,
    failure,
    merged_document,
    metrics_of,
    rate_metric,
    run_document,
    validate,
    value_metric,
)


def _run(**extra):
    metrics = [
        rate_metric("nlu.dev.red_present_strict", "red, raised as red", 8, 10, "higher"),
        value_metric("speech.clean.wer", "word error rate", 0.25, 0.2, 0.3, 120, "lower"),
    ]
    return run_document(
        suite="nlu",
        set_name="dev",
        git_sha="abc123",
        created="",
        metrics=metrics,
        failures=[failure("D0001", "missed", "ANC_BLEEDING present")],
        **extra,
    )


def test_a_rate_metric_carries_k_n_rate_and_a_wilson_interval():
    metric = rate_metric("numbers.bp", "bp exact", 95, 100, "higher")
    assert metric["k"] == 95 and metric["n"] == 100 and metric["rate"] == 0.95
    assert 0.88 < metric["low"] < 0.89 and 0.97 < metric["high"] < 0.98
    assert set(metric) == {"id", "label", "k", "n", "rate", "low", "high", "direction"}


def test_a_value_metric_carries_value_interval_n_and_direction():
    metric = value_metric("speech.clean.wer", "wer", 0.25, 0.2, 0.3, 120, "lower")
    assert set(metric) == {"id", "label", "value", "low", "high", "n", "direction"}


def test_a_rate_metric_of_zero_cases_is_refused_rather_than_invented():
    with pytest.raises(ValueError):
        rate_metric("x", "no cases", 0, 0, "higher")


def test_a_valid_run_document_passes_and_has_the_fields_of_the_schema():
    doc = _run()
    validate(doc)
    assert set(doc) >= {"schema", "suite", "set", "git_sha", "created", "metrics", "failures"}
    assert doc["schema"] == 1 and doc["created"] == ""


def test_extra_keys_are_kept_and_do_not_break_validation():
    doc = _run(sealed=False, set_path="fixtures/eval/nlu-dev.json")
    validate(doc)
    assert doc["set_path"].endswith("nlu-dev.json")


def _change(path, value):
    def edit(doc):
        node = doc
        for key in path[:-1]:
            node = node[key]
        if value is _DELETE:
            del node[path[-1]]
        else:
            node[path[-1]] = value

    return edit


_DELETE = object()
CASES = [
    ("schema", _change(["schema"], 2)),
    ("suite", _change(["suite"], _DELETE)),
    ("set", _change(["set"], 7)),
    ("git_sha", _change(["git_sha"], None)),
    ("created", _change(["created"], _DELETE)),
    ("metrics", _change(["metrics"], "none")),
    ("failures", _change(["failures"], _DELETE)),
    ("metrics[0].id", _change(["metrics", 0, "id"], "")),
    ("metrics[0].label", _change(["metrics", 0, "label"], _DELETE)),
    ("metrics[0].k", _change(["metrics", 0, "k"], 11)),  # k above n
    ("metrics[0].k", _change(["metrics", 0, "k"], -1)),
    ("metrics[0].n", _change(["metrics", 0, "n"], 0)),
    ("metrics[0].rate", _change(["metrics", 0, "rate"], 0.1)),
    ("metrics[0].direction", _change(["metrics", 0, "direction"], "up")),
    ("metrics[0].direction", _change(["metrics", 0, "direction"], _DELETE)),
    ("metrics[0].low", _change(["metrics", 0, "low"], 0.99)),  # low above high
    ("metrics[0].high", _change(["metrics", 0, "high"], "high")),
    ("metrics[1].value", _change(["metrics", 1, "value"], "x")),
    ("metrics[1].low", _change(["metrics", 1, "low"], 0.5)),
    ("metrics[1].n", _change(["metrics", 1, "n"], _DELETE)),
    ("failures[0].klass", _change(["failures", 0, "klass"], _DELETE)),
    ("failures[0].id", _change(["failures", 0, "id"], 5)),
]


@pytest.mark.parametrize(
    ("field", "edit"), CASES, ids=[f"{n}-{i}" for i, (n, _) in enumerate(CASES)]
)
def test_each_malformed_document_fails_with_a_message_naming_the_field(field, edit):
    doc = copy.deepcopy(_run())
    edit(doc)
    with pytest.raises(SchemaError) as stop:
        validate(doc)
    assert field in str(stop.value)


def test_a_metric_with_neither_a_rate_nor_a_value_is_refused():
    doc = _run()
    doc["metrics"][0] = {"id": "a", "label": "a", "low": 0.1, "high": 0.2, "direction": "higher"}
    with pytest.raises(SchemaError, match=r"metrics\[0\]"):
        validate(doc)


def test_a_document_that_is_not_an_object_is_refused():
    with pytest.raises(SchemaError):
        validate([])


def test_a_repeated_metric_id_is_refused():
    doc = _run()
    doc["metrics"].append(copy.deepcopy(doc["metrics"][0]))
    with pytest.raises(SchemaError, match="repeated"):
        validate(doc)


def test_all_problems_are_reported_together():
    doc = _run()
    doc["schema"] = 9
    doc["metrics"][0]["direction"] = "sideways"
    found = results.problems(doc)
    assert len(found) == 2


# --- the merged document ---------------------------------------------------------------------


def test_a_merged_document_holds_the_runs_and_validates_each_of_them():
    other = run_document(
        suite="numbers",
        set_name="grid",
        git_sha="abc123",
        created="",
        metrics=[rate_metric("numbers.bp", "bp", 5, 5, "higher")],
        failures=[],
    )
    merged = merged_document(git_sha="abc123", created="", runs=[_run(), other], failed=[])
    validate(merged)
    assert merged["partial"] is False and results.is_partial(merged) is False
    assert [m["id"] for m in metrics_of(merged)] == [
        "nlu.dev.red_present_strict",
        "speech.clean.wer",
        "numbers.bp",
    ]


def test_a_bad_run_inside_a_merged_document_is_named_by_its_position():
    bad = _run()
    bad["metrics"][0]["direction"] = "sideways"
    merged = merged_document(git_sha="x", created="", runs=[bad], failed=[])
    with pytest.raises(SchemaError, match=r"runs\[0\]\.metrics\[0\]\.direction"):
        validate(merged)


def test_the_same_metric_id_in_two_runs_is_refused():
    merged = merged_document(git_sha="x", created="", runs=[_run(), _run()], failed=[])
    with pytest.raises(SchemaError, match="repeated"):
        validate(merged)


def test_a_failed_suite_makes_the_merged_document_partial():
    failed = [{"suite": "speech", "set": "speech-corpus", "reason": "cannot reach the stack"}]
    merged = merged_document(git_sha="x", created="", runs=[_run()], failed=failed)
    validate(merged)
    assert merged["partial"] is True and results.is_partial(merged) is True


def test_a_merged_document_without_its_partial_marker_is_refused():
    merged = merged_document(git_sha="x", created="", runs=[_run()], failed=[])
    del merged["partial"]
    with pytest.raises(SchemaError, match="partial"):
        validate(merged)


def test_a_failed_entry_needs_a_suite_and_a_reason():
    merged = merged_document(git_sha="x", created="", runs=[], failed=[{"suite": "speech"}])
    with pytest.raises(SchemaError, match=r"failed\[0\]\.reason"):
        validate(merged)


# --- the JSON text ---------------------------------------------------------------------------


def test_the_json_text_is_stable_sorted_and_ends_with_a_newline():
    first = results.dumps(_run())
    second = results.dumps(json.loads(first))
    assert first == second and first.endswith("\n")
    assert first.index('"created"') < first.index('"failures"') < first.index('"metrics"')


def test_write_and_read_round_trip(tmp_path):
    path = tmp_path / "deep" / "latest.json"
    doc = _run()
    results.write_json(path, doc)
    assert results.read_json(path) == doc


def test_reading_a_file_that_is_not_a_valid_document_raises_a_schema_error(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text('{"schema": 1}', encoding="utf-8")
    with pytest.raises(SchemaError):
        results.read_json(path)
    path.write_text("not json", encoding="utf-8")
    with pytest.raises(SchemaError):
        results.read_json(path)


def test_is_sealed_reads_the_flag_of_a_run_document():
    assert results.is_sealed(_run(sealed=True)) is True
    assert results.is_sealed(_run()) is False
