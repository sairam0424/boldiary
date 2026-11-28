"""Lane DD, finding D6: calendar dates ("5 तारीख", "5 दिसंबर", "बुधवार 2 दिसंबर").

How follow-ups are usually said in India. A day number with a month name is the next such day (a
follow-up or referral) or the latest such day (a visit that happened). A day number with only the
word तारीख is the latest such day for a visit, but for a follow-up or referral the month would be a
guess (the numbers grid pins "5 तारीख को फिर आना है" as empty), so it is heard and left empty and
uncertain. A date that cannot be placed (day 31 of November, 29 February two years out, a weekday
that does not match the date, a date that has only just gone by) is an empty uncertain field, never
a wrong date. The app's own read-back wording ("बुधवार, 2 दिसंबर", the comma is not heard) comes back
as the same date. Fixed clock: Saturday 28 Nov 2026, 14:30 in India.
"""

from datetime import UTC, date, datetime, timedelta

import pytest
from app.domain.dates import IST, find_dates, today_ist
from app.domain.extract import extract, verify_quotes
from app.domain.normalize import normalize, tokenize
from app.domain.readback import FIELD_LABEL_HI, build_readback
from app.domain.schema import Fld
from tests.support.clock import NOW

TODAY = date(2026, 11, 28)


def ex(text, visit_type="antenatal", now=NOW):
    return extract(text, now, visit_type)


def hits(text, role, now=NOW):
    return find_dates(tokenize(normalize(text)), now, role)


# --- a day number with only तारीख: heard, not placed, for a follow-up or a referral -----------------

BARE_DAY = [
    "फॉलो अप 5 तारीख को",
    "फॉलो अप पाँच तारीख",
    "फॉलो अप बारह तारीख को आना",
    "अगली बार 12 तारीख को आना",
    "फिर आना 30 तारीख को",
    "फॉलो अप 31 तारीख",
    "फॉलो अप 15 तारीख़ को",
    "फॉलो अप १५ तारीख",
    "फॉलो अप 28 तारीख",
    "फॉलो अप 1 तारीख को",
    "फॉलो अप बीस तारीख",
    "अगली विज़िट 9 तारीख को",
    "फॉलो अप शुक्रवार 4 तारीख",
    "फॉलो अप सोमवार 7 तारीख को",
]


@pytest.mark.parametrize("text", BARE_DAY)
def test_a_day_with_only_tarikh_is_an_uncertain_empty_follow_up(text):
    record = ex(text)
    assert record.follow_up_date.value is None
    assert record.follow_up_date.uncertain is True
    assert record.follow_up_date.source_quote
    assert verify_quotes(record) == []


def test_the_quote_of_a_heard_day_is_the_day_and_the_word():
    assert ex("फॉलो अप 5 तारीख को").follow_up_date.source_quote == "5 तारीख"


def test_a_bare_day_with_a_referral_is_an_uncertain_empty_referral_date():
    record = ex("पीएचसी भेजा 3 तारीख को")
    assert record.referral_to.value == "PHC"
    assert record.referral_date.value is None
    assert record.referral_date.uncertain is True


# --- a day number with a month name: the next such day -------------------------------------------

DAY_AND_MONTH = [
    ("फॉलो अप 5 दिसंबर", date(2026, 12, 5)),
    ("अगली विज़िट 5 दिसंबर को", date(2026, 12, 5)),
    ("फॉलो अप 14 जनवरी", date(2027, 1, 14)),
    ("फॉलो अप 2 फ़रवरी को", date(2027, 2, 2)),
    ("फॉलो अप 2 फरवरी को", date(2027, 2, 2)),
    ("फॉलो अप 20 दिसम्बर", date(2026, 12, 20)),
    ("फॉलो अप 31 जनवरी", date(2027, 1, 31)),
    ("फॉलो अप 31 दिसंबर", date(2026, 12, 31)),
]

# Past the New Year and farther than three months out: the day and month are heard, the year is a
# guess, so the date is there but uncertain (a weekday that fits says the year, see below).
FAR_NEXT_YEAR = [
    ("फॉलो अप पंद्रह मार्च", date(2027, 3, 15)),
    ("फॉलो अप 3 मई", date(2027, 5, 3)),
    ("फॉलो अप 10 सितंबर", date(2027, 9, 10)),
    ("फॉलो अप 1 अक्तूबर", date(2027, 10, 1)),
    ("फॉलो अप 7 अप्रैल को", date(2027, 4, 7)),
    ("फॉलो अप 9 जून", date(2027, 6, 9)),
    ("फॉलो अप 18 जुलाई", date(2027, 7, 18)),
    ("फॉलो अप 22 अगस्त", date(2027, 8, 22)),
]


@pytest.mark.parametrize("text,want", DAY_AND_MONTH)
def test_a_day_with_a_month_name_is_the_next_such_day(text, want):
    record = ex(text)
    assert record.follow_up_date.value == want
    assert record.follow_up_date.uncertain is False
    assert verify_quotes(record) == []


@pytest.mark.parametrize("text,want", FAR_NEXT_YEAR)
def test_a_far_date_in_next_year_is_there_but_uncertain(text, want):
    record = ex(text)
    assert record.follow_up_date.value == want
    assert record.follow_up_date.uncertain is True


@pytest.mark.parametrize(
    "text,want",
    [
        ("फॉलो अप 5 दिसंबर 2026", date(2026, 12, 5)),
        ("फॉलो अप 14 जनवरी 2027", date(2027, 1, 14)),
    ],
)
def test_a_year_that_matches_the_date_is_part_of_the_date(text, want):
    record = ex(text)
    assert record.follow_up_date.value == want
    assert record.follow_up_date.source_quote == text.removeprefix("फॉलो अप ")


def test_a_year_that_does_not_match_leaves_an_uncertain_empty_date():
    record = ex("फॉलो अप 14 जनवरी 2026")
    assert record.follow_up_date.value is None
    assert record.follow_up_date.uncertain is True


# --- a date that cannot be placed is empty and uncertain, never a wrong date -------------------

UNPLACED = [
    "फॉलो अप 31 नवंबर",  # November has 30 days
    "फॉलो अप 30 फरवरी",
    "फॉलो अप 29 फरवरी",  # 2028 is more than a year away
    "फॉलो अप 0 तारीख",
    "फॉलो अप 32 तारीख",
    "फॉलो अप 28 नवंबर",  # today is no follow-up
    "फॉलो अप 5 नवंबर",  # it has only just gone by: not next year's
    "फॉलो अप 2.5 तारीख",
]


@pytest.mark.parametrize("text", UNPLACED)
def test_a_date_that_cannot_be_placed_is_an_uncertain_empty_follow_up(text):
    record = ex(text)
    assert record.follow_up_date.value is None
    assert record.follow_up_date.uncertain is True
    assert record.follow_up_date.source_quote
    assert verify_quotes(record) == []


# --- the month before the day or after the word तारीख -------------------------------------------

MONTH_AROUND_THE_DAY = [
    ("फॉलो अप दिसंबर की 5 तारीख", date(2026, 12, 5), "दिसंबर की 5 तारीख"),
    ("फॉलो अप जनवरी की 14 तारीख को", date(2027, 1, 14), "जनवरी की 14 तारीख"),
    ("फॉलो अप फ़रवरी के 2 तारीख", date(2027, 2, 2), "फ़रवरी के 2 तारीख"),
    ("फॉलो अप 5 तारीख दिसंबर को", date(2026, 12, 5), "5 तारीख दिसंबर"),
    ("फॉलो अप 14 तारीख जनवरी", date(2027, 1, 14), "14 तारीख जनवरी"),
]


@pytest.mark.parametrize("text,want,quote", MONTH_AROUND_THE_DAY)
def test_the_month_named_beside_the_day_is_the_month_of_the_date(text, want, quote):
    record = ex(text)
    assert record.follow_up_date.value == want
    assert record.follow_up_date.uncertain is False
    assert record.follow_up_date.source_quote == quote


def test_a_month_that_reaches_back_into_an_earlier_date_is_not_read_twice():
    found = hits("5 दिसंबर की 7 तारीख", "future")
    spans = [(h.start_tok, h.end_tok) for h in found]
    assert spans[0] == (0, 2)
    assert all(a[1] <= b[0] for a, b in zip(spans, spans[1:], strict=False))


# --- a weekday before the date is only a check on it (the way the app reads a date) -------------

WEEKDAY_AND_DATE = [
    ("अगली विज़िट बुधवार 2 दिसंबर", date(2026, 12, 2)),
    ("अगली विज़िट बुधवार, 2 दिसंबर", date(2026, 12, 2)),
    ("फॉलो अप शनिवार 19 दिसंबर", date(2026, 12, 19)),
    ("फॉलो अप बुधवार 16 दिसंबर को", date(2026, 12, 16)),
    ("फॉलो अप गुरुवार 14 जनवरी", date(2027, 1, 14)),
    ("फॉलो अप सोमवार 15 मार्च", date(2027, 3, 15)),  # far in next year: the weekday says the year
    ("फॉलो अप शुक्रवार 10 सितंबर को", date(2027, 9, 10)),
]


@pytest.mark.parametrize("text,want", WEEKDAY_AND_DATE)
def test_a_weekday_and_a_date_are_one_date(text, want):
    record = ex(text)
    assert record.follow_up_date.value == want
    assert record.follow_up_date.uncertain is False


def test_the_weekday_is_inside_the_quote_of_the_date():
    assert ex("फॉलो अप बुधवार 16 दिसंबर").follow_up_date.source_quote == "बुधवार 16 दिसंबर"


@pytest.mark.parametrize(
    "text",
    [
        "फॉलो अप मंगलवार 5 दिसंबर",  # 5 December 2026 is a Saturday
        "फॉलो अप सोमवार 16 दिसंबर",
        "फॉलो अप रविवार 4 दिसंबर",  # 4 December 2026 is a Friday
    ],
)
def test_a_weekday_that_does_not_fit_the_date_leaves_it_unplaced(text):
    record = ex(text)
    assert record.follow_up_date.value is None
    assert record.follow_up_date.uncertain is True


def test_a_bare_weekday_is_still_the_next_such_weekday():
    record = ex("फॉलो अप बुधवार")
    assert record.follow_up_date.value == date(2026, 12, 2)
    assert record.follow_up_date.uncertain is False


# --- the app's own read-back wording comes back as the same date ---------------------------------


def _readback_sentence(day):
    base = ex("बीपी एक सौ बीस बटा अस्सी")
    follow = Fld(value=day, source_quote="कल", origin="speech")
    record = base.model_copy(update={"follow_up_date": follow})
    text = build_readback(record, today_ist(NOW)).text
    label = FIELD_LABEL_HI["follow_up_date"]
    return next(s.strip() for s in text.split("।") if s.strip().startswith(label))


def test_the_readback_of_a_date_a_week_out_is_a_weekday_and_a_calendar_date():
    assert _readback_sentence(date(2026, 12, 2)) == "अगली विज़िट बुधवार, 2 दिसंबर"


def test_every_follow_up_the_app_can_read_back_comes_back_as_the_same_date():
    failures = []
    for days in range(1, 330):
        day = TODAY + timedelta(days=days)
        heard = ex(_readback_sentence(day))
        got = heard.follow_up_date
        if got.value != day or got.uncertain or heard.visit_date.origin != "default":
            failures.append((days, day.isoformat(), got.value, got.uncertain))
    assert failures == []


# --- a visit that happened: the latest such day ---------------------------------------------------

VISIT_DATES = [
    ("5 तारीख को विज़िट की", date(2026, 11, 5)),
    ("20 नवंबर को विज़िट की थी", date(2026, 11, 20)),
    ("विज़िट 28 तारीख को हुई", date(2026, 11, 28)),
    ("विज़िट 31 तारीख को हुई", date(2026, 10, 31)),
    ("सोमवार 23 नवंबर को विज़िट की", date(2026, 11, 23)),
    ("विज़िट 15 अक्टूबर को की थी", date(2026, 10, 15)),
]


@pytest.mark.parametrize("text,want", VISIT_DATES)
def test_a_calendar_date_of_a_visit_is_the_latest_such_day(text, want):
    record = ex(text)
    assert record.visit_date.value == want
    assert record.visit_date.uncertain is False
    assert record.visit_date.origin == "speech"
    assert record.follow_up_date.value is None


@pytest.mark.parametrize("text", ["विज़िट 5 दिसंबर को", "विज़िट 15 मार्च को हुई", "विज़िट 29 फरवरी"])
def test_a_visit_date_in_the_future_or_long_ago_is_unplaced(text):
    record = ex(text)
    assert record.visit_date.value is None
    assert record.visit_date.uncertain is True


# --- a referral date ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text,place,want",
    [
        ("पीएचसी भेजा 3 दिसंबर को", "PHC", date(2026, 12, 3)),
        ("5 दिसंबर को सीएचसी रेफर किया", "CHC", date(2026, 12, 5)),
        ("बुधवार 2 दिसंबर को पीएचसी भेजा", "PHC", date(2026, 12, 2)),
    ],
)
def test_a_calendar_date_of_a_referral_is_the_referral_date(text, place, want):
    record = ex(text)
    assert record.referral_date.value == want
    assert record.referral_to.value == place


def test_a_referral_said_in_the_past_still_gets_no_date():
    record = ex("3 दिसंबर को पीएचसी भेजा था")
    assert record.referral_date.value is None
    assert record.referral_date.uncertain is True


# --- the clock is the injected one, in India -----------------------------------------------------


def test_the_day_is_counted_in_india_not_in_utc():
    now = datetime(2026, 11, 29, 19, 0, tzinfo=UTC)  # 00:30 on 30 Nov in India
    today_there = ex("फॉलो अप 30 नवंबर", now=now).follow_up_date
    assert today_there.value is None and today_there.uncertain is True  # the 30th is today
    tomorrow = ex("फॉलो अप 1 दिसंबर", now=now).follow_up_date
    assert tomorrow.value == date(2026, 12, 1) and tomorrow.uncertain is False


def test_a_date_after_new_year_is_the_next_year():
    now = datetime(2026, 12, 28, 10, 0, tzinfo=IST)
    near = ex("फॉलो अप 5 जनवरी", now=now).follow_up_date
    assert (near.value, near.uncertain) == (date(2027, 1, 5), False)
    far = ex("फॉलो अप 10 जून", now=now).follow_up_date
    assert (far.value, far.uncertain) == (date(2027, 6, 10), True)
    said = ex("फॉलो अप गुरुवार 10 जून", now=now).follow_up_date
    assert (said.value, said.uncertain) == (date(2027, 6, 10), False)


def test_29_february_is_found_in_a_leap_year():
    now = datetime(2027, 12, 28, 10, 0, tzinfo=IST)
    assert ex("फॉलो अप 29 फरवरी", now=now).follow_up_date.value == date(2028, 2, 29)


# --- the date phrases themselves -----------------------------------------------------------------


def test_the_phrase_of_a_calendar_date_spans_the_weekday_the_day_and_the_month():
    text = "अगली विज़िट बुधवार 2 दिसंबर को"
    (hit,) = [h for h in hits(text, "future") if h.value is not None]
    clean = normalize(text)
    assert clean[hit.start : hit.end] == "बुधवार 2 दिसंबर"
    assert hit.value == date(2026, 12, 2)


@pytest.mark.parametrize("role", ["future", "visit"])
def test_each_role_gets_its_own_reading_of_the_same_words(role):
    (hit,) = hits("20 नवंबर", role)
    assert hit.role == role
    assert hit.value == (date(2026, 11, 20) if role == "visit" else None)


# --- negative controls: nothing here may change --------------------------------------------------


@pytest.mark.parametrize(
    "text,want",
    [
        ("5 दिन बाद फॉलो अप", date(2026, 12, 3)),
        ("फॉलो अप तीन हफ्ते बाद", date(2026, 12, 19)),
        ("फॉलो अप कल", date(2026, 11, 29)),
        ("फॉलो अप परसों", date(2026, 11, 30)),
        ("तारीख बता दी फॉलो अप कल", date(2026, 11, 29)),
        ("बीपी 120 80 फॉलो अप 5 दिसंबर", date(2026, 12, 5)),
        ("वजन पाँच किलो फॉलो अप कल", date(2026, 11, 29)),
    ],
)
def test_the_earlier_follow_up_wordings_and_neighbours_are_unchanged(text, want):
    assert ex(text).follow_up_date.value == want


def test_the_numbers_of_other_fields_are_not_taken_for_days():
    record = ex("बीपी 120 80 वजन 65 किलो फॉलो अप कल")
    assert record.bp.value is not None and record.weight_kg.value == 65
    assert record.follow_up_date.value == date(2026, 11, 29)
    assert record.visit_date.origin == "default"


@pytest.mark.parametrize(
    "text",
    [
        "हीमोग्लोबिन की जाँच 5 तारीख को",
        "दो दिसंबर को बारिश हुई",
        "मई का महीना है",
        "5 तारीख को राशन मिला",
        "आज दो दिसंबर है",
    ],
)
def test_a_date_with_no_date_cue_near_it_is_not_a_field(text):
    record = ex(text)
    assert record.follow_up_date.value is None
    assert record.referral_date.value is None
    assert record.visit_date.origin == "default"


def test_the_visit_date_label_is_not_a_calendar_date():
    record = ex("विज़िट की तारीख़ कल")
    assert record.visit_date.value == date(2026, 11, 27)
    assert record.follow_up_date.value is None


def test_a_counted_date_is_not_read_as_a_calendar_date():
    (hit,) = hits("5 दिन बाद", "future")
    assert hit.value == date(2026, 12, 3)
    assert (hit.start_tok, hit.end_tok) == (0, 3)
