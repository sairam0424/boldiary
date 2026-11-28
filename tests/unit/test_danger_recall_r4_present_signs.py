"""Recall lane R4, safety property: a sign that is stated as present is never lowered or silenced
by a negation or a hypothetical rule.

A fresh reviewer found sentences where the R4 rules turned an affirmed present sign into a yellow
check or into silence:
  * a tag question after a finished verb ("खून आया ना") was read as the opener of a "न ... न"
    pair, so a later न closed the next sign as denied;
  * a warning word, "ऐसा हो तो", a list closed by "तो" and a far "अगर" lowered signs that the
    sentence states as present ("आ रहा है", "बुखार है", "आने लगे", "नहीं रुका").
Each row below is a stated present sign; it must stay red. The hypothetical neighbours that the
rules were written for stay yellow in test_danger_recall_r4_hypothetical.py.
"""

import pytest
from app.domain.danger import detect_danger, load_signs
from app.domain.lexicon import load_lexicon
from app.domain.normalize import normalize, tokenize

SIGNS, LEX = load_signs(), load_lexicon()


def flags(text, vt):
    clean = normalize(text)
    return {f.code: f.level for f in detect_danger(clean, tokenize(clean), vt, SIGNS, LEX).flags}


TAG_BEFORE_A_PAIR_ROWS = [  # a tag "ना" or "न" is no opener and no second of a "न ... न" pair
    ("खून आया ना और बुखार भी है और न कुछ खा रही न बोल रही", "antenatal", "ANC_FEVER"),
    ("न दवा ली न टीका लगा खून आया ना और बुखार भी है", "antenatal", "ANC_FEVER"),
    ("न दवा ली न टीका लगा खून आया ना और बुखार भी है", "antenatal", "ANC_BLEEDING"),
    ("न खा रहा न पी रहा पैर सूज गए हैं न और खून भी आ रहा है", "antenatal", "ANC_BLEEDING"),
    ("न खा रहा न पी रहा पैर सूज गए हैं न और खून भी आ रहा है", "antenatal", "ANC_SWELLING"),
    ("न बहू ने कुछ खाया न खून आया ना और बुखार भी है", "antenatal", "ANC_FEVER"),
    ("सांस फूली ना और बुखार भी है और न कुछ बोल रही न हिल रही", "antenatal", "ANC_FEVER"),
    ("न चाय पी न खाना खाया बहू को झटके आए ना और बुखार भी है", "antenatal", "ANC_FEVER"),
    ("न चाय पी न रोटी खाई पानी रिस रहा है न और बुखार भी है", "antenatal", "ANC_FEVER"),
]


@pytest.mark.parametrize("text,vt,code", TAG_BEFORE_A_PAIR_ROWS)
def test_a_tag_question_does_not_make_a_stated_sign_denied_or_yellow(text, vt, code):
    assert flags(text, vt).get(code) == "red"


WARNING_ROWS = [  # the sign is stated (started, negated, finished); the warning only remarks on it
    ("दौरे आने लगे यह खतरनाक है", "antenatal", "ANC_FITS"),
    ("बच्चा उठता ही नहीं यह खतरनाक है", "child", "CH_LETHARGIC"),
    ("खून अभी तक नहीं रुका यह खतरनाक है", "antenatal", "ANC_BLEEDING"),
    ("बच्चे को झटके आने लगे यह खतरे की निशानी है", "child", "CH_CONVULSION"),
    ("बहू का खून नहीं रुका यह खतरे की निशानी है", "antenatal", "ANC_BLEEDING"),
    ("बच्ची जगाने पर भी नहीं उठती यह खतरे की बात है", "child", "CH_LETHARGIC"),
]


@pytest.mark.parametrize("text,vt,code", WARNING_ROWS)
def test_a_warning_word_after_a_stated_sign_leaves_it_red(text, vt, code):
    assert flags(text, vt).get(code) == "red"


IF_SO_ROWS = [  # a progressive, a bare copula or a finished verb states the sign
    ("खून आ रहा है ऐसा हो तो क्या करना है", "antenatal", "ANC_BLEEDING"),
    ("बहू को तेज बुखार है ऐसा हो तो क्या करूं", "antenatal", "ANC_FEVER"),
    ("बच्चे को दौरे पड़ रहे हैं ऐसा हो तो अस्पताल ले जाते हैं", "child", "CH_CONVULSION"),
    ("सूजन बढ़ रही है ऐसा हो तो कौन सी दवा दूं", "antenatal", "ANC_SWELLING"),
    ("गाँव में दौरा पड़ा ऐसा हो तो क्या करना है", "antenatal", "ANC_FITS"),
    ("बच्चे को झटके आए ना ऐसा हो तो क्या करना है", "newborn", "NB_CONVULSION"),
    ("पानी की थैली फट गई ऐसा हो तो क्या करना है", "antenatal", "ANC_WATER_LEAKING"),
]


@pytest.mark.parametrize("text,vt,code", IF_SO_ROWS)
def test_an_if_so_after_a_stated_sign_leaves_it_red(text, vt, code):
    assert flags(text, vt).get(code) == "red"


LIST_ROWS = [  # a stated sign before "और ... तो" is not a member of the condition
    ("खून नहीं रुक रहा और सांस फूलने लगे तो आना", "antenatal", "ANC_BLEEDING"),
    ("बच्चा दूध नहीं पी रहा और बेहोश हो जाए तो बताना", "child", "CH_CANNOT_DRINK"),
    ("झटके आ रहे हैं और चक्कर आए तो बताना", "antenatal", "ANC_FITS"),
    ("बच्चे को झटके आए ना और सांस फूलने लगे तो आना", "newborn", "NB_CONVULSION"),
    ("खून बहा ना और चक्कर आए तो आना", "antenatal", "ANC_BLEEDING"),
    ("बच्चा जगाने पर भी नहीं उठता और खांसी आने लगे तो बताना", "child", "CH_LETHARGIC"),
]


@pytest.mark.parametrize("text,vt,code", LIST_ROWS)
def test_a_stated_sign_in_front_of_a_condition_stays_red(text, vt, code):
    assert flags(text, vt).get(code) == "red"


FAR_IF_ROWS = [  # an "अगर" that is a figure of speech and has no closing तो states the sign
    ("अगर बताऊं मैडम बहू को तीन दिन से बुखार आ रहा है", "antenatal", "ANC_FEVER"),
    ("अगर कहूं दीदी बच्चे को दो दिन से झटके आ रहे हैं", "child", "CH_CONVULSION"),
    ("अगर सच बोलूं मैडम बहू को कल रात से पानी रिस रहा है", "antenatal", "ANC_WATER_LEAKING"),
]


@pytest.mark.parametrize("text,vt,code", FAR_IF_ROWS)
def test_a_far_if_without_a_closing_to_leaves_the_sign_red(text, vt, code):
    assert flags(text, vt).get(code) == "red"


STILL_YELLOW_ROWS = [  # the neighbours that the frames were written for stay yellow
    ("दौरा पड़ना बहुत खतरनाक है", "child", "CH_CONVULSION"),
    ("बहू को सांस फूलने लगे या चक्कर आए तो बताना", "antenatal", "ANC_BREATHLESS"),
    ("झटके आना बड़ी चेतावनी है ऐसा हो तो एंबुलेंस बुलाना", "child", "CH_CONVULSION"),
    ("अगर कभी रात में बहू को अचानक बुखार चढ़ जाता है तो दवा देना", "antenatal", "ANC_FEVER"),
]


@pytest.mark.parametrize("text,vt,code", STILL_YELLOW_ROWS)
def test_the_hypothetical_neighbours_are_still_a_yellow_check(text, vt, code):
    assert flags(text, vt).get(code) == "check"


def symptom_state(text, vt, symptom_id):
    clean = normalize(text)
    result = detect_danger(clean, tokenize(clean), vt, SIGNS, LEX)
    return next((s.negated, s.uncertain) for s in result.symptoms if s.id == symptom_id)


CONSEQUENCE_ROWS = [  # "इतना नहीं है कि ...": the negator denies the consequence, the sign is there
    ("सिर में दर्द इतना नहीं है कि गोली खानी पड़े", "child", "headache"),
    ("सिर में दर्द उतना नहीं है कि दवा लेनी पड़े", "newborn", "headache"),
]


@pytest.mark.parametrize("text,vt,symptom_id", CONSEQUENCE_ROWS)
def test_a_consequence_clause_does_not_record_the_symptom_as_denied(text, vt, symptom_id):
    assert symptom_state(text, vt, symptom_id) == (False, False)


def test_a_consequence_clause_does_not_lower_a_stated_sign():
    assert flags("बुखार इतना नहीं है कि दवा लेनी पड़े", "antenatal").get("ANC_FEVER") == "red"
    assert flags("बुखार इतना नहीं है", "antenatal").get("ANC_FEVER") == "check"
