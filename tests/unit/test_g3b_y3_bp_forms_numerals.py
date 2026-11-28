"""G3b Y3: blood pressure written with a comma, a misheard connector, सो for सौ, other cues.

Round 2 of the review found that the first fix round broke the neighbours of the sentence it fixed.
These tests are written for the class of each defect, with controls that must not change.
"""

import pytest
from app.domain.extract import extract
from app.domain.normalize import normalize
from tests.support.clock import NOW

HIGH = "ANC_HIGH_BP"


def ex(text, visit_type="antenatal"):
    return extract(text, NOW, visit_type)


def pair_of(record):
    value = record.bp.value
    return None if value is None else (value.sys, value.dia)


def checks(record):
    return {flag.code for flag in record.danger_signs}


# --- 2 and 15: a comma between two blood pressure numbers is not a thousands group ---------------


@pytest.mark.parametrize(
    "text,pair",
    [
        ("बीपी 160,110 है", (160, 110)),
        ("बीपी 140,100", (140, 100)),
        ("बीपी 150,100", (150, 100)),
        ("बीपी 120,100", (120, 100)),
        ("बीपी 140,110", (140, 110)),
        ("बीपी 130,100", (130, 100)),
        ("BP 140,100 PHC refer किया", (140, 100)),
        ("बीपी १६०,११० है", (160, 110)),
        ("ब्लड प्रेशर 170,120 है", (170, 120)),
        ("आज बीपी 180,110 लिया", (180, 110)),
    ],
)
def test_a_comma_joined_pair_after_the_cue_is_a_reading_with_the_check(text, pair):
    record = ex(text)
    assert pair_of(record) == pair
    assert record.bp.uncertain is True
    assert HIGH in checks(record)


@pytest.mark.parametrize(
    "text,pair",
    [("बीपी 130,90", (130, 90)), ("बीपी 120,80", (120, 80)), ("बीपी 160, 110 है", (160, 110))],
)
def test_the_comma_pairs_that_always_read_keep_reading(text, pair):
    assert pair_of(ex(text)) == pair


@pytest.mark.parametrize(
    "text,grams",
    [
        ("वज़न 2,500 ग्राम", 2.5),
        ("वज़न 3,200 ग्राम", 3.2),
        ("बीपी 120 वज़न 2,500 ग्राम", 2.5),
        ("वज़न 2,500 ग्राम बीपी 130,100", 2.5),
    ],
)
def test_a_grouped_quantity_stays_one_number(text, grams):
    assert ex(text, "newborn").weight_kg.value == grams


def test_grouped_numbers_outside_a_pressure_stay_joined():
    assert normalize("1,25,000") == "125000"
    assert normalize("12,345,678") == "12345678"
    assert normalize("रकम 160,110 रुपये") == "रकम 160110 रुपये"
    assert normalize("बीपी 120,80") == "बीपी 120 80"


# --- 3: any one misheard connector between the two numbers still gives an uncertain reading ------


@pytest.mark.parametrize(
    "text,pair",
    [
        ("बीपी 130 बट 100", (130, 100)),
        ("बीपी एक सौ तीस बट्टा सौ", (130, 100)),
        ("बीपी 120 बाटे 100", (120, 100)),
        ("बीपी 130 बता 100", (130, 100)),
        ("बीपी 150 बटी 100", (150, 100)),
        ("बीपी 160 पटा 110", (160, 110)),
        ("बीपी 140 पाटा 90", (140, 90)),
        ("बीपी 130 बाटी 100", (130, 100)),
        ("बीपी एक सौ तीस बाद सौ", (130, 100)),
        ("बीपी एक सौ साठ बाद एक सौ", (160, 100)),
        ("बीपी 130 झूठा 100", (130, 100)),
        ("बीपी एक सौ तीस ज़ाटा एक सौ", (130, 100)),
    ],
)
def test_a_misheard_connector_reads_an_uncertain_pair(text, pair):
    record = ex(text)
    assert pair_of(record) == pair
    assert record.bp.uncertain is True
    assert HIGH in checks(record)


@pytest.mark.parametrize(
    "word", ["और", "फिर", "में", "से", "तक", "का", "की", "के", "को", "पर", "या", "तो", "भी", "ही", "है"]
)
def test_a_real_function_word_between_two_numbers_is_not_a_connector(word):
    assert pair_of(ex(f"बीपी 130 {word} 100")) is None


def test_the_correctly_heard_connector_stays_certain():
    record = ex("बीपी 130 बटा 100")
    assert (pair_of(record), record.bp.uncertain) == ((130, 100), False)


def test_a_count_after_the_pressure_is_not_taken_as_its_second_number():
    record = ex("बीपी 130 बहुत 2 दिन बाद आना")
    assert pair_of(record) is None


# --- 14: सो is another spelling of सौ, except as the verb after a finished number ----------------


@pytest.mark.parametrize(
    "text,pair",
    [
        ("बीपी एक सो साठ बटा एक सो दस", (160, 110)),
        ("बीपी एक सो पचास बटा एक सो", (150, 100)),
        ("बीपी एक सो बीस बटा अस्सी", (120, 80)),
        ("बीपी एक सो चालीस बटा नब्बे", (140, 90)),
        ("बीपी डेढ़ सो बटा सौ", (150, 100)),
        ("बीपी एक सो साठ बटा एक सो दस है", (160, 110)),
    ],
)
def test_so_for_a_hundred_reads_the_pair(text, pair):
    record = ex(text)
    assert pair_of(record) == pair
    assert (HIGH in checks(record)) is (pair[0] >= 140 or pair[1] >= 90)


def test_so_for_a_hundred_gives_the_temperature():
    temp = ex("तापमान एक सो एक डिग्री").temperature.value
    assert (temp.value, temp.unit) == (101.0, "F")


@pytest.mark.parametrize(
    "text,kg",
    [
        ("वज़न दो किलो सात सो ग्राम", 2.7),
        ("वज़न तीन किलो पाँच सो ग्राम", 3.5),
        ("वज़न दो किलो सात सौ ग्राम", 2.7),
        ("वज़न तीन किलो दो सो ग्राम", 3.2),
    ],
)
def test_so_for_a_hundred_gives_the_weight(text, kg):
    record = ex(text, "newborn")
    assert record.weight_kg.value == kg
    assert record.weight_kg.uncertain is False


@pytest.mark.parametrize(
    "text",
    [
        "बीपी एक सौ बीस बटा नब्बे सो गई",
        "बीपी एक सौ बीस बटा नब्बे सो गया",
        "बीपी एक सौ बीस बटा नब्बे सो गयी",
        "बीपी 120 बटा 90 सो गई",
    ],
)
def test_so_as_the_verb_after_a_finished_number_stays_a_verb(text):
    assert pair_of(ex(text)) == (120, 90)


@pytest.mark.parametrize("text", ["बीपी एक सौ बीस बटा बारह सो गई", "बीपी एक सौ बीस बटा सात सो गई"])
def test_so_with_a_verb_after_it_is_never_a_hundred(text):
    record = ex(text)
    assert record.bp.value is None or record.bp.value.dia < 100


# --- 8: more cues, and a reading said before the cue ---------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "ब्लड प्रेसर 160 बटा 110 है",
        "रक्तचाप 160 बटा 110 है",
        "ब्लडप्रेसर 160 बटा 110 है",
        "ब्लड प्रेशर 160 बटा 110 है",
        "ब्लड प्रेसर एक सौ साठ बटा एक सौ दस",
        "रक्तचाप एक सौ साठ बटा एक सौ दस है",
    ],
)
def test_other_spellings_of_the_cue_read_the_pair(text):
    record = ex(text)
    assert pair_of(record) == (160, 110)
    assert HIGH in checks(record)


@pytest.mark.parametrize(
    "text,pair",
    [
        ("160 बटा 110 बीपी है", (160, 110)),
        ("एक सौ साठ बटा एक सौ दस है बीपी", (160, 110)),
        ("120 बटा 80 बीपी है", (120, 80)),
        ("आज एक सौ बीस बटा अस्सी बीपी था", (120, 80)),
        ("160 बटा 110 ब्लड प्रेसर है", (160, 110)),
        ("160 बटा 110 रक्तचाप है", (160, 110)),
        ("160/110 बीपी है", (160, 110)),
        ("एक सौ पचास बटा सौ बीपी", (150, 100)),
    ],
)
def test_a_reading_said_before_the_cue_is_read(text, pair):
    record = ex(text)
    assert pair_of(record) == pair
    assert (HIGH in checks(record)) is (pair[0] >= 140 or pair[1] >= 90)


def test_an_unplaceable_pair_before_the_cue_is_kept_uncertain_with_the_check():
    record = ex("300 बटा 250 बीपी है")
    assert record.bp.value is None
    assert record.bp.uncertain is True
    assert HIGH in checks(record)


@pytest.mark.parametrize(
    "text",
    [
        "160 बटा 110 वज़न 60 किलो",
        "लक्ष्मी देवी 120 बटा 80",
        "वज़न 65 किलो बीपी नहीं लिया",
        "बीपी नहीं लिया वज़न 65 किलो",
        "दो दिन से बीपी नहीं लिया",
    ],
)
def test_without_a_cue_next_to_the_numbers_no_reading_is_invented(text):
    assert pair_of(ex(text)) is None
