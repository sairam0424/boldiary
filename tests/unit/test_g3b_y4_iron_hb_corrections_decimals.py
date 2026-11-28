"""G3b Y4: iron tablets with a following negator, haemoglobin near a count, self-corrections,
decimals followed by another number, and a counted range after a unit-less number.

Round 2 of the review found that the first fix round broke the neighbours of the sentence it fixed.
Each test is written for the class of the defect, with controls that must not change.
"""

from datetime import date

import pytest
from app.domain.beneficiaries import load_roster
from app.domain.confirm import CommandKind, interpret_reply
from app.domain.correct import apply_command
from app.domain.extract import extract
from app.domain.numerals import find_numbers
from app.domain.normalize import tokenize
from tests.support.clock import NOW

ROSTER = load_roster()


def ex(text, visit_type="antenatal"):
    return extract(text, NOW, visit_type)


def temp_of(record):
    value = record.temperature.value
    return None if value is None else (value.value, value.unit)


# --- 4 and 10: a negator that follows the iron verb says the tablets were not given ----------------


@pytest.mark.parametrize(
    "text",
    [
        "आयरन की गोली खाई नहीं",
        "आयरन की गोली ली नहीं है",
        "आयरन की गोली खाती नहीं है",
        "आयरन की गोली दी नहीं",
        "आयरन की गोलियाँ दीं नहीं",
        "आईएफए दी नहीं",
        "आयरन की गोली दी नहीं गई",
        "आयरन की गोली खा नहीं रही",
        "आयरन की गोली खाई नहीं है",
        "आयरन की गोली लिया नहीं",
    ],
)
def test_a_negator_after_the_iron_verb_means_not_given(text):
    record = ex(text)
    assert record.ifa_given.value is False


@pytest.mark.parametrize(
    "text",
    [
        "आयरन की गोलियाँ दीं, बुखार नहीं है",
        "आयरन की गोली दी बीपी नहीं लिया",
        "आयरन की गोलियाँ दीं खून नहीं आया",
        "आयरन की गोली खाई सिर दर्द नहीं है",
        "आईएफए दी चक्कर नहीं",
    ],
)
def test_an_unrelated_later_negator_does_not_flip_given_iron(text):
    assert ex(text).ifa_given.value is True


@pytest.mark.parametrize(
    "text",
    [
        "आयरन की गोली नहीं ली",
        "आयरन की गोलियाँ नहीं दीं",
        "आयरन की गोली ना दी",
        "आईएफए नहीं दी",
    ],
)
def test_a_negator_before_the_iron_verb_still_means_not_given(text):
    assert ex(text).ifa_given.value is False


def test_an_unclear_iron_sentence_stays_unclear():
    record = ex("आयरन की गोली खत्म हो गई")
    assert record.ifa_given.value is None and record.ifa_given.uncertain is True


def test_the_reply_not_taken_after_the_verb_patches_to_false():
    old = ex("एएनसी जाँच, आयरन की गोलियाँ दीं")
    assert old.ifa_given.value is True
    command = interpret_reply("नहीं आयरन की गोली खाई नहीं", old, allow_confirm=True, roster=ROSTER)
    assert command.kind is CommandKind.PATCH
    assert command.changed == {"ifa_given": False}
    assert apply_command(old, command).ifa_given.value is False


# --- 7: a number followed by a date, a count or a clock word is not a haemoglobin -----------------


@pytest.mark.parametrize(
    "text",
    [
        "हीमोग्लोबिन की जाँच 5 तारीख को",
        "हीमोग्लोबिन कम है आठ गोली देनी हैं",
        "हीमोग्लोबिन कम है छह बजे जाँच",
        "हीमोग्लोबिन की जाँच दस तारीख को होगी",
        "हीमोग्लोबिन कम है चार टैबलेट रोज",
        "हीमोग्लोबिन कम है दस गोलियाँ दीं",
        "हीमोग्लोबिन कम है चार कैप्सूल रोज",
        "हीमोग्लोबिन कम है आठ घंटे बाद",
        "हीमोग्लोबिन कम है पंद्रह मिनट",
        "हीमोग्लोबिन कम है नौ खुराक",
    ],
)
def test_a_counted_number_near_the_haemoglobin_cue_is_not_a_haemoglobin(text):
    assert ex(text).hb_g_dl.value is None


@pytest.mark.parametrize(
    "text,value",
    [
        ("हीमोग्लोबिन सात", 7.0),
        ("हीमोग्लोबिन सात ग्राम", 7.0),
        ("हीमोग्लोबिन 9 ग्राम", 9.0),
        ("हीमोग्लोबिन आठ पॉइंट पाँच", 8.5),
        ("हीमोग्लोबिन 9 वजन 60 किलो", 9.0),
        ("हीमोग्लोबिन 10 बीपी 120 बटा 80", 10.0),
        ("हीमोग्लोबिन आठ आया", 8.0),
    ],
)
def test_a_plain_haemoglobin_is_still_read(text, value):
    record = ex(text)
    assert record.hb_g_dl.value == value and record.hb_g_dl.uncertain is False


# --- 9: a self-correction takes the later number ---------------------------------------------------


@pytest.mark.parametrize(
    "text,reading",
    [
        ("तापमान 98 नहीं 101 डिग्री", (101.0, "F")),
        ("तापमान 37 नहीं 39 डिग्री", (39.0, "C")),
        ("तापमान 99 नहीं 102", (102.0, "F")),
        ("तापमान सैंतीस नहीं उनतालीस डिग्री", (39.0, "C")),
        ("तापमान 98 डिग्री नहीं 101 डिग्री", (101.0, "F")),
        ("तापमान 38 नहीं 37 डिग्री", (37.0, "C")),
    ],
)
def test_a_corrected_temperature_takes_the_later_number(text, reading):
    record = ex(text)
    assert temp_of(record) == reading
    assert record.temperature.uncertain is True


@pytest.mark.parametrize(
    "text,kilos",
    [
        ("वजन 60 किलो नहीं 65 किलो", 65.0),
        ("वजन साठ किलो नहीं पैंसठ किलो", 65.0),
        ("वजन 55 नहीं 58", 58.0),
        ("वजन 60 किलो नहीं 65 किलो 500 ग्राम", 65.5),
        ("वजन 62 किलो नहीं 64 किलो", 64.0),
    ],
)
def test_a_corrected_weight_takes_the_later_number(text, kilos):
    record = ex(text)
    assert record.weight_kg.value == kilos
    assert record.weight_kg.uncertain is True


@pytest.mark.parametrize(
    "text,value",
    [
        ("हीमोग्लोबिन 9 नहीं 10", 10.0),
        ("हीमोग्लोबिन आठ नहीं दस", 10.0),
        ("हीमोग्लोबिन 7 नहीं 8", 8.0),
        ("हीमोग्लोबिन सात नहीं आठ पॉइंट पाँच", 8.5),
    ],
)
def test_a_corrected_haemoglobin_takes_the_later_number(text, value):
    record = ex(text)
    assert record.hb_g_dl.value == value
    assert record.hb_g_dl.uncertain is True


@pytest.mark.parametrize(
    "text",
    [
        "तापमान 98 डिग्री",
        "तापमान 98 नहीं है 3 दिन बाद आना",
        "वजन 60 किलो नहीं 3 दिन बाद आना",
        "हीमोग्लोबिन 9 है जाँच नहीं हुई",
    ],
)
def test_a_negator_that_is_not_a_correction_leaves_the_first_number_certain(text):
    record = ex(text)
    fields = (record.temperature, record.weight_kg, record.hb_g_dl)
    assert [f.value for f in fields if f.value is not None]
    assert all(not f.uncertain for f in fields if f.value is not None)


@pytest.mark.parametrize(
    "text,visit_type",
    [
        ("बच्चे को तीन दिन तक बुखार रहा", "newborn"),
        ("बच्चे को तीन दिन भर बुखार रहा", "newborn"),
        ("बच्चे को पाँच दिन के लिए दवा दी", "newborn"),
        ("बच्चे को चार दिन की दवा दी", "newborn"),
        ("बच्चे को दो दिन में आराम मिला", "newborn"),
        ("बच्चे को तीन महीने तक दवा चली", "child"),
        ("बच्चे को दो महीने की दवा दी", "child"),
    ],
)
def test_a_duration_is_never_an_age(text, visit_type):
    record = ex(text, visit_type)
    assert record.baby_age_days.value is None
    assert record.child_age_months.value is None


@pytest.mark.parametrize(
    "text",
    [
        "गर्भ में तीन हफ्ते की दवा",
        "गर्भ में तीन हफ्ते तक दवा",
        "गर्भ में दो हफ्ते के लिए आराम",
        "गर्भ में चार हफ्ते की गोली",
        "गर्भ में दो महीने तक दवा",
        "गर्भ में तीन हफ्ते भर दवा",
    ],
)
def test_a_duration_is_never_a_gestation(text):
    assert ex(text).gestation_weeks.value is None


@pytest.mark.parametrize(
    "text,visit_type,field,value",
    [
        ("तीन दिन का बच्चा", "newborn", "baby_age_days", 3),
        ("बच्चा तीन दिन का है", "newborn", "baby_age_days", 3),
        ("तीन दिन के बच्चे को बुखार है", "newborn", "baby_age_days", 3),
        ("बच्चा दो महीने का है", "child", "child_age_months", 2),
        ("तीस हफ्ते का गर्भ है", "antenatal", "gestation_weeks", 30),
        ("गर्भ तीस हफ्ते का है", "antenatal", "gestation_weeks", 30),
        ("गर्भ में 30 हफ्ते है", "antenatal", "gestation_weeks", 30),
    ],
)
def test_a_real_age_or_gestation_is_still_read(text, visit_type, field, value):
    assert getattr(ex(text, visit_type), field).value == value


# --- 11: a decimal takes one fraction digit and the next number is separate ------------------------


@pytest.mark.parametrize(
    "text,hb,weeks",
    [
        ("हीमोग्लोबिन सात पॉइंट दो 20 हफ्ते का गर्भ है", 7.2, 20),
        ("हीमोग्लोबिन आठ पॉइंट दो 32 हफ्ते का गर्भ है", 8.2, 32),
        ("हीमोग्लोबिन 9 पॉइंट 5 30 हफ्ते का गर्भ", 9.5, 30),
        ("हीमोग्लोबिन 10 पॉइंट 5 24 हफ्ते का गर्भ", 10.5, 24),
        ("हीमोग्लोबिन सात पॉइंट पाँच 8 हफ्ते का गर्भ", 7.5, 8),
        ("हीमोग्लोबिन सात पॉइंट दो 5 महीने का गर्भ है", 7.2, 22),
        ("हीमोग्लोबिन 7 पॉइंट 2 3 हफ्ते का गर्भ", 7.2, 3),
        ("हीमोग्लोबिन 11 पॉइंट 5 36 हफ्ते का गर्भ", 11.5, 36),
    ],
)
def test_a_decimal_does_not_swallow_the_gestation_after_it(text, hb, weeks):
    record = ex(text)
    assert record.hb_g_dl.value == hb
    assert record.gestation_weeks.value == weeks


@pytest.mark.parametrize(
    "text,reading,weeks",
    [
        ("तापमान 37 पॉइंट 5 28 हफ्ते का गर्भ", (37.5, "C"), 28),
        ("तापमान 38 पॉइंट 2 30 हफ्ते का गर्भ", (38.2, "C"), 30),
        ("तापमान 99 पॉइंट 5 24 हफ्ते का गर्भ", (99.5, "F"), 24),
    ],
)
def test_a_decimal_temperature_does_not_swallow_the_gestation_after_it(text, reading, weeks):
    record = ex(text)
    assert temp_of(record) == reading
    assert record.gestation_weeks.value == weeks


@pytest.mark.parametrize(
    "text,hb",
    [
        ("हीमोग्लोबिन 7 पॉइंट 2 3 दिन बाद फिर आना", 7.2),
        ("हीमोग्लोबिन सात पॉइंट दो तीन दिन बाद फिर आना", 7.2),
        ("हीमोग्लोबिन 8 पॉइंट 5 3 दिन बाद फिर आना", 8.5),
        ("हीमोग्लोबिन सात पॉइंट दो 3 दिन बाद फिर आना", 7.2),
        ("हीमोग्लोबिन 7 पॉइंट 2 15 दिन बाद फिर आना", 7.2),
    ],
)
def test_a_decimal_does_not_swallow_the_follow_up_count_after_it(text, hb):
    record = ex(text)
    assert record.hb_g_dl.value == hb
    assert record.follow_up_date.value is not None


def test_a_decimal_followed_by_three_days_keeps_the_date():
    record = ex("हीमोग्लोबिन 7 पॉइंट 2 3 दिन बाद फिर आना")
    assert record.follow_up_date.value == date(2026, 12, 1)


@pytest.mark.parametrize(
    "text,reading,days",
    [
        ("तापमान अड़तीस पॉइंट आठ 7 दिन का बच्चा", (38.8, "C"), 7),
        ("तापमान 37 पॉइंट 5 7 दिन का बच्चा", (37.5, "C"), 7),
        ("तापमान सैंतीस पॉइंट पाँच 3 दिन का बच्चा", (37.5, "C"), 3),
        ("तापमान 38 पॉइंट 2 10 दिन का बच्चा", (38.2, "C"), 10),
    ],
)
def test_a_decimal_temperature_keeps_the_baby_age_after_it(text, reading, days):
    record = ex(text, "newborn")
    assert temp_of(record) == reading
    assert record.baby_age_days.value == days


@pytest.mark.parametrize(
    "text,value",
    [
        ("आठ पॉइंट पाँच", 8.5),
        ("छत्तीस पॉइंट आठ", 36.8),
        ("दो पॉइंट शून्य पाँच", 2.05),
        ("दो पॉइंट सात पाँच", 2.75),
        ("8 पॉइंट 2 5", 8.25),
        ("10 पॉइंट पाँच", 10.5),
        ("एक सौ बीस पॉइंट पाँच", 120.5),
    ],
)
def test_a_decimal_still_takes_its_digits(text, value):
    numbers = find_numbers(tokenize(text))
    assert len(numbers) == 1 and numbers[0].value == pytest.approx(value)


def test_a_decimal_stops_at_a_number_of_two_digits():
    values = [n.value for n in find_numbers(tokenize("37 पॉइंट 5 28"))]
    assert values == [37.5, 28.0]


# --- 16: a counted range needs two counts, not a reading and a count -------------------------------


@pytest.mark.parametrize(
    "text,hb,when",
    [
        ("हीमोग्लोबिन 9 15 दिन बाद फिर आना", 9.0, date(2026, 12, 13)),
        ("हीमोग्लोबिन नौ पंद्रह दिन बाद फिर आना", 9.0, date(2026, 12, 13)),
        ("हीमोग्लोबिन 8 दस दिन बाद फिर आना है", 8.0, date(2026, 12, 8)),
        ("एचबी 7 10 दिन बाद फिर आना", 7.0, date(2026, 12, 8)),
        ("हीमोग्लोबिन 10 12 दिन बाद फिर आना", 10.0, date(2026, 12, 10)),
        ("हीमोग्लोबिन 11 14 दिन बाद फिर आना", 11.0, date(2026, 12, 12)),
        ("हीमोग्लोबिन 6 सात दिन बाद फिर आना", 6.0, date(2026, 12, 5)),
        ("हीमोग्लोबिन 9 20 दिन बाद फिर आना", 9.0, date(2026, 12, 18)),
    ],
)
def test_a_follow_up_count_after_a_unit_less_haemoglobin_is_a_date(text, hb, when):
    record = ex(text)
    assert record.hb_g_dl.value == hb
    assert record.follow_up_date.value == when


def test_a_follow_up_count_after_a_cued_weight_is_a_date():
    record = ex("वजन 3 5 दिन बाद फिर आना", "newborn")
    assert record.weight_kg.value == 3.0
    assert record.follow_up_date.value == date(2026, 12, 3)


@pytest.mark.parametrize(
    "text",
    [
        "2 3 दिन बाद फिर आना",
        "दो तीन दिन बाद फिर आना",
        "फिर आना 5 7 दिन बाद",
        "अगली बार तीन चार दिन बाद",
        "हीमोग्लोबिन सात है 2 3 दिन बाद फिर आना",
    ],
)
def test_a_genuine_range_of_counts_is_still_not_placed_on_one_day(text):
    record = ex(text)
    assert record.follow_up_date.value is None
    assert record.follow_up_date.uncertain is True
