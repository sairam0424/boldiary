"""Generated spoken sentences, and the value each must give, for the number and date exactness grid.

Every case is a Hindi sentence built from number words and a phrasing frame copied from a golden
case, with the value the extractor must read known by construction. The number words come from the
independent table `tests/support/hindi_numbers.py`, never from the app's own numeral code. The grid
checks the composition grammar and the pair and unit logic against an independent table; it cannot
find a spelling of a word the speech engine never produces. Pure functions: the expected dates are
plain calendar arithmetic on the day passed in, and this module imports nothing from `app`.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from tests.support.hindi_numbers import WORDS_0_99

FAMILIES = ("bp", "weight", "hb", "temperature", "dates", "age")
FIELDS = {  # the record field each family is about
    "bp": "bp",
    "weight": "weight_kg",
    "hb": "hb_g_dl",
    "temperature": "temperature",
    "dates": "follow_up_date",
    "age": "baby_age_days",
}

_MAX_WORDS = 999
_HUNDRED = "सौ"
_HALF_DIGIT = WORDS_0_99[5]  # the fraction digit of every x.5
_DAYS_PER_WEEK = 7

BP_SYSTOLIC = range(70, 231)
BP_DIASTOLIC = range(40, 141)
BP_MIN_GAP = 10
WEIGHT_KILOS = range(30, 121)
WEIGHT_HALVES = range(30, 100)  # "साढ़े" takes a word of 0..99 (golden 006: साढ़े पैंसठ)
HB_VALUES = tuple(4 + 0.5 * step for step in range(25))  # 4.0 to 16.0
TEMP_FAHRENHEIT = range(95, 107)
TEMP_CELSIUS = tuple(35 + 0.5 * step for step in range(13))  # 35.0 to 41.0
AGE_DAYS = range(1, 43)
DAY_COUNTS = range(2, 31)

_DEDH_SYSTOLIC = 150
_DEDH = "डेढ़ सौ"
_BP_FRAMES = (  # golden 001, 142 and the cue-last order of 220 and 221
    ("plain", "बीपी {s} बटा {d} है"),
    ("labelled", "बीपी ऊपर का {s} नीचे का {d}"),
    ("before-cue", "{s} बटा {d} बीपी है"),
)
_WEIGHT_FRAMES = ("वजन {w} किलो", "वज़न {w} किलो है")  # golden 006, 004
_HB_CUE = "हीमोग्लोबिन"
_POINT_WORDS = (("point", "पॉइंट"), ("dashamlav", "दशमलव"))  # golden 007, 117
_TEMP_FRAMES = (("degree", "तापमान {v} डिग्री"), ("bare", "तापमान {v} है"))  # golden 215, 148
_AGE_FRAMES = (("baby-is", "बच्चा {n} दिन का है"), ("days-old-baby", "{n} दिन का बच्चा"))
_FOLLOW_UP = "फॉलो अप"
_DAY_NAMES = (("कल", 1), ("परसों", 2), ("नरसों", 3))
_WEEKDAYS = ("सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार")  # Monday first

# What the grid leaves out on purpose, and why: printed under every run.
NOT_COVERED: tuple[tuple[str, str], ...] = (
    ("thousands", "every number word here stops at 999"),
    ("ढाई सौ (250)", "250 is above every range of the grid (systolic stops at 230, weight at 120)"),
    ("डेढ़ सौ as a weight (150 kg)", "above the weight range of 30 to 120 kilos"),
    (
        "साढ़े from 100 up",
        "the prefix takes a word of 0..99 in the documented grammar; 'साढ़े एक सौ' is 150",
    ),
    (
        "iron (ifa_given)",
        "a yes or no, no number or date to be exact about; golden 130-136 and 226-231 cover it",
    ),
    (
        "digit forms (ASCII, Devanagari)",
        "this grid tests number words; golden 002, 003 and 113-118 cover digits",
    ),
    (
        "महीने (months) in dates",
        "the extractor counts a month as 30 days, its own assumption, not a calendar fact",
    ),
    ("explicit unit words (फारेनहाइट, सेल्सियस)", "no golden case speaks them"),
    ("bare सौ for 100", "hundreds are '<digit word> सौ <tail>'; golden 101, 102 and 210 use it"),
    ("two fields in one sentence", "each case holds one family's phrase; golden cases mix fields"),
    ("gestation, child age in months, newborn weight", "not among the six families of this grid"),
)


@dataclass(frozen=True)
class Case:
    """One spoken sentence and what the extractor must make of record field `field` in it."""

    family: str
    variant: str  # the phrasing, or for a control the class of sentence
    text: str
    field: str
    expected: Any  # as `tests.support.golden.plain` shows a value; None means the field stays empty
    visit_type: str = "antenatal"
    uncertain: bool = False  # the flag the field must carry
    control: bool = False  # a negative control: the field must stay empty


def number_words(number: int) -> str:
    """0 to 999 as spoken Hindi: '<hundreds word> सौ <word 0..99>', the tail left out when zero."""
    if not 0 <= number <= _MAX_WORDS:
        raise ValueError(f"number words cover 0..{_MAX_WORDS}, got {number}")
    hundreds, tail = divmod(number, 100)
    if hundreds == 0:
        return WORDS_0_99[number]
    head = f"{WORDS_0_99[hundreds]} {_HUNDRED}"
    return head if tail == 0 else f"{head} {WORDS_0_99[tail]}"


def sample[T](cases: Sequence[T], limit: int | None) -> list[T]:
    """At most `limit` items, evenly spread over the list (all of them when `limit` is None)."""
    if limit is not None and limit < 1:
        raise ValueError(f"limit must be at least 1, got {limit}")
    if limit is None or limit >= len(cases):
        return list(cases)
    return [cases[index * len(cases) // limit] for index in range(limit)]


# --- blood pressure ------------------------------------------------------------------------------


def bp_pairs() -> list[tuple[int, int]]:
    """Every (systolic, diastolic) of the stated ranges whose systolic is at least 10 higher."""
    return [(s, d) for s in BP_SYSTOLIC for d in BP_DIASTOLIC if s - d >= BP_MIN_GAP]


def bp_cases() -> list[Case]:
    """Three phrasings of every pair, then the same three with 150 said 'डेढ़ सौ'."""
    cases: list[Case] = []
    pairs = bp_pairs()
    for systolic, diastolic in pairs:
        for name, frame in _BP_FRAMES:
            text = frame.format(s=number_words(systolic), d=number_words(diastolic))
            cases.append(Case("bp", name, text, FIELDS["bp"], [systolic, diastolic]))
    for systolic, diastolic in pairs:
        if systolic != _DEDH_SYSTOLIC:
            continue
        for name, frame in _BP_FRAMES:
            text = frame.format(s=_DEDH, d=number_words(diastolic))
            cases.append(Case("bp", f"{name}-dedh", text, FIELDS["bp"], [systolic, diastolic]))
    return cases


# --- weight, haemoglobin, temperature, age -------------------------------------------------------


def _weight_pair(words: str, value: float, names: tuple[str, str]) -> list[Case]:
    return [
        Case("weight", name, frame.format(w=words), FIELDS["weight"], value)
        for name, frame in zip(names, _WEIGHT_FRAMES, strict=True)
    ]


def weight_cases() -> list[Case]:
    cases: list[Case] = []
    for kilos in WEIGHT_KILOS:
        cases += _weight_pair(number_words(kilos), float(kilos), ("kilo", "kilo-hai"))
    for base in WEIGHT_HALVES:
        words = f"साढ़े {number_words(base)}"
        cases += _weight_pair(words, base + 0.5, ("half", "half-hai"))
    return cases


def _hb_texts(value: float) -> list[tuple[str, str]]:
    """(phrasing, sentence) pairs: whole values as golden 106 and 235, halves as 007 and 117."""
    words = number_words(int(value))
    if value.is_integer():
        return [("whole", f"{_HB_CUE} {words}"), ("whole-gram", f"{_HB_CUE} {words} ग्राम")]
    return [(name, f"{_HB_CUE} {words} {point} {_HALF_DIGIT}") for name, point in _POINT_WORDS]


def hb_cases() -> list[Case]:
    return [
        Case("hb", name, text, FIELDS["hb"], value)
        for value in HB_VALUES
        for name, text in _hb_texts(value)
    ]


def _temperature_words(value: float) -> str:
    words = number_words(int(value))
    return words if value.is_integer() else f"{words} {_POINT_WORDS[0][1]} {_HALF_DIGIT}"


def temperature_cases() -> list[Case]:
    cases: list[Case] = []
    readings = [(float(n), "F") for n in TEMP_FAHRENHEIT] + [(v, "C") for v in TEMP_CELSIUS]
    for value, unit in readings:
        words = _temperature_words(value)
        for name, frame in _TEMP_FRAMES:
            text = frame.format(v=words)
            cases.append(Case("temperature", name, text, FIELDS["temperature"], [value, unit]))
    return cases


def age_cases() -> list[Case]:
    return [
        Case("age", name, frame.format(n=number_words(days)), FIELDS["age"], days, "newborn")
        for days in AGE_DAYS
        for name, frame in _AGE_FRAMES
    ]


# --- dates: expected values by plain calendar arithmetic -----------------------------------------


def follow_up_after(today: date, days: int) -> str:
    """The ISO date `days` calendar days after `today`."""
    return (today + timedelta(days=days)).isoformat()


def next_weekday(today: date, weekday: int) -> tuple[str, bool]:
    """(ISO date, said on today's own weekday) of the nearest `weekday` strictly after today.

    `weekday` counts from Monday as 0. Today's own weekday is a week away; the speaker may have
    meant today, so that one is expected to carry the uncertain flag."""
    gap = (weekday - today.weekday()) % _DAYS_PER_WEEK
    return follow_up_after(today, gap or _DAYS_PER_WEEK), gap == 0


def next_week_day(today: date, weekday: int) -> str:
    """The ISO date of `weekday` (Monday 0) in the week after the one that holds today."""
    monday = today - timedelta(days=today.weekday())
    return (monday + timedelta(days=_DAYS_PER_WEEK + weekday)).isoformat()


def _follow_up(variant: str, text: str, iso: str, uncertain: bool = False) -> Case:
    return Case("dates", variant, text, FIELDS["dates"], iso, uncertain=uncertain)


def date_cases(today: date) -> list[Case]:
    """Relative follow-up phrases resolved against `today`."""
    cases: list[Case] = []
    for count in DAY_COUNTS:
        words = number_words(count)
        cases.append(
            _follow_up("days-after", f"{words} दिन बाद फिर आना है", follow_up_after(today, count))
        )
        cases.append(_follow_up("days-in", f"{words} दिन में फिर आना", follow_up_after(today, count)))
        weeks = follow_up_after(today, _DAYS_PER_WEEK * count)
        cases.append(_follow_up("weeks-after", f"{words} हफ्ते बाद फिर आना है", weeks))
    for name, days in _DAY_NAMES:
        cases.append(_follow_up("day-name", f"{_FOLLOW_UP} {name}", follow_up_after(today, days)))
    for index, name in enumerate(_WEEKDAYS):
        iso, same_day = next_weekday(today, index)
        cases.append(_follow_up("weekday", f"{_FOLLOW_UP} {name}", iso, same_day))
    for index, name in enumerate(_WEEKDAYS):
        text = f"{_FOLLOW_UP} अगले हफ्ते {name}"
        cases.append(_follow_up("next-week-weekday", text, next_week_day(today, index)))
    return cases


def positive_cases(family: str, today: date) -> list[Case]:
    """Every case of one family; `today` is the day the extractor's clock stands on."""
    builders: dict[str, Callable[[], list[Case]]] = {
        "bp": bp_cases,
        "weight": weight_cases,
        "hb": hb_cases,
        "temperature": temperature_cases,
        "dates": lambda: date_cases(today),
        "age": age_cases,
    }
    return builders[family]()
