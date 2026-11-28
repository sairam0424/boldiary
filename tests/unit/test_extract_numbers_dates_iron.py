"""G3 fixes for numbers, dates and the iron tablet: crashes and wrong saved values."""

import time
from datetime import date

import pytest
from app.domain.confirm import CommandKind, interpret_reply
from app.domain.extract import extract, verify_quotes
from app.domain.normalize import normalize, tokenize
from app.domain.numerals import parse_number
from tests.support.clock import NOW

HUGE = "9" * 400
SLOW_SECONDS = 2.0


def ex(text, vt=None):
    return extract(text, NOW, vt)


def number_at(text, i=0):
    return parse_number(tokenize(normalize(text)), i)


# --- no input makes extract or interpret_reply raise -------------------------------------------


@pytest.mark.parametrize("unit", ["हफ्ते", "महीने"])
@pytest.mark.parametrize("digits", [HUGE, "9" * 308, "1" + "0" * 308, "1" + "0" * 9])
def test_an_oversized_number_next_to_a_gestation_cue_is_uncertain_not_a_crash(digits, unit):
    record = ex(f"गर्भ {digits} {unit}", "antenatal")
    assert record.gestation_weeks.value is None
    assert record.gestation_weeks.uncertain is True
    assert verify_quotes(record) == []


def test_an_oversized_number_next_to_a_gestation_cue_in_a_reply_asks_for_a_value():
    record = ex("एएनसी जाँच", "antenatal")
    command = interpret_reply(f"नहीं गर्भ {HUGE} हफ्ते", record, allow_confirm=True)
    assert command.kind is CommandKind.ASK
    assert command.ask.value == "need_value"


def test_a_digit_string_of_more_than_nine_digits_is_not_a_number():
    span = number_at("1234567890")
    assert span is not None and span.uncertain is True and span.value >= 10**9


def test_a_digit_string_of_nine_digits_is_still_a_number():
    span = number_at("123456789")
    assert span is not None and span.uncertain is False and span.value == 123456789.0


@pytest.mark.parametrize(
    "text", [f"बच्चा {HUGE} दिन का है", f"{HUGE} दिन बाद फॉलो अप", f"{HUGE} किलो"]
)
@pytest.mark.parametrize("visit_type", ["newborn", "child", "antenatal"])
def test_an_oversized_number_never_raises_in_any_field(text, visit_type):
    record = ex(text, visit_type)
    assert verify_quotes(record) == []
    assert record.baby_age_days.value is None
    assert record.weight_kg.value is None


# --- the quadratic parts stay fast on long text ------------------------------------------------

SMALL_REPEATS, LARGE_REPEATS = 300, 2400  # eight times more text may cost far less than 64 times
MAX_SLOWDOWN = 24  # linear is 8; the quadratic cue matching measured more than 60


def seconds_for(unit, repeats):
    started = time.monotonic()
    ex(unit * repeats, "newborn")
    return time.monotonic() - started


@pytest.mark.parametrize(
    "unit",
    ["फॉलो अप तीन दिन बाद ", "पीएचसी भेजा कल ", "बच्चा तीन दिन का पीएचसी "],
    ids=["follow-up-dates", "referral-dates", "ages-and-places"],
)
def test_cost_grows_in_step_with_the_length_of_the_text(unit):
    small = seconds_for(unit, SMALL_REPEATS)
    large = seconds_for(unit, LARGE_REPEATS)
    assert large < MAX_SLOWDOWN * max(small, 0.02)


def test_many_places_far_from_the_referral_verbs_stay_fast():
    def seconds(repeats):
        started = time.monotonic()
        ex("पीएचसी " * repeats + "x " * 10 + "भेजा " * repeats, "antenatal")
        return time.monotonic() - started

    assert seconds(6000) < MAX_SLOWDOWN * max(seconds(750), 0.02)


# --- a standalone सौ ----------------------------------------------------------------------------


@pytest.mark.parametrize("text", ["सौ दो दिन बाद", "सौ पाँच दिन बाद", "सौ दो हफ्ते बाद"])
def test_a_bare_hundred_does_not_swallow_the_count_of_the_next_phrase(text):
    span = number_at(text)
    assert span is not None and span.value == 100 and span.end_tok == 1


@pytest.mark.parametrize("text,value", [("सौ बीस", 120), ("सौ बीस बटा", 120), ("सौ पाँच", 105)])
def test_a_bare_hundred_still_takes_a_tail_that_is_not_a_count(text, value):
    span = number_at(text)
    assert span is not None and span.value == value


def test_diastolic_hundred_then_days():
    record = ex("बीपी एक सौ साठ बटा सौ पाँच दिन बाद फिर आना", "antenatal")
    assert (record.bp.value.sys, record.bp.value.dia) == (160, 100)
    assert record.follow_up_date.value == date(2026, 12, 3)


# --- haemoglobin --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "हीमोग्लोबिन 15 दिन बाद",
        "हीमोग्लोबिन तीन दिन बाद देखेंगे",
        "हीमोग्लोबिन की जाँच दस दिन बाद करेंगे",
        "हीमोग्लोबिन कम है 12 हफ्ते का गर्भ",
        "हीमोग्लोबिन की जाँच दो महीने में",
    ],
)
def test_hb_is_never_taken_from_a_duration_or_schedule(text):
    assert ex(text, "antenatal").hb_g_dl.value is None


def test_hb_keeps_the_number_a_later_cue_needs():
    record = ex("हीमोग्लोबिन नहीं वजन 65 किलो", "antenatal")
    assert record.hb_g_dl.value is None
    assert record.weight_kg.value == 65.0


def test_hb_twenty_is_plausible_and_twenty_one_is_not():
    assert ex("हीमोग्लोबिन 20", "antenatal").hb_g_dl.value == 20.0
    assert ex("हीमोग्लोबिन 21", "antenatal").hb_g_dl.value is None


def test_a_hb_that_is_just_out_of_range_next_to_the_cue_is_uncertain_not_silent():
    field = ex("हीमोग्लोबिन पचास", "antenatal").hb_g_dl
    assert field.value is None and field.uncertain is True


# --- a duration with से is not an age -----------------------------------------------------------


def test_a_gestation_duration_with_se_is_not_the_gestation():
    assert ex("गर्भ में बच्चा दो हफ्ते से नहीं हिल रहा", "antenatal").gestation_weeks.value is None


def test_a_month_duration_does_not_beat_the_real_gestation_months():
    record = ex("तीन महीने से उल्टी है गर्भ आठ महीने का", "antenatal")
    assert record.gestation_weeks.value == 35


def test_age_phrase_with_ka_still_counts_after_a_duration():
    assert ex("दो दिन से बुखार है बच्चा सात दिन का है", "newborn").baby_age_days.value == 7


def test_child_months_with_ki_still_count():
    assert ex("बच्ची दस महीने की है दो दिन से खाँसी है", "child").child_age_months.value == 10


# --- decimal words ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text,value",
    [
        ("3 दशमलव 5", 3.5),
        ("10 पॉइंट पाँच", 10.5),
        ("9 दशमलव 5", 9.5),
        ("तीन दशमलव 5", 3.5),
        ("8 पॉइंट 2 5", 8.25),
        ("3.5 दशमलव 5", 3.5),
    ],
)
def test_a_decimal_word_joins_the_digits_after_it(text, value):
    span = number_at(text)
    assert span is not None and span.value == pytest.approx(value)


def test_a_decimal_word_without_digits_after_it_changes_nothing():
    span = number_at("3 दशमलव किलो")
    assert span is not None and span.value == 3 and span.end_tok == 1


# --- past-tense referral and follow-up -----------------------------------------------------------


@pytest.mark.parametrize(
    "text,field",
    [
        ("तीन दिन पहले पीएचसी भेजा था", "referral_date"),
        ("पिछले मंगलवार पीएचसी भेजा", "referral_date"),
        ("कल पीएचसी भेजी गई", "referral_date"),
        ("कल फॉलो अप हो चुका", "follow_up_date"),
        ("कल फिर आना था", "follow_up_date"),
    ],
)
def test_a_past_sentence_never_gives_a_forward_date(text, field):
    fld = getattr(ex(text, "antenatal"), field)
    assert fld.value is None and fld.uncertain is True


@pytest.mark.parametrize(
    "text,field,expected",
    [
        ("बुधवार को पीएचसी भेजा", "referral_date", date(2026, 12, 2)),
        ("कल पीएचसी भेजना है", "referral_date", date(2026, 11, 29)),
        ("कल पीएचसी भेजा जाएगा", "referral_date", date(2026, 11, 29)),
        ("फॉलो अप कल होगा", "follow_up_date", date(2026, 11, 29)),
        ("कल था बुखार अब ठीक है तीन दिन बाद फॉलो अप", "follow_up_date", date(2026, 12, 1)),
    ],
)
def test_a_future_sentence_keeps_its_forward_date(text, field, expected):
    assert getattr(ex(text, "antenatal"), field).value == expected


# --- thousands commas ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw,clean",
    [
        ("2,500 ग्राम", "2500 ग्राम"),
        ("1,25,000", "125000"),
        ("12,345,678", "12345678"),
        ("वज़न 3,5 किलो", "वज़न 3.5 किलो"),
        ("बीपी 120,80", "बीपी 120 80"),
        ("1,2,3", "1 2 3"),
        ("x,500", "x 500"),
    ],
)
def test_normalize_reads_thousands_commas(raw, clean):
    assert normalize(raw) == clean
    assert normalize(normalize(raw)) == normalize(raw)


def test_a_typed_weight_with_a_thousands_comma_is_read_in_grams():
    assert ex("वज़न 2,500 ग्राम", "newborn").weight_kg.value == 2.5


# --- the iron tablets ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text,expected",
    [
        ("आयरन की गोलियाँ दीं, बुखार नहीं है", True),
        ("आयरन की गोलियाँ दीं खून नहीं आ रहा", True),
        ("आयरन की गोली दी बुखार नहीं है", True),
        ("आयरन की गोली बिना नागा खाती है", True),
        ("आयरन की गोली नियमित खाती है", True),
        ("आयरन की गोली ना दी", False),
        ("आयरन की गोलियाँ नहीं दीं", False),
        ("आयरन की गोली नहीं दी बुखार भी नहीं है", False),
        ("आयरन की गोली न खाई", False),
        ("आयरन की गोलियाँ नहीं", False),
        ("आयरन की गोलियाँ बिना दिए", False),
    ],
)
def test_ifa_given_follows_only_the_words_about_the_iron_tablets(text, expected):
    field = ex(text, "antenatal").ifa_given
    assert field.value is expected and field.uncertain is False


@pytest.mark.parametrize(
    "text",
    ["आयरन की गोली खत्म हो गई", "आयरन की गोली बुखार नहीं है", "आयरन की गोलियाँ"],
)
def test_an_unclear_iron_report_is_uncertain_not_a_certain_value(text):
    field = ex(text, "antenatal").ifa_given
    assert field.value is None and field.uncertain is True


def test_iron_tablet_reply_with_a_negated_symptom_stays_given():
    record = ex("एएनसी जाँच", "antenatal")
    command = interpret_reply("आयरन की गोलियाँ दीं, बुखार नहीं है", record, allow_confirm=True)
    assert command.kind is CommandKind.PATCH
    assert command.changed == {"ifa_given": True}
