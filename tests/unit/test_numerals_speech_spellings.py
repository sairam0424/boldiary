"""R5: spellings of the number words 1 to 99 that a speech engine or a typist produces.

The independent table `tests/support/hindi_numbers.py` is untouched; each case below is a spelling
that is NOT in it, with the value it must read. The classes: a doubled consonant written single (पचीस)
or the other way round, a nasal or a vowel added or dropped (चौंतालीस), ब for व before the ending
(बानबे), and the 40s, 80s and 90s, where the stems are least regular. Spellings that fold to the
table word already (a short or a long vowel, a nukta, a chandrabindu) are not listed: `fold` joins
them.
"""

import pytest
from app.domain.normalize import normalize, tokenize
from app.domain.numerals import parse_number

SPELLINGS = [
    ("पंदरह", 15),
    ("सतरह", 17),
    ("सत्तरह", 17),
    ("इकीस", 21),
    ("पचीस", 25),
    ("छबीस", 26),
    ("सताईस", 27),
    ("उन्तीस", 29),
    ("उनत्तीस", 29),
    ("इकत्तीस", 31),
    ("बतीस", 32),
    ("छतीस", 36),
    ("अठतीस", 38),
    ("उन्तालीस", 39),
    ("उनचालीस", 39),
    ("बियालीस", 42),
    ("तिरतालीस", 43),
    ("चौंतालीस", 44),
    ("चौतालीस", 44),
    ("चौआलीस", 44),
    ("छयालीस", 46),
    ("अठतालीस", 48),
    ("उन्चास", 49),
    ("इकावन", 51),
    ("बाबन", 52),
    ("चौअन", 54),
    ("छपन", 56),
    ("सतावन", 57),
    ("उनसट", 59),
    ("इकसट", 61),
    ("बासट", 62),
    ("तिरेसठ", 63),
    ("चौसट", 64),
    ("छयासठ", 66),
    ("अरसठ", 68),
    ("सतर", 70),
    ("इकहतर", 71),
    ("बहतर", 72),
    ("सतत्तर", 77),
    ("उन्नासी", 79),
    ("असी", 80),
    ("इकयासी", 81),
    ("बियासी", 82),
    ("छयासी", 86),
    ("सतासी", 87),
    ("अठासी", 88),
    ("अठ्ठासी", 88),
    ("नबे", 90),
    ("इकानवे", 91),
    ("इक्यानबे", 91),
    ("बानबे", 92),
    ("बयानवे", 92),
    ("तिरानबे", 93),
    ("चौरानबे", 94),
    ("पचानबे", 95),
    ("छयानवे", 96),
    ("छियानबे", 96),
    ("सतानवे", 97),
    ("सत्तानबे", 97),
    ("अट्ठानबे", 98),
    ("अठ्ठानवे", 98),
    ("निन्यानबे", 99),
    ("निन्नानबे", 99),
]


def number_of(word):
    tokens = tokenize(normalize(word))
    span = parse_number(tokens, 0)
    return None if span is None or span.end_tok != len(tokens) else span.value


@pytest.mark.parametrize(("word", "value"), SPELLINGS)
def test_a_spelling_variant_of_a_number_word_reads_its_value(word, value):
    assert number_of(word) == value


@pytest.mark.parametrize(
    ("spoken", "value"),
    [
        ("एक सौ चौंतालीस", 144),
        ("एक सौ अठासी", 188),
        ("एक सौ बानबे", 192),
        ("दो सौ पचीस", 225),
        ("सौ छयासी", 186),
    ],
)
def test_a_spelling_variant_composes_with_a_hundred(spoken, value):
    assert number_of(spoken) == value


@pytest.mark.parametrize(
    "word",
    ["चौंतीस", "चौवालीस", "अट्ठासी", "अट्ठानवे", "पंचानवे", "छासठ", "उनासी", "सत्ताईस"],
)
def test_the_spellings_that_were_already_accepted_still_read(word):
    assert number_of(word) is not None


@pytest.mark.parametrize(
    "word", ["साथ", "सा", "साठी", "असीम", "बीती", "बीबी", "तेरा", "सतरंगी", "नबी"]
)
def test_an_ordinary_word_is_never_a_number_by_the_spelling_aliases(word):
    assert number_of(word) is None
