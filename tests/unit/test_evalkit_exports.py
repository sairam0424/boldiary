"""The number grid's and the speech benchmark's JSON export, on hand-made results."""

import json

import pytest
from scripts.eval_numbers import Failure, GroupResult
from scripts.evalkit import results
from scripts.evalkit.metrics import Outcome, summarise
from scripts.evalkit.numbers_export import MAX_FAILURES_PER_GROUP, numbers_document
from scripts.evalkit.numbers_grid import Case
from scripts.evalkit.speech_export import speech_document

BP_SAYING = "बीपी एक सौ बीस बटा अस्सी है"


def _case(variant, n, control=False):
    return Case(
        "bp", variant, f"{BP_SAYING} {n}", "bp", None if control else [120, 80], control=control
    )


def _group(hits, total, variants, failures=()):
    return GroupResult(total, hits, tuple(failures), variants)


def _numbers(limit=None, failures=()):
    positives = {
        "bp": _group(7, 10, {"before-cue": (3, 5), "plain": (4, 5), "empty": (0, 0)}, failures),
        "hb": _group(5, 5, {"point": (5, 5)}),
    }
    controls = {"bp": _group(4, 4, {"phone": (4, 4)}), "hb": _group(2, 3, {"clock": (2, 3)})}
    return numbers_document(positives, controls, limit=limit, git_sha="abc", created="")


def _by_id(doc):
    return {m["id"]: m for m in doc["metrics"]}


def test_the_number_grid_has_a_metric_for_every_row_it_prints():
    doc = _numbers()
    results.validate(doc)
    by_id = _by_id(doc)
    assert (doc["suite"], doc["set"]) == ("numbers", "grid")
    assert (by_id["numbers.bp"]["k"], by_id["numbers.bp"]["n"]) == (7, 10)
    assert by_id["numbers.bp.before_cue"]["n"] == 5  # a hyphen becomes an underscore
    assert by_id["numbers.hb.point"]["k"] == 5
    assert by_id["numbers.control.bp"]["k"] == 4
    assert by_id["numbers.control.hb.clock"]["n"] == 3
    assert all(m["direction"] == "higher" for m in doc["metrics"])


def test_a_variant_without_cases_has_no_metric():
    assert "numbers.bp.empty" not in _by_id(_numbers())


def test_a_limited_sample_says_so_in_the_set_name():
    assert _numbers(limit=5)["set"] == "grid-sample-5"


def test_failures_carry_the_sentence_the_expectation_and_what_was_read():
    failing = [Failure(_case("plain", 1), "[130, 80] uncertain=False")]
    doc = _numbers(failures=failing)
    (one,) = doc["failures"]
    assert one["klass"] == "positive:plain" and one["id"] == "bp:positive:1"
    assert BP_SAYING in one["detail"] and "[130, 80]" in one["detail"]


def test_failures_are_capped_per_group_and_ids_stay_unique():
    many = [Failure(_case("plain", n), "x") for n in range(100)]
    doc = _numbers(failures=many)
    assert len(doc["failures"]) == MAX_FAILURES_PER_GROUP
    assert len({f["id"] for f in doc["failures"]}) == len(doc["failures"])


def test_a_control_failure_is_marked_as_a_control():
    controls = {"bp": _group(3, 4, {"phone": (3, 4)}, [Failure(_case("phone", 9, True), "[1, 2]")])}
    doc = numbers_document(
        {"bp": _group(1, 1, {"plain": (1, 1)})}, controls, limit=None, git_sha="", created=""
    )
    assert [f["klass"] for f in doc["failures"]] == ["control:phone"]


# --- speech ----------------------------------------------------------------------------------

_HIT = Outcome(BP_SAYING, BP_SAYING, (120, 80), frozenset(), (120, 80), False, frozenset())
_MISS = Outcome("खून नहीं रुक रहा", "", None, frozenset({"ANC_BLEEDING"}), None, False, frozenset())
_BAD = Outcome(BP_SAYING, "", (120, 80), frozenset(), None, False, frozenset())


def _rows(names=("clean", "noise10", "text-only", "silence")):
    return [(name, summarise([_HIT, _MISS, _HIT, _BAD], seed=3)) for name in names]


def _speech(rows=None):
    return speech_document(
        rows or _rows(), corpus_size=4, seed=20261128, stream_errors=1, git_sha="abc", created=""
    )


def test_the_speech_document_has_the_brief_ids_and_validates():
    doc = _speech()
    results.validate(doc)
    by_id = _by_id(doc)
    assert (doc["suite"], doc["set"]) == ("speech", "speech-corpus")
    for name in ("clean.bp_exact", "clean.red_recall", "clean.wer", "noise10.bp_exact"):
        assert f"speech.{name}" in by_id
    assert "speech.text_only.bp_exact" in by_id  # a hyphen becomes an underscore
    assert (doc["seed"], doc["corpus_size"], doc["stream_errors"]) == (20261128, 4, 1)


def test_wer_and_cer_are_value_metrics_with_their_own_interval_and_a_count():
    by_id = _by_id(_speech())
    for name in ("wer", "cer"):
        metric = by_id[f"speech.clean.{name}"]
        assert "k" not in metric and metric["direction"] == "lower"
        assert metric["low"] <= metric["value"] <= metric["high"] and metric["n"] > 0
    assert by_id["speech.clean.wer"]["n"] == _rows()[0][1].wer_words
    assert by_id["speech.clean.cer"]["n"] == _rows()[0][1].cer_chars


def test_the_k_of_n_rows_use_the_counts_the_table_prints():
    summary = _rows()[0][1]
    by_id = _by_id(_speech())
    bp = by_id["speech.clean.bp_exact"]
    assert (bp["k"], bp["n"], bp["direction"]) == (summary.bp_hits, summary.bp_total, "higher")
    red = by_id["speech.clean.red_recall"]
    assert (red["k"], red["n"]) == (summary.red_hits, summary.red_total)
    alarm = by_id["speech.clean.false_alarm"]
    assert (alarm["k"], alarm["n"], alarm["direction"]) == (
        summary.false_alarms,
        summary.no_red_total,
        "lower",
    )
    assert by_id["speech.clean.number_words"]["n"] == summary.number_total
    empty = by_id["speech.clean.empty_transcript"]
    assert (empty["k"], empty["n"], empty["direction"]) == (summary.empty_heard, summary.n, "lower")


def test_the_silence_floor_is_gated_the_other_way_round():
    by_id = _by_id(_speech())
    assert by_id["speech.silence.wer"]["direction"] == "higher"
    assert by_id["speech.silence.bp_exact"]["direction"] == "lower"
    assert by_id["speech.silence.empty_transcript"]["direction"] == "higher"
    assert by_id["speech.clean.wer"]["direction"] == "lower"


def test_a_row_with_no_cases_has_no_metric():
    only_text = [Outcome("बुखार नहीं है", "बुखार नहीं है", None, frozenset(), None, False, frozenset())]
    doc = _speech([("clean", summarise(only_text, seed=1))])
    ids = _by_id(doc)
    assert "speech.clean.bp_exact" not in ids and "speech.clean.red_recall" not in ids
    assert "speech.clean.false_alarm" in ids


def test_the_export_is_text_free_json_that_round_trips():
    doc = _speech()
    assert json.loads(results.dumps(doc)) == doc
    assert BP_SAYING not in results.dumps(doc)


@pytest.mark.parametrize("name", ["clean", "noise20", "noise10", "noise5", "phone", "babble10"])
def test_every_audio_condition_gets_the_same_set_of_rows(name):
    ids = {m["id"] for m in _speech(_rows((name,)))["metrics"]}
    assert {f"speech.{name}.{suffix}" for suffix in ("wer", "cer", "bp_exact")} <= ids
