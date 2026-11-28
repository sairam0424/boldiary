"""G3 fixes for blood pressure forms, units, relative dates and number spellings."""

from datetime import date

import pytest
from app.domain.confirm import CommandKind, interpret_reply
from app.domain.extract import extract, verify_quotes
from app.domain.normalize import normalize, tokenize
from app.domain.numerals import find_numbers, parse_number
from app.domain.readback import build_readback
from tests.support.clock import NOW

HIGH = "ANC_HIGH_BP"


def ex(text, vt="antenatal"):
    return extract(text, NOW, vt)


def codes(record):
    return {f.code for f in record.danger_signs}


def bp_of(record):
    value = record.bp.value
    return None if value is None else (value.sys, value.dia)


def number_of(text):
    return parse_number(tokenize(normalize(text)), 0)


# --- blood pressure: readings, cues, words ------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "बीपी था 120/80 अब 160/110 है",
        "बीपी 120/80 नहीं 160/110",
        "बीपी एक सौ बीस बटा अस्सी था अब एक सौ साठ बटा एक सौ दस है",
        "पिछली बार बीपी 110 बटा 70 था आज बीपी 160 बटा 110 है",
        "बीपी नॉर्मल था 110 बटा 70 लेकिन आज बीपी 160 बटा 110 है",
    ],
)
def test_the_last_complete_reading_is_the_current_one(text):
    record = ex(text)
    assert bp_of(record) == (160, 110)
    assert record.bp.uncertain is True
    assert HIGH in codes(record)
    assert verify_quotes(record) == []


def test_an_earlier_high_reading_still_raises_the_check():
    record = ex("बीपी 160/110 था अब 120/80 है")
    assert bp_of(record) == (120, 80)
    assert HIGH in codes(record)


def test_two_normal_readings_stay_unflagged():
    record = ex("पिछली बार बीपी 120 बटा 80 आज बीपी 118 बटा 78 है")
    assert bp_of(record) == (118, 78)
    assert codes(record) == set()


@pytest.mark.parametrize(
    "text,weight,gestation",
    [
        ("बीपी नहीं लिया वजन 65 किलो गर्भ 28 हफ्ते", 65.0, 28),
        ("बीपी नहीं लिया वजन 65 किलो है", 65.0, None),
        ("बीपी 160 वजन 65 किलो गर्भ 28 हफ्ते", 65.0, 28),
    ],
)
def test_a_bp_cue_with_no_reading_does_not_absorb_the_next_numbers(text, weight, gestation):
    record = ex(text)
    assert record.weight_kg.value == weight
    assert record.gestation_weeks.value == gestation
    assert verify_quotes(record) == []


def test_a_bp_that_was_not_taken_is_empty_and_flags_nothing():
    record = ex("बीपी नहीं लिया वजन 65 किलो गर्भ 28 हफ्ते")
    assert record.bp.value is None
    assert codes(record) == set()


@pytest.mark.parametrize(
    "text",
    [
        "ब्लड प्रेशर 160/110",
        "ब्लड प्रेशर एक सौ साठ बटा एक सौ दस",
        "बीपी ऊपर का एक सौ साठ नीचे का एक सौ दस",
        "बीपी ऊपर वाला 160 नीचे वाला 110",
        "ऊपर का बीपी एक सौ साठ नीचे का एक सौ दस",
    ],
)
def test_common_bp_wordings_are_read_with_the_check(text):
    record = ex(text)
    assert bp_of(record) == (160, 110)
    assert HIGH in codes(record)


def test_upar_between_two_numbers_is_still_a_connector():
    assert bp_of(ex("बीपी एक सौ बीस ऊपर अस्सी")) == (120, 80)


def test_adjacent_numbers_without_a_connector_leave_the_weight_alone():
    record = ex("बीपी एक सौ बीस अस्सी वजन 65 किलो")
    assert bp_of(record) == (120, 80)
    assert record.bp.uncertain is True
    assert record.weight_kg.value == 65.0


@pytest.mark.parametrize(
    "text",
    [
        "बीपी एक सौ साठ बटा",
        "बीपी एक सौ साठ",
        "BP 160",
        "बीपी एक सौ पचास आया",
        "बीपी एक सौ साठ बटा नौ",
        "बीपी नब्बे बटा एक सौ साठ",
    ],
)
def test_a_heard_high_systolic_without_a_usable_diastolic_raises_the_check(text):
    record = ex(text)
    assert record.bp.value is None and record.bp.uncertain is True
    assert HIGH in codes(record)
    assert verify_quotes(record) == []


def test_the_readback_mentions_the_check_when_only_the_systolic_was_heard():
    record = ex("बीपी एक सौ साठ बटा")
    assert "ऊँचा बीपी" in build_readback(record, date(2026, 11, 28)).text


@pytest.mark.parametrize(
    "text",
    ["बीपी एक सौ बीस बटा", "बीपी 120", "बीपी अस्सी बटा एक सौ बीस", "बीपी नॉर्मल है", "बीपी"],
)
def test_a_normal_or_missing_systolic_raises_no_check(text):
    assert codes(ex(text)) == set()


@pytest.mark.parametrize("text", ["बीपी हाई है", "बीपी ज़्यादा है", "ब्लड प्रेशर बढ़ा हुआ है"])
def test_bp_said_to_be_high_is_a_check_and_never_a_value(text):
    record = ex(text)
    assert record.bp.value is None and record.bp.uncertain is True
    assert HIGH in codes(record)
    assert verify_quotes(record) == []


def test_a_negated_high_bp_raises_nothing():
    record = ex("बीपी हाई नहीं है")
    assert codes(record) == set()


def test_bp_said_to_be_high_is_an_antenatal_check_only():
    assert HIGH not in codes(ex("बीपी हाई है", "newborn"))


def test_a_blood_pressure_correction_in_a_reply_is_read():
    previous = ex("एएनसी जाँच")
    command = interpret_reply("नहीं ब्लड प्रेशर एक सौ तीस बटा अस्सी", previous, allow_confirm=True)
    assert command.kind is CommandKind.PATCH
    assert command.changed["bp"].sys == 130 and command.changed["bp"].dia == 80


# --- number spellings ----------------------------------------------------------------------------

SPELLINGS = [
    ("तैतीस", 33), ("चौतीस", 34), ("पैतीस", 35), ("सैतीस", 37), ("तैतालीस", 43),
    ("पैतालीस", 45), ("सैतालीस", 47), ("चौसठ", 64), ("पैसठ", 65), ("छासठ", 66),
    ("सरसठ", 67), ("अठसठ", 68), ("तिहतर", 73), ("चौहतर", 74), ("पचहतर", 75),
    ("छिहतर", 76), ("सतहतर", 77), ("अठहतर", 78), ("अट्ठारह", 18), ("निन्नानवे", 99),
    ("पंचानवे", 95), ("दश", 10),
]  # fmt: skip


@pytest.mark.parametrize("word,value", SPELLINGS)
def test_common_spellings_of_the_small_numbers_are_numbers(word, value):
    span = number_of(word)
    assert span is not None and span.value == value and not span.uncertain


@pytest.mark.parametrize(
    "text,sys,dia",
    [
        ("बीपी एक सौ चालीस बटा चौसठ", 140, 64),
        ("बीपी एक सौ बीस बटा पैसठ", 120, 65),
        ("बीपी एक सौ पैतालीस नब्बे", 145, 90),
        ("बीपी एक सौ पैतालीस बटा नब्बे", 145, 90),
    ],
)
def test_bp_with_nasal_less_number_words(text, sys, dia):
    assert bp_of(ex(text)) == (sys, dia)


def test_the_check_for_a_nasal_less_high_bp_fires():
    assert HIGH in codes(ex("बीपी एक सौ चालीस बटा चौसठ"))


def test_a_child_weight_with_a_variant_spelling_is_read():
    assert ex("वजन अट्ठारह किलो", "child").weight_kg.value == 18.0


def test_so_after_a_number_is_sleep_and_never_a_hundred():
    assert number_of("नब्बे सो").value == 90
    record = ex("बीपी एक सौ बीस बटा नब्बे सो गई")
    assert bp_of(record) == (120, 90)
    assert HIGH in codes(record)


def test_sau_after_a_number_still_multiplies():
    assert [n.value for n in find_numbers(tokenize(normalize("दो सौ पचास")))] == [250]


# --- units ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text,value,unit",
    [
        ("तापमान 37.5", 37.5, "C"),
        ("तापमान 37.5°C", 37.5, "C"),
        ("तापमान 37.5 °C", 37.5, "C"),
        ("तापमान 98.6 F", 98.6, "F"),
        ("तापमान 98.6 फ़ारेनहाइट", 98.6, "F"),
        ("तापमान सैंतीस पॉइंट पाँच है", 37.5, "C"),
        ("तापमान 38 डिग्री सेल्सियस", 38.0, "C"),
        ("100 डिग्री", 100.0, "F"),
    ],
)
def test_temperature_with_a_unit_variant_is_read(text, value, unit):
    temp = ex(text, "newborn").temperature
    assert temp.value is not None
    assert (temp.value.value, temp.value.unit) == (value, unit)
    assert verify_quotes(ex(text, "newborn")) == []


@pytest.mark.parametrize("text", ["तापमान 25", "तापमान 37.5 F", "तापमान 98.6 °C"])
def test_a_temperature_that_does_not_fit_its_unit_is_uncertain_not_dropped(text):
    temp = ex(text, "newborn").temperature
    assert temp.value is None and temp.uncertain is True and temp.source_quote is not None


def test_a_temperature_cue_without_a_number_leaves_the_numbers_alone():
    record = ex("तापमान नहीं लिया वजन 65 किलो")
    assert record.temperature.value is None
    assert record.weight_kg.value == 65.0


@pytest.mark.parametrize(
    "text,vt,kilos",
    [
        ("वजन 65 किलोग्राम", "antenatal", 65.0),
        ("वजन 65 kgs", "antenatal", 65.0),
        ("वजन 65 kilo", "antenatal", 65.0),
        ("वजन 3200 gm", "newborn", 3.2),
        ("वजन 3200 ग्राम", "newborn", 3.2),
        ("वजन 3200 grams", "newborn", 3.2),
    ],
)
def test_weight_unit_variants_are_read(text, vt, kilos):
    record = ex(text, vt)
    assert record.weight_kg.value == pytest.approx(kilos)
    assert record.weight_kg.uncertain is False


@pytest.mark.parametrize(
    "text,vt,kilos", [("वजन 65", "antenatal", 65.0), ("वजन 3200", "newborn", 3.2)]
)
def test_a_weight_with_no_unit_is_kept_but_uncertain(text, vt, kilos):
    record = ex(text, vt)
    assert record.weight_kg.value == pytest.approx(kilos)
    assert record.weight_kg.uncertain is True


def test_a_weight_cue_with_a_duration_is_not_a_weight():
    assert ex("वजन दो दिन से कम है", "newborn").weight_kg.value is None


# --- relative dates (NOW is Saturday 28 Nov 2026, 14:30 IST) -----------------------------------


@pytest.mark.parametrize(
    "text,want",
    [
        ("तीन दिन में फिर आना", date(2026, 12, 1)),
        ("तीन दिन के बाद फिर आना", date(2026, 12, 1)),
        ("सात दिनों बाद फिर आना", date(2026, 12, 5)),
        ("दो हफ्तों बाद फिर आना", date(2026, 12, 12)),
        ("अगले हफ्ते शुक्रवार फॉलो अप", date(2026, 12, 4)),
        ("अगले सोमवार फॉलो अप", date(2026, 11, 30)),
        ("कल फॉलो अप", date(2026, 11, 29)),
        ("परसों फॉलो अप", date(2026, 11, 30)),
    ],
)
def test_follow_up_dates_resolve_forward_from_the_clock(text, want):
    fld = ex(text).follow_up_date
    assert fld.value == want and fld.uncertain is False


@pytest.mark.parametrize(
    "text",
    [
        "अगले हफ्ते फॉलो अप",
        "दो तीन दिन बाद फिर आना",
        "अगले महीने फॉलो अप",
        "पिछले मंगलवार फॉलो अप",
    ],
)
def test_a_follow_up_phrase_that_cannot_be_placed_is_null_and_uncertain(text):
    fld = ex(text).follow_up_date
    assert fld.value is None and fld.uncertain is True and fld.source_quote is not None


def test_a_visit_said_to_be_last_week_is_not_saved_as_today():
    record = ex("पिछले हफ्ते विजिट की थी")
    assert record.visit_date.value is None and record.visit_date.uncertain is True
    assert record.visit_date.origin != "default"


def test_last_tuesday_for_a_visit_is_a_date():
    assert ex("पिछले मंगलवार विजिट की थी").visit_date.value == date(2026, 11, 24)


def test_a_duration_with_no_follow_up_cue_makes_no_date():
    assert ex("तीन दिन में बुखार उतर गया").follow_up_date.value is None
