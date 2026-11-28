"""Hindi dates resolved against an injected clock.

Pure functions over the tokens of `app.domain.normalize` (standard library only). The caller passes
the moment of recording as an aware `datetime`; this module never reads the wall clock, so every
result is reproducible. Days are counted in India Standard Time, which has no daylight saving.

कल and परसों mean both the past and the future in Hindi, so the caller names the `role` of the date:

    future  follow-up and referral dates; they only ever point forward from today.
    visit   the date a visit happened; it only ever points back to today or earlier.

A phrase that cannot be placed on the calendar (today in the future role, a number of days out of
range, a vague "last week", the 31st of November) gives `value=None` with `uncertain=True`, never a
wrong date. A calendar date with a month ("5 दिसंबर", "बुधवार 2 दिसंबर") is the next such day for a
follow-up or referral and the latest such day for a visit that happened; a day of the month with no
month ("5 तारीख") is the latest such day for a visit and, for a follow-up or referral, heard but
not placed.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import Literal

from app.domain.normalize import Token, fold, normalize
from app.domain.numerals import parse_number

IST: tzinfo = timezone(timedelta(hours=5, minutes=30), "IST")  # fixed offset, India has no DST
MAX_FUTURE_DAYS = 365
MAX_VISIT_LOOKBACK_DAYS = 92  # assumption: a visit is recorded within three months of the day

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

# Calendar dates. The spellings of the months are the ones the app reads aloud plus the common
# ones a speech engine writes (assumption: needs a native check).
_DATE_WORDS = frozenset(_key(word) for word in ("तारीख", "तरीख"))
_MONTH_SPELLINGS = (
    ("जनवरी", "जनवरि"),
    ("फरवरी", "फ़रवरी", "फरबरी"),
    ("मार्च",),
    ("अप्रैल", "अप्रेल"),
    ("मई",),
    ("जून",),
    ("जुलाई", "जुलाइ"),
    ("अगस्त",),
    ("सितंबर", "सितम्बर", "सेप्टेंबर"),
    ("अक्टूबर", "अक्तूबर", "अक्टोबर", "ऑक्टोबर"),
    ("नवंबर", "नवम्बर", "नवमबर"),
    ("दिसंबर", "दिसम्बर", "डिसेंबर", "डिसम्बर"),
)
_MONTHS = {_key(name): m for m, names in enumerate(_MONTH_SPELLINGS, 1) for name in names}
_OF_WORDS = frozenset(_key(word) for word in ("की", "के"))  # "दिसंबर की 5 तारीख"
_DAYS_IN_MONTH_MAX = 31
_YEAR_RANGE = (1900, 2200)  # a number in this range right after a month name is its year
_SEARCH_YEARS = 5  # years after today searched for a day and month ("29 फरवरी" is in a leap year)
_RECENT_DAYS = 31  # a month and day that went by up to this long ago is not next year's
_WRAP_SURE_DAYS = 92  # assumption: a day in next year this near is sure to be the coming one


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


def _calendar_days(today: date, day: int, month: int | None) -> list[date]:
    """The dates with this day number, in the given month of each year or in every month, from a
    year before today on. A day the month does not have (31 November) is left out."""
    months = range(1, 13) if month is None else (month,)
    found: list[date] = []
    for year in range(today.year - 1, today.year + _SEARCH_YEARS + 1):
        for m in months:
            try:
                found.append(date(year, m, day))
            except ValueError:
                continue
    return found


def _resolve_calendar(
    today: date, number: float, month: int | None, role: Role, corroborated: bool
) -> tuple[date | None, bool]:
    """(value, uncertain) of a day number and an optional month. Future: a day number with no month
    is heard but not placed (the month would be a guess, and the numbers grid pins that "5 तारीख को
    फिर आना है" leaves the follow-up empty); with a month it is the next such day, but a day that
    has just gone by (or is today) is unplaced, because it cannot be next year's, and one in next
    year farther than `_WRAP_SURE_DAYS` is uncertain unless a weekday that fits (`corroborated`)
    says the year. Visit: the latest such day up to today, within `MAX_VISIT_LOOKBACK_DAYS`."""
    if not number.is_integer() or not 1 <= number <= _DAYS_IN_MONTH_MAX:
        return None, True
    days = _calendar_days(today, int(number), month)
    past = max((d for d in days if d <= today), default=None)
    ahead = min((d for d in days if d > today), default=None)
    if role == "visit":
        recent = past is not None and (today - past).days <= MAX_VISIT_LOOKBACK_DAYS
        return (past, False) if recent else (None, True)
    if month is None or ahead is None or (ahead - today).days > MAX_FUTURE_DAYS:
        return None, True
    if past is not None and (today - past).days <= _RECENT_DAYS:
        return None, True
    far_next_year = ahead.year > today.year and (ahead - today).days > _WRAP_SURE_DAYS
    return ahead, far_next_year and not corroborated


def _month_before(tokens: Sequence[Token], i: int) -> tuple[int, int] | None:
    """(month, its token) of `MONTH` or `MONTH की` right before token i."""
    at = i - 2 if _is_key(tokens, i - 1, _OF_WORDS) else i - 1
    month = _lookup(_MONTHS, tokens, at)
    return None if month is None else (month, at)


def _calendar_frame(
    tokens: Sequence[Token], i: int, after: int
) -> tuple[int | None, int, int] | None:
    """(month or None, first token, end token) of the date whose day number runs from token i to
    `after`: `5 दिसंबर`, `5 तारीख`, `दिसंबर की 5 तारीख`, `5 तारीख दिसंबर`; None when neither a month
    name nor the word तारीख follows the number."""
    month = _lookup(_MONTHS, tokens, after)
    if month is not None:
        return month, i, after + 1
    if not _is_key(tokens, after, _DATE_WORDS):
        return None
    before = _month_before(tokens, i)
    if before is not None:
        return before[0], before[1], after + 1
    named = _lookup(_MONTHS, tokens, after + 1)
    return (named, i, after + 2) if named is not None else (None, i, after + 1)


def _year_after(tokens: Sequence[Token], at: int) -> tuple[int, int] | None:
    """(year, end token) of a four-digit year at token `at`."""
    number = parse_number(tokens, at)
    if number is None or not number.value.is_integer():
        return None
    low, high = _YEAR_RANGE
    return (int(number.value), number.end_tok) if low <= number.value <= high else None


def _calendar(
    tokens: Sequence[Token],
    i: int,
    today: date,
    role: Role,
    claimed: frozenset[int],
    corroborated: bool = False,
) -> DateHit | None:
    """A day number with तारीख or a month name ("5 तारीख", "5 दिसंबर", "5 दिसंबर 2026"). A year
    that is not the one the date falls in leaves it unplaced. A number another field has read
    (`claimed`) is never a day."""
    number = parse_number(tokens, i)
    frame = None if number is None or i in claimed else _calendar_frame(tokens, i, number.end_tok)
    if number is None or frame is None:
        return None
    month, start, end = frame
    year = _year_after(tokens, end) if month is not None else None
    resolved = _resolve_calendar(today, number.value, month, role, corroborated)
    if year is not None:
        end = year[1]
        if resolved[0] is not None and resolved[0].year != year[0]:
            resolved = (None, True)
    return _hit(tokens, start, end, role, resolved, number.uncertain)


def _weekday_calendar(
    tokens: Sequence[Token], i: int, today: date, role: Role, claimed: frozenset[int]
) -> DateHit | None:
    """`बुधवार 2 दिसंबर`, the way the app reads a date back: the weekday only checks the date. A
    weekday that is not the date's leaves the date unplaced."""
    weekday = _lookup(_WEEKDAYS, tokens, i)
    inner = None if weekday is None else _calendar(tokens, i + 1, today, role, claimed, True)
    if weekday is None or inner is None:
        return None
    fits = inner.value is None or inner.value.weekday() == weekday
    value = inner.value if fits else None
    return replace(
        inner,
        value=value,
        uncertain=inner.uncertain or value is None,
        start_tok=i,
        start=tokens[i].start,
    )


def _match_at(
    tokens: Sequence[Token], i: int, today: date, role: Role, claimed: frozenset[int]
) -> DateHit | None:
    return (
        _counted(tokens, i, today, role, claimed)
        or _next_week(tokens, i, today, role)
        or _past_phrase(tokens, i, role)
        or _day_name(tokens, i, today, role)
        or _weekday_calendar(tokens, i, today, role, claimed)
        or _calendar(tokens, i, today, role, claimed)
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
    i = last_end = 0
    while i < len(tokens):
        hit = _match_at(tokens, i, today, role, claimed)
        # A date such as "दिसंबर की 5 तारीख" reaches back to its month, but never into a hit.
        if hit is None or hit.start_tok < last_end:
            i += 1
        else:
            hits.append(hit)
            i = last_end = hit.end_tok
    return hits
