"""Blood pressure in one utterance: every reading, the one that counts, and what was heard.

An ASHA says a blood pressure in many ways ("बीपी 120/80", "ब्लड प्रेशर एक सौ बीस बटा अस्सी", "बीपी
ऊपर का एक सौ साठ नीचे का एक सौ दस"), corrects herself ("120/80 नहीं 160/110"), or says it was not
taken. `find_bp` reads the words after each blood pressure cue:

* a reading is two numbers joined by a connector (बटा, बाई, by, /, or ऊपर between them), two numbers
  labelled ऊपर/नीचे, or, with no connector, two numbers spoken one after the other;
* the LAST readable reading is the current one; an earlier one stays in the transcript, and the
  value is marked uncertain because two readings were spoken;
* numbers that belong to something else (a unit follows, a "no" or another field's cue stands in
  between) are never taken, so "बीपी नहीं लिया वजन 65 किलो" leaves the weight alone;
* what a speech engine writes for the cue (बीती, नीति, बीपीओ, "ब्लड परेशर") counts as a cue only
  beside a plausible pair, and a word it writes for a number (साथ for साठ) is read as that number
  only where a blood pressure says one; both readings are always uncertain. बीबी (wife) is no such
  cue: a normal pair after it reads nothing, a high pair with a connector is the cue-less rule's.

What was heard is kept apart from the value: a systolic of 140 or more with no usable diastolic, a
swapped pair, or a bare "बीपी हाई है" still raises the yellow check (`bp_check`) although the value
stays empty. Pure functions, standard library and the modules of this package only.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Protocol

from app.domain.danger import FlagHit, bp_flag, bp_heard_high_flag, bp_said_high_flag
from app.domain.normalize import Token, fold, normalize
from app.domain.numerals import COUNT_NOUNS, NumberSpan, find_numbers
from app.domain.schema import BP, Fld


def _keys(*words: str) -> frozenset[str]:
    return frozenset(fold(normalize(word)) for word in words)


_BP_CUE = "BP"
_CONNECTORS = _keys("बटा", "बाई", "by", "/")
# What the speech engine writes when it mishears "बटा" ("एक सौ पचास बटा सौ" came out as "एक सौ
# पचास बता सौ", or बट, बट्टा, बाटे): the pair is still read, as an uncertain reading like two numbers
# said in a row. Any one token between the numbers is taken for the connector when it starts like
# one (ब or प, at most six characters) or is not a real function word (assumption: needs clinician
# review of the stop list).
_CONNECTOR_STARTS = ("ब", "प")
_CONNECTOR_MAX_LEN = 6
_FUNCTION_WORDS = _keys(
    "और", "फिर", "में", "से", "तक", "का", "की", "के", "को", "पर", "या", "तो", "भी", "ही", "नहीं", "है"
)
# Hesitation words an ASHA says around a number or a misheard connector ("130 जी बता 100"). Skipped
# between the two numbers when exactly one other word stands there to be the connector; a gap of
# fillers alone is no connector (assumption: needs clinician review of the list).
_FILLERS = _keys("अं", "जी", "हाँ", "मतलब", "देखिए", "तो", "है", "और", "भी", "अभी", "ठीक")
_FILLER_REACH = 2  # fillers allowed on each side of the connector
# The spellings of a misheard "बटा" a pair with NO cue may still be joined by (a closed list: with a
# cue any word that starts like one is taken, with none only these are).
_MISHEARD_CONNECTORS = _keys("बता", "बटे", "बट", "बट्टा", "बाटा", "बाटे", "बाय", "बटी", "बाटी")
_CUELESS_CONNECTORS = _CONNECTORS | _MISHEARD_CONNECTORS
# A pair followed by a month name is a date, not a pressure (assumption: needs a native check).
_MONTHS = _keys(
    "जनवरी", "फरवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "सितम्बर",
    "अक्टूबर", "अक्तूबर", "नवंबर", "नवम्बर", "दिसंबर", "दिसम्बर",
    "फ़रवरी", "फरबरी", "अप्रेल", "जुलाइ", "सेप्टेंबर", "ऑक्टोबर", "अक्टोबर", "नवमबर",
    "डिसेंबर", "डिसम्बर", "जनवरि",
)  # fmt: skip
_UPPER, _LOWER = fold(normalize("ऊपर")), fold(normalize("नीचे"))  # "ऊपर" is also a connector
_LABEL_SUFFIXES = _keys("का", "वाला", "वाली", "की")
_NEGATORS = _keys("नहीं", "न", "ना", "बिना")
_NOT = _keys("नहीं", "न")  # "हाई है ना" is a tag question, not a denial
# The words that say a blood pressure is high (assumption: needs clinician review).
_HIGH_WORDS = _keys("हाई", "high", "ज्यादा", "ज़्यादा", "बढ़ा", "बढ़ी", "ऊँचा", "ऊंचा", "ऊँची")
# The words of other fields: a number after one of them is not a blood pressure.
_OTHER_CUES = _keys("वजन", "तापमान", "गर्भ", "गर्भावस्था")
_OTHER_CANON = frozenset({"Hb", "deg", "kg", "g", "IFA", "follow-up"})
# A cue of another field owns the number said right after it ("हीमोग्लोबिन 10", "वजन 65", "तापमान
# 38"), unless a number or a unit stands right before the cue: "68 किलो वजन 100 बाई 60" has its
# weight already.
_OWNER_CANON = frozenset({"Hb"})
_OWNER_KEYS = _keys("वजन", "तापमान")
_UNIT_CANON = frozenset({"kg", "g", "deg"})
# A number followed by one of these is a duration, a schedule, a date or a count of something ("सात
# दिन बाद", "5 तारीख", "10 दिसंबर", "आठ गोली", "छह बजे"), never a reading.
_DURATION_WORDS = _keys(
    "दिन", "हफ्ते", "हफ्ता", "सप्ताह", "महीने", "महीना", "साल", "बाद", "पहले", "में", "जाँच", "तक",
    "बार",
)  # fmt: skip
SCHEDULE_WORDS = _DURATION_WORDS | COUNT_NOUNS | _MONTHS

_KNOWN_WORDS = (
    _FUNCTION_WORDS | _NEGATORS | _OTHER_CUES | _HIGH_WORDS | SCHEDULE_WORDS | _LABEL_SUFFIXES
    | {_UPPER, _LOWER}
)  # fmt: skip

_SYS_RANGE, _DIA_RANGE = (60, 260), (30, 160)
_READING_REACH = 16  # tokens after the cue in which a connector or a label is looked for
_IMPLICIT_REACH = 8  # ... and in which two numbers with no connector are looked for
_LONE_REACH = 3  # a lone number must start within this many tokens of the cue
_BEFORE_REACH = 8  # tokens before the cue in which a reading said ahead of its cue is looked for
_BEFORE_GAP = 2  # ... and the words allowed between that reading and the cue ("160 बटा 110 है बीपी")
_HIGH_REACH = 3  # "हाई" must follow the cue this closely
_DENIAL_REACH = 2  # tokens after "हाई" in which a "नहीं" still denies it

# What a speech engine writes for the cue when it mishears it (one synthetic voice; assumption:
# needs a native check on real recordings): two letter names (बीती is बी and ती; `fold` joins short
# and long vowels), a sound after them (बीपीओ), transliterations of "ब्लड प्रेशर" and look-alikes.
# Each counts as a cue only beside a plausible pair of numbers (`_is_evidence`), else it is a word.
_SPOKEN_HEADS = ("बी", "वी", "डी", "पी", "नी")  # a letter name, said first; भी is no word apart
_CUE_ENDS = ("पी", "बी", "टी", "ती", "डी")  # ... and the letter name said second
_CUE_TAILS = ("ओ", "ए", "ई", "आ", "एस")  # a sound after them
_PHRASES = (  # ब्लड प्रेशर and रक्त चाप as the engine may write them, in two words or one
    *((blood, pressure) for blood in ("ब्लड", "ब्लेड", "बल्ड", "ब्लर", "ब्लंड")
      for pressure in ("प्रेशर", "प्रेसर", "परेशर", "पेशर", "प्रेशार", "प्रेशन", "प्रेस")),
    ("रक्त", "चाप"), ("रक्त", "चाब"),
)  # fmt: skip
_RUNS = tuple(head + end for head in ("भी", *_SPOKEN_HEADS) for end in _CUE_ENDS)
# "बीबी" (wife), written alone or as "बी बी", is an ordinary word and so no cue even beside a normal
# pair. It stays with the cue-less rule (`_cueless`): a high pair joined by a connector is read.
_WIFE_ONE = _keys("बीबी")
_WIFE_TWO = frozenset({(fold(normalize("बी")), fold(normalize("बी")))})
_CUE_ONE = _keys(
    *_RUNS, *(run + tail for run in _RUNS for tail in _CUE_TAILS),
    *(first + second for first, second in _PHRASES), "बीप", "बीपे",
) - _WIFE_ONE  # fmt: skip
_CUE_TWO = (
    frozenset(
        (fold(normalize(first)), fold(normalize(second)))
        for first, second in (*((h, e) for h in _SPOKEN_HEADS for e in _CUE_ENDS), *_PHRASES)
    )
    - _WIFE_TWO
)
# Pair evidence: systolic 70 to 260 over diastolic 40 to 150, at least ten apart, starting within
# `_DOUBTFUL_REACH` words of the cue (or ending right before it), no "no" or other cue in between.
_PAIR_SYS, _PAIR_DIA, _PAIR_GAP = (70, 260), (40, 150), 10
_DOUBTFUL_REACH = 3

# A word the engine writes for a number word, and the word it stands for (a closed list, one
# synthetic voice). It is read so ONLY where a blood pressure says that number (`_number_word_for`):
# साथ is an ordinary word and सा a particle everywhere else.
_HUNDRED_WORD = "सौ"
_HEARD_AS_NUMBER = {fold(normalize("साथ")): "साठ", fold(normalize("सा")): _HUNDRED_WORD}
# After a first number with no connector the word must end the sentence: "बीपी नब्बे साथ है", but
# "साथ में" and "के साथ" are the ordinary word.
_SENTENCE_CLOSERS = _keys("है", "हैं", "था", "थी", "और")


class Parsed(Protocol):
    """What the reader needs of a parsed utterance (`extract._Utterance` has it)."""

    @property
    def canon(self) -> Sequence[Token]: ...
    @property
    def numbers(self) -> Sequence[NumberSpan]: ...
    @property
    def by_start(self) -> Mapping[int, int]: ...
    @property
    def by_end(self) -> Mapping[int, int]: ...
    def quote(self, start: int, end: int) -> str: ...


@dataclass(frozen=True)
class Heard:
    """A blood pressure, or part of one, that was heard: what the check rule looks at."""

    quote: str
    sys: int | None = None
    dia: int | None = None
    complete: bool = False  # a readable pair
    said_high: bool = False  # "बीपी हाई है", no number


@dataclass(frozen=True)
class BpResult:
    field: Fld[BP]
    heard: tuple[Heard, ...]


@dataclass(frozen=True)
class _Reading:
    left: int | None  # index of the systolic number
    right: int | None  # index of the diastolic number
    joined: bool  # a connector or labels said which is which
    at: int  # token where it starts, to keep readings in speaking order
    span: tuple[int, int]  # text offsets of the connector, the quote of a reading with no number
    guessed: bool = False  # found beside a doubtful cue: never certain


def _in(value: float, bounds: tuple[int, int]) -> bool:
    return bounds[0] <= value <= bounds[1]


def _heard_int(value: float | None) -> int | None:
    if value is None or not value.is_integer() or not 0 < value <= _SYS_RANGE[1]:
        return None
    return int(value)


def _systolic(u: Parsed, index: int) -> tuple[float, int, bool]:
    """(value, start offset, uncertain) of the number at `index`; a lone `1` directly before a
    number from 20 to 99 makes it 1NN ("एक तीस" is 130), which is a guess."""
    number = u.numbers[index]
    before = u.by_end.get(number.start_tok)
    if before is not None and u.numbers[before].value == 1 and 20 <= number.value <= 99:
        return 100 + number.value, u.numbers[before].start, True
    return number.value, number.start, number.uncertain


def _evaluate(u: _View, reading: _Reading) -> tuple[Fld[BP], Heard]:
    """The field one reading gives, and what it let us hear. It is uncertain when no connector or
    label said which number is which, when a doubtful cue or a word heard as a number is in it."""
    sys_value = dia_value = None
    uncertain = not reading.joined or reading.guessed
    start, end = reading.span
    if reading.left is not None:
        sys_value, start, sys_uncertain = _systolic(u, reading.left)
        end = u.numbers[reading.left].end
        uncertain = uncertain or sys_uncertain or u.holds_guess(u.numbers[reading.left])
    if reading.right is not None:
        number = u.numbers[reading.right]
        dia_value = number.value
        uncertain = uncertain or number.uncertain or u.holds_guess(number)
        start = start if reading.left is not None else number.start
        end = number.end
    quote = u.quote(start, end)
    readable = (
        sys_value is not None
        and dia_value is not None
        and sys_value.is_integer()
        and dia_value.is_integer()
        and _in(sys_value, _SYS_RANGE)
        and _in(dia_value, _DIA_RANGE)
        and sys_value > dia_value
    )
    if readable and sys_value is not None and dia_value is not None:
        pair = BP(sys=int(sys_value), dia=int(dia_value))
        return (
            Fld(value=pair, source_quote=quote, uncertain=uncertain),
            Heard(quote, pair.sys, pair.dia, complete=True),
        )
    heard = Heard(quote, _heard_int(sys_value), _heard_int(dia_value))
    return Fld(value=None, source_quote=quote, uncertain=True), heard


# --- finding the readings ------------------------------------------------------------------------


def _is_stop(u: Parsed, i: int) -> bool:
    token = u.canon[i]
    return token.key in _NEGATORS or token.key in _OTHER_CUES or token.canon in _OTHER_CANON


def _first_stop(u: Parsed, lo: int, hi: int) -> int:
    return next((i for i in range(lo, hi) if _is_stop(u, i)), hi)


def _is_measure(u: Parsed, number: NumberSpan, *, ends_pair: bool = False) -> bool:
    """A unit or a schedule word follows the number: it counts something else. A count noun after
    the second number of a plausible pair (`ends_pair`) is the next clause ("130 95 टीका लगवाया"),
    so only a unit or a duration cancels there."""
    if number.end_tok >= len(u.canon):
        return False
    after = u.canon[number.end_tok]
    words = _DURATION_WORDS if ends_pair else SCHEDULE_WORDS
    return after.key in words or after.canon in _UNIT_CANON


def _second_is_measure(u: Parsed, first: int, second: int) -> bool:
    """The second number counts something else: a unit or a duration follows it, or a count noun
    follows a number that does not end a plausible pair."""
    return _is_measure(
        u, u.numbers[second], ends_pair=_plausible(u.numbers[first].value, u.numbers[second].value)
    )


def _free_before(u: Parsed, at: int, lo: int, claimed: set[int]) -> int | None:
    """Index of the number that ends right before token `at`, inside the region and unclaimed."""
    index = u.by_end.get(at)
    if index is None or index in claimed or u.numbers[index].start_tok < lo:
        return None
    return index


def _free_at(u: Parsed, at: int, claimed: set[int]) -> int | None:
    index = u.by_start.get(at)
    return None if index is None or index in claimed else index


def _label_number(u: Parsed, at: int, claimed: set[int]) -> int | None:
    """The number after a label word at token `at`, past an optional का or वाला."""
    after = at + 1
    if after < len(u.canon) and u.canon[after].key in _LABEL_SUFFIXES:
        after += 1
    return _free_at(u, after, claimed)


def _labelled(u: Parsed, lo: int, hi: int, claimed: set[int]) -> list[_Reading]:
    """Readings said with labels: "ऊपर का 160 नीचे का 110", or "160 नीचे का 110"."""
    uppers: list[tuple[int, int]] = []
    lowers: list[tuple[int, int]] = []
    for t in range(lo, hi):
        key = u.canon[t].key
        if key not in (_UPPER, _LOWER):
            continue
        if key == _UPPER and u.by_end.get(t) is not None and u.by_start.get(t + 1) is not None:
            continue  # a number on both sides: ऊपर is a connector here
        index = _label_number(u, t, claimed)
        if index is not None:
            (uppers if key == _UPPER else lowers).append((t, index))
    found: list[_Reading] = []
    spent: set[int] = set()
    for t, dia in lowers:
        above = [(at, i) for at, i in uppers if at < t and i not in spent]
        sys_at, sys_index = above[-1] if above else (t, _free_before(u, t, lo, claimed))
        if above:
            spent.add(above[-1][1])
        claimed.update(i for i in (sys_index, dia) if i is not None)
        found.append(_Reading(sys_index, dia, True, sys_at, (0, 0)))
    for t, index in uppers:
        if index not in spent:
            claimed.add(index)
            found.append(_Reading(index, None, True, t, (0, 0)))
    return found


def _skip_fillers(u: Parsed, at: int, step: int) -> int:
    """`at` moved over at most `_FILLER_REACH` filler words in the direction `step` (-1 looks at the
    token before `at`, +1 at the token `at`), so a number beside them is found."""
    for _ in range(_FILLER_REACH):
        look = at - 1 if step < 0 else at
        if not 0 <= look < len(u.canon) or u.canon[look].fold not in _FILLERS:
            break
        at += step
    return at


def _joined(u: Parsed, lo: int, hi: int, claimed: set[int]) -> list[_Reading]:
    """Readings with a connector between the numbers; a missing number leaves a half reading. A
    filler between a number and the connector ("150 अं बटा 100") is skipped when that gives a
    plausible pair, and the reading is then uncertain."""
    found: list[_Reading] = []
    for t in range(lo, hi):
        key = u.canon[t].key
        left, right = _free_before(u, t, lo, claimed), _free_at(u, t + 1, claimed)
        if key in _CONNECTORS or (key == _UPPER and left is not None and right is not None):
            exact = left is not None and right is not None
            if key in _CONNECTORS and not exact:
                left, right = _across_fillers(u, t, lo, claimed, (left, right))
            claimed.update(i for i in (left, right) if i is not None)
            span = (u.canon[t].start, u.canon[t].end)
            found.append(_Reading(left, right, exact, t, span))
    return found


def _across_fillers(
    u: Parsed, t: int, lo: int, claimed: set[int], plain: tuple[int | None, int | None]
) -> tuple[int | None, int | None]:
    """The numbers of the connector at `t` found past fillers; `plain` when that is no plausible
    pair or its second number counts something else."""
    left = (
        plain[0] if plain[0] is not None else _free_before(u, _skip_fillers(u, t, -1), lo, claimed)
    )
    right = plain[1] if plain[1] is not None else _free_at(u, _skip_fillers(u, t + 1, 1), claimed)
    if left is None or right is None:
        return left, right
    first, second = u.numbers[left], u.numbers[right]
    if _plausible(first.value, second.value) and not _is_measure(u, second):
        return left, right
    return plain


def _connector_word(u: Parsed, first: int, second: int) -> Token | None:
    """The one word that may be a misheard connector between the numbers: the only word that is not
    a filler, with at most `_FILLER_REACH` fillers on each side; None when there is none or more."""
    start, end = u.numbers[first].end_tok, u.numbers[second].start_tok
    if not 1 <= end - start <= 1 + 2 * _FILLER_REACH:
        return None
    words = [token for token in u.canon[start:end] if token.fold not in _FILLERS]
    if len(words) == 1:
        return words[0]
    return u.canon[start] if end - start == 1 else None


def _heard_as_connector(u: Parsed, first: int, second: int) -> bool:
    """One word stands between the two numbers (fillers aside) and could be a misheard "बटा": it
    starts like one ("बाद" is what the engine wrote for it too), or it is no known word of this
    module and the pair is a plausible reading. A real function word or a "no" never is."""
    token = _connector_word(u, first, second)
    if token is None or token.canon is not None or token.key in _FUNCTION_WORDS | _NEGATORS:
        return False
    if token.text.startswith(_CONNECTOR_STARTS) and len(token.text) <= _CONNECTOR_MAX_LEN:
        return True
    return token.key not in _KNOWN_WORDS and _plausible(
        u.numbers[first].value, u.numbers[second].value
    )


def _plausible(sys_value: float, dia_value: float) -> bool:
    return _in(sys_value, _SYS_RANGE) and _in(dia_value, _DIA_RANGE) and sys_value > dia_value


def _implicit(u: Parsed, lo: int, hi: int, claimed: set[int]) -> list[_Reading]:
    """Two numbers one after the other, or one number right after the cue, with no connector.
    Looking stops at a "no" and at the cue of another field."""
    stop = _first_stop(u, lo, min(hi, lo + _IMPLICIT_REACH))
    free = [i for t in range(lo, stop) if (i := _free_at(u, t, claimed)) is not None]
    indexes = [i for i in free if not _is_measure(u, u.numbers[i])]
    for first, second in zip(free, free[1:], strict=False):
        if _second_is_measure(u, first, second):
            continue
        gap = u.numbers[second].start_tok - u.numbers[first].end_tok
        # the word after the first number may be the misheard connector ("एक सौ तीस बाद सौ")
        if (gap == 0 and first in indexes) or _heard_as_connector(u, first, second):
            claimed.update((first, second))
            return [_Reading(first, second, False, u.numbers[first].start_tok, (0, 0))]
    if indexes and u.numbers[indexes[0]].start_tok < lo + _LONE_REACH:
        claimed.add(indexes[0])
        return [_Reading(indexes[0], None, False, u.numbers[indexes[0]].start_tok, (0, 0))]
    return []


def _has_own_number(u: Parsed, at: int) -> bool:
    """A number of the cue at token `at` stands in front of it ("98.2 फारेनहाइट तापमान", "68 किलो
    वज़न"): the number ends right before it or before one unit word, and no other cue owns it."""
    index = u.by_end.get(at)
    if index is None and at >= 1:
        index = u.by_end.get(at - 1)
    if index is None:
        return False
    first = u.numbers[index].start_tok
    return first == 0 or not _is_owner(u, first - 1)


def _is_owner(u: Parsed, at: int) -> bool:
    token = u.canon[at]
    return token.key in _OWNER_KEYS or token.canon in _OWNER_CANON


def _owns_next(u: Parsed, stop: int) -> bool:
    """The token at `stop` is the cue of a field whose number follows it: a weight, a temperature
    or an Hb cue that no number of its own stands in front of."""
    return _is_owner(u, stop) and not _has_own_number(u, stop)


def _owned_end(u: Parsed, stop: int, cue: int) -> int:
    """First token after the number that the cue of another field at token `stop` owns (the one
    that starts right after it: "हीमोग्लोबिन 10"), or `stop + 1` when it owns none."""
    index = u.by_start.get(stop + 1)
    if index is None or not _owns_next(u, stop):
        return stop + 1
    return min(u.numbers[index].end_tok, cue)


def _before_start(u: Parsed, cue: int) -> int:
    """First token of the stretch before `cue` that may hold its reading: it stops at a "no", at
    the cue of another field (past the number that cue owns) and at another blood pressure cue."""
    lo = max(0, cue - _BEFORE_REACH)
    for t in range(cue - 1, lo - 1, -1):
        if u.canon[t].canon == _BP_CUE:
            return t + 1
        if _is_stop(u, t):
            return _owned_end(u, t, cue)
    return lo


def _adjacent_pair(u: Parsed, lo: int, hi: int, claimed: set[int]) -> list[_Reading]:
    """The last two numbers in tokens `lo:hi` said one right after the other, or with a misheard
    connector between them when they are a plausible reading."""
    free = [i for t in range(lo, hi) if (i := _free_at(u, t, claimed)) is not None]
    free = [i for i in free if not _is_measure(u, u.numbers[i])]
    for first, second in reversed(list(zip(free, free[1:], strict=False))):
        left, right = u.numbers[first], u.numbers[second]
        if right.start_tok == left.end_tok or (
            _plausible(left.value, right.value) and _heard_as_connector(u, first, second)
        ):
            return [_Reading(first, second, False, left.start_tok, (0, 0))]
    return []


def _before_cue(u: Parsed, cue: int, claimed: set[int]) -> list[_Reading]:
    """A reading said before its cue ("160 बटा 110 बीपी है"): the last pair of numbers that ends
    within `_BEFORE_GAP` tokens of the cue. It counts as said without a cue label, so the pair a
    connector joins is read like one after the cue and two bare numbers stay uncertain."""
    lo = _before_start(u, cue)
    trial = set(claimed)
    found = _joined(u, lo, cue, trial) or _adjacent_pair(u, lo, cue, trial)
    near = [
        r for r in found if r.right is not None and cue - u.numbers[r.right].end_tok <= _BEFORE_GAP
    ]
    if not near:
        return []
    claimed.update(i for i in (near[-1].left, near[-1].right) if i is not None)
    return near[-1:]


def _is_date_or_count(u: Parsed, left: int, right: int) -> bool:
    """A pair that is no pressure: a unit, a schedule word or a month follows it, or the number
    before it belongs to the cue of another field ("वजन 65 बटा 40")."""
    first, second = u.numbers[left], u.numbers[right]
    if _is_measure(u, second):
        return True
    if second.end_tok < len(u.canon) and u.canon[second.end_tok].key in _MONTHS:
        return True
    before = first.start_tok - 1
    return before >= 0 and (u.canon[before].key in _OTHER_CUES or _owns_next(u, before))


def _is_high(sys_value: float, dia_value: float) -> bool:
    """The pair reaches the high-pressure rule of the sign table, whatever the visit type."""
    sys_int, dia_int = _heard_int(sys_value), _heard_int(dia_value)
    return (
        sys_int is not None
        and dia_int is not None
        and bp_flag(sys_int, dia_int, "", None) is not None
    )


def _starts_other_field(u: Parsed, number: NumberSpan) -> bool:
    """The word right after the number is the cue of another field: a list of measurements."""
    if number.end_tok >= len(u.canon):
        return False
    token = u.canon[number.end_tok]
    return token.key in _OTHER_CUES or token.canon in _OTHER_CANON


def _cueless(u: Parsed, claimed: set[int]) -> tuple[list[_Reading], list[Heard]]:
    """A high pair joined by a connector with no cue ("बीबी 160 बटा 110", "160/110"): the cue may
    have been misheard or left out, and a high pressure must not vanish, so it stays an uncertain
    reading. Only a high pair is taken (a normal one has no check to lose, and no reading is
    invented from bare numbers); a date, a count or a pair that belongs to another field is not
    one; a pair right before another field's cue is only heard, with no value."""
    readings: list[_Reading] = []
    heard: list[Heard] = []
    for t, token in enumerate(u.canon):
        if token.key not in _CUELESS_CONNECTORS:
            continue
        left, right = _free_before(u, t, 0, claimed), _free_at(u, t + 1, claimed)
        if left is None or right is None or _is_date_or_count(u, left, right):
            continue
        first, second = u.numbers[left], u.numbers[right]
        if not (_plausible(first.value, second.value) and _is_high(first.value, second.value)):
            continue
        claimed.update((left, right))
        if _starts_other_field(u, second):
            quote = u.quote(first.start, second.end)
            heard.append(Heard(quote, _heard_int(first.value), _heard_int(second.value), True))
        else:
            readings.append(_Reading(left, right, False, first.start_tok, (0, 0)))
    return readings, heard


def _said_high(u: Parsed, cue: int, hi: int) -> Heard | None:
    """ "बीपी हाई है": a blood pressure said to be high with no number, unless it is denied."""
    stop = _first_stop(u, cue + 1, min(hi, cue + 1 + _HIGH_REACH))
    for t in range(cue + 1, stop):
        if u.canon[t].key not in _HIGH_WORDS:
            continue
        denial = range(t + 1, min(len(u.canon), t + 1 + _DENIAL_REACH))
        if any(u.canon[j].key in _NOT for j in denial):
            return None
        return Heard(u.quote(u.canon[cue].start, u.canon[t].end), said_high=True)
    return None


def _current(evaluated: Sequence[tuple[Fld[BP], Heard]], unread: Sequence[Heard]) -> Fld[BP]:
    """The last readable reading (uncertain when several were said); else an empty uncertain
    field with the words of the last one; else what was heard with no value ("बीपी हाई है", a pair
    with no place); else nothing."""
    if not evaluated:
        return Fld(value=None, source_quote=unread[0].quote, uncertain=True) if unread else Fld()
    readable = [fld for fld, _ in evaluated if fld.value is not None]
    if readable:
        last = readable[-1]
        return last.model_copy(update={"uncertain": last.uncertain or len(evaluated) > 1})
    return evaluated[-1][0]


# --- doubtful cues and words heard as numbers -----------------------------------------------


@dataclass(frozen=True)
class _Cue:
    first: int  # first token of the cue
    end: int  # the token after its last word
    guessed: bool = False  # a confusable that pair evidence turned into a cue


@dataclass(frozen=True)
class _View:
    """The utterance as the reader sees it: the same tokens, with a word the engine wrote for a
    number put back as that number inside the stretch of a cue (`guessed` holds their positions)."""

    canon: tuple[Token, ...]
    numbers: tuple[NumberSpan, ...]
    by_start: Mapping[int, int]
    by_end: Mapping[int, int]
    guessed: frozenset[int]
    quote: Callable[[int, int], str]

    def holds_guess(self, number: NumberSpan) -> bool:
        return any(number.start_tok <= at < number.end_tok for at in self.guessed)


@dataclass(frozen=True)
class _Scan:
    view: _View
    readings: tuple[_Reading, ...]
    unread: tuple[Heard, ...]
    claimed: frozenset[int]
    by_cue: Mapping[int, tuple[_Reading, ...]]  # the readings of each cue, by its first token


def _key_at(u: Parsed, at: int) -> str | None:
    return u.canon[at].key if 0 <= at < len(u.canon) else None


def _after_first_number(u: Parsed, at: int, lo: int) -> NumberSpan | None:
    """The number that ends right before token `at` when it is the first after the cue (its
    stretch starts at `lo`) and starts near it."""
    index = u.by_end.get(at)
    first = next((i for i, number in enumerate(u.numbers) if number.start_tok >= lo), None)
    if index is None or index != first or u.numbers[index].start_tok >= lo + _LONE_REACH:
        return None
    return u.numbers[index]


def _is_diastolic_place(u: Parsed, at: int, lo: int) -> bool:
    """Token `at` stands where the second number is said: right after a connector that follows a
    number, after "नीचे का", or after the first number when that ends the sentence ("बीपी नब्बे
    साथ है"); after a bare hundred ("एक सौ साथ") a connector may follow too."""
    if _key_at(u, at - 1) in _CUELESS_CONNECTORS | {_UPPER} and u.by_end.get(at - 1) is not None:
        return True
    if _key_at(u, at - 1 - (_key_at(u, at - 1) in _LABEL_SUFFIXES)) == _LOWER:
        return True
    first = _after_first_number(u, at, lo)
    if first is None:
        return False
    following = _key_at(u, at + 1)
    if following is None or following in _SENTENCE_CLOSERS:
        return True
    hundreds = first.value >= 100 and first.value % 100 == 0
    return hundreds and following in _CUELESS_CONNECTORS | {_LOWER}


def _is_hundred_place(u: Parsed, at: int, lo: int) -> bool:
    """Token `at` stands where "सौ" is said: after a first "एक" or "दो" and before the rest of
    the number or a connector ("एक सा बीस बटा अस्सी")."""
    first = _after_first_number(u, at, lo)
    if first is None or first.value not in (1, 2):
        return False
    return u.by_start.get(at + 1) is not None or _key_at(u, at + 1) in _CUELESS_CONNECTORS


def _number_word_for(u: Parsed, at: int, lo: int) -> str | None:
    """The number word the token at `at` stands for in the stretch of a cue that starts at `lo`,
    or None when it is no such word or does not stand where that number is said."""
    token = u.canon[at]
    word = None if token.canon is not None else _HEARD_AS_NUMBER.get(token.fold)
    if word is None:
        return None
    place = _is_hundred_place if word == _HUNDRED_WORD else _is_diastolic_place
    return word if place(u, at, lo) else None


def _regions(cues: Sequence[_Cue], size: int) -> list[tuple[_Cue, int]]:
    """Each cue with the end token of its stretch, real cues first. A real cue's stretch ends at
    the next real cue, a doubtful one's at the next cue of any kind (or `_READING_REACH` on)."""
    regions: list[tuple[_Cue, int]] = []
    for cue in sorted(cues, key=lambda c: (c.guessed, c.first)):
        stops = [c.first for c in cues if c.first > cue.first and (cue.guessed or not c.guessed)]
        regions.append((cue, min(size, cue.end + _READING_REACH, *stops)))
    return regions


def _view_of(u: Parsed, cues: Sequence[_Cue]) -> _View:
    """`u` with the words heard as numbers put back inside the stretches of the cues."""
    tokens = list(u.canon)
    guessed: set[int] = set()
    for cue, hi in _regions(cues, len(tokens)):
        for at in range(cue.end, hi):
            word = _number_word_for(u, at, cue.end)
            if word is not None:
                text = normalize(word)
                tokens[at] = replace(tokens[at], text=text, fold=fold(text))
                guessed.add(at)
    if not guessed:
        return _View(tuple(u.canon), tuple(u.numbers), u.by_start, u.by_end, frozenset(), u.quote)
    numbers = find_numbers(tokens)
    by_start = {number.start_tok: i for i, number in enumerate(numbers)}
    by_end = {number.end_tok: i for i, number in enumerate(numbers)}
    return _View(tuple(tokens), tuple(numbers), by_start, by_end, frozenset(guessed), u.quote)


def _scan(u: Parsed, cues: Sequence[_Cue]) -> _Scan:
    """The readings beside every cue: real cues first, then the doubtful ones with what is left."""
    view = _view_of(u, cues)
    claimed: set[int] = set()
    readings: list[_Reading] = []
    unread: list[Heard] = []
    by_cue: dict[int, tuple[_Reading, ...]] = {}
    for cue, hi in _regions(cues, len(view.canon)):
        found = [*_labelled(view, cue.end, hi, claimed), *_joined(view, cue.end, hi, claimed)]
        found = (
            found or _implicit(view, cue.end, hi, claimed) or _before_cue(view, cue.first, claimed)
        )
        if cue.guessed:
            found = [replace(reading, guessed=True) for reading in found]
        elif not found and (heard := _said_high(view, cue.end - 1, hi)) is not None:
            unread.append(heard)
        by_cue[cue.first] = tuple(found)
        readings.extend(found)
    return _Scan(view, tuple(readings), tuple(unread), frozenset(claimed), by_cue)


def _is_evidence(u: _View, cue: _Cue, reading: _Reading) -> bool:
    """The reading beside a doubtful cue is a plausible pair, near the cue, that no date, count
    or other field owns."""
    if reading.left is None or reading.right is None:
        return False
    first, second = u.numbers[reading.left], u.numbers[reading.right]
    sys_value, dia_value = _systolic(u, reading.left)[0], second.value
    pair = _in(sys_value, _PAIR_SYS) and _in(dia_value, _PAIR_DIA)
    if not (pair and sys_value - dia_value >= _PAIR_GAP and sys_value % 1 == 0 == dia_value % 1):
        return False
    if _is_date_or_count(u, reading.left, reading.right):
        return False
    if second.end_tok <= cue.first:  # said before the cue: `_before_cue` kept it close
        return True
    near = first.start_tok - cue.end <= _DOUBTFUL_REACH
    return near and _first_stop(u, cue.end, first.start_tok) == first.start_tok


def _doubtful_cues(u: Parsed) -> list[_Cue]:
    """Where a word, or two words, of the closed cue lists stand (a real cue is one already)."""
    found: list[_Cue] = []
    at = 0
    while at < len(u.canon):
        token, pair = u.canon[at], u.canon[at + 1 : at + 2]
        two = bool(pair) and (token.fold, pair[0].fold) in _CUE_TWO and pair[0].canon is None
        width = 2 if two else int(token.fold in _CUE_ONE)
        if width and token.canon is None:
            found.append(_Cue(at, at + width, True))
        at += width or 1
    return found


def _confirmed(u: Parsed, cues: Sequence[_Cue], doubtful: _Cue) -> bool:
    """With `cues` already read, the doubtful cue has a plausible pair beside it."""
    scan = _scan(u, [*cues, doubtful])
    return any(_is_evidence(scan.view, doubtful, r) for r in scan.by_cue[doubtful.first])


def _mark_used(u: Parsed, view: _View, claimed: set[int], used: set[int]) -> None:
    """The numbers of `u` that the readings took, however the view joined them."""
    for span in (view.numbers[index] for index in claimed):
        inside = (
            j for j, n in enumerate(u.numbers) if span.start_tok <= n.start_tok < span.end_tok
        )
        used.update(inside)


def find_bp(u: Parsed, used: set[int]) -> BpResult:
    """The blood pressure of the utterance and what was heard of it; the numbers read are added to
    `used` so no other field takes them."""
    cues = [_Cue(i, i + 1) for i, token in enumerate(u.canon) if token.canon == _BP_CUE]
    for doubtful in _doubtful_cues(u):
        if _confirmed(u, cues, doubtful):
            cues.append(doubtful)
    scan = _scan(u, cues)
    claimed = set(scan.claimed)
    loose, unplaced = _cueless(scan.view, claimed)
    readings = [*scan.readings, *loose]
    unread = [*scan.unread, *unplaced]
    numbered = [r for r in readings if r.left is not None or r.right is not None]
    ordered = sorted(numbered or readings[:1], key=lambda r: r.at)
    evaluated = [_evaluate(scan.view, reading) for reading in ordered]
    _mark_used(u, scan.view, claimed, used)
    return BpResult(_current(evaluated, unread), (*(h for _, h in evaluated), *unread))


def bp_check(
    heard: Sequence[Heard], visit_type: str | None, also_types: Sequence[str] = ()
) -> FlagHit | None:
    """The yellow check for the first heard blood pressure that reaches the rule, or None."""
    for item in heard:
        flag = _flag_of(item, visit_type, also_types)
        if flag is not None:
            return flag
    return None


def _flag_of(item: Heard, visit_type: str | None, also_types: Sequence[str]) -> FlagHit | None:
    if item.said_high:
        return bp_said_high_flag(item.quote, visit_type, also_types)
    if item.sys is not None and item.dia is not None:
        if item.complete:
            return bp_flag(item.sys, item.dia, item.quote, visit_type, also_types)
        # an equal or swapped pair: its larger number may be the systolic, its smaller the diastolic
        return bp_heard_high_flag(
            max(item.sys, item.dia), item.quote, visit_type, also_types
        ) or bp_flag(0, min(item.sys, item.dia), item.quote, visit_type, also_types)
    if item.sys is not None:
        return bp_flag(item.sys, 0, item.quote, visit_type, also_types)
    if item.dia is not None:
        return bp_flag(0, item.dia, item.quote, visit_type, also_types)
    return None
