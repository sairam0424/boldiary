from datetime import date, datetime

import pytest
from app.domain.danger import FlagHit
from app.domain.extract import _without_offenders, extract, to_danger_flag, verify_quotes
from app.domain.normalize import WordConf, normalize
from app.domain.schema import BP, Beneficiary, Fld, RosterEntry, Temp, VisitType
from tests.support.clock import NOW

B03 = RosterEntry(
    id="B03",
    name_hi="लेखा देवी",
    name_en="Lekha Devi",
    husband="सुरेश",
    village="ढाणी",
    visit_type="antenatal",
)


def ex(text, vt=None, **kw):
    return extract(text, NOW, vt, **kw)


def codes(record, level=None):
    return {f.code for f in record.danger_signs if level is None or f.level == level}


VITALS = [  # text, visit type, field, value, uncertain, quote
    (
        "बीपी एक सौ बीस बटा अस्सी है",
        "antenatal",
        "bp",
        BP(sys=120, dia=80),
        False,
        "एक सौ बीस बटा अस्सी",
    ),
    ("बीपी १२० बटा ८०", "antenatal", "bp", BP(sys=120, dia=80), False, "120 बटा 80"),
    ("BP 130 by 90", "antenatal", "bp", BP(sys=130, dia=90), False, "130 by 90"),
    ("बीपी सौ बीस अस्सी", "antenatal", "bp", BP(sys=120, dia=80), True, "सौ बीस अस्सी"),
    ("बीपी एक तीस बटा नब्बे", "antenatal", "bp", BP(sys=130, dia=90), True, "एक तीस बटा नब्बे"),
    ("बीपी अस्सी बटा एक सौ बीस", "antenatal", "bp", None, True, None),
    ("बीपी एक सौ बीस बटा", "antenatal", "bp", None, True, None),
    ("बच्चे का वज़न ढाई किलो है", "newborn", "weight_kg", 2.5, False, "ढाई किलो"),
    ("वज़न दो किलो सात सौ ग्राम", "newborn", "weight_kg", 2.7, False, "दो किलो सात सौ ग्राम"),
    ("वजन साढ़े पैंसठ किलो", "antenatal", "weight_kg", 65.5, False, "साढ़े पैंसठ किलो"),
    ("बच्चे का वज़न एक सौ बीस किलो", "newborn", "weight_kg", None, True, None),
    ("हीमोग्लोबिन आठ पॉइंट पाँच", "antenatal", "hb_g_dl", 8.5, False, "आठ पॉइंट पाँच"),
    (
        "तापमान छत्तीस पॉइंट आठ डिग्री",
        "antenatal",
        "temperature",
        Temp(value=36.8, unit="C"),
        False,
        "छत्तीस पॉइंट आठ डिग्री",
    ),
    (
        "तापमान निन्यानवे पॉइंट छह डिग्री",
        "antenatal",
        "temperature",
        Temp(value=99.6, unit="F"),
        False,
        "निन्यानवे पॉइंट छह डिग्री",
    ),
    ("बुखार चार सौ डिग्री", "newborn", "temperature", None, True, None),
]
FIELDS = [
    ("फॉलो अप कल", "antenatal", "follow_up_date", date(2026, 11, 29), False, "कल"),
    (
        "तीन दिन बाद फिर आना है",
        "antenatal",
        "follow_up_date",
        date(2026, 12, 1),
        False,
        "तीन दिन बाद",
    ),
    ("फॉलो अप शनिवार", "antenatal", "follow_up_date", date(2026, 12, 5), True, "शनिवार"),
    ("फॉलो अप आज", "antenatal", "follow_up_date", None, True, None),
    ("बुधवार को पीएचसी भेजा", "antenatal", "referral_date", date(2026, 12, 2), False, "बुधवार"),
    ("बुधवार को पीएचसी भेजा", "antenatal", "referral_to", "PHC", False, "पीएचसी"),
    ("PHC refer", "antenatal", "referral_to", "PHC", False, "phc"),
    ("कल विजिट की थी", "antenatal", "visit_date", date(2026, 11, 27), False, "कल"),
    ("आयरन की गोलियाँ दीं", "antenatal", "ifa_given", True, False, None),
    ("आयरन की गोली नहीं दी", "antenatal", "ifa_given", False, False, None),
    ("बच्चा तीन दिन का है", "newborn", "baby_age_days", 3, False, None),
    ("आठ महीने का गर्भ", "antenatal", "gestation_weeks", 35, True, None),
    ("गर्भ बीस हफ्ते", "antenatal", "gestation_weeks", 20, False, None),
    ("बच्ची दस महीने की है", "child", "child_age_months", 10, False, None),
]


@pytest.mark.parametrize("text,vt,field,value,unsure,quote", VITALS + FIELDS)
def test_field(text, vt, field, value, unsure, quote):
    r = ex(text, vt)
    f = getattr(r, field)
    assert (
        f.value == value
        and f.uncertain is unsure
        and (quote is None or f.source_quote == quote)
        and verify_quotes(r) == []
    )


def test_no_visit_cue_gives_today_by_default():
    r = ex("बीपी एक सौ बीस बटा अस्सी", "antenatal")
    assert r.visit_date.value == date(2026, 11, 28)
    assert r.visit_date.origin == "default"
    assert r.visit_date.source_quote is None


def test_spoken_visit_type_and_explicit_argument():
    spoken = ex("एएनसी जाँच")
    assert spoken.visit_type.value is VisitType.antenatal
    assert spoken.visit_type.origin == "speech"
    assert spoken.visit_type.source_quote == "एएनसी"
    explicit = ex("एएनसी जाँच", "newborn")
    assert explicit.visit_type.value is VisitType.newborn
    assert explicit.visit_type.origin == "button"
    assert explicit.visit_type.source_quote is None


@pytest.mark.parametrize(
    "text,expected",
    [
        ("एचबीएनसी विजिट", "newborn"),
        ("नवजात की जाँच", "newborn"),
        ("टीकाकरण हुआ", "child"),
        ("पोषण जाँच", "child"),
    ],
)
def test_other_spoken_visit_cues(text, expected):
    assert ex(text).visit_type.value.value == expected


def test_unset_visit_type_stays_empty():
    assert ex("बीपी एक सौ बीस बटा अस्सी").visit_type == Fld()


def test_invalid_visit_type_argument_is_an_error():
    with pytest.raises(ValueError):
        ex("बीपी", "nonsense")


def test_naive_now_is_an_error():
    with pytest.raises(ValueError):
        extract("बीपी", datetime(2026, 11, 28, 14, 30))


def test_record_carries_time_schema_and_transcript():
    text = "बीपी १२० बटा ८०  "
    r = ex(text)
    assert r.reference_time == NOW
    assert r.schema_version == 1
    assert r.transcript == normalize(text)


def test_selected_beneficiary_is_a_button_value():
    r = ex("बीपी एक सौ बीस बटा अस्सी", None, roster=[B03], selected_id="B03")
    assert r.beneficiary.value == Beneficiary(id="B03", name="लेखा देवी", score=1.0)
    assert r.beneficiary.origin == "button"
    assert r.visit_type.value is VisitType.antenatal
    assert r.visit_type.origin == "default"


def test_explicit_visit_type_beats_the_roster_default():
    r = ex("बीपी", "newborn", roster=[B03], selected_id="B03")
    assert r.visit_type.value is VisitType.newborn and r.visit_type.origin == "button"


def test_unknown_selected_id_is_ignored():
    r = ex("बीपी एक सौ बीस बटा अस्सी", None, roster=[B03], selected_id="B99")
    assert r.beneficiary == Fld() and r.visit_type == Fld()


def test_bleeding_is_red_with_its_quote():
    r = ex("खून आ रहा है", "antenatal")
    flag = next(f for f in r.danger_signs if f.code == "ANC_BLEEDING")
    assert flag.level == "red" and flag.source_quote == "खून आ" and r.has_danger


def test_high_bp_is_a_check_for_antenatal_only():
    r = ex("बीपी एक सौ चालीस बटा नब्बे", "antenatal")
    flag = next(f for f in r.danger_signs if f.code == "ANC_HIGH_BP")
    assert flag.level == "check" and flag.source_quote == "एक सौ चालीस बटा नब्बे"
    assert r.has_check and not r.has_danger
    assert "ANC_HIGH_BP" not in codes(ex("बीपी एक सौ चालीस बटा नब्बे", "newborn"))


def test_normal_bp_raises_no_flag():
    assert codes(ex("बीपी एक सौ बीस बटा अस्सी", "antenatal")) == set()


def test_fever_without_a_visit_type_raises_both_signs():
    assert {"ANC_FEVER", "NB_COLD_OR_FEVER"} <= codes(ex("बुखार"))


def test_negated_fever_raises_nothing_red():
    assert "ANC_FEVER" not in codes(ex("बुखार नहीं है", "antenatal"), "red")


def test_to_danger_flag_copies_a_hit():
    hit = FlagHit("ANC_BLEEDING", "red", "खून आ", ("S1", "S2"), "")
    flag = to_danger_flag(hit)
    assert (flag.code, flag.level, flag.source_quote, flag.sources) == (
        "ANC_BLEEDING",
        "red",
        "खून आ",
        ("S1", "S2"),
    )


def test_word_confidence_reaches_the_danger_rules():
    conf = [WordConf("खून", 0.2), WordConf("आ", 0.9), WordConf("रहा", 0.9), WordConf("है", 0.9)]
    r = ex("खून आ रहा है", "antenatal", word_conf=conf)
    assert next(f for f in r.danger_signs if f.code == "ANC_BLEEDING").level == "check"


def test_verify_quotes_names_a_field_whose_quote_left_the_transcript():
    r = ex("बीपी एक सौ बीस बटा अस्सी", "antenatal")
    broken = r.model_copy(update={"bp": r.bp.model_copy(update={"source_quote": "कुछ और"})})
    assert verify_quotes(broken) == ["bp"]


def test_a_field_whose_quote_left_the_transcript_is_dropped_to_uncertain_null():
    r = ex("बीपी एक सौ बीस बटा अस्सी", "antenatal")
    broken = r.model_copy(update={"bp": r.bp.model_copy(update={"source_quote": "कुछ और"})})
    fixed = _without_offenders(broken)
    assert fixed.bp.value is None and fixed.bp.uncertain and fixed.bp.source_quote is None
    assert verify_quotes(fixed) == [] and _without_offenders(r) is r


def test_no_invented_value_for_a_cut_off_bp_or_a_heavy_newborn():
    assert ex("बीपी एक सौ बीस बटा", "antenatal").bp.value is None
    assert ex("बच्चे का वज़न एक सौ बीस किलो", "newborn").weight_kg.value is None


def test_a_bare_cue_without_numbers_leaves_the_field_empty():
    assert ex("बीपी", "antenatal").bp == Fld()


def test_past_or_today_follow_up_is_never_a_wrong_date():
    r = ex("फॉलो अप आज", "antenatal")
    assert r.follow_up_date.value is None and r.follow_up_date.uncertain is True


def test_a_date_goes_to_its_nearest_cue_only():
    r = ex("कल विजिट की थी फॉलो अप परसों", "antenatal")
    assert r.visit_date.value == date(2026, 11, 27)
    assert r.follow_up_date.value == date(2026, 11, 30)
    assert r.follow_up_date.source_quote == "परसों"


def test_hb_number_is_not_also_a_weight_in_grams():
    r = ex("हीमोग्लोबिन आठ पॉइंट पाँच ग्राम", "antenatal")
    assert r.hb_g_dl.value == 8.5 and r.weight_kg == Fld()


NOISY = [
    "",
    "   ",
    "।",
    "‍",
    "हूँ अं हाँ",
    "बीपी",
    "बीपी बटा बटा",
    "एक सौ बीस बटा अस्सी बटा नब्बे",
    "सवा साढ़े पौने",
    "फॉलो अप फॉलो अप फॉलो अप",
    "BP 999999999999 by 1",
    "एक सौ " * 300,
    "खून आ रहा है " * 50,
    "बुखार नहीं नहीं नहीं",
    "😀 बुखार 😀",
]


@pytest.mark.parametrize("text", NOISY)
def test_noisy_input_never_raises_and_keeps_quotes_honest(text):
    r = ex(text)
    assert verify_quotes(r) == []
    assert all(s.source_quote in r.transcript for s in r.symptoms)
    assert all(f.source_quote in r.transcript for f in r.danger_signs)
    assert type(r).model_validate_json(r.model_dump_json()) == r
    assert ex(text) == r


@pytest.mark.parametrize("text", NOISY)
def test_a_danger_phrase_is_never_lost_to_noise(text):
    r = ex(text + " । खून आ रहा है", "antenatal")
    assert "ANC_BLEEDING" in codes(r)
