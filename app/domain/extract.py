"""Rule-based extraction of a visit record from what an ASHA said.

`extract` turns one utterance into a frozen `VisitRecord`: vitals, dates, ages, the iron tablet,
a referral and the danger signs. It reads the words, never guesses: a value that cannot be placed
(a blood pressure cut off in the middle, a weight no baby has, a follow-up "today") becomes an empty
uncertain field, never a wrong value. Every `source_quote` is a piece of the normalised transcript,
so the screen can show the words a value came from. Pure functions; the moment of recording is
passed in. Standard library and the modules of this package only.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime
from functools import cache
from typing import Any

from app.domain.beneficiaries import match_beneficiary
from app.domain.bp import SCHEDULE_WORDS, Heard, bp_check, find_bp
from app.domain.danger import (
    DECIDING_ORIGINS,
    FlagHit,
    SignTable,
    detect_danger,
    load_signs,
    scope_types,
)
from app.domain.dates import DateHit, Role, find_dates, to_ist, today_ist
from app.domain.lexicon import Lexicon, canonicalize_english, load_lexicon
from app.domain.normalize import Token, WordConf, fold, normalize, tokenize
from app.domain.numerals import NumberSpan, find_numbers
from app.domain.schema import (
    FIELD_NAMES,
    Beneficiary,
    DangerFlag,
    Fld,
    Origin,
    RosterEntry,
    Symptom,
    Temp,
    VisitRecord,
    VisitType,
)


def _key(word: str) -> str:
    return fold(normalize(word))


def _keys(*words: str) -> frozenset[str]:
    return frozenset(_key(word) for word in words)


# --- what the rules look for -------------------------------------------------------------------

_HB_RANGE = (3.0, 20.0)
_HB_REACH = 3
_DATE_MARKER = _key("को")  # "की जाँच 8 को": a day to do the test, not a reading
_FAHRENHEIT, _CELSIUS = (90, 110), (34, 42)
_CUED_REACH = 2  # a temperature or weight cue this close before a number names it
_WEIGHT_RANGES: dict[VisitType | None, tuple[float, float]] = {
    VisitType.antenatal: (30.0, 150.0),
    VisitType.newborn: (0.5, 6.0),
    VisitType.child: (2.0, 30.0),
}
_ANY_WEIGHT_RANGE = (0.5, 150.0)
_GESTATION_RANGE, _BABY_DAYS_RANGE, _CHILD_MONTHS_RANGE = (1, 42), (0, 42), (0, 60)
_WEEKS_PER_MONTH = 4.35
_GESTATION_REACH = 4
_IFA_CLAUSE_REACH = 4  # tokens after the iron tablets in which their verb is looked for
_IFA_COPULAS = ("है", "हैं", "था", "थी", "थे", "थीं", "रही", "रहा", "रहे")  # may sit before a "नहीं"
_REFERRAL_PLACE_REACH = 4
_DATE_CUE_REACH = 5
_CUE_SPAN_MAX = 3  # a cue is one to three tokens wide ("आने वाली विज़िट")
_PAST_REACH = 3  # tokens after a date and its cue in which a past-tense word still belongs to them
_GRAMS_PER_KG = 1000

_GESTATION_CUES = _keys("गर्भ", "गर्भावस्था")
_WEEK_UNITS = _keys("हफ्ते", "हफ्ता", "सप्ताह")
_MONTH_UNITS = _keys("महीने", "महीना")
_DAY_UNIT = _key("दिन")
_AGE_SUFFIXES = _keys("का", "की")
_AFTER = _key("बाद")
_NO = _key("नहीं")  # "37 नहीं 39": the speaker takes the first number back
# After "NUM unit", these say a length of time, not an age or a gestation ("तीन दिन से", "तक", "भर",
# "के लिए"); "में" counts only for an age. After का/की/के a course word does too ("तीन हफ्ते की
# दवा"). Assumption: needs clinician review.
_DURATION_ENDERS = _keys("से", "तक", "भर", "लिए")
_DURATION_IN_AGE = _keys("में")
_OF_WORDS = _keys("का", "की", "के")
_COURSE_WORDS = _keys(
    "दवा", "दवाई", "गोली", "गोलियाँ", "इलाज", "कोर्स", "खुराक", "छुट्टी", "आराम", "डोज़",
    "इंजेक्शन", "पट्टी", "सिरप", "टीका", "लिए",
)  # fmt: skip
_NEGATORS = _keys("नहीं", "न", "ना", "बिना")
_TEMPERATURE_CUES = _keys("तापमान", "टेम्प्रेचर", "टेम्परेचर", "टेंपरेचर", "temperature", "temp")
_WEIGHT_CUES = _keys("वजन")
_CELSIUS_WORDS = _keys("c", "सेल्सियस", "सेंटीग्रेड", "celsius")
_FAHRENHEIT_WORDS = _keys("f", "फारेनहाइट", "फ़ारेनहाइट", "फॉरेनहाइट", "fahrenheit")
_WITHOUT, _REGULARLY = _key("बिना"), _key("नागा")  # "बिना नागा" is every day, not "without"
# The verbs that say what happened to the iron tablets (assumption: needs clinician review).
_IFA_VERBS = _keys(
    "दी", "दिया", "दिए", "दिये", "दे", "ली", "लिया", "ले", "लेती", "लेता", "लेते",
    "खाई", "खाया", "खाती", "खाता", "खाते", "खा", "खाए", "मिली", "मिला", "मिले",
)  # fmt: skip
# Words that put a referral or follow-up sentence in the past, and the endings of the future.
_PAST_WORDS = _keys(
    "था", "थी", "थे", "गया", "गई", "गयी", "गए", "गये", "चुका", "चुकी", "चुके"
)  # fmt: skip
_FUTURE_ENDINGS = ("एगा", "एगी", "एंगे", "ेंगे", "ेगा", "ेगी", "ोगा", "ोगी", "ोंगे")
_PAST_AWARE_CUES = frozenset({"follow_up", "referral"})
# What may stand between the verb of the iron tablets and its "नहीं" without breaking the clause:
# a copula or aspect word, an emphatic particle ("खाई ही नहीं"), the second verb of a compound ("दे
# दी नहीं", "खा ली नहीं") and a past auxiliary ("दी गई नहीं"). Assumption: needs clinician review.
_IFA_PARTICLES = _keys("ही", "भी", "कभी", "तो", "अभी", "बिल्कुल", "बिलकुल", "कतई")
_IFA_AUX = _keys(
    "गई", "गयी", "गया", "गए", "गये", "चुकी", "चुका", "चुके", "रही", "रहा", "रहे", "पाई", "पाया",
    "जा", "जाती", "जाता", "जाते"
)  # fmt: skip
_IFA_BRIDGE = _keys(*_IFA_COPULAS) | _IFA_PARTICLES | _IFA_AUX | _IFA_VERBS
_IFA_BRIDGE_REACH = 3  # tokens after the verb in which its "नहीं" is looked for
_TAG_NO = _key("न")  # "दी न गई" negates only when a verb follows; "खाई न" alone is a tag question

_PLACES = frozenset({"ANM", "MO", "PHC", "CHC", "FRU"})
_HOSPITAL = _key("अस्पताल")
_REFERRAL_VERBS = _keys("रेफर", "refer", "भेजा", "भेजी")
# Tokens after a place or verb in which a "नहीं" still takes the referral back.
_REFERRAL_NEG_REACH = 3
_BUT = _key("बल्कि")  # "पीएचसी नहीं बल्कि सीएचसी"
_OTHERWISE = _key("तो")  # "भेजा नहीं तो ...": "otherwise", no taking back
# What may stand between a referral word and its "नहीं": the other referral verb, a light verb or a
# particle ("रेफर नहीं किया", "भेजा ही नहीं गया", "पीएचसी को नहीं भेजा").
_REFERRAL_BRIDGE = (
    _REFERRAL_VERBS
    | _IFA_PARTICLES
    | _IFA_AUX
    | _keys(*_IFA_COPULAS)
    | _keys("किया", "की", "कीं", "कर", "करना", "करने", "करवाया", "दिया", "को")
)
_VISIT_WORD = _key("विजिट")  # "विज़िट" and "विजिट" fold to the same key
_VISIT_WORDS = frozenset({_VISIT_WORD})
_FOLLOW_UP = "follow-up"
# The word groups that say "the next visit": the cue of the follow-up date, here and in confirm.py.
# A visit word directly after a next-word is the app's own wording ("अगली विज़िट कल"), not a visit.
_NEXT_WORDS = ("अगली", "अगला", "अगले")
FOLLOW_UP_PAIRS: tuple[tuple[str, ...], ...] = (
    (_key("अगली"), _key("बार")),
    (_key("फिर"), _key("आना")),
    *((_key(word), _VISIT_WORD) for word in _NEXT_WORDS),
    (_key("आने"), _key("वाली"), _VISIT_WORD),
)

_NEWBORN_WORDS = _keys("नवजात")
_CHILD_WORDS = _keys("टीकाकरण", "पोषण")

_CUE_ROLE: dict[str, Role] = {"follow_up": "future", "referral": "future", "visit": "visit"}
_CUE_FIELD = {"follow_up": "follow_up_date", "referral": "referral_date", "visit": "visit_date"}


@cache
def _default_signs() -> SignTable:
    return load_signs()


@cache
def _default_lexicon() -> Lexicon:
    return load_lexicon()


# --- one parsed utterance ----------------------------------------------------------------------


@dataclass(frozen=True)
class _Utterance:
    clean: str
    tokens: tuple[Token, ...]  # as heard
    canon: tuple[Token, ...]  # English words merged into one token each
    numbers: tuple[NumberSpan, ...]
    by_start: dict[int, int]  # token index -> index in numbers
    by_end: dict[int, int]  # end token index (exclusive) -> index in numbers
    now: datetime

    def quote(self, start: int, end: int) -> str:
        return self.clean[start:end]

    def is_key(self, i: int, keys: frozenset[str] | str) -> bool:
        if not 0 <= i < len(self.canon):
            return False
        key = self.canon[i].key
        return key == keys if isinstance(keys, str) else key in keys


def _parse(clean: str, word_conf: Sequence[WordConf] | None, now: datetime) -> _Utterance:
    tokens = tokenize(clean, word_conf)
    canon = canonicalize_english(tokens)
    numbers = find_numbers(canon)
    return _Utterance(
        clean,
        tuple(tokens),
        tuple(canon),
        tuple(numbers),
        {n.start_tok: i for i, n in enumerate(numbers)},
        {n.end_tok: i for i, n in enumerate(numbers)},
        now,
    )


def _spoken[T](value: T, quote: str, uncertain: bool = False) -> Fld[T]:
    return Fld(value=value, source_quote=quote, uncertain=uncertain)


def _unreadable[T](quote: str | None) -> Fld[T]:
    """A cue was heard but no usable value: empty and uncertain, the words kept."""
    return Fld(value=None, source_quote=quote, uncertain=True)


def _within(value: float, bounds: tuple[float, float]) -> bool:
    return bounds[0] <= value <= bounds[1]


# --- vitals ------------------------------------------------------------------------------------


def _right_after_cue(u: _Utterance, number: NumberSpan, cues: frozenset[str]) -> bool:
    """A cue word within `_CUED_REACH` tokens before the number."""
    low = max(0, number.start_tok - _CUED_REACH)
    return any(u.canon[i].key in cues for i in range(low, number.start_tok))


def _temperature_unit(u: _Utterance, at: int) -> tuple[int, str | None] | None:
    """The unit words after a number, from token `at`: an optional degree word and an optional
    C or F word. (end token, "C", "F" or None), or None when there are no unit words."""
    end, unit = at, None
    if end < len(u.canon) and u.canon[end].canon == "deg":
        end += 1
    if u.is_key(end, _CELSIUS_WORDS):
        end, unit = end + 1, "C"
    elif u.is_key(end, _FAHRENHEIT_WORDS):
        end, unit = end + 1, "F"
    return (end, unit) if end > at else None


def _temperature_of(value: float, spoken_unit: str | None) -> Temp | None:
    """The reading, its unit taken from the words when there are any, else from the range."""
    if spoken_unit in (None, "F") and _within(value, _FAHRENHEIT):
        return Temp(value=value, unit="F")
    if spoken_unit in (None, "C") and _within(value, _CELSIUS):
        return Temp(value=value, unit="C")
    return None


def _said_instead(u: _Utterance, end_tok: int, used: set[int]) -> int | None:
    """The number said right after a "नहीं" that follows a reading ending at token `end_tok`, if it
    does not count something else ("37 नहीं 39": the speaker took the first number back)."""
    index = u.by_start.get(end_tok + 1)
    if not u.is_key(end_tok, _NO) or index is None or index in used:
        return None
    return None if u.is_key(u.numbers[index].end_tok, SCHEDULE_WORDS) else index


def _corrected[T](
    u: _Utterance,
    used: set[int],
    first: tuple[Fld[T], int],
    read: Callable[[int], tuple[Fld[T], int]],
) -> Fld[T]:
    """A reading the speaker took back is replaced by the number said after the "नहीं" (the later
    reading wins), marked uncertain because two were said. `first` is the reading and the token
    after it; `read` makes the reading of the number at an index of `u.numbers`."""
    fld, end = first
    while (index := _said_instead(u, end, used)) is not None:
        used.add(index)
        later, end = read(index)
        fld = Fld(value=later.value, source_quote=later.source_quote, uncertain=True)
    return fld


def _temperature_at(u: _Utterance, index: int) -> tuple[Fld[Temp], int]:
    """The reading of number `index` with its unit words, and the token after them."""
    number = u.numbers[index]
    words = _temperature_unit(u, number.end_tok)
    end, unit = words if words is not None else (number.end_tok, None)
    quote = u.quote(number.start, u.canon[end - 1].end)
    reading = _temperature_of(number.value, unit)
    if reading is None:
        return _unreadable(quote), end
    return _spoken(reading, quote, number.uncertain), end


def _find_temperature(u: _Utterance, used: set[int]) -> Fld[Temp]:
    """A number with degree or unit words after it, or right after a temperature cue."""
    for index, number in enumerate(u.numbers):
        if index in used:
            continue
        words = _temperature_unit(u, number.end_tok)
        cued = _right_after_cue(u, number, _TEMPERATURE_CUES)
        if words is None and (not cued or u.is_key(number.end_tok, SCHEDULE_WORDS)):
            continue
        used.add(index)
        return _corrected(u, used, _temperature_at(u, index), lambda n: _temperature_at(u, n))
    return Fld()


def _hb_at(u: _Utterance, index: int) -> tuple[Fld[float], int]:
    number = u.numbers[index]
    quote = u.quote(number.start, number.end)
    if not _within(number.value, _HB_RANGE):
        return _unreadable(quote), number.end_tok
    return _spoken(number.value, quote, number.uncertain), number.end_tok


def _find_hb(u: _Utterance, used: set[int]) -> Fld[float]:
    cue = next((i for i, t in enumerate(u.canon) if t.canon == "Hb"), None)
    if cue is None:
        return Fld()
    for index, number in enumerate(u.numbers):
        if index in used or not cue < number.start_tok <= cue + _HB_REACH:
            continue
        if u.is_key(number.end_tok, SCHEDULE_WORDS):
            continue
        right_after = number.start_tok == cue + 1
        if u.is_key(number.end_tok, _DATE_MARKER) and not right_after:
            continue  # "हीमोग्लोबिन की जाँच 8 को": a day for the test, left to the dates module
        if not _within(number.value, _HB_RANGE) and not right_after:
            continue  # only a number right after the cue is read as the haemoglobin, even if absurd
        used.add(index)
        found = _corrected(u, used, _hb_at(u, index), lambda n: _hb_at(u, n))
        dated = u.is_key(number.end_tok, _DATE_MARKER)  # "हीमोग्लोबिन 8 को": a reading or a date?
        return found if not dated else found.model_copy(update={"uncertain": True})
    return Fld()


def _weight_value(u: _Utterance, kg_at: int, whole: int, used: set[int]) -> tuple[float, int, int]:
    """Kilograms, the end offset and the end token of `NUM kg [NUM g]` whose kg word is `kg_at`."""
    kilos = u.numbers[whole].value
    end, end_tok = u.canon[kg_at].end, kg_at + 1
    extra = u.by_start.get(kg_at + 1)
    if extra is not None and extra not in used and u.is_key(u.numbers[extra].end_tok, "g"):
        used.add(extra)
        kilos += u.numbers[extra].value / _GRAMS_PER_KG
        end_tok = u.numbers[extra].end_tok + 1
        end = u.canon[end_tok - 1].end
    return kilos, end, end_tok


def _weight_at(
    u: _Utterance, unit: int, index: int, bounds: tuple[float, float], used: set[int]
) -> tuple[Fld[float], int]:
    """The reading of number `index` whose unit word (kg or g) is token `unit`, and the token after
    it."""
    number = u.numbers[index]
    if u.canon[unit].canon == "kg":
        kilos, end, end_tok = _weight_value(u, unit, index, used)
    else:
        kilos, end, end_tok = number.value / _GRAMS_PER_KG, u.canon[unit].end, unit + 1
    quote = u.quote(number.start, end)
    if not _within(kilos, bounds):
        return _unreadable(quote), end_tok
    return _spoken(round(kilos, 3), quote, number.uncertain), end_tok


def _guessed_weight_at(
    u: _Utterance, index: int, bounds: tuple[float, float]
) -> tuple[Fld[float], int]:
    """A number with no unit: kilos if that fits the bounds, else grams; the unit was a guess, so
    the value is uncertain."""
    number = u.numbers[index]
    quote = u.quote(number.start, number.end)
    for kilos in (number.value, number.value / _GRAMS_PER_KG):
        if _within(kilos, bounds):
            return _spoken(round(kilos, 3), quote, True), number.end_tok
    return _unreadable(quote), number.end_tok


def _weight_after(
    u: _Utterance, index: int, bounds: tuple[float, float], used: set[int]
) -> tuple[Fld[float], int]:
    """The reading of a number said in place of an earlier weight, with its unit or without."""
    unit = u.numbers[index].end_tok
    if 0 <= unit < len(u.canon) and u.canon[unit].canon in ("kg", "g"):
        return _weight_at(u, unit, index, bounds, used)
    return _guessed_weight_at(u, index, bounds)


def _find_weight(u: _Utterance, visit_type: VisitType | None, used: set[int]) -> Fld[float]:
    bounds = _WEIGHT_RANGES.get(visit_type, _ANY_WEIGHT_RANGE)
    for i, token in enumerate(u.canon):
        index = u.by_end.get(i)
        if token.canon not in ("kg", "g") or index is None or index in used:
            continue
        used.add(index)
        first = _weight_at(u, i, index, bounds, used)
        return _corrected(u, used, first, lambda n: _weight_after(u, n, bounds, used))
    return _find_cued_weight(u, bounds, used)


def _find_cued_weight(u: _Utterance, bounds: tuple[float, float], used: set[int]) -> Fld[float]:
    """A number right after the weight cue with no unit: kilos if that fits the visit type, else
    grams; the unit was a guess, so the value is uncertain."""
    for index, number in enumerate(u.numbers):
        if index in used or not _right_after_cue(u, number, _WEIGHT_CUES):
            continue
        if u.is_key(number.end_tok, SCHEDULE_WORDS):
            continue
        used.add(index)
        first = _guessed_weight_at(u, index, bounds)
        return _corrected(u, used, first, lambda n: _weight_after(u, n, bounds, used))
    return Fld()


# --- ages --------------------------------------------------------------------------------------


def _age_quote(u: _Utterance, number: NumberSpan, unit: int) -> str:
    """The words from the number to the unit and an optional trailing का or की."""
    end = unit + 2 if u.is_key(unit + 1, _AGE_SUFFIXES) else unit + 1
    return u.quote(number.start, u.canon[end - 1].end)


def _near(u: _Utterance, start: int, end: int, cues: frozenset[str], reach: int) -> bool:
    """A cue word within `reach` tokens of the span `[start, end)`, on either side."""
    low, high = max(0, start - reach - 1), min(len(u.canon), end + reach + 1)
    return any(u.canon[i].key in cues for i in range(low, high) if not start <= i < end)


def _is_duration(u: _Utterance, unit: int, extra: frozenset[str] = frozenset()) -> bool:
    """`NUM unit` said as a length of time, never an age or a gestation: the unit is followed by
    से, तक, भर or लिए (and the `extra` words), or by का/की/के and a course word ("तीन हफ्ते की दवा")."""
    if u.is_key(unit + 1, _DURATION_ENDERS | extra):
        return True
    return u.is_key(unit + 1, _OF_WORDS) and u.is_key(unit + 2, _COURSE_WORDS)


def _find_gestation(u: _Utterance, used: set[int]) -> Fld[int]:
    for unit, token in enumerate(u.canon):
        index = u.by_end.get(unit)
        is_weeks, is_months = token.key in _WEEK_UNITS, token.key in _MONTH_UNITS
        if not (is_weeks or is_months) or index is None or index in used:
            continue
        number = u.numbers[index]
        if (
            u.is_key(unit + 1, _AFTER)
            or _is_duration(u, unit)
            or not _near(u, number.start_tok, unit + 1, _GESTATION_CUES, _GESTATION_REACH)
        ):
            continue
        used.add(index)
        quote = u.quote(number.start, token.end)
        weeks = number.value if is_weeks else number.value * _WEEKS_PER_MONTH
        if not _within(round(weeks), _GESTATION_RANGE):
            return _unreadable(quote)
        return _spoken(round(weeks), quote, number.uncertain or is_months)
    return Fld()


def _find_age(
    u: _Utterance,
    units: frozenset[str],
    bounds: tuple[int, int],
    covered: frozenset[int],
    used: set[int],
) -> Fld[int]:
    """The age in `units` from the first `NUM unit` that is not part of a date phrase (`covered`
    holds the tokens of those) and not a duration ("तीन दिन से", "तीन दिन तक")."""
    for unit, token in enumerate(u.canon):
        index = u.by_end.get(unit)
        if token.key not in units or index is None or index in used:
            continue
        number = u.numbers[index]
        if _is_duration(u, unit, _DURATION_IN_AGE) or any(
            t in covered for t in range(number.start_tok, unit + 1)
        ):
            continue
        used.add(index)
        quote = _age_quote(u, number, unit)
        if not number.value.is_integer() or not _within(number.value, bounds):
            return _unreadable(quote)
        return _spoken(int(number.value), quote, number.uncertain)
    return Fld()


# --- cues, dates, referral, iron tablet ---------------------------------------------------------


@dataclass(frozen=True)
class _Cue:
    kind: str  # follow_up, referral or visit
    start_tok: int
    end_tok: int


def follow_up_pair_len(keys: Sequence[str], i: int) -> int:
    """The tokens of the follow-up word group ("अगली बार", "अगली विज़िट") that starts at `keys[i]`,
    or 0 when none does."""
    return next((len(p) for p in FOLLOW_UP_PAIRS if tuple(keys[i : i + len(p)]) == p), 0)


def _cues(u: _Utterance) -> list[_Cue]:
    """The cue words. A follow-up word group is one cue and takes its visit word with it."""
    found: list[_Cue] = []
    keys = [token.key for token in u.canon]
    taken = -1  # the last token that belongs to a follow-up word group
    for i, key in enumerate(keys):
        pair = follow_up_pair_len(keys, i) if i > taken else 0
        if pair:
            found.append(_Cue("follow_up", i, i + pair))
            taken = i + pair - 1
        elif i <= taken:
            continue
        elif key == _FOLLOW_UP:
            found.append(_Cue("follow_up", i, i + 1))
        elif key in _REFERRAL_VERBS or key in _PLACES or key == _HOSPITAL:
            found.append(_Cue("referral", i, i + 1))
        elif key in _VISIT_WORDS:
            found.append(_Cue("visit", i, i + 1))
    return found


def _gap(first: tuple[int, int], second: tuple[int, int]) -> int:
    """Tokens strictly between two token spans (0 when they touch)."""
    if second[0] >= first[1]:
        return second[0] - first[1]
    return max(0, first[0] - second[1])


def _date_hits(u: _Utterance, claimed: frozenset[int]) -> list[DateHit]:
    """The date phrases; `claimed` holds the tokens of the numbers another field has read."""
    return [
        *find_dates(u.canon, u.now, "future", claimed),
        *find_dates(u.canon, u.now, "visit", claimed),
    ]


def _cues_in_reach(
    cues: Sequence[_Cue], starts: Sequence[int], span: tuple[int, int]
) -> list[_Cue]:
    """The cues within `_DATE_CUE_REACH` tokens of `span`, found by position (`starts` is the sorted
    start token of every cue) so a long text costs no more than a short one per date."""
    low = bisect_left(starts, span[0] - _DATE_CUE_REACH - _CUE_SPAN_MAX)
    high = bisect_right(starts, span[1] + _DATE_CUE_REACH)
    return [c for c in cues[low:high] if _gap(span, (c.start_tok, c.end_tok)) <= _DATE_CUE_REACH]


def _is_past_sentence(u: _Utterance, span: tuple[int, int], cue: _Cue) -> bool:
    """A past-tense word (था, गया, चुका ...) between a date and its cue or right after them, and no
    future ending: the date is something that already happened, so it cannot be a future date."""
    first = min(span[0], cue.start_tok)
    last = max(span[1], cue.end_tok) + _PAST_REACH
    keys = [t.key for t in u.canon[first:last]]
    future = any(key.endswith(_FUTURE_ENDINGS) for key in keys)
    return not future and any(key in _PAST_WORDS for key in keys)


def _assign_dates(u: _Utterance, hits: Sequence[DateHit]) -> dict[str, Fld[date]]:
    """Each date goes to the nearest cue within reach (the earlier cue on a tie), once; it counts
    only if its role is the one that cue asks for. Per field, the nearest date wins. A follow-up or
    referral said in the past tense gets no date, whatever its role: empty and uncertain."""
    cues = _cues(u)
    starts = [c.start_tok for c in cues]
    best: dict[str, tuple[tuple[int, int], DateHit]] = {}
    for hit in hits:
        span = (hit.start_tok, hit.end_tok)
        near = _cues_in_reach(cues, starts, span)
        if not near:
            continue
        cue = min(near, key=lambda c: (_gap(span, (c.start_tok, c.end_tok)), c.start_tok))
        if cue.kind in _PAST_AWARE_CUES and _is_past_sentence(u, span, cue):
            hit = replace(hit, value=None, uncertain=True)
        elif _CUE_ROLE[cue.kind] != hit.role:
            continue
        rank = (_gap(span, (cue.start_tok, cue.end_tok)), hit.start_tok)
        if cue.kind not in best or rank < best[cue.kind][0]:
            best[cue.kind] = (rank, hit)
    return {
        _CUE_FIELD[kind]: _spoken(hit.value, u.quote(hit.start, hit.end), hit.uncertain)
        if hit.value is not None
        else _unreadable(u.quote(hit.start, hit.end))
        for kind, (_, hit) in best.items()
    }


def _near_a_verb(verbs: Sequence[int], i: int) -> bool:
    """A referral verb (token indexes `verbs`, sorted) within the place reach of token `i`."""
    at = bisect_left(verbs, i)
    nearest = verbs[max(0, at - 1) : at + 1]
    return any(abs(i - v) - 1 <= _REFERRAL_PLACE_REACH for v in nearest)


def _place_at(u: _Utterance, i: int) -> str | None:
    """The referral place word at token `i`, or None."""
    if not 0 <= i < len(u.canon):
        return None
    key = u.canon[i].key
    return key if key in _PLACES else "hospital" if key == _HOSPITAL else None


def _nearest_verb(verbs: Sequence[int], i: int) -> int:
    """The referral verb (token indexes `verbs`, sorted, not empty) nearest to token `i`; the verb
    after it when two are as near (the verb comes last: "पीएचसी भेजा")."""
    at = bisect_left(verbs, i)
    return min(verbs[max(0, at - 1) : at + 1], key=lambda v: (abs(i - v), -v))


def _negator_after(u: _Utterance, at: int) -> int | None:
    """The "नहीं" that takes back the word at token `at`: only verbs, light verbs and particles
    stand between them ("रेफर नहीं किया", "भेजा ही नहीं गया"), so a "नहीं" of the next clause is
    not read. A bare "न" counts only before such a word, a tag question "ना" never does."""
    for j in range(at + 1, min(len(u.canon), at + 1 + _REFERRAL_NEG_REACH)):
        if u.is_key(j, _NO):
            return None if u.is_key(j + 1, _OTHERWISE) else j
        if u.is_key(j, _TAG_NO) and u.is_key(j + 1, _REFERRAL_BRIDGE):
            return j
        if not u.is_key(j, _REFERRAL_BRIDGE):
            return None
    return None


def _referral_negator(u: _Utterance, verbs: Sequence[int], place: int) -> tuple[int, int] | None:
    """(the token of the "नहीं", the verb it belongs to) when the referral of the place at token
    `place` is taken back: a "नहीं" after the place, after its nearest verb or right before it."""
    verb = _nearest_verb(verbs, place)
    for negator in (_negator_after(u, place), _negator_after(u, verb)):
        if negator is not None:
            return negator, verb
    return (verb - 1, verb) if _is_negator(u, verb - 1) else None


def _place_after_no(u: _Utterance, verbs: Sequence[int], negator: int) -> int | None:
    """The token of the place said right after a taking-back "नहीं" ("पीएचसी नहीं सीएचसी भेजा",
    "एमओ नहीं बल्कि पीएचसी"), or None."""
    at = negator + 1 + int(u.is_key(negator + 1, _BUT))
    return at if _place_at(u, at) is not None and _near_a_verb(verbs, at) else None


def _referral_place(u: _Utterance, verbs: Sequence[int], i: int) -> Fld[Any]:
    """The place at token `i`, which stands near a referral verb. A "नहीं" that takes the referral
    back leaves it empty and uncertain; a place said right after it is the place, uncertain (the
    later reading wins, as for a corrected number)."""
    place = _place_at(u, i)
    token = u.canon[i]
    taken_back = _referral_negator(u, verbs, i)
    if taken_back is None:
        return _spoken(place, u.quote(token.start, token.end))
    negator, verb = taken_back
    later = _place_after_no(u, verbs, negator)
    if later is not None:
        words = u.canon[later]
        return _spoken(_place_at(u, later), u.quote(words.start, words.end), uncertain=True)
    first, last = min(i, negator, verb), max(i, negator, verb)
    return _unreadable(u.quote(u.canon[first].start, u.canon[last].end))


def _find_referral_to(u: _Utterance) -> Fld[Any]:
    """The first place near a referral verb that is not taken back; if every one is, the first of
    them, empty and uncertain."""
    verbs = [i for i, t in enumerate(u.canon) if t.key in _REFERRAL_VERBS]
    taken_back: Fld[Any] | None = None
    for i in range(len(u.canon)):
        if _place_at(u, i) is None or not _near_a_verb(verbs, i):
            continue
        found = _referral_place(u, verbs, i)
        if found.value is not None:
            return found
        taken_back = taken_back or found
    if taken_back is not None:
        return taken_back
    if verbs:  # "रेफर किया" with no place: heard, not placed
        verb = u.canon[verbs[0]]
        return _unreadable(u.quote(verb.start, verb.end))
    return Fld()


def _is_negator(u: _Utterance, i: int) -> bool:
    """A "no" word at token `i`; "बिना नागा" (every day, without a gap) is not one."""
    if not u.is_key(i, _NEGATORS):
        return False
    return not (u.is_key(i, _WITHOUT) and u.is_key(i + 1, _REGULARLY))


def _negated_after_verb(u: _Utterance, verb: int) -> bool:
    """A "नहीं" after the verb, past any copula, aspect word, particle or compound-verb part ("दी
    नहीं", "खाई ही नहीं", "दे दी नहीं", "खा रही नहीं", "दी न गई"): the tablets were not given.
    The walk stops at the first other word, so a "नहीं" of the next clause ("दीं बुखार नहीं है")
    is not read. A bare "न" counts only before a verb word; "ना" is a tag question."""
    last = min(len(u.canon), verb + 1 + _IFA_BRIDGE_REACH)
    for at in range(verb + 1, last):
        if u.is_key(at, _NO):
            return True
        if u.is_key(at, _TAG_NO):
            return u.is_key(at + 1, _IFA_BRIDGE)
        if not u.is_key(at, _IFA_BRIDGE):
            return False
    return False


def _ifa_given(u: _Utterance, i: int) -> bool | None:
    """Were the iron tablets (token `i`) given? A "no" before the verb ("गोलियाँ नहीं दीं") or right
    after it ("गोली खाई नहीं") says not given; a "no" further on belongs to something else
    ("गोलियाँ दीं, बुखार नहीं है"). Without a verb, only a "no" right after the tablets is read;
    else unclear."""
    negated = False
    for j in range(i + 1, min(len(u.canon), i + 1 + _IFA_CLAUSE_REACH)):
        if u.is_key(j, _IFA_VERBS):
            return not (negated or _negated_after_verb(u, j))
        negated = negated or _is_negator(u, j)
    return False if _is_negator(u, i + 1) else None


def _find_ifa(u: _Utterance) -> Fld[bool]:
    for i, token in enumerate(u.canon):
        if token.canon != "IFA":
            continue
        quote = u.quote(token.start, token.end)
        given = _ifa_given(u, i)
        return _unreadable(quote) if given is None else _spoken(given, quote)
    return Fld()


# --- visit type, beneficiary ---------------------------------------------------------------------


def _spoken_visit_type(u: _Utterance) -> Fld[VisitType]:
    for token in u.canon:
        if token.canon == "ANC":
            kind = VisitType.antenatal
        elif token.canon == "HBNC" or token.key in _NEWBORN_WORDS:
            kind = VisitType.newborn
        elif token.key in _CHILD_WORDS:
            kind = VisitType.child
        else:
            continue
        return _spoken(kind, u.quote(token.start, token.end))
    return Fld()


def _visit_type(
    u: _Utterance, argument: VisitType | str | None, entry: RosterEntry | None
) -> Fld[VisitType]:
    if argument is not None:
        return Fld(value=VisitType(argument), origin="button")
    spoken = _spoken_visit_type(u)
    if spoken.value is None and entry is not None:
        return Fld(value=entry.visit_type, origin="default")
    return spoken


# --- danger signs ------------------------------------------------------------------------------


def _danger_types(
    u: _Utterance,
    visit_type: VisitType | str | None,
    visit_origin: Origin,
    entry: RosterEntry | None,
    hint: VisitType | None = None,
) -> tuple[str | None, tuple[str, ...]]:
    """The visit types whose signs are red: (main type, further types); the rule is
    `danger.scope_types`, the same for a first utterance and for a reply to it. The type is a
    button's when `visit_origin` says so; a household card is the `entry` of this utterance or
    the type of a record opened from a card (origin "default"). A spoken cue ("टीकाकरण",
    "नवजात"), or the `hint` of a type spoken earlier, adds its signs to a card's. A sign of
    any other type is not dropped, it is a yellow check."""
    button = VisitType(visit_type).value if visit_origin == "button" and visit_type else None
    if entry is not None:
        card: str | None = entry.visit_type.value
    elif visit_origin == "default" and visit_type:
        card = VisitType(visit_type).value
    else:
        card = None
    spoken = _spoken_visit_type(u).value or hint
    return scope_types(button, card, spoken.value if spoken is not None else None)


def to_danger_flag(hit: FlagHit) -> DangerFlag:
    return DangerFlag(
        code=hit.code, level=hit.level, source_quote=hit.source_quote, sources=tuple(hit.sources)
    )


def _flags_and_symptoms(
    u: _Utterance,
    types: tuple[str | None, tuple[str, ...]],
    bp_heard: Sequence[Heard],
    lexicon: Lexicon,
    signs: SignTable,
) -> tuple[tuple[Symptom, ...], tuple[DangerFlag, ...]]:
    type_name, also_types = types
    found = detect_danger(u.clean, u.tokens, type_name, signs, lexicon, also_types=also_types)
    flags = [to_danger_flag(hit) for hit in found.flags]
    extra = bp_check(bp_heard, type_name, also_types)
    if extra is not None and all(f.code != extra.code for f in flags):
        flags.append(to_danger_flag(extra))
    symptoms = tuple(
        Symptom(id=s.id, negated=s.negated, uncertain=s.uncertain, source_quote=s.source_quote)
        for s in found.symptoms
    )
    return symptoms, tuple(flags)


# --- assembly ------------------------------------------------------------------------------------


def verify_quotes(record: VisitRecord) -> list[str]:
    """Names of the fields whose `source_quote` is not a piece of the transcript."""
    offenders: list[str] = []
    for name in FIELD_NAMES:
        quote = getattr(record, name).source_quote
        if quote is not None and quote not in record.transcript:
            offenders.append(name)
    return offenders


def _without_offenders(record: VisitRecord) -> VisitRecord:
    """Every field whose quote is not in the transcript becomes empty and uncertain."""
    offenders = verify_quotes(record)
    if not offenders:
        return record
    emptied: dict[str, Any] = {name: _unreadable(None) for name in offenders}
    return record.model_copy(update=emptied)


def _selected_entry(roster: Sequence[RosterEntry], selected_id: str | None) -> RosterEntry | None:
    if selected_id is None:
        return None
    return next((entry for entry in roster if entry.id == selected_id), None)


def _person(entry: RosterEntry) -> Beneficiary:
    return Beneficiary(id=entry.id, name=entry.name_hi, score=1.0)


def _resolve_beneficiary(
    u: _Utterance, roster: Sequence[RosterEntry], selected_id: str | None
) -> tuple[RosterEntry | None, Fld[Beneficiary]]:
    """The person of the visit and the field that records how we know. A household card wins;
    without one, a spoken full name that matches exactly one roster person is accepted."""
    selected = _selected_entry(roster, selected_id)
    if selected is not None:
        return selected, Fld(value=_person(selected), origin="button")
    if selected_id is None:
        heard = match_beneficiary(u.tokens, roster)
        if heard.entry is not None:
            return heard.entry, Fld(
                value=_person(heard.entry), source_quote=heard.quote, origin="speech"
            )
    return None, Fld()


def _vitals(
    u: _Utterance, visit_type: VisitType | None, used: set[int]
) -> tuple[dict[str, Fld[Any]], tuple[Heard, ...]]:
    bp = find_bp(u, used)
    fields: dict[str, Fld[Any]] = {
        "bp": bp.field,
        "temperature": _find_temperature(u, used),
        "hb_g_dl": _find_hb(u, used),
        "weight_kg": _find_weight(u, visit_type, used),
        "gestation_weeks": _find_gestation(u, used),
    }
    return fields, bp.heard


def _ages(
    u: _Utterance, visit_type: VisitType | None, hits: Sequence[DateHit], used: set[int]
) -> dict[str, Fld[Any]]:
    covered = frozenset(t for h in hits for t in range(h.start_tok, h.end_tok))
    baby: Fld[int] = Fld()
    child: Fld[int] = Fld()
    if visit_type is VisitType.newborn:
        baby = _find_age(u, frozenset({_DAY_UNIT}), _BABY_DAYS_RANGE, covered, used)
    if visit_type is VisitType.child:
        child = _find_age(u, _MONTH_UNITS, _CHILD_MONTHS_RANGE, covered, used)
    return {"baby_age_days": baby, "child_age_months": child}


def _vitals_dates_ages(
    u: _Utterance, visit_type: VisitType | None
) -> tuple[dict[str, Fld[Any]], tuple[Heard, ...], list[DateHit]]:
    """The vitals first, so the numbers they read are `claimed` when the dates are found; then the
    ages, which leave out the words of a date phrase."""
    used: set[int] = set()
    vitals, bp_heard = _vitals(u, visit_type, used)
    claimed = frozenset(
        t for i in used for t in range(u.numbers[i].start_tok, u.numbers[i].end_tok)
    )
    hits = _date_hits(u, claimed)
    return {**vitals, **_ages(u, visit_type, hits, used)}, bp_heard, hits


def extract(
    text: str,
    now: datetime,
    visit_type: VisitType | str | None = None,
    roster: Sequence[RosterEntry] = (),
    word_conf: Sequence[WordConf] | None = None,
    selected_id: str | None = None,
    *,
    lexicon: Lexicon | None = None,
    signs: SignTable | None = None,
    visit_origin: Origin = "button",
) -> VisitRecord:
    """The visit record of one utterance. `now` must be timezone-aware; `visit_type` and
    `selected_id` come from buttons and win over what was said. Without `selected_id`, a spoken
    full name that exactly matches one person of `roster` fills `beneficiary`. `visit_origin` says
    where `visit_type` came from (the type of a record being corrected): only a button or a card
    decides which signs are red, a type that was merely spoken is no more than a hint for the
    fields. A sign of another visit type is a yellow check, never dropped (see `detect_danger`)."""
    reference = to_ist(now)
    u = _parse(normalize(text), word_conf, reference)
    entry, person = _resolve_beneficiary(u, roster, selected_id)
    decided = visit_type if visit_origin in DECIDING_ORIGINS else None
    hint = VisitType(visit_type) if visit_type is not None and decided is None else None
    type_field = _visit_type(u, decided, entry)
    vitals, bp_heard, hits = _vitals_dates_ages(u, type_field.value or hint)
    fields: dict[str, Fld[Any]] = {
        "visit_type": type_field,
        "visit_date": Fld(value=today_ist(reference), origin="default"),
        "ifa_given": _find_ifa(u),
        "referral_to": _find_referral_to(u),
        **vitals,
        **_assign_dates(u, hits),
    }
    if person.value is not None:
        fields["beneficiary"] = person
    symptoms, flags = _flags_and_symptoms(
        u,
        _danger_types(u, visit_type, visit_origin, entry, hint),
        bp_heard,
        lexicon or _default_lexicon(),
        signs or _default_signs(),
    )
    record = VisitRecord.model_validate(
        {
            "transcript": u.clean,
            "reference_time": reference,
            "symptoms": symptoms,
            "danger_signs": flags,
            **fields,
        }
    )
    return _without_offenders(record)
