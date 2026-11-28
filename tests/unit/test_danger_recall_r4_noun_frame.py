"""Recall lane R4, class 2a: "no complaint of X" as a noun frame denies the sign.

"X की कोई शिकायत नहीं", "X जैसी कोई बात नहीं", "X वाली कोई चीज़ नहीं", "X का कोई लक्षण नहीं": the
negator belongs to the complaint noun, and the complaint noun belongs to the sign in front of it.
The controls are the neighbours that must not change: a complaint that exists, a complaint that
has not gone, a negator that belongs to some other verb.
"""

import pytest
from app.domain.danger import detect_danger, load_signs
from app.domain.lexicon import load_lexicon
from app.domain.normalize import normalize, tokenize

SIGNS, LEX = load_signs(), load_lexicon()


def flags(text, vt):
    clean = normalize(text)
    return {f.code: f.level for f in detect_danger(clean, tokenize(clean), vt, SIGNS, LEX).flags}


def red(*codes):
    return dict.fromkeys(codes, "red")


NOUN_FRAME_ROWS = [
    ("तेज बुखार की कोई समस्या नहीं है", "antenatal"),
    ("सांस फूलने की कोई परेशानी नहीं है", "antenatal"),
    ("खून आने की कोई बात नहीं है", "antenatal"),
    ("झटके आने की कोई शिकायत नहीं", "antenatal"),
    ("सूजन की कोई परेशानी नहीं", "antenatal"),
    ("पानी रिसने जैसी कोई चीज़ नहीं है", "antenatal"),
    ("सूजन का कोई भी लक्षण नहीं है", "antenatal"),
    ("बच्चे को झटके की कोई शिकायत नहीं", "child"),
    ("बच्चे को बुखार की शिकायत नहीं है", "newborn"),
    ("पसली चलने की कोई शिकायत नहीं", "newborn"),
    ("नाभि से पस आने की कोई बात नहीं", "newborn"),
    ("पानी रिसने वाली कोई बात नहीं है", "antenatal"),
    ("सूजन वाली कोई चीज़ नहीं है", "antenatal"),
    ("बुखार की कोई भी शिकायत नहीं", "antenatal"),
    ("बुखार जैसी कोई तकलीफ नहीं है", "antenatal"),
    ("दौरा या झटके जैसी कोई बात नहीं है", "antenatal"),
    ("बुखार या सूजन की कोई शिकायत नहीं है", "antenatal"),
    ("पेट में तेज दर्द की कोई शिकायत नहीं", "antenatal"),
    ("बहू को सांस की कोई समस्या नहीं है", "antenatal"),
    ("बच्चे को पीलेपन की कोई शिकायत नहीं है", "newborn"),
]


@pytest.mark.parametrize("text,vt", NOUN_FRAME_ROWS)
def test_no_complaint_of_a_sign_raises_nothing(text, vt):
    assert flags(text, vt) == {}


NOUN_FRAME_CONTROLS = [
    ("बुखार की शिकायत है", "antenatal", red("ANC_FEVER")),
    ("बुखार की कोई शिकायत है", "antenatal", red("ANC_FEVER")),
    ("सूजन की शिकायत बनी हुई है", "antenatal", red("ANC_SWELLING")),
    ("बुखार की शिकायत कम नहीं हुई", "antenatal", red("ANC_FEVER")),
    ("बुखार की शिकायत नहीं गई", "antenatal", red("ANC_FEVER")),
    ("बुखार की शिकायत है पर खांसी की कोई शिकायत नहीं", "antenatal", red("ANC_FEVER")),
    ("सांस फूलने की शिकायत है और चक्कर की कोई शिकायत नहीं", "antenatal", red("ANC_BREATHLESS")),
    ("बुखार की शिकायत है नहीं खा रही", "antenatal", red("ANC_FEVER")),
    ("बुखार की बात नहीं मानी", "antenatal", red("ANC_FEVER")),
    ("बुखार की कोई बात नहीं की उसने", "antenatal", red("ANC_FEVER")),
    ("बुखार की शिकायत नहीं की पर बदन गरम है", "antenatal", red("ANC_FEVER")),
    ("पैरों में सूजन है कोई परेशानी नहीं है", "antenatal", red("ANC_SWELLING")),
]  # fmt: skip


@pytest.mark.parametrize("text,vt,want", NOUN_FRAME_CONTROLS)
def test_a_complaint_that_exists_or_a_negator_of_another_verb_keeps_the_sign(text, vt, want):
    assert flags(text, vt) == want


STAND_ALONE_COMPLAINT_ROWS = [  # a "no problem" after a finished statement is no frame: still yellow
    ("बहू को बुखार चढ़ा है कोई तकलीफ नहीं है", "antenatal", {"ANC_FEVER": "check"}),
    ("बुखार है पैरों की कोई शिकायत नहीं", "antenatal", {"ANC_FEVER": "check"}),
]


@pytest.mark.parametrize("text,vt,want", STAND_ALONE_COMPLAINT_ROWS)
def test_a_stand_alone_no_problem_does_not_deny_an_earlier_statement(text, vt, want):
    assert flags(text, vt) == want
