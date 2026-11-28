"""The FLEURS run's machine-readable export on hand-made runs: ids, numbers, directions, privacy.

No real FLEURS text: the sentences are the golden blood-pressure cases, as in the scoring tests.
"""

import json
from typing import Any

import pytest
from scripts.evalkit import results
from scripts.evalkit.external import Manifest, parse_tsv
from scripts.evalkit.external_export import external_document
from scripts.evalkit.external_score import CUT, FAILED, SCORED, ClipRun, build_rows

ROW_WORDS = "बीपी एक सौ बीस बटा अस्सी है"  # 7 words, 27 characters, no digit
ROW_ASCII = "बीपी 120 बटा 80"  # 4 words, 15 characters, with digits
REVISION = "d" * 40
SEED = 11
IDS = ("a.wav", "b.wav", "c.wav", "d.wav", "e.wav", "f.wav")
MANIFEST = Manifest("google/fleurs", "hi_in", "test", REVISION, "note", (), IDS)


def _refs(*texts: str) -> Any:
    rows = "".join(
        f"{n}\t{clip}\t{text}\t{text}\ttok\t1\tMALE\n"
        for n, (clip, text) in enumerate(zip(IDS, texts, strict=False))
    )
    return parse_tsv(rows, IDS[: len(texts)])


def _run(clip: str, heard: str, status: str = SCORED, reason: str = "silence") -> ClipRun:
    return ClipRun(clip, 5.0, status, heard, reason)


def _mixed() -> tuple[dict[str, Any], list[Any], list[ClipRun]]:
    """Six selected clips: three scored (one empty), one cut, two refused or failed."""
    refs = _refs(ROW_WORDS, ROW_ASCII, ROW_WORDS, ROW_WORDS, ROW_WORDS, ROW_WORDS)
    runs = [
        _run("a.wav", ROW_WORDS),  # exact: 0 of 7 words, 0 of 27 characters
        _run("b.wav", "", reason="no_speech"),  # empty: 4 of 4 words, 15 of 15 characters
        _run("c.wav", ROW_WORDS),  # exact
        _run("d.wav", ROW_WORDS, CUT, "max_turn"),
        _run("e.wav", "", FAILED, "busy"),
        _run("f.wav", "", FAILED, "OSError: connection reset"),
    ]
    rows = build_rows(refs, runs, SEED)
    doc = external_document(MANIFEST, runs, rows, seed=SEED, git_sha="abc", created="")
    return doc, rows, runs


def _by_id(doc: dict[str, Any]) -> dict[str, Any]:
    return {m["id"]: m for m in doc["metrics"]}


def test_the_document_is_valid_and_names_the_suite_and_the_set():
    doc, _, _ = _mixed()
    results.validate(doc)
    assert (doc["suite"], doc["set"]) == ("external", "fleurs-hi_in-test")
    assert (doc["git_sha"], doc["created"], doc["failures"]) == ("abc", "", [])
    assert doc["dataset"] == "google/fleurs" and doc["seed"] == SEED
    assert REVISION in doc["note"]


def test_the_error_rates_are_corpus_totals_with_the_interval_the_run_computed():
    doc, rows, _ = _mixed()
    by_id = _by_id(doc)
    everything, no_digit = rows[0], rows[1]
    wer = by_id["external.wer"]
    assert (wer["n"], wer["value"]) == (18, 4 / 18)  # 4 missed words of 7 + 4 + 7, not a mean
    assert (wer["low"], wer["high"]) == (everything.wer.low, everything.wer.high)
    cer = by_id["external.cer"]
    assert (cer["n"], cer["value"]) == (69, 15 / 69)
    assert (cer["low"], cer["high"]) == (everything.cer.low, everything.cer.high)
    plain = by_id["external.wer_no_digit"]
    assert (plain["n"], plain["value"]) == (14, 0.0)
    assert (plain["low"], plain["high"]) == (no_digit.wer.low, no_digit.wer.high)
    assert by_id["external.cer_no_digit"]["n"] == 54


def test_the_counts_are_k_of_n_rates_and_the_error_rates_are_not():
    by_id = _by_id(_mixed()[0])
    counts = {
        name: (by_id[f"external.{name}"]["k"], by_id[f"external.{name}"]["n"])
        for name in ("clips_scored", "clips_cut", "clips_failed", "clips_empty")
    }
    assert counts == {
        "clips_scored": (3, 6),
        "clips_cut": (1, 6),
        "clips_failed": (2, 6),
        "clips_empty": (1, 3),  # the empty hypotheses are counted over the scored clips
    }
    assert all("value" in by_id[f"external.{name}"] for name in ("wer", "cer", "wer_no_digit"))


def test_every_metric_says_which_way_is_better():
    by_id = _by_id(_mixed()[0])
    higher = {name for name, metric in by_id.items() if metric["direction"] == "higher"}
    assert higher == {"external.clips_scored"}
    assert {m["direction"] for m in by_id.values()} == {"higher", "lower"}


def test_the_document_holds_no_clip_id_no_reference_and_no_hypothesis():
    doc, _, _ = _mixed()
    text = json.dumps(doc, ensure_ascii=False)
    for secret in (*IDS, ROW_WORDS, ROW_ASCII, "connection reset", "busy", "no_speech"):
        assert secret not in text


def test_a_set_without_a_digit_free_clip_leaves_the_no_digit_rows_out():
    refs = _refs(ROW_ASCII, ROW_ASCII)
    runs = [_run("a.wav", ROW_ASCII), _run("b.wav", "")]
    doc = external_document(
        MANIFEST, runs, build_rows(refs, runs, SEED), seed=SEED, git_sha="", created=""
    )
    results.validate(doc)
    by_id = _by_id(doc)
    assert "external.wer_no_digit" not in by_id and "external.cer_no_digit" not in by_id
    assert by_id["external.wer"]["n"] == 8


def test_a_run_where_no_clip_is_scored_has_no_error_rate_and_no_empty_count():
    refs = _refs(ROW_WORDS, ROW_WORDS)
    runs = [_run("a.wav", "", FAILED, "busy"), _run("b.wav", "", FAILED, "busy")]
    doc = external_document(
        MANIFEST, runs, build_rows(refs, runs, SEED), seed=SEED, git_sha="", created=""
    )
    results.validate(doc)
    by_id = _by_id(doc)
    assert set(by_id) == {"external.clips_scored", "external.clips_cut", "external.clips_failed"}
    assert (by_id["external.clips_scored"]["k"], by_id["external.clips_scored"]["n"]) == (0, 2)
    assert (by_id["external.clips_failed"]["k"], by_id["external.clips_failed"]["n"]) == (2, 2)


def test_a_run_of_no_clips_is_a_valid_document_without_metrics():
    doc = external_document(
        MANIFEST, [], build_rows({}, [], SEED), seed=SEED, git_sha="", created=""
    )
    results.validate(doc)
    assert doc["metrics"] == []


def test_the_row_list_must_hold_the_two_rows_the_export_reads():
    with pytest.raises(ValueError, match="rows"):
        external_document(MANIFEST, [], [], seed=SEED, git_sha="", created="")


def test_the_document_is_written_and_read_back_through_the_shared_schema(tmp_path):
    doc, _, _ = _mixed()
    target = tmp_path / "out" / "external.json"
    results.write_json(target, doc)
    assert results.read_json(target) == doc
