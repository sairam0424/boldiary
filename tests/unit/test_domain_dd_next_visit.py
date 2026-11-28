"""Lane DD, finding D4: the app's own follow-up wording ("अगली विज़िट <day>") is the follow-up.

The read-back says the next visit as "अगली विज़िट ...". A visit word directly after a next-word
(अगली, अगला, अगले, आने वाली) is the follow-up date's cue, not the cue of the visit date, so what the
app says comes back as the same field. Fixed clock: Saturday 28 Nov 2026, 14:30 in India.
"""

from datetime import date, timedelta

import pytest
from app.domain.confirm import CommandKind, interpret_reply
from app.domain.dates import today_ist
from app.domain.extract import extract, verify_quotes
from app.domain.readback import FIELD_LABEL_HI, build_readback
from app.domain.schema import Fld
from tests.support.clock import NOW

TODAY = date(2026, 11, 28)


def ex(text, visit_type="antenatal"):
    return extract(text, NOW, visit_type)


# --- the next-word and the visit word, both spellings of the visit word -------------------------

NEXT_WORDS = ["अगली", "अगला", "अगले", "आने वाली"]
VISIT_SPELLINGS = ["विज़िट", "विजिट"]
DAY_PHRASES = [
    ("कल", date(2026, 11, 29)),
    ("परसों", date(2026, 11, 30)),
    ("नरसों", date(2026, 12, 1)),
    ("सोमवार को", date(2026, 11, 30)),
    ("शुक्रवार", date(2026, 12, 4)),
    ("तीन दिन बाद", date(2026, 12, 1)),
    ("दो हफ्ते बाद", date(2026, 12, 12)),
    ("अगले हफ्ते मंगलवार", date(2026, 12, 1)),
]


@pytest.mark.parametrize("next_word", NEXT_WORDS)
@pytest.mark.parametrize("spelling", VISIT_SPELLINGS)
@pytest.mark.parametrize("phrase,want", DAY_PHRASES)
def test_a_visit_word_after_a_next_word_is_the_follow_up(next_word, spelling, phrase, want):
    record = ex(f"{next_word} {spelling} {phrase}")
    assert record.follow_up_date.value == want
    assert record.follow_up_date.uncertain is False
    assert verify_quotes(record) == []


@pytest.mark.parametrize("spelling", VISIT_SPELLINGS)
@pytest.mark.parametrize("phrase", ["कल", "परसों", "सोमवार को", "शुक्रवार", "अगले हफ्ते मंगलवार"])
def test_the_visit_date_stays_the_default_when_the_next_visit_is_said(spelling, phrase):
    record = ex(f"अगली {spelling} {phrase}")
    assert record.visit_date.value == TODAY
    assert record.visit_date.origin == "default"
    assert record.visit_date.uncertain is False


@pytest.mark.parametrize("spelling", VISIT_SPELLINGS)
def test_a_next_visit_with_a_week_and_no_day_is_an_uncertain_empty_follow_up(spelling):
    record = ex(f"सुनीता की अगली {spelling} अगले हफ्ते है")
    assert record.follow_up_date.value is None
    assert record.follow_up_date.uncertain is True
    assert record.visit_date.origin == "default"


@pytest.mark.parametrize("visit_type", ["antenatal", "newborn", "child", None])
def test_the_follow_up_does_not_depend_on_the_visit_type(visit_type):
    record = ex("अगली विज़िट परसों", visit_type)
    assert record.follow_up_date.value == date(2026, 11, 30)


# --- a next visit and the visit that happened, in one sentence ----------------------------------


def test_a_past_visit_and_the_next_visit_in_one_sentence_keep_their_own_dates():
    record = ex("कल विज़िट की थी अगली विज़िट परसों")
    assert record.visit_date.value == date(2026, 11, 27)
    assert record.follow_up_date.value == date(2026, 11, 30)


def test_the_visit_of_today_and_the_next_visit_in_one_sentence():
    record = ex("आज विज़िट की अगली विज़िट शुक्रवार")
    assert record.visit_date.value == TODAY
    assert record.follow_up_date.value == date(2026, 12, 4)


# --- negative controls: nothing here may change --------------------------------------------------


@pytest.mark.parametrize(
    "text,want",
    [
        ("कल विज़िट की थी", date(2026, 11, 27)),
        ("विज़िट परसों हुई", date(2026, 11, 26)),
        ("पिछली विज़िट सोमवार को हुई थी", date(2026, 11, 23)),
        ("पहली विज़िट कल की", date(2026, 11, 27)),
        ("विज़िट की तारीख़ कल", date(2026, 11, 27)),
        ("विजिट तीन दिन पहले की", date(2026, 11, 25)),
    ],
)
def test_a_visit_word_that_is_not_after_a_next_word_still_dates_the_visit(text, want):
    record = ex(text)
    assert record.visit_date.value == want
    assert record.follow_up_date.value is None


@pytest.mark.parametrize(
    "text,want",
    [
        ("अगली बार कल आना", date(2026, 11, 29)),
        ("फिर आना परसों", date(2026, 11, 30)),
        ("फॉलो अप शुक्रवार", date(2026, 12, 4)),
        ("फॉलो अप तीन दिन बाद", date(2026, 12, 1)),
    ],
)
def test_the_earlier_follow_up_wordings_are_unchanged(text, want):
    assert ex(text).follow_up_date.value == want


@pytest.mark.parametrize("spelling", VISIT_SPELLINGS)
def test_a_next_visit_with_no_day_leaves_no_date_and_no_marker(spelling):
    record = ex(f"अगली {spelling} का पर्चा दे दिया")
    assert record.follow_up_date.value is None
    assert record.follow_up_date.uncertain is False
    assert record.visit_date.origin == "default"


# --- the app's own read-back sentences come back as the same field -------------------------------


def _record_with_follow_up(day):
    base = ex("बीपी एक सौ बीस बटा अस्सी")
    follow = Fld(value=day, source_quote="कल", origin="speech")
    return base.model_copy(update={"follow_up_date": follow})


def _next_visit_sentence(record):
    text = build_readback(record, today_ist(NOW)).text
    label = FIELD_LABEL_HI["follow_up_date"]
    return next(s.strip() for s in text.split("।") if s.strip().startswith(label))


def test_the_readback_wording_for_tomorrow_is_the_next_visit_label_and_the_day():
    sentence = _next_visit_sentence(_record_with_follow_up(TODAY + timedelta(days=1)))
    assert sentence == "अगली विज़िट कल"


@pytest.mark.parametrize("days", [1, 2])
def test_the_readback_of_tomorrow_and_the_day_after_comes_back_as_the_follow_up(days):
    day = TODAY + timedelta(days=days)
    sentence = _next_visit_sentence(_record_with_follow_up(day))
    heard = ex(sentence)
    assert heard.follow_up_date.value == day
    assert heard.follow_up_date.uncertain is False
    assert heard.visit_date.origin == "default"


@pytest.mark.parametrize("days", [1, 2])
def test_the_readback_sentence_as_a_reply_corrects_only_the_follow_up(days):
    day = TODAY + timedelta(days=days)
    record = _record_with_follow_up(date(2026, 12, 20))
    sentence = _next_visit_sentence(_record_with_follow_up(day))
    command = interpret_reply(sentence, record, allow_confirm=True)
    assert command.kind is CommandKind.PATCH
    assert command.changed == {"follow_up_date": day}


def test_a_reply_that_names_the_next_visit_without_a_readable_day_asks_for_a_value():
    record = _record_with_follow_up(date(2026, 12, 20))
    command = interpret_reply("अगली विज़िट अगले हफ्ते", record, allow_confirm=True)
    assert command.kind is CommandKind.ASK
    assert command.field == "follow_up_date"


@pytest.mark.parametrize(
    "reply,want",
    [
        ("नहीं अगली विजिट कल", date(2026, 11, 29)),
        ("अगली विज़िट शुक्रवार", date(2026, 12, 4)),
        ("गलत आने वाली विज़िट परसों", date(2026, 11, 30)),
    ],
)
def test_a_reply_with_the_next_visit_wording_never_moves_the_visit_date(reply, want):
    record = _record_with_follow_up(date(2026, 12, 20))
    command = interpret_reply(reply, record, allow_confirm=True)
    assert command.kind is CommandKind.PATCH
    assert command.changed == {"follow_up_date": want}
