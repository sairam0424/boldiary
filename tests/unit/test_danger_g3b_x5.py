"""Question and date-word context, wordings and inflections (lane X5, findings 6, 12, 13 and 17).
Each group is the CLASS the review found, with several variants, plus controls that must not change.
"""

import pytest
from app.domain.danger import detect_danger, load_signs
from app.domain.lexicon import load_lexicon
from app.domain.normalize import normalize, tokenize

SIGNS, LEX = load_signs(), load_lexicon()


def detect(text, vt):
    clean = normalize(text)
    return detect_danger(clean, tokenize(clean), vt, SIGNS, LEX)


def flags(text, vt):
    return {f.code: f.level for f in detect(text, vt).flags}


def red(*codes):
    return dict.fromkeys(codes, "red")


def check(*codes):
    return dict.fromkeys(codes, "check")


# --- finding 6: plural seizure wordings and "has not stopped" wordings -------------------------

PLURAL_FITS_ROWS = [
    ("दौरे हो रहे हैं", "antenatal", "ANC_FITS"),
    ("दौरे नहीं रुक रहे", "antenatal", "ANC_FITS"),
    ("दौरे आने लगे", "antenatal", "ANC_FITS"),
    ("दौरे लग रहे हैं", "antenatal", "ANC_FITS"),
    ("दौरे रुक नहीं रहे", "antenatal", "ANC_FITS"),
    ("दौरे आ रहे हैं", "antenatal", "ANC_FITS"),
    ("बार बार दौरे हो रहे हैं", "antenatal", "ANC_FITS"),
    ("सीता देवी को दौरे आने लगे", "antenatal", "ANC_FITS"),
    ("बच्चे को दौरे हो रहे हैं", "newborn", "NB_CONVULSION"),
    ("बच्चे को दौरे नहीं रुक रहे", "newborn", "NB_CONVULSION"),
    ("दौरे आने लगे", "newborn", "NB_CONVULSION"),
    ("दौरे लग रहे हैं", "newborn", "NB_CONVULSION"),
    ("दौरे हो रहे हैं", "child", "CH_CONVULSION"),
    ("दौरे नहीं रुक रहे", "child", "CH_CONVULSION"),
    ("दौरे आने लगे", "child", "CH_CONVULSION"),
    ("दौरे लग रहे हैं", "child", "CH_CONVULSION"),
]


@pytest.mark.parametrize("text,vt,code", PLURAL_FITS_ROWS)
def test_the_plural_seizure_wordings_are_red(text, vt, code):
    assert flags(text, vt) == red(code)


NOT_STOPPED_ROWS = [
    ("खून अभी तक नहीं रुका", "antenatal", "ANC_BLEEDING"),
    ("खून अब तक नहीं रुका", "antenatal", "ANC_BLEEDING"),
    ("खून का आना नहीं रुका", "antenatal", "ANC_BLEEDING"),
    ("खून का बहना नहीं रुका", "antenatal", "ANC_BLEEDING"),
    ("खून अभी भी नहीं रुका", "antenatal", "ANC_BLEEDING"),  # control: this one worked before
    ("खून रुका ही नहीं", "antenatal", "ANC_BLEEDING"),
    ("खून ही नहीं रुक रहा", "antenatal", "ANC_BLEEDING"),
    ("खून अभी तक नहीं थमा", "antenatal", "ANC_BLEEDING"),
    ("खून अब तक नहीं रुक रहा", "antenatal", "ANC_BLEEDING"),
    ("खून अभी तक नहीं रुका", "newborn", "PNC_HEAVY_BLEEDING"),
    ("खून अब तक नहीं रुका", "newborn", "PNC_HEAVY_BLEEDING"),
    ("खून का आना नहीं रुका", "newborn", "PNC_HEAVY_BLEEDING"),
]


@pytest.mark.parametrize("text,vt,code", NOT_STOPPED_ROWS)
def test_the_bleeding_has_not_stopped_wordings_are_red(text, vt, code):
    assert flags(text, vt) == red(code)


NEGATED_TWINS = [  # the same sign, absent: it must stay quiet
    ("दौरे नहीं हो रहे हैं", "antenatal"),
    ("दौरे नहीं पड़ रहे", "antenatal"),
    ("दौरे नहीं आ रहे", "antenatal"),
    ("दौरे नहीं लग रहे हैं", "antenatal"),
    ("बच्चे को दौरे नहीं आ रहे", "newborn"),
    ("खून अभी तक नहीं आया", "antenatal"),
    ("खून अब तक नहीं आया", "antenatal"),
    ("खून नहीं आ रहा", "antenatal"),
    ("खून अभी भी नहीं आ रहा", "antenatal"),
]


@pytest.mark.parametrize("text,vt", NEGATED_TWINS)
def test_the_negated_twins_of_the_new_wordings_stay_quiet(text, vt):
    assert not any(level == "red" for level in flags(text, vt).values())


def test_a_village_round_is_still_not_a_fit():
    assert flags("आज गाँव का दौरा किया", "antenatal") == {}
    assert flags("दौरे के बाद आराम", "antenatal") == {}


# --- finding 12: "क्या करूँ" is an emergency report, "क्या खून आ रहा है" is a question ---------

ASK_WHAT_TO_DO_ROWS = [
    ("क्या करूँ बच्चे को झटके आ रहे हैं", "newborn", "NB_CONVULSION"),
    ("मैडम क्या करूँ बच्चे को झटके आ रहे हैं", "newborn", "NB_CONVULSION"),
    ("क्या बताऊँ खून बह रहा है", "antenatal", "ANC_BLEEDING"),
    ("सीता देवी क्या बताऊँ झटके आ रहे हैं", "antenatal", "ANC_FITS"),
    ("क्या करूँ बच्चा पी नहीं रहा", "child", "CH_CANNOT_DRINK"),
    ("क्या करें खून बह रहा है", "antenatal", "ANC_BLEEDING"),
    ("क्या करना है खून आ रहा है", "antenatal", "ANC_BLEEDING"),
    ("मैं क्या करूँ पानी निकल रहा है", "antenatal", "ANC_WATER_LEAKING"),
    ("क्या करूं बच्चे को झटके आ रहे हैं", "newborn", "NB_CONVULSION"),
    ("क्या बताऊं खून बह रहा है", "antenatal", "ANC_BLEEDING"),
]


@pytest.mark.parametrize("text,vt,code", ASK_WHAT_TO_DO_ROWS)
def test_asking_what_to_do_about_a_present_sign_is_red(text, vt, code):
    assert flags(text, vt) == red(code)


YES_NO_QUESTION_ROWS = [
    ("क्या खून आ रहा है", "antenatal", "ANC_BLEEDING"),
    ("क्या बच्चे को झटके आ रहे हैं", "newborn", "NB_CONVULSION"),
    ("क्या बुखार है", "antenatal", "ANC_FEVER"),
    ("क्या पानी निकल रहा है", "antenatal", "ANC_WATER_LEAKING"),
    ("सीता देवी क्या खून बह रहा है", "antenatal", "ANC_BLEEDING"),
    ("क्या बच्चा पी नहीं रहा", "child", "CH_CANNOT_DRINK"),
]


@pytest.mark.parametrize("text,vt,code", YES_NO_QUESTION_ROWS)
def test_a_yes_no_question_about_the_sign_stays_yellow(text, vt, code):
    assert flags(text, vt) == check(code)


CONDITION_ROWS = [
    ("अगर खून आए तो क्या करूँ", "antenatal", "ANC_BLEEDING"),
    ("अगर क्या करूँ खून आ रहा है", "antenatal", "ANC_BLEEDING"),
    ("यदि बुखार आए तो", "antenatal", "ANC_FEVER"),
]


@pytest.mark.parametrize("text,vt,code", CONDITION_ROWS)
def test_a_condition_stays_yellow_even_with_a_question_in_it(text, vt, code):
    assert flags(text, vt) == check(code)


# --- finding 13: कल and परसों as the date words of a follow-up or a referral -------------------

DATE_WORD_RED_ROWS = [
    ("बच्चे को झटके आए फॉलो अप कल", "newborn", "NB_CONVULSION"),
    ("खून आया फॉलो अप कल", "antenatal", "ANC_BLEEDING"),
    ("बुखार फॉलो अप परसों", "antenatal", "ANC_FEVER"),
    ("खून आया फॉलो अप परसों", "antenatal", "ANC_BLEEDING"),
    ("झटके आए कल पीएचसी जाना", "newborn", "NB_CONVULSION"),
    ("खून आया परसों अस्पताल जाना", "antenatal", "ANC_BLEEDING"),
    ("खून आ रहा है कल पीएचसी जाना", "antenatal", "ANC_BLEEDING"),
    ("फॉलो अप कल खून आया", "antenatal", "ANC_BLEEDING"),
    ("झटके आए कल फिर आना", "newborn", "NB_CONVULSION"),
    ("बुखार है कल फॉलो अप", "antenatal", "ANC_FEVER"),
]


@pytest.mark.parametrize("text,vt,code", DATE_WORD_RED_ROWS)
def test_a_follow_up_or_referral_date_word_does_not_make_a_sign_past(text, vt, code):
    assert flags(text, vt) == red(code)


DATE_WORD_NEGATED_ROWS = [
    ("फॉलो अप कल बुखार नहीं है", "antenatal"),
    ("फॉलो अप परसों बुखार नहीं है", "antenatal"),
    ("झटके नहीं आए कल पीएचसी जाना", "newborn"),
    ("बुखार नहीं है फॉलो अप कल", "antenatal"),
    ("खून नहीं आ रहा कल अस्पताल जाना", "antenatal"),
    ("बुखार नहीं है कल फिर आना", "antenatal"),
]


@pytest.mark.parametrize("text,vt", DATE_WORD_NEGATED_ROWS)
def test_a_negated_sign_with_a_date_word_raises_nothing(text, vt):
    assert flags(text, vt) == {}


PAST_MARKER_ROWS = [  # the past reading is still there when कल belongs to the sign
    ("कल बुखार था", "antenatal", "ANC_FEVER"),
    ("कल बुखार था फॉलो अप", "antenatal", "ANC_FEVER"),
    ("परसों बुखार था", "antenatal", "ANC_FEVER"),
    ("कल खून आया था", "antenatal", "ANC_BLEEDING"),
    ("कल बच्चे को झटके आए थे", "newborn", "NB_CONVULSION"),
    ("कल बुखार आया", "antenatal", "ANC_FEVER"),
]


@pytest.mark.parametrize("text,vt,code", PAST_MARKER_ROWS)
def test_कल_before_a_sign_with_a_past_verb_is_still_past(text, vt, code):
    assert flags(text, vt) == check(code)


def test_a_negated_past_sign_is_still_a_yellow_check():
    assert flags("कल बुखार नहीं था", "antenatal") == check("ANC_FEVER")


# --- finding 17: the child who does not wake up, in every inflection ----------------------------

NOT_WAKING_ROWS = [
    "बच्चा उठते नहीं",
    "बच्ची उठती नहीं",
    "बच्चा उठता नहीं",
    "बच्चा उठते ही नहीं",
    "बच्चा उठता ही नहीं",
    "बच्ची उठती ही नहीं",
    "बच्चा उठे नहीं",
    "बच्चा उठेगा नहीं",
    "बच्चे उठेंगे नहीं",
    "बच्चा उठ नहीं रहा",
    "बच्चा उठा नहीं",
    "बच्ची उठी नहीं",
]


@pytest.mark.parametrize("text", NOT_WAKING_ROWS)
def test_a_child_who_does_not_wake_up_is_red_in_every_inflection(text):
    assert flags(text, "child") == red("CH_LETHARGIC")


QUIET_WAKING_ROWS = [
    "बच्चा उठाया नहीं",
    "बच्चे को उठाते नहीं",
    "बच्चा उठता है",
    "बच्चा उठ गया",
    "बच्चा उठ रहा है",
    "बच्चा उठा",
]


@pytest.mark.parametrize("text", QUIET_WAKING_ROWS)
def test_a_child_who_wakes_or_was_not_picked_up_raises_nothing(text):
    assert flags(text, "child") == {}
