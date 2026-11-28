"""Recall lane R4, class 2c: one negator after a list of signs denies every item of the list.

"A वगैरह कुछ नहीं", "A वौरा कुछ नहीं" (an echo word), "A B कुछ नहीं", "A या B कुछ नहीं", "A कुछ नहीं
हुआ": the word "कुछ" right before the negator means "none of it", and what follows the negator is
only the end of the sentence, a copula or the sign's own verb. When it is another verb ("कुछ नहीं
खा रही") the "कुछ" is the object of that verb and the sign stays raised.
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


LIST_NEGATION_ROWS = [
    ("बुखार वगैरह कुछ नहीं है", "antenatal"),
    ("बुखार शुखार कुछ नहीं है", "antenatal"),
    ("दौरा शौरा कुछ नहीं पड़ा", "antenatal"),
    ("सूजन वूजन कुछ नहीं है", "antenatal"),
    ("झटके वटके कुछ नहीं आए", "antenatal"),
    ("सूजन बुखार कुछ नहीं है", "antenatal"),
    ("बुखार या सूजन कुछ नहीं है", "antenatal"),
    ("ब्लीडिंग कुछ नहीं हुई", "antenatal"),
    ("बुखार कुछ नहीं", "antenatal"),
    ("बुखार कुछ भी नहीं है", "antenatal"),
    ("सांस फूलना वूलना कुछ नहीं है", "antenatal"),
    ("सूजन कुछ नहीं दिखी", "antenatal"),
    ("बच्चे को बुखार वगैरह कुछ नहीं है", "newborn"),
    ("बच्चे को फिट या झटके कुछ नहीं आए", "child"),
    ("दौरा वगैरह कुछ नहीं पड़ा", "antenatal"),
    ("बुखार कुछ नहीं बस थोड़ी थकान है", "antenatal"),
    ("दौरा कोई नहीं आया", "antenatal"),
    ("दौरा कोई नहीं पड़ा", "antenatal"),
    ("सूजन कोई नहीं है", "antenatal"),
    ("बुखार कोई नहीं", "antenatal"),
    ("बच्चे को दौरा कोई नहीं आया", "child"),
    ("पीलापन कुछ नहीं बेटी की रंगत ठीक है", "newborn"),
    ("सूजन कुछ नहीं बहू का वजन ठीक है", "antenatal"),
    ("बुखार कुछ नहीं दीदी", "antenatal"),
]


@pytest.mark.parametrize("text,vt", LIST_NEGATION_ROWS)
def test_one_negator_after_a_list_denies_every_item(text, vt):
    assert flags(text, vt) == {}


LIST_NEGATION_PARTIAL_ROWS = [  # only the denied list disappears, what is stated stays
    ("खून आया झटके कुछ नहीं आए", "antenatal", red("ANC_BLEEDING")),
    ("बुखार कुछ नहीं हुआ पर सूजन है", "antenatal", red("ANC_SWELLING")),
    ("सूजन है बुखार वगैरह कुछ नहीं है", "antenatal", red("ANC_SWELLING")),
    ("बुखार वगैरह कुछ नहीं है पर झटके आ रहे हैं", "antenatal", red("ANC_FITS")),
]  # fmt: skip


@pytest.mark.parametrize("text,vt,want", LIST_NEGATION_PARTIAL_ROWS)
def test_a_denied_list_does_not_hide_a_sign_that_is_stated(text, vt, want):
    assert flags(text, vt) == want


LIST_NEGATION_CONTROLS = [  # "कुछ" is the object of another verb: the sign is still there
    ("बुखार है कुछ नहीं खा रही", "antenatal", red("ANC_FEVER")),
    ("बुखार कुछ नहीं खा रही", "antenatal", red("ANC_FEVER")),
    ("बुखार कुछ नहीं बोल रही", "antenatal", red("ANC_FEVER")),
    ("बुखार कुछ नहीं खाया", "antenatal", red("ANC_FEVER")),
    ("बुखार शुखार कुछ नहीं खा रही", "antenatal", red("ANC_FEVER")),
    ("बुखार कुछ नहीं उतर रहा", "antenatal", red("ANC_FEVER")),
    ("बुखार कुछ नहीं मैंने दवा दी", "antenatal", red("ANC_FEVER")),
    ("बच्चे को बुखार कुछ नहीं पी रहा", "newborn", red("NB_COLD_OR_FEVER", "NB_NOT_FEEDING")),
    ("बच्चा सुस्त है कुछ नहीं खा रहा", "child", red("CH_LETHARGIC")),
    ("बुखार कुछ नहीं चल पा रही", "antenatal", red("ANC_FEVER")),
    ("बुखार कुछ नहीं हो पा रहा", "antenatal", red("ANC_FEVER")),
    ("बुखार कोई नहीं देख रहा", "antenatal", red("ANC_FEVER")),
    ("बुखार कोई नहीं खा रहा", "antenatal", red("ANC_FEVER")),
    ("बुखार कोई नहीं बता रहा", "antenatal", red("ANC_FEVER")),
    ("बुखार नहीं है", "antenatal", {}),
    ("पैरों की सूजन जैसा कुछ नहीं है", "antenatal", {}),
    ("बुखार वगैरह नहीं है", "antenatal", {}),
]  # fmt: skip


@pytest.mark.parametrize("text,vt,want", LIST_NEGATION_CONTROLS)
def test_a_kuch_that_belongs_to_another_verb_keeps_the_sign(text, vt, want):
    assert flags(text, vt) == want
