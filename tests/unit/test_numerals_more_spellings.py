"""R5c: more printed spellings of the number words 1 to 99, found by a mechanical sweep.

The sweep took every accepted word of `app.domain.numerals` and made its single-edit variants: ब for
व and back, a doubled consonant written single or the other way round, ट्ठ for ठ्ठ. Each variant that
was not yet read was looked up in printed Hindi (government orders, court orders, press releases, the
Jain and Puranic texts, printed number lists); only a spelling found there is listed below. The three
that started this (चौवीस, छव्वीस, नव्वे) are the ब-for-व spellings of the table words चौबीस, छब्बीस and
नब्बे. A variant nobody prints (a word-initial व for ब as in वीस, a doubled consonant at the end of a
word) stays unread: its test is the last block.
"""

import pytest
from app.domain.normalize import normalize, tokenize
from app.domain.numerals import parse_number

SPELLINGS = [
    ("अठ्ठारह", 18),
    ("चौवीस", 24),
    ("छव्वीस", 26),
    ("इक्याबन", 51),
    ("चौबन", 54),
    ("अठ्ठावन", 58),
    ("नव्वे", 90),
    ("इकानबे", 91),
    ("बयानबे", 92),
    ("पंचानबे", 95),
    ("छयानबे", 96),
    ("सतानबे", 97),
    ("अठानबे", 98),
    ("अठ्ठानबे", 98),
]


def number_of(word):
    tokens = tokenize(normalize(word))
    span = parse_number(tokens, 0)
    return None if span is None or span.end_tok != len(tokens) else span.value


@pytest.mark.parametrize(("word", "value"), SPELLINGS)
def test_a_printed_spelling_variant_reads_its_value(word, value):
    assert number_of(word) == value


@pytest.mark.parametrize(
    ("spoken", "value"),
    [
        ("एक सौ चौवीस", 124),
        ("एक सौ छव्वीस", 126),
        ("दो सौ नव्वे", 290),
        ("सौ चौबन", 154),
        ("एक सौ अठ्ठारह", 118),
        ("एक सौ पंचानबे", 195),
    ],
)
def test_a_printed_spelling_variant_composes_with_a_hundred(spoken, value):
    assert number_of(spoken) == value


@pytest.mark.parametrize(
    ("word", "value"),
    [("चौबीस", 24), ("छब्बीस", 26), ("नब्बे", 90), ("छबीस", 26), ("नबे", 90), ("अट्ठारह", 18)],
)
def test_the_table_word_and_the_spellings_read_before_still_read(word, value):
    assert number_of(word) == value


@pytest.mark.parametrize(
    "word",
    [
        "नवाब",  # nawab: starts like नव्वे
        "नवीन",
        "नव",
        "नव्य",
        "बयान",  # a statement: the stem of बयानबे
        "पंचानन",
        "पंचायत",
        "चौबे",  # a surname: looks like चौबन
        "चौबारा",
        "छवि",
        "इकाई",
        "सताना",
        "अठन्नी",
        "चौक",
        "नब्बू",
    ],
)
def test_an_ordinary_word_that_looks_like_a_number_spelling_is_no_number(word):
    assert number_of(word) is None


@pytest.mark.parametrize(
    "word",
    ["वीस", "वावन", "वहत्तर", "वयासी", "वत्तीस", "चौवा", "छव्वा", "चौबीस्स", "पचास्स"],
)
def test_a_spelling_nobody_prints_is_no_number(word):
    assert number_of(word) is None
