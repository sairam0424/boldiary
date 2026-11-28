"""Negative controls for the number and date grid, so that exactness is not bought by saying yes.

Each control is a sentence with a number word that is NOT the value of the family's field: a count
of children, a phone-number-like run of digit words, a day of the month, and the near misses the
golden cases pin (a tablet count, a clock time, a duration, "और" between two numbers, a range of
days). The field must stay empty. Pure functions, no import from `app`; the digit words come from
the independent table `tests/support/hindi_numbers.py`.
"""

from __future__ import annotations

from collections.abc import Callable

from scripts.evalkit.numbers_grid import FIELDS, Case, bp_pairs, number_words
from tests.support.hindi_numbers import WORDS_0_99

_SMALL_COUNTS = range(1, 10)
_MONTH_DAYS = range(1, 32)
_PHONE_COUNT = 100
_PHONE_DIGITS = 10
_PHONE_MULTIPLIER = 9_876_543_211  # coprime to 10**10, so every index gives a different number
_AND_STRIDE = 50  # every 50th blood pressure pair gets the "और" sentence

_CHILDREN_FRAME = "घर में {n} बच्चे हैं"
_PHONE_FRAME = "फोन नंबर {digits}"
_DAY_OF_MONTH_FRAMES = {  # the cue of the family, then a day of the month (golden 232)
    "bp": "बीपी की जाँच {n} तारीख को",
    "weight": "वजन {n} तारीख को लिया",
    "hb": "हीमोग्लोबिन की जाँच {n} तारीख को",
    "temperature": "तापमान {n} तारीख को लिया",
    "dates": "{n} तारीख को फिर आना है",
    "age": "बच्चे को {n} तारीख को देखा",
}


def _control(family: str, variant: str, text: str) -> Case:
    visit_type = "newborn" if family == "age" else "antenatal"
    return Case(family, variant, text, FIELDS[family], None, visit_type, control=True)


def _counted(family: str, variant: str, frame: str, numbers: range) -> list[Case]:
    return [_control(family, variant, frame.format(n=number_words(n))) for n in numbers]


def _phone_cases(family: str) -> list[Case]:
    cases: list[Case] = []
    for index in range(_PHONE_COUNT):
        number = (index + 1) * _PHONE_MULTIPLIER % 10**_PHONE_DIGITS
        digits = " ".join(WORDS_0_99[int(ch)] for ch in f"{number:0{_PHONE_DIGITS}d}")
        cases.append(_control(family, "phone", _PHONE_FRAME.format(digits=digits)))
    return cases


def _bp_extra() -> list[Case]:
    return [
        _control("bp", "and-not-connector", f"बीपी {number_words(s)} और {number_words(d)} है")
        for s, d in bp_pairs()[::_AND_STRIDE]
    ]


def _hb_extra() -> list[
    Case
]:  # golden 103, 233, 234: a number near the cue that counts something else
    return [
        *_counted("hb", "days", "हीमोग्लोबिन कम है {n} दिन बाद फिर जाँच", range(2, 31)),
        *_counted("hb", "tablets", "हीमोग्लोबिन कम है {n} गोली देनी हैं", _SMALL_COUNTS),
        *_counted("hb", "clock", "हीमोग्लोबिन कम है {n} बजे जाँच", range(1, 13)),
    ]


def _dates_extra() -> list[Case]:  # two numbers before "दिन बाद" are a range, never one day
    return [
        _control("dates", "range", f"{number_words(a)} {number_words(a + 1)} दिन बाद फिर आना है")
        for a in range(2, 30)
    ]


def _age_extra() -> list[Case]:  # golden 107: "तीन दिन से बुखार" is a duration, not an age
    return _counted("age", "duration", "बच्चे को {n} दिन से बुखार है", range(1, 31))


_EXTRAS: dict[str, Callable[[], list[Case]]] = {
    "bp": _bp_extra,
    "hb": _hb_extra,
    "dates": _dates_extra,
    "age": _age_extra,
}


def control_cases(family: str) -> list[Case]:
    """The negative controls of one family, in a fixed order."""
    cases = _counted(family, "children", _CHILDREN_FRAME, _SMALL_COUNTS)
    cases += _phone_cases(family)
    cases += _counted(family, "day-of-month", _DAY_OF_MONTH_FRAMES[family], _MONTH_DAYS)
    extra = _EXTRAS.get(family)
    return cases + (extra() if extra is not None else [])
