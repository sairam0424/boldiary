"""R5c: the look-alike lists that `app.domain.bp` reads now live in `app.domain.bp_confusables`.

The move changes no behaviour (the bp suites and the golden cases prove that); these cases pin the
module's own contract: what its cue finder returns, which words its lists hold and which ordinary
words they must not, that `bp` still offers the names `extract` imports, and that the new module
needs nothing from `bp`.
"""

import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from app.domain import bp
from app.domain.bp_confusables import (
    CONNECTOR_MAX_LEN,
    CONNECTOR_STARTS,
    CUE_ONE,
    CUE_TWO,
    FUNCTION_WORDS,
    HEARD_AS_NUMBER,
    HUNDRED_WORD,
    MISHEARD_CONNECTORS,
    SENTENCE_CLOSERS,
    doubtful_cue_spans,
    keys,
)
from app.domain.normalize import fold, normalize, tokenize

ROOT = Path(__file__).resolve().parents[2]


def spans(text):
    return doubtful_cue_spans(tokenize(normalize(text)))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("बीती एक सौ बीस बटा अस्सी", [(0, 1)]),  # one word
        ("ब्लड परेशर एक सौ बीस बटा अस्सी", [(0, 2)]),  # two words
        ("ब्लडप्रेशर एक सौ बीस बटा अस्सी", [(0, 1)]),  # the same two words run together
        ("एक सौ बीस बटा अस्सी बीपीओ", [(5, 6)]),  # a sound after the letter names
        ("बी पी एक सौ बीस बटा अस्सी", [(0, 2)]),  # two letter names
        ("बीती एक सौ बीस बटा अस्सी नीति", [(0, 1), (6, 7)]),  # two cues in one utterance
        ("बीबी एक सौ बीस बटा अस्सी", []),  # wife is no cue
        ("बी बी एक सौ बीस बटा अस्सी", []),  # ... written as two words either
        ("एक सौ बीस बटा अस्सी", []),
        ("", []),
    ],
)
def test_the_cue_finder_returns_the_first_token_and_the_token_after(text, expected):
    assert spans(text) == expected


def test_a_token_that_already_is_a_real_cue_is_never_a_doubtful_one():
    tokens = tokenize(normalize("बीती एक सौ बीस"))
    real = [replace(tokens[0], canon="BP"), *tokens[1:]]
    assert doubtful_cue_spans(real) == []


def test_the_lists_hold_the_look_alikes_and_leave_the_wife_word_out():
    assert keys("बीती", "बीपीओ", "ब्लडप्रेशर") <= CUE_ONE
    assert keys("बीबी") & CUE_ONE == frozenset()
    assert (fold(normalize("ब्लड")), fold(normalize("परेशर"))) in CUE_TWO
    assert (fold(normalize("बी")), fold(normalize("बी"))) not in CUE_TWO


def test_the_heard_as_number_map_turns_two_ordinary_words_into_number_words():
    assert HEARD_AS_NUMBER == {fold(normalize("साथ")): "साठ", fold(normalize("सा")): HUNDRED_WORD}
    assert HUNDRED_WORD == "सौ"
    assert fold(normalize("साठ")) not in HEARD_AS_NUMBER


def test_the_connector_lists_keep_the_real_connector_out_and_the_stop_words_in():
    assert keys("बता", "बट्टा", "बाटी") <= MISHEARD_CONNECTORS
    assert keys("बटा") & MISHEARD_CONNECTORS == frozenset()
    assert keys("में", "नहीं", "है") <= FUNCTION_WORDS
    assert keys("है", "और") <= SENTENCE_CLOSERS
    assert CONNECTOR_STARTS == ("ब", "प")
    assert CONNECTOR_MAX_LEN == 6


def test_bp_still_offers_the_names_that_extract_imports():
    for name in ("SCHEDULE_WORDS", "Heard", "bp_check", "find_bp", "BpResult", "Parsed"):
        assert hasattr(bp, name)


def test_the_new_module_needs_nothing_from_bp():
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); import app.domain.bp_confusables; "
        "sys.exit(1 if 'app.domain.bp' in sys.modules else 0)"
    )
    done = subprocess.run([sys.executable, "-I", "-c", code, str(ROOT)], check=False)
    assert done.returncode == 0
