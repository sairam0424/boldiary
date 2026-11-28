"""Recall lane R4, class 2d: the correlative "न ... न" and a negated verb of the sign.

* "न तो X बढ़ रही है न Y है": the opener negates the first phrase even when the phrase ends in
  its own verb; the item after the second न stays a yellow check (an earlier round pinned that:
  "न बुखार है न खून आ रहा है", golden 173 "न तो ... न ही ..."), also when a subject word stands
  between them ("न ही वो सुस्त है").
* "बदन नहीं अकड़ा", "बच्चा कभी नहीं हांफा": a negator right in front of a sign that is itself a
  verb stem negates that verb. A negator in front of a sign NOUN ("नहीं बुखार है") stays a
  doubtful yellow check.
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


PAIR_ROWS = [  # a bare second न: the first phrase is denied, the second stays yellow
    ("न तो सूजन बढ़ रही है न बुखार है", "antenatal", check("ANC_FEVER")),
    ("न तो खून आ रहा है न बहू को झटके आए", "antenatal", check("ANC_FITS")),
    ("न तो पानी निकल रहा है न बहू को बुखार है", "antenatal", check("ANC_FEVER")),
    ("न सूजन बढ़ रही है न बुखार है", "antenatal", check("ANC_FEVER")),
    ("न सांस फूल रही है न बुखार है", "antenatal", check("ANC_FEVER")),
    ("न तो बच्चे को दौरा पड़ा है न बेहोशी है", "child", check("CH_LETHARGIC")),
    ("न बच्चा सुस्त पड़ा है न झटके आ रहे हैं", "newborn", check("NB_CONVULSION")),
    ("न तो बुखार चढ़ा है न सूजन बढ़ रही है", "antenatal", check("ANC_SWELLING")),
    ("न तो सूजन आई है न सांस फूल रही है", "antenatal", check("ANC_BREATHLESS")),
    ("न तो बच्चा हांफ रहा है न उसे बुखार है", "newborn", check("NB_COLD_OR_FEVER")),
    ("न तो पानी रिस रहा है न बुखार है", "antenatal", check("ANC_FEVER")),
    ("न तो सूजन दिख रही है न बुखार है", "antenatal", check("ANC_FEVER")),
    ("न बुखार चढ़ा है न ही खून आ रहा है", "antenatal", check("ANC_BLEEDING")),
]  # fmt: skip


@pytest.mark.parametrize("text,vt,want", PAIR_ROWS)
def test_the_first_phrase_of_a_neither_nor_pair_is_denied_the_second_is_yellow(text, vt, want):
    assert flags(text, vt) == want


PAIR_WITH_HI_ROWS = [  # "न तो X ... न ही Y": the second phrase is yellow too (golden 173 pins it)
    ("न तो सूजन बढ़ रही है न ही बुखार है", "antenatal", check("ANC_FEVER")),
    ("न तो सांस फूल रही है न ही बुखार है", "antenatal", check("ANC_FEVER")),
    ("न तो फिट आ रहा है न ही वो सुस्त है", "child", check("CH_LETHARGIC")),
    ("न तो बच्चा सुस्त पड़ा है न ही झटके आ रहे हैं", "newborn", check("NB_CONVULSION")),
    ("न तो पानी रिस रहा है न ही बुखार है", "antenatal", check("ANC_FEVER")),
    ("न तो बुखार चढ़ा है न ही सूजन बढ़ रही है", "antenatal", check("ANC_SWELLING")),
    ("न तो सूजन आई है न ही सांस फूल रही है", "antenatal", check("ANC_BREATHLESS")),
    ("न तो मुन्ने को फिट आ रहा है न ही वह बेहोश है", "child", check("CH_LETHARGIC")),
    ("न तो पानी निकल रहा है न ही बहू को बुखार है", "antenatal", check("ANC_FEVER")),
    ("न तो बच्चा हांफ रहा है न ही उसे बुखार है", "newborn", check("NB_COLD_OR_FEVER")),
    ("न तो सूजन दिख रही है न ही बुखार है", "antenatal", check("ANC_FEVER")),
    ("न तो खून आ रहा है न ही बहू को झटके आए", "antenatal", check("ANC_FITS")),
]  # fmt: skip


@pytest.mark.parametrize("text,vt,want", PAIR_WITH_HI_ROWS)
def test_the_second_phrase_of_a_neither_nor_pair_with_hi_is_yellow_too(text, vt, want):
    assert flags(text, vt) == want


def test_a_pair_does_not_hide_a_sign_that_is_stated_after_it():
    text = "न तो बुखार है न ही खून आ रहा है पर झटके आ रहे हैं"
    assert flags(text, "antenatal") == {"ANC_FITS": "red", "ANC_BLEEDING": "check"}


PAIR_CONTROLS = [
    ("न बुखार है न खून आ रहा है", "antenatal", check("ANC_BLEEDING")),
    ("न बुखार है न खांसी", "antenatal", {}),
    ("बुखार है न खांसी", "antenatal", red("ANC_FEVER")),
    ("बुखार है न", "antenatal", red("ANC_FEVER")),
    ("खून आ रहा है न बुखार है", "antenatal", {"ANC_BLEEDING": "red", "ANC_FEVER": "check"}),
    ("न तो बुखार है न सूजन है पर झटके आ रहे हैं", "antenatal", {"ANC_FITS": "red", "ANC_SWELLING": "check"}),
    ("सूजन बढ़ रही है न बुखार है", "antenatal", {"ANC_SWELLING": "red", "ANC_FEVER": "check"}),
    ("बहू को सूजन बढ़ रही है और बुखार नहीं है", "antenatal", red("ANC_SWELLING")),
]  # fmt: skip


@pytest.mark.parametrize("text,vt,want", PAIR_CONTROLS)
def test_the_neither_nor_rules_of_the_earlier_rounds_do_not_change(text, vt, want):
    assert flags(text, vt) == want


NEGATED_VERB_ROWS = [
    ("बदन नहीं अकड़ा", "newborn"),
    ("हाथ पैर नहीं अकड़े", "newborn"),
    ("बच्चा कभी नहीं अकड़ा", "newborn"),
    ("बच्चे को दौरा नहीं पड़ा बदन भी नहीं अकड़ा", "newborn"),
    ("बच्चा नहीं अकड़ा और झटके नहीं आए", "child"),
    ("बच्ची नहीं हांफ रही", "antenatal"),
    ("बहू कभी नहीं हांफती", "antenatal"),
    ("बहू आज नहीं हांफी", "antenatal"),
    ("बच्चा रात को नहीं अकड़ा", "child"),
    ("बच्चे का बदन आज नहीं अकड़ा", "newborn"),
    ("बहू नहीं हांफ रही बस थोड़ी थकी है", "antenatal"),
    ("बच्चा नहीं हांफा", "newborn"),
]


@pytest.mark.parametrize("text,vt", NEGATED_VERB_ROWS)
def test_a_negator_in_front_of_a_verb_sign_negates_it(text, vt):
    assert flags(text, vt) == {}


NEGATED_VERB_CONTROLS = [
    ("बच्चे को दौरा पड़ा और बदन अकड़ा", "newborn", red("NB_CONVULSION")),
    ("दवा नहीं दी बच्चा अकड़ा", "newborn", red("NB_CONVULSION")),
    ("बच्चे का बदन अकड़ा हुआ है नहीं खा रहा", "newborn", red("NB_CONVULSION")),
    ("बच्चा नहीं खा रहा बदन अकड़ा हुआ है", "newborn", red("NB_CONVULSION")),
    ("बच्चे का बदन अकड़ा नहीं", "newborn", {}),
    ("बच्चा हांफ रहा है", "antenatal", red("ANC_BREATHLESS")),
    ("बच्चा बुखार नहीं झटके आए", "newborn", check("NB_CONVULSION")),
    ("नहीं बुखार है", "antenatal", check("ANC_FEVER")),
    ("बच्ची हांफ रही है और रो रही है", "antenatal", red("ANC_BREATHLESS")),
    # after another verb the negator belongs to that verb: the sign stays a doubtful yellow check
    ("बच्चा हिला नहीं अकड़ा पड़ा है", "newborn", check("NB_CONVULSION")),
    ("बहू बोली नहीं हांफ रही है", "antenatal", check("ANC_BREATHLESS")),
    ("बच्चा उठा नहीं अकड़ा हुआ है", "newborn", check("NB_CONVULSION")),
    ("बच्चा रोया नहीं अकड़ गया", "newborn", check("NB_CONVULSION")),
    ("बहू खाना खाकर नहीं हांफी", "antenatal", check("ANC_BREATHLESS")),
    ("बच्ची जागी नहीं बेहोश पड़ी है", "child", red("CH_LETHARGIC")),
    ("बच्चे ने दूध पिया नहीं बेहोश हो गया", "child", red("CH_CANNOT_DRINK", "CH_LETHARGIC")),
]  # fmt: skip


@pytest.mark.parametrize("text,vt,want", NEGATED_VERB_CONTROLS)
def test_a_negator_that_is_not_in_front_of_the_verb_sign_changes_nothing(text, vt, want):
    assert flags(text, vt) == want
