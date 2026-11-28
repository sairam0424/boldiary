"""G3c lane Y5: blood pressure edge cases, each written as the rule of its class.

* 1: a count noun after the second number of a plausible pair that follows a cue does not cancel
  the pair ("बीपी 130 95 टीका लगवाया"), while a count noun after a lone number still does.
* 2: hesitation fillers beside a misheard connector are skipped, a real function word still ends it.
* 3: the number right after an Hb, temperature or weight cue is that cue's, not a BP number.
* 8: a typed comma pair is a reading when a cue stands in the same short sentence, a quantity is not.
* 5: a pair joined by a connector is an uncertain reading although its cue was misheard or missing.
"""

import pytest
from app.domain.extract import extract, verify_quotes
from app.domain.normalize import normalize
from tests.support.clock import NOW

HIGH = "ANC_HIGH_BP"


def ex(text, vt="antenatal"):
    return extract(text, NOW, vt)


def pair_of(record):
    value = record.bp.value
    return None if value is None else (value.sys, value.dia)


def checks(record):
    return {flag.code for flag in record.danger_signs if flag.level == "check"}


COUNT_NOUNS = [
    "गोली", "गोलियाँ", "टीका", "टीके", "इंजेक्शन", "खुराक", "डोज़", "टैबलेट", "कैप्सूल", "शीशी",
    "बोतल", "पैकेट", "चम्मच", "गिलास", "रुपये", "रु", "पैसे", "रोज़", "दफा", "बारी", "तारीख",
    "बजे", "घंटे", "मिनट", "सेकंड", "कदम",
]  # fmt: skip

# --- 1: a count noun after the second number of a plausible cued pair -----------------------------

FORMS_1 = [
    ("बीपी 130 95 {n} लगवाया", (130, 95), True),
    ("बीपी 128, 96 {n} दी खून निकल रहा है", (128, 96), True),
    ("बीपी 130 बता 95 {n} दी", (130, 95), True),
    ("बीपी 130 बट 95 {n} दी", (130, 95), True),
    ("बीपी एक सौ बीस अस्सी {n} लगवाया", (120, 80), False),
    ("बीपी 120 80 {n} दी", (120, 80), False),
]


@pytest.mark.parametrize("noun", COUNT_NOUNS)
@pytest.mark.parametrize("template,pair,high", FORMS_1)
def test_a_count_noun_after_the_second_number_does_not_cancel_the_pair(noun, template, pair, high):
    record = ex(template.format(n=noun))
    assert pair_of(record) == pair
    assert record.bp.uncertain is True
    assert (HIGH in checks(record)) is high
    assert verify_quotes(record) == []


@pytest.mark.parametrize(
    "text",
    [
        "बीपी ली, 5 गोली",
        "बीपी 130 5 गोली दी",
        "बीपी 130 सात दिन बाद आना",
        "बीपी 130 95 दिन बाद आना",
        "बीपी 130 95 बार",
        "बीपी 130 2 टीका लगवाया",
    ],
)
def test_a_count_noun_after_a_lone_number_or_a_duration_still_cancels(text):
    record = ex(text)
    assert pair_of(record) is None


# --- 2: hesitation fillers beside a misheard connector ---------------------------------------------

FILLERS = ["अं", "जी", "हाँ", "मतलब", "देखिए", "तो", "है", "और", "भी", "अभी", "ठीक"]
CONNECTORS = ["बता", "बट", "बटे", "बाटा"]


@pytest.mark.parametrize("connector", CONNECTORS)
@pytest.mark.parametrize("filler", FILLERS)
@pytest.mark.parametrize("template", ["बीपी 130 {f} {c} 100", "बीपी 130 {c} {f} 100"])
def test_a_filler_on_either_side_of_a_misheard_connector_is_skipped(template, filler, connector):
    record = ex(template.format(f=filler, c=connector))
    assert pair_of(record) == (130, 100)
    assert record.bp.uncertain is True
    assert HIGH in checks(record)


@pytest.mark.parametrize(
    "text,pair",
    [
        ("बीपी 130 जी बता 100", (130, 100)),
        ("बीपी 130 बट अं 100", (130, 100)),
        ("बीपी 130 अं बता 100", (130, 100)),
        ("बीपी 130 अं जी बता 100", (130, 100)),
        ("बीपी 130 बता अं जी 100", (130, 100)),
        ("बीपी 130 अं बता जी 100", (130, 100)),
        ("बीपी एक सौ पचास देखिए बता सौ तेज सिरदर्द है", (150, 100)),
        ("बीपी एक सौ पचास बता देखिए सौ तेज सिरदर्द है", (150, 100)),
        ("बीपी 150 अं बटा अं 100", (150, 100)),
    ],
)
def test_the_listed_filler_sentences_read_the_pair(text, pair):
    record = ex(text)
    assert pair_of(record) == pair
    assert record.bp.uncertain is True
    assert HIGH in checks(record)
    assert verify_quotes(record) == []


@pytest.mark.parametrize(
    "text",
    [
        "बीपी एक सौ पचास और सौ है",
        "बीपी एक सौ पचास फिर सौ है",
        "बीपी 130 और फिर में 100",
        "बीपी 130 और बाद में 100",
        "बीपी 130 है फिर 100",
        "बीपी 130 और भी 100",
        "बीपी 130 तो है 100",
        "बीपी 130 अं जी हाँ मतलब देखिए बता 100",
        "बीपी 130 और 100 किलो",
        "बीपी 130 बता अं 100 किलो",
    ],
)
def test_a_real_function_word_or_a_connectorless_filler_run_still_ends_the_reading(text):
    assert pair_of(ex(text)) is None


# --- 3: the number after an Hb, temperature or weight cue is that cue's ----------------------------


@pytest.mark.parametrize(
    "text,hb",
    [
        ("हीमोग्लोबिन 10 130 बता 90 बीपी है", 10.0),
        ("hb 10.2 124 बाटा 100 बीपी", 10.2),
        ("हीमोग्लोबिन 10 124 बाटा 100 बीपी", 10.0),
        ("हीमोग्लोबिन 9 140 बटे 90 बीपी", 9.0),
        ("हीमोग्लोबिन 11 130 बट 90 बीपी", 11.0),
        ("हीमोग्लोबिन 10 130 बटा 90 बीपी", 10.0),
        ("हीमोग्लोबिन 10 130 90 बीपी", 10.0),
        ("हीमोग्लोबिन 10 130 बता अं 90 बीपी", 10.0),
    ],
)
def test_the_hb_number_survives_and_the_pair_after_it_is_the_bp(text, hb):
    record = ex(text)
    assert record.hb_g_dl.value == hb
    value = pair_of(record)
    assert value is None or value[0] >= 124
    assert "10 130" not in (record.bp.source_quote or "")
    assert verify_quotes(record) == []


@pytest.mark.parametrize(
    "text,pair,uncertain",
    [
        ("हीमोग्लोबिन 10 130 बता 90 बीपी है", (130, 90), True),
        ("हीमोग्लोबिन 10 124 बाटा 100 बीपी", (124, 100), True),
        ("हीमोग्लोबिन 10 130 बटा 90 बीपी", (130, 90), False),
    ],
)
def test_the_reading_said_before_the_cue_is_read_after_the_hb_number(text, pair, uncertain):
    record = ex(text)
    assert pair_of(record) == pair
    assert record.bp.uncertain is uncertain


@pytest.mark.parametrize(
    "text,celsius",
    [
        ("तापमान 38 130 बता 90 बीपी", 38.0),
        ("तापमान 39 124 बाटा 100 बीपी", 39.0),
        ("तापमान 38 130 बटा 90 बीपी", 38.0),
    ],
)
def test_the_temperature_number_survives_and_the_pair_after_it_is_the_bp(text, celsius):
    record = ex(text)
    assert record.temperature.value is not None
    assert record.temperature.value.value == celsius
    assert "38 130" not in (record.bp.source_quote or "")
    assert pair_of(record) is not None


@pytest.mark.parametrize(
    "text",
    ["वजन 65 130 बता 90 बीपी", "वजन 65 130 बटा 90 बीपी", "वजन 65 किलो 130 बटा 90 बीपी"],
)
def test_the_weight_number_survives_and_the_pair_after_it_is_the_bp(text):
    record = ex(text)
    assert record.weight_kg.value == 65.0
    assert pair_of(record) == (130, 90)


@pytest.mark.parametrize(
    "text,pair",
    [
        ("130 बता 90 बीपी है", (130, 90)),
        ("130 बटा 90 बीपी है", (130, 90)),
        ("130 90 बीपी है", (130, 90)),
        ("हीमोग्लोबिन 10 है 130 90 बीपी", (130, 90)),
    ],
)
def test_a_pair_said_before_its_cue_is_still_read(text, pair):
    assert pair_of(ex(text)) == pair


# --- 8: a typed comma pair with the cue anywhere in the same short sentence ------------------------


@pytest.mark.parametrize(
    "text",
    [
        "बीपी की रीडिंग आज 160,110 है",
        "बीपी चेक किया तो 160,110 आया",
        "बीपी दो बार नापा 160,110",
        "बीपी आज सुबह की 160,110",
        "160,110 बीपी है",
        "आज सुबह 160,110 बीपी आया",
        "आशा ने आज सुबह की जाँच में बीपी लिया तो रीडिंग 160,110 है",
        "ब्लड प्रेशर की रीडिंग आज सुबह 160,110 है",
        "BP की रीडिंग आज 160,110 है",
        "बीपी की रीडिंग आज १६०,११० है",
        "बीपी 130, 95 आया",
        "आज रीडिंग 160,110 थी बीपी",
    ],
)
def test_a_comma_pair_with_the_cue_in_the_same_sentence_is_a_reading(text):
    record = ex(text)
    assert pair_of(record) is not None
    assert pair_of(record)[0] >= 130
    assert record.bp.uncertain is True
    assert HIGH in checks(record)
    assert verify_quotes(record) == []


@pytest.mark.parametrize(
    "text,pair",
    [
        ("बीपी की रीडिंग आज 160,110 है", (160, 110)),
        ("160,110 बीपी है", (160, 110)),
        ("बीपी आज सुबह की 160,110", (160, 110)),
        ("बीपी दो बार नापा 160,110", (160, 110)),
    ],
)
def test_the_comma_pair_value_is_the_pair(text, pair):
    assert pair_of(ex(text)) == pair


@pytest.mark.parametrize(
    "text",
    [
        "बीपी ठीक है। रकम 160,110 रुपये",
        "बीपी 120 वजन 2,500 ग्राम",
        "बीपी लिया 100,200",
        "बीपी लिया 500,100",
        "बीपी लिया 2,500 रुपये",
        "बीपी नहीं लिया, 120,100 गोली",
        "बीपी 160,110 रुपये",
    ],
)
def test_a_comma_pair_that_could_only_be_a_quantity_is_not_a_bp(text):
    record = ex(text)
    assert pair_of(record) is None
    assert HIGH not in checks(record)


@pytest.mark.parametrize(
    "text,grams",
    [("वज़न 2,500 ग्राम", 2.5), ("बीपी 120 वज़न 2,500 ग्राम", 2.5), ("वज़न 3,200 ग्राम", 3.2)],
)
def test_a_grouped_weight_stays_one_number(text, grams):
    assert ex(text, "newborn").weight_kg.value == grams


@pytest.mark.parametrize(
    "text,expected",
    [
        ("रकम 160,110 रुपये", "रकम 160110 रुपये"),
        ("बीपी ठीक है। रकम 160,110 रुपये", "बीपी ठीक है रकम 160110 रुपये"),
        ("वज़न 2,500 ग्राम", "वज़न 2500 ग्राम"),
        ("160,110 गोली", "160110 गोली"),
        ("बीपी 160,110 किलो", "बीपी 160110 किलो"),
    ],
)
def test_normalize_keeps_a_quantity_joined(text, expected):
    assert normalize(text) == expected


# --- 5: a connector pair with a misheard or missing cue is an uncertain reading --------------------


@pytest.mark.parametrize(
    "text,pair",
    [
        ("लक्ष्मी देवी की आज एएनसी जाँच की बीबी एक सौ साठ बटा सौ दस", (160, 110)),
        ("डीपी 160/110", (160, 110)),
        ("एक सौ साठ बटा सौ दस", (160, 110)),
        ("160/110", (160, 110)),
        ("पीपी 160/110 है", (160, 110)),
        ("लक्ष्मी देवी आज 160 बाई 110", (160, 110)),
        ("आज की रीडिंग 160 by 110 है", (160, 110)),
        ("बीबी 150 बटा 100 आया", (150, 100)),
        ("एक सौ साठ बता सौ दस है", (160, 110)),
        ("160 बटे 110", (160, 110)),
        ("सिर में दर्द है 170/120", (170, 120)),
    ],
)
def test_a_connector_pair_with_no_cue_is_an_uncertain_reading_with_the_check(text, pair):
    record = ex(text)
    assert pair_of(record) == pair
    assert record.bp.uncertain is True
    assert HIGH in checks(record)
    assert verify_quotes(record) == []


@pytest.mark.parametrize(
    "text",
    [
        "10/12",
        "10/12 को आना",
        "15 बटा 11 को",
        "28/11 को आना",
        "120/80 तारीख",
        "120/80 जनवरी",
        "130 बटा 90 नवंबर में आना",
        "130 बटा 90 रुपये",
        "वजन 65/40",
        "वजन 65 बटा 40 किलो",
        "100/80 ग्राम",
        "5/2 बजे",
        "सीता बाई 100 है",
        "2026/11/28",
        "बुखार 99/101",
    ],
)
def test_a_date_a_unit_or_an_implausible_pair_is_never_a_bp(text):
    record = ex(text)
    assert pair_of(record) is None
    assert HIGH not in checks(record)


@pytest.mark.parametrize(
    "text",
    ["बीपी 120/80", "बीपी 120 बटा 80", "बीपी 160/110", "बीपी एक सौ साठ बटा सौ दस"],
)
def test_a_cued_connector_pair_stays_certain(text):
    record = ex(text)
    assert record.bp.uncertain is False


def test_a_cued_pair_and_a_cueless_pair_are_two_readings_and_the_last_wins():
    record = ex("बीपी 120/80 था अब 170/120")
    assert pair_of(record) == (170, 120)
    assert record.bp.uncertain is True


def test_a_cueless_pair_in_a_non_antenatal_visit_has_no_check():
    record = ex("160/110", "child")
    assert pair_of(record) == (160, 110)
    assert HIGH not in checks(record)


# --- an equal or swapped pair whose smaller number is a high diastolic keeps the check -------------


@pytest.mark.parametrize(
    "text",
    [
        "बीपी 100 बटा 100",
        "बीपी एक सौ भी by एक सौ है",
        "बीपी 100 जी बता 100",
        "बीपी 95 बटा 100",
        "बीपी 120 बटा 120",
    ],
)
def test_an_equal_or_swapped_pair_with_a_high_diastolic_still_raises_the_check(text):
    record = ex(text)
    assert pair_of(record) is None
    assert HIGH in checks(record)


@pytest.mark.parametrize("text", ["बीपी 80 बटा 80", "बीपी 70 बटा 80", "बीपी 85 बटा 85"])
def test_an_equal_or_swapped_pair_with_a_normal_diastolic_raises_nothing(text):
    assert HIGH not in checks(ex(text))


# --- 5 and 8: what the cue-less rule leaves alone --------------------------------------------------


@pytest.mark.parametrize(
    "text",
    ["लक्ष्मी देवी 120 बटा 80", "120/80", "एक सौ बीस बटा अस्सी", "बीबी 118/76", "130 बटा 85"],
)
def test_a_normal_pair_with_no_cue_is_still_not_invented(text):
    record = ex(text)
    assert pair_of(record) is None
    assert HIGH not in checks(record)


def test_a_high_pair_right_before_another_cue_is_heard_with_no_value():
    record = ex("160 बटा 110 वज़न 60 किलो")
    assert pair_of(record) is None
    assert record.bp.uncertain is True
    assert record.weight_kg.value == 60.0
    assert HIGH in checks(record)


@pytest.mark.parametrize(
    "text",
    [
        "आज की रीडिंग 160,110 है",
        "160,110 आया",
        "आज 170,120 आया",
        "आज सुबह 150,100",
    ],
)
def test_a_comma_pair_with_no_cue_and_no_quantity_is_an_uncertain_reading(text):
    record = ex(text)
    assert pair_of(record) is not None
    assert record.bp.uncertain is True
    assert HIGH in checks(record)


@pytest.mark.parametrize(
    "text",
    ["रकम 160,110", "रुपये 160,110", "खर्च 150,100 हुआ", "वजन 160,110", "₹160,110", "160,110 रु"],
)
def test_a_comma_pair_that_a_quantity_word_claims_is_no_bp(text):
    record = ex(text)
    assert pair_of(record) is None
    assert HIGH not in checks(record)


def test_a_comma_pair_in_another_sentence_than_the_cue_is_still_read_with_the_check():
    record = ex("बीपी ठीक है। आज 170,120 आया")
    assert pair_of(record) == (170, 120)
    assert HIGH in checks(record)


@pytest.mark.parametrize(
    "text,pair",
    [
        ("अभी देखा , 101 डिग्री तापमान तो 128 बाई 56 बीपी", (128, 56)),
        ("तापमान तो 130 बाई 90 बीपी", (130, 90)),
        ("आयरन की गोली ली । 90 बटा 60 ब्लड प्रेशर", (90, 60)),
        ("आयरन की गोली 120 बटा 80 बीपी", (120, 80)),
        ("वजन अड़सठ किलो 146 बटा 60 है बीपी", (146, 60)),
        ("हीमोग्लोबिन दस 124 बाटा 100 बीपी", (124, 100)),
        ("फॉलो अप 140 बाई 70 है ब्लडप्रेशर", (140, 70)),
    ],
)
def test_only_the_number_right_after_another_cue_is_left_to_it(text, pair):
    assert pair_of(ex(text)) == pair


@pytest.mark.parametrize(
    "text,pair",
    [
        ("68 किलो वज़न 100 बाई 60 बीपी", (100, 60)),
        ("चार महीने का गर्भ एक सौ छियालीस बटा साठ है बीपी", (146, 60)),
        ("अड़तीस हफ्ते की गर्भावस्था १२४/९० है बीपी", (124, 90)),
        ("101 डिग्री तापमान तो 128 बाई 56 बीपी", (128, 56)),
        ("तीन किलो पाँच सौ ग्राम वज़न 108 बटा 76 रक्तचाप", (108, 76)),
        ("फॉलो अप गुरुवार एक सौ नब्बे ऊपर पचास बीपी", (190, 50)),
    ],
)
def test_a_cue_that_already_has_its_number_leaves_the_next_pair_to_the_bp(text, pair):
    assert pair_of(ex(text)) == pair


def test_a_filler_never_carries_the_pair_over_a_month_count():
    record = ex("बीपी है 120 बटा अभी तो 6 महीने की बच्ची", "child")
    assert pair_of(record) is None
    assert record.child_age_months.value == 6
    record = ex("ब्लड प्रैशर एक सौ चौवालीस / ठीक । ८ महीने की गर्भावस्था")
    assert record.gestation_weeks.value is not None
    assert "8" not in (record.bp.source_quote or "")


@pytest.mark.parametrize("text", ["बीपी अस्सी और बटा एक सौ बीस", "बीपी अस्सी अं बटा एक सौ बीस"])
def test_a_filler_never_turns_a_lone_high_diastolic_into_an_unreadable_pair(text):
    assert HIGH in checks(ex(text))


@pytest.mark.parametrize(
    "text,pair",
    [
        ("hb छह पॉइंट पाँच 98.2 फारेनहाइट तापमान सौ चौंतीस बटा चौरानवे बीपी", (134, 94)),
        ("101.5 फारेनहाइट तापमान ... दो सौ ऊपर साठ है बीपी", (200, 60)),
        ("तापमान 38 हीमोग्लोबिन 10 130 बता 90 बीपी", (130, 90)),
    ],
)
def test_a_value_then_unit_then_cue_has_its_number_and_the_chain_of_cues_is_read(text, pair):
    record = ex(text)
    assert pair_of(record) == pair
    assert verify_quotes(record) == []


def test_a_chain_of_cues_keeps_each_number():
    record = ex("तापमान 38 हीमोग्लोबिन 10 130 बता 90 बीपी")
    assert record.hb_g_dl.value == 10.0
    assert record.temperature.value.value == 38.0
