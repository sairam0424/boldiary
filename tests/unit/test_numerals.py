import pytest
from app.domain.normalize import fold, normalize, tokenize
from app.domain.numerals import find_numbers, number_to_words, parse_number, to_words
from tests.support.hindi_numbers import WORDS_0_99


def span(text, i=0):
    t = tokenize(normalize(text))
    return t, parse_number(t, i)


@pytest.mark.parametrize("n", range(100))
def test_table_word_parses(n):  # every irregular form 0..99
    t, s = span(WORDS_0_99[n])
    assert s.value == n and s.end_tok == len(t) and not s.uncertain


@pytest.mark.parametrize("n", range(100))
def test_to_words_matches_table(n):
    assert to_words(n) == WORDS_0_99[n]


def test_fold_keys_unique():
    assert len({fold(w) for w in WORDS_0_99}) == 100


ALIASES = [
    ("छः", 6),
    ("छे", 6),
    ("अठाईस", 28),
    ("चवालीस", 44),
    ("तिरेपन", 53),
    ("अठावन", 58),
    ("उनासी", 79),
    ("अठानवे", 98),
]
CASES = [
    ("एक सौ बीस", 120),
    ("सवा सौ", 125),
    ("डेढ़ सौ", 150),
    ("ढाई सौ", 250),
    ("पौने दो सौ", 175),
    ("साढ़े तीन सौ", 350),
    ("सवा दो सौ", 225),
    ("एक हज़ार दो सौ पचास", 1250),
    ("ढाई हज़ार", 2500),
    ("डेढ़ हज़ार", 1500),
    ("साढ़े चार हज़ार", 4500),
    ("दो हज़ार", 2000),
    ("एक हज़ार", 1000),
    ("हज़ार", 1000),
    ("सौ", 100),
    ("सौ बीस", 120),
    ("बारह सौ", 1200),
    ("एक सौ एक", 101),
    ("नौ सौ निन्यानवे", 999),
    ("साढ़े पैंसठ", 65.5),
    ("साढ़े पाँच", 5.5),
    ("सवा दो", 2.25),
    ("पौने तीन", 2.75),
    ("डेढ़", 1.5),
    ("ढाई", 2.5),
    ("सवा", 1.25),
    ("आठ पॉइंट पाँच", 8.5),
    ("छत्तीस पॉइंट आठ", 36.8),
    ("निन्यानवे पॉइंट छह", 99.6),
    ("दो पॉइंट शून्य पाँच", 2.05),
    ("दो दशमलव सात पाँच", 2.75),
    ("एक सौ बीस पॉइंट पाँच", 120.5),
    ("120", 120),
    ("36.8", 36.8),
    ("१२०", 120),
    ("शून्य", 0),
]


@pytest.mark.parametrize("text,value", ALIASES + CASES)
def test_full_span(text, value):
    t, s = span(text)
    assert s.value == pytest.approx(value) and s.end_tok == len(t) and not s.uncertain


def test_lakh_uncertain():
    s = span("पाँच लाख")[1]
    assert s.value == 500000 and s.uncertain


def test_find_numbers():
    c = normalize("सीता देवी बीपी एक सौ बीस बटा अस्सी")
    n = find_numbers(tokenize(c))
    assert [x.value for x in n] == [120, 80] and [c[x.start : x.end] for x in n] == [
        "एक सौ बीस",
        "अस्सी",
    ]


def test_span_offsets():
    c = normalize("बीपी एक सौ बीस")
    s = parse_number(tokenize(c), 1)
    assert (s.start_tok, s.end_tok, c[s.start : s.end]) == (1, 4, "एक सौ बीस")


def test_sau_lookalike_is_not_a_number():
    assert find_numbers(tokenize(normalize("बच्चा सो रहा है"))) == []


@pytest.mark.parametrize("w", ["साढ़े", "पौने"])
def test_fraction_prefix_needs_a_number(w):
    assert span(w)[1] is None


SPOKEN = {
    100: "सौ",
    101: "एक सौ एक",
    120: "एक सौ बीस",
    150: "एक सौ पचास",
    200: "दो सौ",
    999: "नौ सौ निन्यानवे",
    1000: "एक हज़ार",
    1100: "एक हज़ार एक सौ",
    1250: "एक हज़ार दो सौ पचास",
    2500: "दो हज़ार पाँच सौ",
    9999: "नौ हज़ार नौ सौ निन्यानवे",
}


@pytest.mark.parametrize("n,words", SPOKEN.items())
def test_to_words_round_trip(n, words):
    assert to_words(n) == words and span(words)[1].value == n


def test_to_words_range():
    for bad in (-1, 10000):
        with pytest.raises(ValueError):
            to_words(bad)


@pytest.mark.parametrize(
    "v,w",
    [
        (2.7, "दो पॉइंट सात"),
        (65.5, "पैंसठ पॉइंट पाँच"),
        (150, "एक सौ पचास"),
        (36.8, "छत्तीस पॉइंट आठ"),
        (2.0, "दो"),
        (2.75, "दो पॉइंट सात पाँच"),
        (0.5, "शून्य पॉइंट पाँच"),
        (2.05, "दो पॉइंट शून्य पाँच"),
    ],
)
def test_number_to_words(v, w):
    assert number_to_words(v) == w
