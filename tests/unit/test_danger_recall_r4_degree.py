"""Recall lane R4, class 2b: a degree adverb between the sign and its negator.

"बुखार बहुत नहीं है" denies the DEGREE, not the sign: a plain sign (fever, swelling, jerks) is a
yellow check, never red and never silent. "ज़्यादा नहीं" is left as an earlier round pinned it (a
plain negation, see test_danger_g3c_x6.py): the owner decides whether it too becomes yellow. A sign
whose own phrase already holds the degree ("खून ज़्यादा", "पेट का दर्द बहुत") is denied outright.
The controls are the neighbours that must not change.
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


def check(*codes):
    return dict.fromkeys(codes, "check")


DEGREE_ROWS = [
    ("बुखार बहुत नहीं है", "antenatal", check("ANC_FEVER")),
    ("सूजन बहुत नहीं है", "antenatal", check("ANC_SWELLING")),
    ("बुखार तेज़ नहीं है", "antenatal", check("ANC_FEVER")),
    ("बुखार इतना नहीं है", "antenatal", check("ANC_FEVER")),
    ("बुखार खास नहीं है", "antenatal", check("ANC_FEVER")),
    ("बुखार तो बहुत नहीं है", "antenatal", check("ANC_FEVER")),
    ("बुखार बहुत ज्यादा नहीं है", "antenatal", check("ANC_FEVER")),
    ("बच्चे को बुखार बहुत नहीं है", "newborn", check("NB_COLD_OR_FEVER")),
    ("सांस फूलना बहुत नहीं है", "antenatal", check("ANC_BREATHLESS")),
    ("झटके बहुत नहीं आए", "antenatal", check("ANC_FITS")),
    ("सूजन इतनी नहीं है", "antenatal", check("ANC_SWELLING")),
    ("बुखार उतना नहीं है", "antenatal", check("ANC_FEVER")),
    ("बुखार ज्यादा तेज़ नहीं है", "antenatal", check("ANC_FEVER")),
    ("सूजन खास नहीं है", "antenatal", check("ANC_SWELLING")),
    ("बुखार बहुत नहीं है पर सूजन है", "antenatal", {"ANC_FEVER": "check", "ANC_SWELLING": "red"}),
]  # fmt: skip


@pytest.mark.parametrize("text,vt,want", DEGREE_ROWS)
def test_a_denied_degree_of_a_plain_sign_is_a_yellow_check(text, vt, want):
    assert flags(text, vt) == want


DEGREE_IN_THE_SIGN_ROWS = [  # the degree is part of the sign: it is denied, nothing is raised
    ("खून ज्यादा नहीं जा रहा", "newborn"),
    ("जच्चा को खून ज्यादा नहीं जा रहा बस हल्का सा आ रहा है", "newborn"),
    ("माँ को खून ज्यादा नहीं आ रहा है", "newborn"),
    ("पेट का दर्द बहुत नहीं है आज", "antenatal"),
    ("पेट में तेज़ दर्द नहीं है", "antenatal"),
    ("तेज़ बुखार नहीं है", "antenatal"),
    ("ज्यादा ब्लीडिंग नहीं हो रही", "newborn"),
    ("खून ज्यादा नहीं निकल रहा", "newborn"),
    ("खून ज्यादा नहीं जाता", "newborn"),
    ("माँ का खून ज्यादा नहीं जा रहा", "newborn"),
]


@pytest.mark.parametrize("text,vt", DEGREE_IN_THE_SIGN_ROWS)
def test_a_degree_that_belongs_to_the_sign_is_denied_with_it(text, vt):
    assert flags(text, vt) == {}


DEGREE_CONTROLS = [
    ("बुखार नहीं है", "antenatal", {}),
    ("बुखार बिल्कुल नहीं है", "antenatal", {}),
    ("बुखार अब नहीं है", "antenatal", {}),
    ("बुखार ज़्यादा नहीं है", "antenatal", {}),  # pinned by an earlier round
    ("खून आना ज़्यादा नहीं है", "antenatal", {}),  # pinned by an earlier round
    ("बुखार ज्यादा है", "antenatal", red("ANC_FEVER")),
    ("बुखार बहुत तेज है", "antenatal", red("ANC_FEVER")),
    ("बुखार है और बहुत नहीं खा रही", "antenatal", red("ANC_FEVER")),
    ("बुखार है और ज्यादा नहीं खा रही", "antenatal", red("ANC_FEVER")),
    ("बुखार है बहुत नहीं खा रही", "antenatal", red("ANC_FEVER")),
    ("बुखार बहुत नहीं उतरा", "antenatal", red("ANC_FEVER")),
    ("बुखार ज्यादा नहीं उतरा", "antenatal", red("ANC_FEVER")),
    ("बुखार बहुत नहीं गया", "antenatal", red("ANC_FEVER")),
    ("खून ज्यादा नहीं रुक रहा", "newborn", red("PNC_HEAVY_BLEEDING")),
    ("पेट में तेज दर्द बहुत नहीं जा रहा", "antenatal", red("ANC_SEVERE_ABD_PAIN")),
    ("बुखार बहुत नहीं जा रहा", "antenatal", red("ANC_FEVER")),
    ("बुखार है बहुत नहीं है", "antenatal", red("ANC_FEVER")),
]  # fmt: skip


@pytest.mark.parametrize("text,vt,want", DEGREE_CONTROLS)
def test_the_behaviours_around_a_degree_negator_do_not_change(text, vt, want):
    assert flags(text, vt) == want
