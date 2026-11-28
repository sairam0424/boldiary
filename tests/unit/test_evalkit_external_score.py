"""Scoring of the FLEURS sanity run: outcomes, corpus rates, empty hypotheses, cut and refused clips.

No real FLEURS text: the sentences are the golden blood-pressure cases.
"""

from typing import Any

from app.domain.normalize import normalize
from scripts.evalkit.external import parse_tsv
from scripts.evalkit.external_score import (
    CUT,
    FAILED,
    SCORED,
    ClipRun,
    Rate,
    build_rows,
    folded,
    percentile,
    read_outcome,
)

ROW_WORDS = "बीपी एक सौ बीस बटा अस्सी है"
ROW_ASCII = "बीपी 120 बटा 80"


def _tsv(*rows: tuple[str, str, str]) -> str:
    return "".join(
        f"{n}\t{clip}\t{raw}\t{norm}\ttok\t1\tMALE\n" for n, (clip, raw, norm) in enumerate(rows)
    )


def _turn_end(text: str, reason: str = "silence") -> dict[str, Any]:
    turn_end = {"t": "turn_end", "text": text, "reason": reason}
    return {"ready": {"max_turn_s": 60}, "turn_end": turn_end, "error": None}


def test_a_server_outcome_is_scored_cut_or_failed():
    assert read_outcome(_turn_end("बीपी")) == (SCORED, "बीपी", "silence")
    assert read_outcome(_turn_end("", "no_speech")) == (SCORED, "", "no_speech")
    assert read_outcome(_turn_end("बीपी", "max_turn")) == (CUT, "बीपी", "max_turn")
    busy = {"turn_end": None, "error": {"t": "error", "code": "busy", "msg": "full"}}
    assert read_outcome(busy) == (FAILED, "", "busy")
    assert read_outcome({"turn_end": None, "error": None}) == (FAILED, "", "no turn_end")


def _run(clip: str, heard: str, status: str = SCORED) -> ClipRun:
    return ClipRun(clip, 5.0, status, heard, "silence")


def _refs() -> Any:
    text = _tsv(
        ("a.wav", ROW_WORDS, ROW_WORDS),
        ("b.wav", ROW_ASCII, ROW_ASCII),
        ("c.wav", ROW_WORDS, ROW_WORDS),
        ("d.wav", ROW_WORDS, ROW_WORDS),
    )
    return parse_tsv(text, ["a.wav", "b.wav", "c.wav", "d.wav"])


def test_rows_use_corpus_totals_and_keep_cut_and_failed_clips_out_of_the_scored_rows():
    runs = [
        _run("a.wav", ROW_WORDS),  # exact: 0 of 7 words
        _run("b.wav", ""),  # empty hypothesis: 4 of 4 words missed
        _run("c.wav", ROW_WORDS, CUT),
        _run("d.wav", "", FAILED),
    ]
    rows = {row.label: row for row in build_rows(_refs(), runs, seed=3)}
    everything = rows["all scored clips"]
    assert everything.clips == 2
    assert (everything.wer.edits, everything.wer.units) == (4, 11)  # 4/11, not the mean of 0 and 1
    assert everything.wer.low <= everything.wer.value <= everything.wer.high
    assert everything.cer.edits == len(normalize(ROW_ASCII))  # the empty hypothesis misses them all
    assert rows["clips with no digit in the reference"].clips == 1
    assert rows["clips with no digit in the reference"].wer.edits == 0
    assert rows["all clips, the cut ones included"].clips == 3


def test_there_is_no_cut_row_when_nothing_was_cut():
    labels = [row.label for row in build_rows(_refs(), [_run("a.wav", ROW_WORDS)], seed=3)]
    assert "all clips, the cut ones included" not in labels
    assert labels[:2] == ["all scored clips", "clips with no digit in the reference"]


def test_a_rate_over_no_units_prints_n_a_and_a_real_zero_still_prints_as_a_number():
    assert Rate(0, 0, 0.0, 0.0).text() == "n/a"
    assert Rate(2, 11, 0.1, 0.3).text() == "0.182 (2/11; 95% CI 0.100-0.300)"
    assert Rate(0, 4, 0.0, 0.0).text() == "0.000 (0/4; 95% CI 0.000-0.000)"  # exact, not empty


def test_when_no_clip_is_scored_every_row_is_n_a():
    rows = build_rows(_refs(), [_run("a.wav", "", FAILED), _run("b.wav", "", FAILED)], seed=3)
    assert rows and all(row.clips == 0 for row in rows)
    assert all(row.wer.text() == "n/a" and row.cer.text() == "n/a" for row in rows)


def test_an_empty_subset_is_n_a_while_the_other_rows_keep_their_numbers():
    rows = {row.label: row for row in build_rows(_refs(), [_run("b.wav", ROW_ASCII)], seed=3)}
    assert rows["clips with no digit in the reference"].wer.text() == "n/a"  # b.wav has digits
    assert rows["all scored clips"].wer.text().startswith("0.000 (0/4;")


def test_the_variant_rows_measure_the_same_hypotheses_under_other_spelling_choices():
    refs = parse_tsv(_tsv(("a.wav", "बाँध", "बांध")), ["a.wav"])  # chandrabindu, then anusvara
    rows = {row.label: row for row in build_rows(refs, [_run("a.wav", "बांध")], seed=3)}
    assert rows["all scored clips"].wer.edits == 0
    assert rows["all scored, reference = raw_transcription"].wer.edits == 1
    assert rows["all scored, spellings folded with app.domain.normalize.fold"].wer.edits == 0


def test_folding_is_stable_when_normalised_again():
    for text in (ROW_WORDS, ROW_ASCII, "बाँध ज़रूरी बांध", "आँकड़ा लोगों"):
        assert normalize(folded(text)) == folded(text)


def test_percentile_is_nearest_rank():
    values = [float(n) for n in range(1, 11)]
    assert percentile(values, 0.5) == 5.0 and percentile(values, 0.9) == 9.0
    assert percentile([4.0], 0.9) == 4.0
