"""Hindi text normalisation, match keys and tokens.

Pure functions over strings (standard library only). `normalize` cleans what a speech engine or a
typist produced; `fold` turns a word into a spelling-insensitive match key; `tokenize` cuts clean
text into tokens that remember where they came from.

Combining marks are written as escapes below so that no source line hides a character.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

_ZERO_WIDTH = str.maketrans("", "", "\u200d\u200c")  # joiner and non-joiner are deleted
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

_SPACE = " "
_DIGIT = "D"
_LETTER = "L"

_HALANT = "्"
_NUKTA = "़"
_ANUSVARA = "ं"

# fold(): each spelling variant on the left is the same word as the one on the right.
_FOLD_MAP = str.maketrans(
    {
        ord(_NUKTA): None,
        # NFC joins a base letter and a nukta for these three, so deleting the nukta is not enough.
        0x0929: "न",  # nnna to na
        0x0931: "र",  # rra to ra
        0x0934: "ळ",  # llla to lla
        0x0901: _ANUSVARA,  # chandrabindu to anusvara
        0x0911: "आ",  # candra O letter to AA letter
        0x0949: "ा",  # candra O sign to AA sign
        0x093F: "ी",  # short i sign to long
        0x0941: "ू",  # short u sign to long
        0x0948: "े",  # ai sign to e sign
        0x094C: "ो",  # au sign to o sign
        0x0907: "ई",  # short I letter to long
        0x0909: "ऊ",  # short U letter to long
    }
)
# A nasal consonant plus halant before another consonant is only a spelling of the anusvara.
_NASAL_CLUSTER = re.compile(f"[ङञणनम]{_HALANT}(?=[क-ह])")
_FINAL_ANUSVARA = re.compile(f"{_ANUSVARA}+(?=\\s|$)")
_WORD = re.compile(r"\S+")
# Grouping commas inside a number: 2,500 and 1,25,000 are 2500 and 125000; a single digit, a comma
# and one or two digits (3,5) is a decimal comma. Anything else (120,80) stays two numbers.
_THOUSANDS = re.compile(r"(?<![\d,])(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?!\d)")
_DECIMAL_COMMA = re.compile(r"(?<![\d,])(\d),(\d{1,2})(?![\d,])")
# Two three-digit numbers joined by a comma (160,110) are a reading, not the grouped number 160110,
# when a blood pressure cue stands in the same short sentence or no word of a quantity follows; a
# weight, money or count unit after the pair keeps it one number.
_COMMA_PAIR = re.compile(r"(?<![\d,])(\d{3}),(\d{3})(?![\d,])")
_LETTERS = "A-Za-z\u0900-\u097f"
_PAIR_CUE = re.compile(
    rf"(?<![{_LETTERS}])(?:बीपी|बी पी|bp|ब्लड ?प्र[ेै][शस]र|blood pressure|रक्त ?चाप)(?![{_LETTERS}])"
)
_SENTENCE_END = re.compile(r"[।?!\n]|\.(?:\s|$)")
_CUE_REACH_WORDS = 8  # the cue may stand this many words before or after the pair
_QUANTITY_UNIT = re.compile(r"\s*(?:ग्राम|gram|g\b|किलो|kg|रुपय|रु\b|₹|टैबलेट|गोली)")
_QUANTITY_WORD = re.compile(r"(?:₹|रुपये|रुपए|रकम|कीमत|खर्च|वज़न|वजन|weight)\s*$")  # before the pair
_SYS_BOUNDS, _DIA_BOUNDS = (60, 260), (30, 160)


@dataclass(frozen=True)
class WordConf:
    """One recognised word with the engine's confidence in it (0 to 1)."""

    w: str
    c: float


@dataclass(frozen=True)
class Token:
    """A word of clean text. `clean[start:end] == text`; `key` is what lookups compare."""

    text: str
    fold: str
    start: int
    end: int
    conf: float | None = None
    canon: str | None = None

    @property
    def key(self) -> str:
        return self.canon or self.fold


def _is_digit(ch: str) -> bool:
    return unicodedata.category(ch) == "Nd"


def _spaced(text: str) -> str:
    """Keep letters, marks and digits; split letters from digits and put `/` on its own."""
    out: list[str] = []
    prev = _SPACE
    last = len(text) - 1
    for i, ch in enumerate(text):
        category = unicodedata.category(ch)
        if category == "Nd":
            kind = _DIGIT
        elif category[0] == "L":
            kind = _LETTER
        elif category[0] == "M":
            kind = _LETTER if prev == _SPACE else prev  # a mark stays with what it follows
        elif ch == "." and 0 < i < last and _is_digit(text[i - 1]) and _is_digit(text[i + 1]):
            kind = _DIGIT
        elif ch == "/":
            out.append(" / ")
            prev = _SPACE
            continue
        else:
            out.append(_SPACE)
            prev = _SPACE
            continue
        if prev not in (_SPACE, kind):
            out.append(_SPACE)
        out.append(ch)
        prev = kind
    return "".join(out)


def _cue_near(before: str, after: str) -> bool:
    """A blood pressure cue stands in the pair's sentence, within `_CUE_REACH_WORDS` words of it."""
    near_before = _SENTENCE_END.split(before)[-1].split()[-_CUE_REACH_WORDS:]
    near_after = _SENTENCE_END.split(after)[0].split()[:_CUE_REACH_WORDS]
    return _PAIR_CUE.search(" ".join(near_before)) is not None or (
        _PAIR_CUE.search(" ".join(near_after)) is not None
    )


def _pressure_pair(match: re.Match[str]) -> str:
    """`160,110` near a blood pressure cue becomes `160 110`, and with no cue and no quantity unit
    `160 / 110` (an uncertain reading); any other 3,3 group is left for the thousands rule. A
    systolic over a smaller diastolic in the plausible ranges is a pair."""
    sys_value, dia_value = int(match.group(1)), int(match.group(2))
    before, after = match.string[: match.start()], match.string[match.end() :]
    is_pair = (
        _SYS_BOUNDS[0] <= sys_value <= _SYS_BOUNDS[1]
        and _DIA_BOUNDS[0] <= dia_value <= _DIA_BOUNDS[1]
        and sys_value > dia_value
        and _QUANTITY_UNIT.match(after) is None
        and _QUANTITY_WORD.search(before) is None
    )
    if not is_pair:
        return match.group()
    return f"{sys_value} {dia_value}" if _cue_near(before, after) else f"{sys_value} / {dia_value}"


def normalize(text: str) -> str:
    """Clean text: joiners gone, NFC, ASCII digits, lower-case Latin, words split by one space.

    Letters, marks and digits survive; `/` becomes a token of its own and `.` survives only between
    two digits; a letter and a digit that touch are split; commas inside a number are read as
    grouping or as a decimal comma (see `_THOUSANDS`). Total and idempotent.
    """
    cleaned = text.translate(_ZERO_WIDTH).translate(_DEVANAGARI_DIGITS).lower()
    cleaned = unicodedata.normalize("NFC", cleaned)
    cleaned = _COMMA_PAIR.sub(_pressure_pair, cleaned)
    cleaned = _THOUSANDS.sub(lambda m: m.group().replace(",", ""), cleaned)
    cleaned = _DECIMAL_COMMA.sub(r"\1.\2", cleaned)
    return " ".join(_spaced(cleaned).split())


def fold(text: str) -> str:
    """Match key: spelling variants of one Hindi word fold to the same string. Total, idempotent."""
    folded = unicodedata.normalize("NFC", text).translate(_FOLD_MAP)
    folded = _NASAL_CLUSTER.sub(_ANUSVARA, folded)
    return _FINAL_ANUSVARA.sub("", folded)


def _take_confidence(
    key: str, words: Sequence[WordConf], keys: Sequence[str], start: int
) -> tuple[int, float] | None:
    """Index and confidence of the first recognised word from `start` on whose fold equals or
    starts with `key`, or `None`."""
    if not key:
        return None
    for j in range(start, len(words)):
        if keys[j].startswith(key):
            return j, words[j].c
    return None


def tokenize(clean: str, word_conf: Sequence[WordConf] | None = None) -> list[Token]:
    """Cut clean text into tokens. Each token takes the confidence of the next unconsumed
    recognised word whose fold equals or starts with its own; otherwise `None`."""
    words = tuple(word_conf or ())
    keys = [fold(normalize(word.w)) for word in words]
    next_unused = 0
    tokens: list[Token] = []
    for match in _WORD.finditer(clean):
        text = match.group()
        key = fold(text)
        found = _take_confidence(key, words, keys, next_unused)
        conf: float | None = None
        if found is not None:
            next_unused, conf = found[0] + 1, found[1]
        tokens.append(Token(text, key, match.start(), match.end(), conf))
    return tokens
