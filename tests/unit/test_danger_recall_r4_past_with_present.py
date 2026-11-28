"""Recall lane R4, class 3: a past sign with a present one beside it.

These rows only pin what the earlier rounds built; the R4 rules for hypothetical frames and
negation must not move any of them. A sign named as past alone is a yellow check. A sign stated as
present, or one that restarts or continues now, is red, also when a past sign is in the same
sentence. Each past marker looks only at its own sign and its own clause.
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


PAST_AND_PRESENT_ROWS = [
    ("पिछले दो दिन से बुखार है", "antenatal", red("ANC_FEVER")),
    ("कल से बुखार चढ़ा है", "antenatal", red("ANC_FEVER")),
    ("पहले से ज्यादा खून आ रहा है", "newborn", red("PNC_HEAVY_BLEEDING")),
    ("पिछले हफ्ते खून आया था और आज भी खून आ रहा है", "antenatal", red("ANC_BLEEDING")),
    ("झटके पिछले महीने आए थे लेकिन आज सिर में बहुत दर्द फिर से उठा है", "antenatal",
     {"ANC_HEADACHE_VISION": "red", "ANC_FITS": "check"}),
    ("कल बुखार उतर गया था लेकिन आज पेट में बहुत दर्द फिर से उठा है", "antenatal",
     {"ANC_SEVERE_ABD_PAIN": "red", "ANC_FEVER": "check"}),
    ("कल रात बुखार था", "antenatal", check("ANC_FEVER")),
    ("बुखार तीन दिन पहले आया था", "antenatal", check("ANC_FEVER")),
    ("झटके आए थे अब ठीक हैं", "antenatal", check("ANC_FITS")),
    ("बच्चा कल बेहोश हुआ था", "child", check("CH_LETHARGIC")),
    ("बहू को बुखार आया और खून भी आया", "antenatal", red("ANC_FEVER", "ANC_BLEEDING")),
    ("बच्चे को झटके आए थे पर आज फिर सुस्त पड़ा है", "child",
     {"CH_LETHARGIC": "red", "CH_CONVULSION": "check"}),
]  # fmt: skip


@pytest.mark.parametrize("text,vt,want", PAST_AND_PRESENT_ROWS)
def test_past_alone_is_yellow_and_a_present_sign_beside_it_is_red(text, vt, want):
    assert flags(text, vt) == want
