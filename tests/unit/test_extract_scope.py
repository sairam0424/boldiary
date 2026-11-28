"""extract() after the G3 review: a spoken visit-type word only adds signs, and a duration is not an age."""

import pytest
from app.domain.beneficiaries import load_roster
from app.domain.extract import extract
from tests.support.clock import NOW

ROSTER = load_roster()
CARD_ANTENATAL = "B01"  # सीता देवी, an antenatal household card
CARD_NEWBORN = "B04"  # रेखा देवी, a newborn household card


def ex(text, visit_type=None, selected_id=None):
    return extract(text, NOW, visit_type, ROSTER, None, selected_id)


def red(record):
    return {f.code for f in record.danger_signs if f.level == "red"}


CARD_ROWS = [
    ("टीकाकरण हो गया खून आ रहा है", "ANC_BLEEDING"),
    ("टेटनस का टीकाकरण हो गया बुखार है", "ANC_FEVER"),
    ("पोषण आहार दिया खून आ रहा है", "ANC_BLEEDING"),
    ("नवजात के लिए कपड़े तैयार हैं पानी निकल रहा है", "ANC_WATER_LEAKING"),
]


@pytest.mark.parametrize("text,code", CARD_ROWS)
def test_a_spoken_visit_word_does_not_switch_off_the_card_signs(text, code):
    assert code in red(ex(text, None, CARD_ANTENATAL))


def test_the_card_signs_and_the_spoken_signs_are_both_applied():
    record = ex("नवजात की जाँच बच्चा दूध नहीं पी रहा खून आ रहा है", None, CARD_ANTENATAL)
    assert {"ANC_BLEEDING", "NB_NOT_FEEDING"} <= red(record)


def test_the_record_still_reports_the_spoken_visit_type():
    record = ex("टीकाकरण हो गया खून आ रहा है", None, CARD_ANTENATAL)
    assert record.visit_type.value.value == "child" and record.visit_type.origin == "speech"


NO_CARD_ROWS = [
    ("पोषण आहार दिया और खून आ रहा है", "ANC_BLEEDING"),
    ("टीकाकरण के लिए गई थी बुखार है और खून आ रहा है", "ANC_BLEEDING"),
    ("एएनसी विजिट है बच्चा दूध नहीं पी रहा", "NB_NOT_FEEDING"),
]


@pytest.mark.parametrize("text,code", NO_CARD_ROWS)
def test_without_a_card_or_button_one_spoken_word_does_not_narrow_the_signs(text, code):
    assert code in red(ex(text))


def test_a_button_still_wins_over_the_spoken_word_and_the_card():
    assert red(ex("टीकाकरण हो गया खून आ रहा है", "child", CARD_ANTENATAL)) == set()
    assert "ANC_BLEEDING" in red(ex("टीकाकरण हो गया खून आ रहा है", "antenatal", CARD_ANTENATAL))


def test_the_card_alone_still_decides_when_nothing_is_spoken():
    assert red(ex("खून आ रहा है", None, CARD_ANTENATAL)) == {"ANC_BLEEDING"}
    assert red(ex("बच्चा दूध नहीं पी रहा", None, CARD_ANTENATAL)) == set()
    assert red(ex("बच्चा दूध नहीं पी रहा", None, CARD_NEWBORN)) == {"NB_NOT_FEEDING"}


def test_a_high_bp_check_follows_the_same_union():
    record = ex("टीकाकरण हो गया बीपी एक सौ साठ बटा एक सौ दस", None, CARD_ANTENATAL)
    assert "ANC_HIGH_BP" in {f.code for f in record.danger_signs}


def test_an_illness_duration_is_not_the_age_of_the_baby():
    assert ex("दो दिन से झटके आ रहे हैं", "newborn").baby_age_days.value is None
    assert ex("पिछले दो दिन से झटके आ रहे हैं", "newborn").baby_age_days.value is None
    assert ex("बच्चा दो दिन का है", "newborn").baby_age_days.value == 2
