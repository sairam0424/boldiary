"""Turn display text into text a Hindi voice can say.

Piper reads Devanagari well but spells out digits and Latin abbreviations badly. ``to_spoken``
rewrites numbers as Hindi words and expands the abbreviations of the ASHA diary (BP, PHC, kg ...).
The screen keeps the original text; only the string sent to Piper changes. Bump
``PRONOUNCE_VERSION`` after any edit to the table so cached audio is not reused.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from app.domain.numerals import to_words

PRONOUNCE_VERSION = 1

PRONUNCIATIONS: Mapping[str, str] = {
    "BP": "बी पी",
    "PHC": "पी एच सी",
    "CHC": "सी एच सी",
    "ANM": "ए एन एम",
    "ANC": "ए एन सी",
    "Hb": "एच बी",
    "OPD": "ओ पी डी",
    "ORS": "ओ आर एस",
    "IFA": "आई एफ ए",
    "TT": "टी टी",
    "kg": "किलो",
    "g": "ग्राम",
    "mmHg": "एम एम एच जी",
    "%": "प्रतिशत",
    "°C": "डिग्री सेल्सियस",
    "follow-up": "फॉलो अप",
}

MAX_WORD_NUMBER = 9999
SLASH_WORD = "बटा"
POINT_WORD = "दशमलव"
PERCENT = "%"
DEGREE_C = "°C"
SPACE = " "
NO_SPACE_BEFORE = frozenset(",.;:!?।)")

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_NUMBER = re.compile(r"([0-9]+)/([0-9]+)|([0-9]+)\.([0-9]+)|([0-9]+)")
_SYMBOLS = re.compile(f"\\s*({re.escape(DEGREE_C)}|{re.escape(PERCENT)})")
_LATIN_TOKEN = re.compile(r"[A-Za-z]+(?:-[A-Za-z]+)*")


def _digit_words(digits: str) -> str:
    return SPACE.join(to_words(int(digit)) for digit in digits)


def _whole_words(digits: str) -> str:
    """0..9999 as one number; longer numbers, and numbers with a leading zero, digit by digit."""
    if len(digits) > len(str(MAX_WORD_NUMBER)) or (len(digits) > 1 and digits[0] == "0"):
        return _digit_words(digits)
    return to_words(int(digits))


def _number_words(match: re.Match[str]) -> str:
    numerator, denominator, whole, decimals, plain = match.groups()
    if numerator is not None:
        return f"{_whole_words(numerator)} {SLASH_WORD} {_whole_words(denominator)}"
    if whole is not None:
        return f"{_whole_words(whole)} {POINT_WORD} {_digit_words(decimals)}"
    return _whole_words(plain)


def _padded(match: re.Match[str], replacement: str) -> str:
    """``replacement`` with a space on a side where it would otherwise touch another word."""
    text, start, end = match.string, match.start(), match.end()
    before = SPACE if start > 0 and not text[start - 1].isspace() else ""
    touches_word = end < len(text) and not text[end].isspace() and text[end] not in NO_SPACE_BEFORE
    return f"{before}{replacement}{SPACE if touches_word else ''}"


def _symbol(match: re.Match[str]) -> str:
    return _padded(match, PRONUNCIATIONS[match.group(1)])


def _abbreviation(match: re.Match[str]) -> str:
    spoken = PRONUNCIATIONS.get(match.group(0))
    return match.group(0) if spoken is None else _padded(match, spoken)


def to_spoken(text: str) -> str:
    """The Hindi words Piper should say for ``text``. Applying it twice changes nothing more."""
    ascii_digits = text.translate(_DEVANAGARI_DIGITS)
    words = _NUMBER.sub(_number_words, ascii_digits)
    words = _SYMBOLS.sub(_symbol, words)
    words = _LATIN_TOKEN.sub(_abbreviation, words)
    return words.strip()
