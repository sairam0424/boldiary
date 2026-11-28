"""Lane DD, finding D5: a negated or taken-back referral is never an affirmed place.

A "नहीं" next to the place or the referral verb ("पीएचसी रेफर नहीं किया", "अस्पताल नहीं भेजा") leaves
the referral place empty and uncertain, so the read-back asks instead of saying "referred to ...".
A place said right after a taken-back one ("पीएचसी नहीं सीएचसी भेजा") is the place, marked uncertain,
the way a corrected number is. Fixed clock: Saturday 28 Nov 2026, 14:30 in India.
"""

import pytest
from app.domain.confirm import AskCode, CommandKind, interpret_reply
from app.domain.dates import today_ist
from app.domain.extract import extract, verify_quotes
from app.domain.readback import build_readback
from tests.support.clock import NOW


def ex(text, visit_type="antenatal"):
    return extract(text, NOW, visit_type)


# --- the six sentences of the finding ------------------------------------------------------------

FINDING_UNREADABLE = [
    "पीएचसी रेफर नहीं किया",
    "अस्पताल नहीं भेजा",
    "अस्पताल रेफर नहीं किया ठीक है",
    "एएनएम को बताया रेफर नहीं किया",
    "रेफर करना है पीएचसी नहीं",
]


@pytest.mark.parametrize("text", FINDING_UNREADABLE)
def test_the_findings_negated_referrals_are_empty_and_uncertain(text):
    place = ex(text).referral_to
    assert place.value is None
    assert place.uncertain is True


def test_the_findings_taken_back_place_is_the_later_one_marked_uncertain():
    place = ex("पीएचसी नहीं सीएचसी भेजा").referral_to
    assert place.value == "CHC"
    assert place.uncertain is True
    assert place.source_quote == "सीएचसी"


# --- the class: a negator near the place or the verb (own variants) -----------------------------

NEGATED = [
    "सीएचसी भेजा नहीं गया",
    "एफआरयू रेफर नहीं करना पड़ा",
    "मरीज़ को अस्पताल नहीं भेजा",
    "पीएचसी को रेफर ही नहीं किया",
    "एमओ को नहीं भेजा",
    "सीएचसी भेजी नहीं गई",
    "अस्पताल में refer नहीं किया",
    "अस्पताल नहीं रेफर किया",
    "हमने नहीं भेजा अस्पताल",
    "पीएचसी न भेजा",
    "एएनएम को रेफर नहीं किया बच्चे को",
    "भेजा पीएचसी नहीं",
    "सीएचसी में सुई लगवाई रेफर नहीं किया",
    "सीएचसी ना भेजा",
    "पीएचसी बिना रेफर किए लौटा दिया",
]


@pytest.mark.parametrize("text", NEGATED)
def test_a_negated_referral_is_empty_and_uncertain(text):
    record = ex(text)
    assert record.referral_to.value is None
    assert record.referral_to.uncertain is True
    assert verify_quotes(record) == []


@pytest.mark.parametrize("text", NEGATED)
def test_a_negated_referral_keeps_the_words_it_was_heard_in(text):
    quote = ex(text).referral_to.source_quote
    assert quote is not None
    assert quote in ex(text).transcript


def test_the_negated_referral_quote_holds_the_place_and_the_no_word():
    quote = ex("पीएचसी रेफर नहीं किया").referral_to.source_quote
    assert quote == "पीएचसी रेफर नहीं"


# --- the class: a taken-back place followed by the right one (own variants) ----------------------

RETRACTED = [
    ("अस्पताल नहीं पीएचसी भेजा", "PHC", "पीएचसी"),
    ("सीएचसी नहीं एएनएम को भेजा", "ANM", "एएनएम"),
    ("एमओ नहीं बल्कि पीएचसी रेफर किया", "PHC", "पीएचसी"),
    ("पीएचसी भेजा नहीं सीएचसी भेजा", "CHC", "सीएचसी"),
    ("सीएचसी नहीं पीएचसी रेफर किया", "PHC", "पीएचसी"),
    ("अस्पताल रेफर नहीं सीएचसी रेफर किया", "CHC", "सीएचसी"),
    ("पीएचसी नहीं अस्पताल भेजा", "hospital", "अस्पताल"),
    ("एएनएम नहीं एफआरयू भेजी", "FRU", "एफआरयू"),
]


@pytest.mark.parametrize("text,place,quote", RETRACTED)
def test_the_place_after_a_taken_back_one_is_the_place_and_uncertain(text, place, quote):
    record = ex(text)
    assert record.referral_to.value == place
    assert record.referral_to.uncertain is True
    assert record.referral_to.source_quote == quote
    assert verify_quotes(record) == []


# --- negative controls: an affirmed referral stays affirmed -------------------------------------

AFFIRMED = [
    ("पीएचसी रेफर किया", "PHC"),
    ("पीएचसी रेफर किया ना", "PHC"),
    ("बुखार नहीं है पीएचसी भेजा", "PHC"),
    ("पीएचसी रेफर किया खून नहीं रुक रहा", "PHC"),
    ("नहीं सीएचसी भेजा", "CHC"),
    ("दौरे नहीं रुके सीएचसी रेफर किया", "CHC"),
    ("बीपी नहीं बढ़ा पीएचसी भेजा", "PHC"),
    ("अस्पताल भेजा सीएचसी नहीं", "hospital"),
    ("पीएचसी रेफर करना है", "PHC"),
    ("रेफर नहीं किया सीएचसी भेजा", "CHC"),
    ("एएनएम को बताया पीएचसी भेजा", "ANM"),
    ("PHC refer", "PHC"),
    ("पीएचसी रेफर कर दिया नहीं तो खतरा था", "PHC"),
    ("सीएचसी भेजा नहीं तो मुश्किल होती", "CHC"),
    ("एएनएम को बताया ना पीएचसी भेजा", "ANM"),
    ("पीएचसी भेजा एएनएम को नहीं भेजा", "PHC"),
    ("एएनएम को नहीं भेजा पीएचसी भेजा", "PHC"),
    ("सीएचसी रेफर नहीं किया पीएचसी रेफर किया", "PHC"),
]


@pytest.mark.parametrize("text,place", AFFIRMED)
def test_an_affirmed_referral_is_still_a_certain_place(text, place):
    record = ex(text)
    assert record.referral_to.value == place
    assert record.referral_to.uncertain is False


def test_a_referral_verb_with_no_place_is_still_heard_but_not_placed():
    place = ex("रेफर किया").referral_to
    assert place.value is None
    assert place.uncertain is True


def test_no_referral_words_leave_the_field_empty_and_certain():
    place = ex("बुखार नहीं है").referral_to
    assert place.value is None
    assert place.uncertain is False


def test_a_place_with_no_referral_verb_is_still_not_a_referral():
    assert ex("पीएचसी में पर्ची बनी नहीं").referral_to.value is None


# --- what the app then says ----------------------------------------------------------------------


def _spoken(record):
    return build_readback(record, today_ist(NOW)).text


def test_a_negated_referral_is_asked_about_not_read_back_as_a_referral():
    text = _spoken(ex("पीएचसी रेफर नहीं किया"))
    assert "रेफ़र की जगह समझ नहीं आया" in text
    assert "पीएचसी रेफ़र" not in text


def test_a_taken_back_place_is_read_back_as_the_later_one():
    text = _spoken(ex("पीएचसी नहीं सीएचसी भेजा"))
    assert "सीएचसी रेफ़र" in text
    assert "पीएचसी रेफ़र" not in text


# --- the same words as a reply to the read-back --------------------------------------------------


def test_a_reply_that_takes_a_place_back_and_names_another_changes_the_place():
    record = ex("पीएचसी भेजा")
    command = interpret_reply("पीएचसी नहीं सीएचसी भेजा", record, allow_confirm=True)
    assert command.kind is CommandKind.PATCH
    assert command.changed == {"referral_to": "CHC"}
    assert command.patch["referral_to"].uncertain is True


def test_a_reply_that_says_there_was_no_referral_asks_for_the_place():
    record = ex("पीएचसी भेजा")
    command = interpret_reply("पीएचसी रेफर नहीं किया", record, allow_confirm=True)
    assert command.kind is CommandKind.ASK
    assert command.ask is AskCode.NEED_VALUE
    assert command.field == "referral_to"


def test_a_reply_with_a_leading_no_and_the_place_still_changes_the_place():
    record = ex("पीएचसी भेजा")
    command = interpret_reply("नहीं सीएचसी भेजा", record, allow_confirm=True)
    assert command.kind is CommandKind.PATCH
    assert command.changed == {"referral_to": "CHC"}
    assert command.patch["referral_to"].uncertain is False
