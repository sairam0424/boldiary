"""Hindi dates resolved against an injected clock.

Pure functions over the tokens of `app.domain.normalize` (standard library only). The caller passes
the moment of recording as an aware `datetime`; this module never reads the wall clock, so every
result is reproducible. Days are counted in India Standard Time, which has no daylight saving.

कल and परसों mean both the past and the future in Hindi, so the caller names the `role` of the date:

    future  follow-up and referral dates; they only ever point forward from today.
    visit   the date a visit happened; it only ever points back to today or earlier.

A phrase that cannot be placed on the calendar (today in the future role, a number of days out of
range, a vague "last week") gives `value=None` with `uncertain=True`, never a wrong date.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import Literal

from app.domain.normalize import Token, fold, normalize
from app.domain.numerals import parse_number

IST: tzinfo = timezone(timedelta(hours=5, minutes=30), "IST")  # fixed offset, India has no DST
MAX_FUTURE_DAYS = 365

Role = Literal["future", "visit"]

_DAYS_PER_WEEK = 7
_DAYS_PER_MONTH = 30  # assumption: a month is 30 days


def _key(word: str) -> str:
    return fold(normalize(word))


# Day names: how many days away from today, in the direction of the role.
_DAY_NAMES = {_key("आज"): 0, _key("कल"): 1, _key("परसों"): 2, _key("नरसों"): 3}

# Units of a counted date ("तीन दिन बाद"): the days in one unit.
_UNIT_DAYS = {
    _key("दिन"): 1,
    _key("दिनों"): 1,
    _key("हफ्ते"): _DAYS_PER_WEEK,
    _key("हफ्ता"): _DAYS_PER_WEEK,
    _key("हफ्तों"): _DAYS_PER_WEEK,
    _key("सप्ताह"): _DAYS_PER_WEEK,
    _key("महीने"): _DAYS_PER_MONTH,
    _key("महीना"): _DAYS_PER_MONTH,
    _key("महीनों"): _DAYS_PER_MONTH,
}
_AFTER = _key("बाद")
_BEFORE = _key("पहले")
_IN = _key("में")  # "तीन दिन में" is "after three days"
_OF = _key("के")  # "तीन दिन के बाद"
_PAST_WORDS = frozenset(_key(word) for word in ("पिछले", "बीते"))
_NEXT_WORDS = frozenset(_key(word) for word in ("अगले", "अगला"))
_WEEK_UNITS = frozenset(_key(word) for word in ("हफ्ते", "हफ्ता", "सप्ताह"))
_MONTH_UNITS = frozenset(_key(word) for word in ("महीने", "महीना"))

# The names of each weekday, Monday first, so the index is `date.weekday()`.
_WEEKDAY_NAMES = (
    ("सोमवार",),
    ("मंगलवार",),
    ("बुधवार",),
    ("गुरुवार", "बृहस्पतिवार", "वीरवार"),
    ("शुक्रवार",),
    ("शनिवार",),
    ("रविवार", "इतवार"),
)
_WEEKDAYS = {_key(name): index for index, names in enumerate(_WEEKDAY_NAMES) for name in names}


@dataclass(frozen=True)
class DateHit:
    """A date phrase in tokens `start_tok:end_tok` (end exclusive), text offsets `start:end`.

    `value` is None when the phrase cannot be placed on the calendar; `uncertain` is then True.
    """

    value: date | None
    uncertain: bool
    start_tok: int
    end_tok: int
    start: int
    end: int
    role: Role


def to_ist(now: datetime) -> datetime:
    """`now` in India Standard Time. Raises ValueError for a naive datetime."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    return now.astimezone(IST)


def today_ist(now: datetime) -> date:
    """The calendar date in India at the moment `now`."""
    return to_ist(now).date()


def _lookup[T](table: Mapping[str, T], tokens: Sequence[Token], i: int) -> T | None:
    """The table entry for the key of token i, or None (also when i is outside the tokens)."""
    return table.get(tokens[i].key) if 0 <= i < len(tokens) else None


def _is_key(tokens: Sequence[Token], i: int, keys: str | frozenset[str]) -> bool:
    if not 0 <= i < len(tokens):
        return False
    return tokens[i].key == keys if isinstance(keys, str) else tokens[i].key in keys


def _shift(today: date, days: float, role: Role) -> tuple[date | None, bool]:
    """(value, uncertain) for today moved `days` in the direction of the role. Not a date this
    role accepts gives (None, True): a fraction of a day, a future date outside
    (today, today+365], a visit date after today."""
    if not days.is_integer() or (role == "future" and days > MAX_FUTURE_DAYS):
        return None, True
    try:
        step = timedelta(days=int(days))
        moved = today + step if role == "future" else today - step
    except OverflowError:  # a count so large that the date leaves the calendar
        return None, True
    if role == "future":
        accepted = today < moved <= today + timedelta(days=MAX_FUTURE_DAYS)
    else:
        accepted = moved <= today
    return (moved, False) if accepted else (None, True)


def _weekday(today: date, weekday: int, role: Role) -> tuple[date, bool]:
    """(value, uncertain): the nearest `weekday` strictly after (future) or before (visit) today.
    Today's own weekday is a week away and uncertain, because it could also mean today."""
    if role == "future":
        gap = (weekday - today.weekday()) % _DAYS_PER_WEEK
    else:
        gap = (today.weekday() - weekday) % _DAYS_PER_WEEK
    uncertain = gap == 0
    step = timedelta(days=_DAYS_PER_WEEK if uncertain else gap)
    return (today + step if role == "future" else today - step), uncertain


def _hit(
    tokens: Sequence[Token],
    start_tok: int,
    end_tok: int,
    role: Role,
    resolved: tuple[date | None, bool],
    also_uncertain: bool = False,
) -> DateHit:
    value, uncertain = resolved
    return DateHit(
        value,
        uncertain or also_uncertain,
        start_tok,
        end_tok,
        tokens[start_tok].start,
        tokens[end_tok - 1].end,
        role,
    )


def _counted_tail(tokens: Sequence[Token], at: int, role: Role) -> tuple[int, int] | None:
    """`unit [के] बाद` or `unit में` (future), `दिन [के] पहले` (visit) at token `at`: the days in
    one unit and the end token, or None."""
    unit = _lookup(_UNIT_DAYS, tokens, at)
    if unit is None:
        return None
    after = at + 2 if _is_key(tokens, at + 1, _OF) else at + 1
    if role == "future":
        fits = _is_key(tokens, after, _AFTER) or (after == at + 1 and _is_key(tokens, after, _IN))
    else:
        fits = unit == 1 and _is_key(tokens, after, _BEFORE)
    return (unit, after + 1) if fits else None


def _counted(
    tokens: Sequence[Token], i: int, today: date, role: Role, claimed: frozenset[int]
) -> DateHit | None:
    """NUM unit बाद (future) or NUM दिन पहले (visit) starting at token i; "दो तीन दिन बाद" is a
    range, which cannot be placed on one day. A number in `claimed` (a reading of another field,
    "हीमोग्लोबिन 9 15 दिन बाद") is never the first of a range: the count after it stands alone."""
    number = parse_number(tokens, i)
    if number is None:
        return None
    tail = _counted_tail(tokens, number.end_tok, role)
    if tail is None:
        if i in claimed:
            return None
        return _counted_range(tokens, i, number.end_tok, number.value, role)
    unit, end_tok = tail
    resolved = _shift(today, number.value * unit, role)
    return _hit(tokens, i, end_tok, role, resolved, number.uncertain)


def _counted_range(
    tokens: Sequence[Token], i: int, at: int, first: float, role: Role
) -> DateHit | None:
    second = parse_number(tokens, at)
    if second is None or not first < second.value:
        return None
    tail = _counted_tail(tokens, second.end_tok, role)
    return None if tail is None else _hit(tokens, i, tail[1], role, (None, True))


def _past_phrase(tokens: Sequence[Token], i: int, role: Role) -> DateHit | None:
    """पिछले or बीते with an optional unit or weekday: a past reference, which a future date
    cannot be. For a visit only "last week" and the like are vague; "पिछले मंगलवार" is a day."""
    if not _is_key(tokens, i, _PAST_WORDS):
        return None
    unit = _lookup(_UNIT_DAYS, tokens, i + 1) is not None
    named = unit or _lookup(_WEEKDAYS, tokens, i + 1) is not None
    if role == "visit" and not unit:
        return None
    end_tok = i + 2 if named else i + 1
    return _hit(tokens, i, end_tok, role, (None, True))


def _next_week(tokens: Sequence[Token], i: int, today: date, role: Role) -> DateHit | None:
    """अगले हफ्ते [weekday]: that weekday of next week, counted from this week's Monday; without a
    weekday, or for अगले महीने, the day is not known. A visit cannot be in the future."""
    if role != "future" or not _is_key(tokens, i, _NEXT_WORDS):
        return None
    if _is_key(tokens, i + 1, _MONTH_UNITS):
        return _hit(tokens, i, i + 2, role, (None, True))
    if not _is_key(tokens, i + 1, _WEEK_UNITS):
        return None
    weekday = _lookup(_WEEKDAYS, tokens, i + 2)
    if weekday is None:
        return _hit(tokens, i, i + 2, role, (None, True))
    monday = today - timedelta(days=today.weekday())
    value = monday + timedelta(days=_DAYS_PER_WEEK + weekday)
    return _hit(tokens, i, i + 3, role, (value, False))


def _day_name(tokens: Sequence[Token], i: int, today: date, role: Role) -> DateHit | None:
    days = _lookup(_DAY_NAMES, tokens, i)
    if days is None:
        return None
    return _hit(tokens, i, i + 1, role, _shift(today, days, role))


def _named_weekday(tokens: Sequence[Token], i: int, today: date, role: Role) -> DateHit | None:
    weekday = _lookup(_WEEKDAYS, tokens, i)
    if weekday is None:
        return None
    return _hit(tokens, i, i + 1, role, _weekday(today, weekday, role))


def _match_at(
    tokens: Sequence[Token], i: int, today: date, role: Role, claimed: frozenset[int]
) -> DateHit | None:
    return (
        _counted(tokens, i, today, role, claimed)
        or _next_week(tokens, i, today, role)
        or _past_phrase(tokens, i, role)
        or _day_name(tokens, i, today, role)
        or _named_weekday(tokens, i, today, role)
    )


def find_dates(
    tokens: Sequence[Token],
    now: datetime,
    role: Role,
    claimed: frozenset[int] = frozenset(),
) -> list[DateHit]:
    """Every date phrase, left to right, none overlapping another, resolved from `now`. `claimed`
    holds the tokens of numbers another field has read."""
    today = today_ist(now)
    hits: list[DateHit] = []
    i = 0
    while i < len(tokens):
        hit = _match_at(tokens, i, today, role, claimed)
        if hit is None:
            i += 1
        else:
            hits.append(hit)
            i = hit.end_tok
    return hits
