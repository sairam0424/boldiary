"""Error rates, number-word accuracy and the per-condition tally of the speech benchmark."""

import pytest
from scripts.evalkit.metrics import (
    Outcome,
    bootstrap_interval,
    char_edits,
    corpus_rate,
    number_words_ok,
    summarise,
    word_edits,
)
from tests.helpers.wer import wer

BP_SENTENCE = "बीपी एक सौ बीस बटा अस्सी है"  # seven words; four of them are number words


# --- word and character edits --------------------------------------------------------------------


def test_identical_text_has_no_edits():
    assert word_edits(BP_SENTENCE, BP_SENTENCE) == (0, 7)


def test_one_deleted_word_is_one_edit():
    assert word_edits(BP_SENTENCE, "बीपी एक सौ बीस अस्सी है") == (1, 7)


def test_one_inserted_word_is_one_edit():
    assert word_edits(BP_SENTENCE, BP_SENTENCE + " है") == (1, 7)


def test_one_substituted_word_is_one_edit():
    assert word_edits(BP_SENTENCE, "बीपी एक सौ बीस बटा नब्बे है") == (1, 7)


@pytest.mark.parametrize(
    "ref, hyp",
    [
        (BP_SENTENCE, "बीपी एक सौ बीस अस्सी है"),
        (BP_SENTENCE, "बीपी एक सौ बीस बटा नब्बे है आज"),
        ("बच्चा दूध नहीं पी रहा", ""),
        ("खून नहीं रुक रहा", "खून रुक रहा नहीं"),
    ],
)
def test_word_edits_agree_with_the_test_helper_wer(ref, hyp):
    edits, words = word_edits(ref, hyp)
    assert edits / words == pytest.approx(wer(ref, hyp))


def test_an_empty_hypothesis_misses_every_reference_word():
    assert word_edits(BP_SENTENCE, "") == (7, 7)
    assert corpus_rate([word_edits(BP_SENTENCE, "")]) == 1.0


def test_words_are_compared_after_normalisation():
    assert word_edits("बीपी १२० बटा ८०", "बीपी 120 बटा 80") == (0, 4)
    assert word_edits("BP  Hai", "bp hai") == (0, 2)


def test_character_edits_count_code_points_of_the_normalised_text():
    assert char_edits("बटा", "बता") == (1, 3)  # ब ट ा against ब त ा
    assert char_edits("सौ", "सो") == (1, 2)  # स ौ against स ो
    assert char_edits("एक सौ", "एक सो") == (1, 5)  # the space counts as one
    assert char_edits("बीस", "") == (3, 3)
    assert char_edits("बीस", "बीस") == (0, 3)


def test_corpus_rate_weights_by_reference_length_not_by_utterance():
    short_wrong = word_edits("हाँ जी", "")  # 2 of 2 words wrong
    long_right = word_edits(BP_SENTENCE + " हाँ जी", BP_SENTENCE + " हाँ जी")  # 0 of 9
    assert corpus_rate([short_wrong, long_right]) == pytest.approx(2 / 11)  # not (1.0 + 0.0) / 2


def test_corpus_rate_of_nothing_is_nan_free():
    assert corpus_rate([]) == 0.0


# --- number words --------------------------------------------------------------------------------


def test_number_words_all_present_in_order_is_a_hit():
    assert number_words_ok(BP_SENTENCE, BP_SENTENCE) is True


def test_one_missing_number_word_is_a_miss():
    assert number_words_ok(BP_SENTENCE, "बीपी एक सौ बटा अस्सी है") is False


def test_a_number_word_in_the_wrong_order_is_a_miss():
    assert number_words_ok(BP_SENTENCE, "बीपी अस्सी बटा एक सौ बीस है") is False


def test_extra_words_in_the_hypothesis_are_ignored():
    assert number_words_ok(BP_SENTENCE, "आज बीपी एक सौ बीस पाँच बटा अस्सी है ठीक") is True


def test_a_reference_with_no_number_word_is_not_counted():
    assert number_words_ok("बुखार नहीं है", "बुखार नहीं है") is None
    assert number_words_ok("बुखार नहीं है", "") is None


def test_a_number_word_spelt_as_the_engine_spells_it_is_still_compared_exactly():
    assert number_words_ok("हीमोग्लोबिन आठ पॉइंट पाँच", "हीमोग्लोबिन आठ पॉइंट पांच") is False


# --- the interval --------------------------------------------------------------------------------

_PAIRS = [
    word_edits(BP_SENTENCE, BP_SENTENCE),
    word_edits(BP_SENTENCE, "बीपी एक सौ बीस अस्सी है"),
    word_edits("बुखार नहीं है", "बुखार है"),
    word_edits("बच्चा दूध नहीं पी रहा", ""),
    word_edits("वजन साढ़े पैंसठ किलो", "वजन साढ़े पैंसठ किलो"),
    word_edits("खून नहीं रुक रहा", "खून नहीं रुका रहा"),
]


def test_bootstrap_interval_is_the_same_for_one_seed_and_moves_with_the_seed():
    assert bootstrap_interval(_PAIRS, seed=5) == bootstrap_interval(_PAIRS, seed=5)
    assert len({bootstrap_interval(_PAIRS, seed=seed) for seed in range(10)}) > 1


def test_bootstrap_interval_contains_the_point_estimate_and_stays_in_range():
    low, high = bootstrap_interval(_PAIRS, seed=5)
    assert 0.0 <= low <= corpus_rate(_PAIRS) <= high <= 1.0
    assert low < high


def test_bootstrap_interval_of_identical_results_has_no_width():
    wrong = [word_edits(BP_SENTENCE, "")] * 5
    assert bootstrap_interval(wrong, seed=1) == (1.0, 1.0)


# --- the tally of one condition ------------------------------------------------------------------


def _outcome(**changes) -> Outcome:
    base = {
        "ref": BP_SENTENCE,
        "heard": BP_SENTENCE,
        "expected_bp": (120, 80),
        "expected_red": frozenset(),
        "got_bp": (120, 80),
        "got_bp_uncertain": False,
        "got_red": frozenset(),
    }
    return Outcome(**{**base, **changes})


def test_summary_counts_each_metric_over_its_own_denominator():
    outcomes = [
        _outcome(),  # a clean bp hit
        _outcome(got_bp=(120, 90), heard="x"),  # a wrong pair
        _outcome(got_bp_uncertain=True),  # a hit that was flagged uncertain
        _outcome(expected_bp=None, got_bp=None, ref="बुखार नहीं है", heard="बुखार नहीं है"),
        _outcome(  # a red positive that was found
            expected_bp=None,
            got_bp=None,
            ref="खून नहीं रुक रहा",
            heard="खून नहीं रुक रहा",
            expected_red=frozenset({"ANC_BLEEDING"}),
            got_red=frozenset({"ANC_BLEEDING"}),
        ),
        _outcome(  # a red positive that was missed
            expected_bp=None,
            got_bp=None,
            ref="बच्चा दूध नहीं पी रहा",
            heard="",
            expected_red=frozenset({"NB_NOT_FEEDING"}),
        ),
        _outcome(got_red=frozenset({"ANC_FEVER"})),  # a false alarm
    ]
    summary = summarise(outcomes, seed=1)
    assert summary.n == 7
    assert (summary.bp_hits, summary.bp_total, summary.bp_uncertain_hits) == (3, 4, 1)
    assert (summary.red_hits, summary.red_total) == (1, 2)
    assert (summary.false_alarms, summary.no_red_total) == (1, 5)
    assert (summary.number_hits, summary.number_total) == (3, 4)  # three refs have no number word
    assert summary.empty_heard == 1
    assert 0.0 < summary.wer < 1.0
    assert summary.wer_low <= summary.wer <= summary.wer_high


def test_all_expected_red_codes_must_be_raised_for_a_hit():
    two_codes = frozenset({"ANC_BLEEDING", "ANC_FEVER"})
    outcomes = [
        _outcome(expected_bp=None, got_bp=None, expected_red=two_codes, got_red=two_codes),
        _outcome(
            expected_bp=None,
            got_bp=None,
            expected_red=two_codes,
            got_red=frozenset({"ANC_BLEEDING"}),
        ),
    ]
    summary = summarise(outcomes, seed=1)
    assert (summary.red_hits, summary.red_total) == (1, 2)


def test_summary_of_no_outcomes_is_empty_not_a_crash():
    summary = summarise([], seed=1)
    assert (summary.n, summary.bp_total, summary.red_total, summary.no_red_total) == (0, 0, 0, 0)
    assert summary.wer == 0.0
