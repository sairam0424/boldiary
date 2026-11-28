"""Hindi spoken numbers: words to values (`parse_number`) and values back to words (`to_words`).

Pure functions over the tokens of `app.domain.normalize`. Grammar read left to right:

    NUM := FRAC? SMALL | (SMALL|FRAC) सौ SMALL? | (SMALL|FRAC) हज़ार NUM<1000? | digits

SMALL is one word of the 0..99 table (Hindi has an irregular word for every one of them). डेढ़ and
ढाई are FRAC on their own; सवा, साढ़े and पौने add a quarter, add a half or take a quarter off the
SMALL that follows.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.normalize import Token, fold, normalize

# Hand-typed on purpose: tests/support/hindi_numbers.py is the independent copy this is checked
# against, so it must never be imported here.
_WORDS_0_99: tuple[str, ...] = (
    "शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ",
    "दस", "ग्यारह", "बारह", "तेरह", "चौदह", "पंद्रह", "सोलह", "सत्रह", "अठारह", "उन्नीस",
    "बीस", "इक्कीस", "बाईस", "तेईस", "चौबीस", "पच्चीस", "छब्बीस", "सत्ताईस", "अट्ठाईस", "उनतीस",
    "तीस", "इकतीस", "बत्तीस", "तैंतीस", "चौंतीस", "पैंतीस", "छत्तीस", "सैंतीस", "अड़तीस", "उनतालीस",
    "चालीस", "इकतालीस", "बयालीस", "तैंतालीस", "चौवालीस",
    "पैंतालीस", "छियालीस", "सैंतालीस", "अड़तालीस", "उनचास",
    "पचास", "इक्यावन", "बावन", "तिरपन", "चौवन", "पचपन", "छप्पन", "सत्तावन", "अट्ठावन", "उनसठ",
    "साठ", "इकसठ", "बासठ", "तिरसठ", "चौंसठ", "पैंसठ", "छियासठ", "सड़सठ", "अड़सठ", "उनहत्तर",
    "सत्तर", "इकहत्तर", "बहत्तर", "तिहत्तर", "चौहत्तर", "पचहत्तर", "छिहत्तर", "सतहत्तर", "अठहत्तर", "उन्यासी",
    "अस्सी", "इक्यासी", "बयासी", "तिरासी", "चौरासी", "पचासी", "छियासी", "सत्तासी", "अट्ठासी", "नवासी",
    "नब्बे", "इक्यानवे", "बानवे", "तिरानवे", "चौरानवे", "पचानवे", "छियानवे", "सत्तानवे", "अट्ठानवे", "निन्यानवे",
)  # fmt: skip

_TABLE_KEYS = {fold(word): n for n, word in enumerate(_WORDS_0_99)}
assert len(_TABLE_KEYS) == 100, "fold() keys of the 0..99 words must be distinct"

# Spellings a speech engine or a typist produces for some of the 0..99 words.
_ALIASES = (
    ("छः", 6),
    ("छे", 6),
    ("दश", 10),
    ("अट्ठारह", 18),
    ("अठाईस", 28),
    ("चवालीस", 44),
    ("तिरेपन", 53),
    ("अठावन", 58),
    ("छासठ", 66),
    ("सरसठ", 67),
    ("अठसठ", 68),
    ("उनहतर", 69),
    ("तिहतर", 73),
    ("चौहतर", 74),
    ("पचहतर", 75),
    ("छिहतर", 76),
    ("सतहतर", 77),
    ("अठहतर", 78),
    ("उनासी", 79),
    ("पंचानवे", 95),
    ("अठानवे", 98),
    ("निन्नानवे", 99),
)
# More spellings, grouped by the number they spell: a doubled consonant written single (पचीस), a
# nasal or a vowel the engine adds or drops (चौंतालीस, चौआलीस), ब for व before the ending (बानबे) or
# व for ब inside the word (चौवीस, छव्वीस, नव्वे). A spelling that `fold` already joins to a word
# above (a short or long vowel, a nukta, a chandrabindu) is not listed, and neither is one that is
# also an ordinary word (assumption: needs a native check). A variant is listed only where it is
# printed (orders, press releases, printed number lists): a word-initial व for ब (वीस) is not.
_SPELLINGS: tuple[tuple[int, tuple[str, ...]], ...] = (
    (15, ("पंदरह",)), (17, ("सतरह", "सत्तरह")), (18, ("अठ्ठारह",)), (21, ("इकीस",)),
    (24, ("चौवीस",)), (25, ("पचीस",)), (26, ("छबीस", "छव्वीस")), (27, ("सताईस",)),
    (28, ("अठ्ठाईस",)), (29, ("उन्तीस", "उनत्तीस")), (31, ("इकत्तीस",)), (32, ("बतीस",)),
    (36, ("छतीस",)), (38, ("अठतीस",)), (39, ("उन्तालीस", "उनचालीस")), (41, ("एकतालीस",)),
    (42, ("बियालीस",)), (43, ("तिरतालीस",)), (44, ("चौंतालीस", "चौआलीस")), (46, ("छयालीस",)),
    (48, ("अठतालीस",)), (49, ("उन्चास", "उनपचास")), (51, ("इकावन", "इक्कावन", "इक्याबन")),
    (52, ("बाबन",)), (54, ("चौअन", "चौपन", "चौबन")), (56, ("छपन",)), (57, ("सतावन",)),
    (58, ("अठ्ठावन",)), (59, ("उनसट",)), (61, ("इकसट",)), (62, ("बासट",)), (63, ("तिरेसठ",)),
    (64, ("चौसट",)), (66, ("छयासठ",)), (68, ("अरसठ",)), (70, ("सतर",)), (71, ("इकहतर",)),
    (72, ("बहतर",)), (77, ("सतत्तर",)), (79, ("उन्नासी",)), (80, ("असी",)), (81, ("इकयासी",)),
    (82, ("बियासी",)), (86, ("छयासी",)), (87, ("सतासी",)), (88, ("अठासी", "अठ्ठासी")),
    (90, ("नबे", "नव्वे")), (91, ("इकानवे", "इक्यानबे", "इकानबे")),
    (92, ("बानबे", "बयानवे", "बयानबे")), (93, ("तिरानबे",)), (94, ("चौरानबे",)),
    (95, ("पचानबे", "पंचानबे")), (96, ("छयानवे", "छियानबे", "छयानबे")),
    (97, ("सतानवे", "सत्तानबे", "सतानबे")),
    (98, ("अट्ठानबे", "अठ्ठानवे", "अठानबे", "अठ्ठानबे")), (99, ("निन्यानबे", "निन्नानबे")),
)  # fmt: skip
_NAMED: dict[str, int] = {
    **{fold(word): n for word, n in _ALIASES},
    **{fold(word): n for n, words in _SPELLINGS for word in words},
    **_TABLE_KEYS,
}
_ANUSVARA = "ं"
# Written without the nasal dot (पैतीस for पैंतीस) is the commonest slip; it is the same number.
_SMALL: dict[str, int] = {
    **{key.replace(_ANUSVARA, ""): n for key, n in _NAMED.items() if _ANUSVARA in key},
    **_NAMED,
}

_WHOLE_FRACTIONS = {fold("डेढ़"): 1.5, fold("ढाई"): 2.5}
_SAVA = fold("सवा")
_FRACTION_PREFIXES = {_SAVA: 0.25, fold("साढ़े"): 0.5, fold("पौने"): -0.25}

_HUNDRED = fold("सौ")  # also the fold of "सो" (to sleep, or a spelling of a hundred)
_THOUSAND = fold("हज़ार")
_LAKH = fold("लाख")
# With no number before it, a multiplier counts only when it is spelled exactly like this.
_BARE_MULTIPLIERS = frozenset(normalize(word) for word in ("सौ", "हज़ार", "हजार"))
_HUNDRED_TEXT = normalize("सौ")  # सौ always multiplies; सो only after a digit word 1..9
# सो is a spelling of a hundred ("एक सो साठ") unless a finished number is followed by it as a verb:
# a base of ten or more ("नब्बे सो") can never take a hundred, and these words after it say "slept".
_SLEPT_BASE_LIMIT = 10
_SLEPT_FOLLOWERS = frozenset(
    fold(normalize(word))
    for word in ("गई", "गयी", "गया", "गए", "गये", "रही", "रहा", "रहे", "जाती", "जाता")
)
_POINT_WORDS = frozenset(
    fold(normalize(word)) for word in ("पॉइंट", "पाइंट", "पोइंट", "दशमलव", "point")
)
_ASCII_NUMBER = re.compile(r"[0-9]+(?:\.[0-9]+)?")
_ASCII_DIGITS = re.compile(r"[0-9]+")
_LAKH_VALUE = 100_000
# A digit string longer than this is not a quantity anyone says; it is read as an uncertain number
# no range accepts, so it can never become a value, a date or an overflow.
_MAX_WHOLE_DIGITS = 9
_UNPLACEABLE = 10.0**_MAX_WHOLE_DIGITS
# After a bare सौ or हज़ार, a small number followed by one of these is the count of the next phrase
# ("सौ दो दिन बाद" is 100, then two days), not the tail of the number.
_COUNTED_UNITS = frozenset(
    fold(normalize(word)) for word in ("दिन", "हफ्ते", "हफ्ता", "सप्ताह", "महीने", "महीना")
)
# Nouns a number counts: a date, a clock time, tablets, doses, money. A number directly followed by
# one is a count of that thing, never a measurement and never a digit of a decimal (assumption:
# needs clinician review).
COUNT_NOUNS = frozenset(
    fold(normalize(word))
    for word in (
        "तारीख", "तारीख़", "बजे", "बजकर", "घंटे", "घंटा", "मिनट", "सेकंड", "रोज़", "दफा", "बारी",
        "गोली", "गोलियाँ", "गोलियां", "टैबलेट", "टेबलेट", "tablet", "tablets", "कैप्सूल",
        "capsule", "खुराक", "डोज़", "डोज", "इंजेक्शन", "टीका", "टीके", "शीशी", "बोतल", "पैकेट",
        "चम्मच", "गिलास", "रुपये", "रुपए", "रुपया", "रु", "पैसे", "कदम",
    )
)  # fmt: skip
_DECIMAL_STOPPERS = _COUNTED_UNITS | COUNT_NOUNS


@dataclass(frozen=True)
class NumberSpan:
    """A number found in tokens `start_tok:end_tok` (end exclusive), text offsets `start:end`."""

    value: float
    start_tok: int
    end_tok: int
    start: int
    end: int
    uncertain: bool


def _key_at(tokens: Sequence[Token], i: int) -> str | None:
    return tokens[i].key if 0 <= i < len(tokens) else None


def _is_hundred(tokens: Sequence[Token], i: int, base: float) -> bool:
    """Token i is सौ, or सो (its fold) meaning a hundred after a base of 1 to 9. A सो after a base
    of ten or more, or one that a verb of going to sleep follows, is the verb."""
    if _key_at(tokens, i) != _HUNDRED:
        return False
    if tokens[i].text == _HUNDRED_TEXT:
        return True
    return base < _SLEPT_BASE_LIMIT and _key_at(tokens, i + 1) not in _SLEPT_FOLLOWERS


def _small(tokens: Sequence[Token], i: int) -> int | None:
    key = _key_at(tokens, i)
    return None if key is None else _SMALL.get(key)


def _base(tokens: Sequence[Token], i: int) -> tuple[float, int] | None:
    """FRAC? SMALL: the value at token i and the index after it, or None."""
    key = _key_at(tokens, i)
    if key is None:
        return None
    if key in _WHOLE_FRACTIONS:
        return _WHOLE_FRACTIONS[key], i + 1
    if key in _FRACTION_PREFIXES:
        delta = _FRACTION_PREFIXES[key]
        small = _small(tokens, i + 1)
        if small is not None:
            return small + delta, i + 2
        return (1 + delta, i + 1) if key == _SAVA else None
    small = _small(tokens, i)
    return None if small is None else (float(small), i + 1)


def _below_thousand(tokens: Sequence[Token], i: int) -> tuple[float, int] | None:
    """(SMALL|FRAC) (सौ SMALL?)? starting at token i."""
    base = _base(tokens, i)
    if base is None:
        return None
    value, j = base
    if _is_hundred(tokens, j, value):
        value, j = value * 100, j + 1
        tail = _small(tokens, j)
        if tail is not None:
            value, j = value + tail, j + 1
    return value, j


def _fraction_digit(tokens: Sequence[Token], k: int) -> tuple[str, bool] | None:
    """One digit of a fraction at token `k`: (digit, is a digit token) for a one-character digit
    token or a digit word 0 to 9. A longer digit token is a number of its own."""
    if not 0 <= k < len(tokens):
        return None
    text = tokens[k].text
    if len(text) == 1 and _ASCII_DIGITS.fullmatch(text):
        return text, True
    digit = _small(tokens, k)
    return (str(digit), False) if digit is not None and digit < 10 else None


def _with_decimals(tokens: Sequence[Token], value: float, j: int) -> tuple[float, int]:
    """A whole number followed by a point word and one fraction digit gains its decimal. Further
    digits of the same kind (words or tokens) are added, except one that counts something ("सात
    पॉइंट दो तीन दिन बाद" is 7.2 and then three days): the number after a decimal is its own."""
    if not value.is_integer() or _key_at(tokens, j) not in _POINT_WORDS:
        return value, j
    digits: list[str] = []
    kind: bool | None = None
    k = j + 1
    while (found := _fraction_digit(tokens, k)) is not None:
        digit, is_token = found
        if digits and (is_token != kind or _key_at(tokens, k + 1) in _DECIMAL_STOPPERS):
            break
        digits.append(digit)
        kind = is_token
        k += 1
    if not digits:
        return value, j
    return float(f"{int(value)}.{''.join(digits)}"), k


def _spoken_number(tokens: Sequence[Token], i: int) -> tuple[float, int, bool] | None:
    """Value, index after the number and whether it is uncertain, for words starting at i."""
    base = _base(tokens, i)
    bare = base is None
    if base is None:
        if tokens[i].text not in _BARE_MULTIPLIERS:
            return None
        base = (1.0, i)  # a bare multiplier counts as one of it
    value, j = base
    multiplier = _key_at(tokens, j)
    if multiplier == _LAKH:
        if j == i + 1 and _small(tokens, i) is not None:
            return value * _LAKH_VALUE, j + 1, True
        return value, j, False
    if _is_hundred(tokens, j, value):
        value, j = value * 100, j + 1
        tail = _small(tokens, j)
        if tail is not None and not (bare and _key_at(tokens, j + 1) in _COUNTED_UNITS):
            value, j = value + tail, j + 1
    elif multiplier == _THOUSAND:
        value, j = value * 1000, j + 1
        rest = _below_thousand(tokens, j)
        if rest is not None and not (bare and _key_at(tokens, rest[1]) in _COUNTED_UNITS):
            value, j = value + rest[0], rest[1]
    value, j = _with_decimals(tokens, value, j)
    return value, j, False


def _ascii_number(tokens: Sequence[Token], i: int) -> tuple[float, int, bool]:
    """Value, index after the number and whether it is uncertain, for the digit token at i."""
    text = tokens[i].text
    if len(text.partition(".")[0]) > _MAX_WHOLE_DIGITS:
        return _UNPLACEABLE, i + 1, True
    if "." in text:
        return float(text), i + 1, False
    value, end_tok = _with_decimals(tokens, float(text), i + 1)
    return value, end_tok, False


def parse_number(tokens: Sequence[Token], i: int) -> NumberSpan | None:
    """The longest number starting at token i, or None."""
    if not 0 <= i < len(tokens):
        return None
    if _ASCII_NUMBER.fullmatch(tokens[i].text):
        value, end_tok, uncertain = _ascii_number(tokens, i)
    else:
        spoken = _spoken_number(tokens, i)
        if spoken is None:
            return None
        value, end_tok, uncertain = spoken
    return NumberSpan(value, i, end_tok, tokens[i].start, tokens[end_tok - 1].end, uncertain)


def find_numbers(tokens: Sequence[Token]) -> list[NumberSpan]:
    """Every number, left to right, none overlapping another."""
    spans: list[NumberSpan] = []
    i = 0
    while i < len(tokens):
        span = parse_number(tokens, i)
        if span is None:
            i += 1
        else:
            spans.append(span)
            i = span.end_tok
    return spans


def _hundreds(n: int) -> str:
    """100..999 as '<h> सौ' plus the 0..99 tail; the 'एक' stays, as after हज़ार."""
    hundreds, tail = divmod(n, 100)
    words = f"{_WORDS_0_99[hundreds]} सौ"
    return f"{words} {_WORDS_0_99[tail]}" if tail else words


def to_words(n: int) -> str:
    """0..9999 as spoken Hindi: 100 is 'सौ', 1250 is 'एक हज़ार दो सौ पचास'."""
    if not 0 <= n <= 9999:
        raise ValueError(f"to_words handles 0..9999, got {n}")
    if n < 100:
        return _WORDS_0_99[n]
    if n == 100:
        return "सौ"
    if n < 1000:
        return _hundreds(n)
    thousands, rest = divmod(n, 1000)
    words = f"{_WORDS_0_99[thousands]} हज़ार"
    if rest == 0:
        return words
    return f"{words} {_hundreds(rest) if rest >= 100 else _WORDS_0_99[rest]}"


def number_to_words(value: float) -> str:
    """Whole numbers through `to_words`; others as '<whole> पॉइंट <digit words>' (3 places)."""
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    whole, _, decimals = text.partition(".")
    if not decimals:
        return to_words(int(whole))
    digits = " ".join(_WORDS_0_99[int(digit)] for digit in decimals)
    return f"{to_words(int(whole))} पॉइंट {digits}"
