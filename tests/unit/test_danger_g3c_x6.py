"""Verbal-noun sign phrases and the क्या that asks what to do (lane X6, findings 4 and 10).

Finding 4: a sign phrase that ends in a verbal noun ("खून आना", "साँस फूलना") is not a finished
predicate, so an adverb may bridge it to its negator, as it bridges a sign noun ("बुखार अब नहीं है").
A finished predicate ("खून आ रहा है ज़्यादा नहीं है", "खून आया अब नहीं है") still starts a new clause.

Finding 10: "क्या" makes a present sign a yes/no question (yellow) only when it stands directly in
front of the sign phrase. Any other word group between them is an exclamation or a request for
advice ("क्या बताएं", "क्या हो गया", "क्या बात है"), and the sign stays red.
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


# --- finding 4: adverb + negator after a verbal noun ---------------------------------------------

VERBAL_NOUN_PHRASES = [
    ("खून आना", "antenatal"),
    ("खून बहना", "antenatal"),
    ("पानी निकलना", "antenatal"),
    ("साँस फूलना", "antenatal"),
    ("खून गिरना", "antenatal"),
    ("पानी रिसना", "antenatal"),
    ("पैर सूजना", "antenatal"),
    ("खून जाना", "antenatal"),
    ("खून आना", "newborn"),
]
BRIDGING_TAILS = [
    "अब नहीं है",
    "बिल्कुल नहीं है",
    "भी नहीं है",
    "अभी नहीं है",
    "बिलकुल नहीं है",
    "कभी नहीं है",
    "ज़्यादा नहीं है",
    "अब भी नहीं है",
    "कभी नहीं हुआ",
    "तो नहीं है",
    "नहीं है",
]


@pytest.mark.parametrize("phrase,vt", VERBAL_NOUN_PHRASES)
@pytest.mark.parametrize("tail", BRIDGING_TAILS)
def test_an_adverb_bridges_a_verbal_noun_phrase_to_its_negator(phrase, vt, tail):
    assert flags(f"{phrase} {tail}", vt) == {}


HEADLINES = [
    "खून आना अब नहीं है",
    "खून आना बिल्कुल नहीं है",
    "खून आना भी नहीं है",
    "खून बहना अब नहीं है",
    "पानी निकलना अब नहीं है",
    "साँस फूलना बिल्कुल नहीं है",
    "साँस फूलना अब नहीं है",
]


@pytest.mark.parametrize("text", HEADLINES)
def test_the_headline_verbal_noun_sentences_are_negated(text):
    result = detect(text, "antenatal")
    assert result.flags == ()
    assert all(s.negated for s in result.symptoms)


FINISHED_PREDICATES = [
    "खून आ रहा है ज़्यादा नहीं है",
    "खून आ रहा है अब नहीं है",
    "खून आ रहा है बिल्कुल नहीं है",
    "खून बह रहा है ज़्यादा नहीं है",
    "खून आया अब नहीं है",
    "खून आया बिल्कुल नहीं है",
    "खून बहा अब नहीं है",
]


@pytest.mark.parametrize("text", FINISHED_PREDICATES)
def test_a_finished_predicate_still_starts_a_new_clause(text):
    assert flags(text, "antenatal") == {"ANC_BLEEDING": "red"}


NOUN_CONTROLS = [
    ("बुखार बिल्कुल नहीं है", "antenatal"),
    ("बुखार अब नहीं है", "antenatal"),
    ("बुखार भी नहीं है", "antenatal"),
    ("खून आना नहीं है", "antenatal"),
    ("साँस फूलना नहीं है", "antenatal"),
]


@pytest.mark.parametrize("text,vt", NOUN_CONTROLS)
def test_noun_and_plain_infinitive_negations_are_unchanged(text, vt):
    assert flags(text, vt) == {}


def test_a_present_infinitive_sign_without_a_negator_stays_red():
    assert flags("खून आना बंद नहीं हुआ", "antenatal") == {"ANC_BLEEDING": "red"}
    assert flags("खून आना है", "antenatal") == {"ANC_BLEEDING": "red"}


# --- finding 10: क्या that is not directly in front of the sign ---------------------------------

KYA_ASKS_WHAT_TO_DO = [
    "क्या बताएं खून आ रहा है",
    "क्या हो गया खून आ रहा है",
    "क्या बात है खून आ रहा है",
    "क्या दवा दूँ खून आ रहा है",
    "मैडम जी क्या बताएं खून आ रहा है",
    "पता नहीं क्या हुआ खून आ रहा है",
    "क्या बोलूँ खून आ रहा है",
    "क्या कहें खून आ रहा है",
    "क्या करूँ खून आ रहा है",
    "क्या बताऊँ खून बह रहा है",
    "क्या करना है खून आ रहा है",
    "क्या खाना दें खून आ रहा है",
]


@pytest.mark.parametrize("text", KYA_ASKS_WHAT_TO_DO)
def test_a_kya_that_asks_what_to_do_keeps_the_sign_red(text):
    assert flags(text, "antenatal") == {"ANC_BLEEDING": "red"}


KYA_OTHER_SIGNS = [
    ("क्या बताएं झटके आ रहे हैं", "antenatal", {"ANC_FITS": "red"}),
    ("क्या करें बच्चे को झटके आ रहे हैं", "newborn", {"NB_CONVULSION": "red"}),
    ("क्या दें बच्चा पी नहीं रहा", "child", {"CH_CANNOT_DRINK": "red"}),
    ("क्या हो गया बच्चा सुस्त है", "newborn", {"NB_LETHARGIC_LIMP": "red"}),
]


@pytest.mark.parametrize("text,vt,want", KYA_OTHER_SIGNS)
def test_the_class_holds_for_other_signs(text, vt, want):
    assert flags(text, vt) == want


KYA_DIRECTLY_BEFORE = [
    ("क्या खून आ रहा है", "antenatal", {"ANC_BLEEDING": "check"}),
    ("क्या खून बह रहा है", "antenatal", {"ANC_BLEEDING": "check"}),
    ("मैडम जी क्या खून आ रहा है", "antenatal", {"ANC_BLEEDING": "check"}),
    ("क्या झटके आ रहे हैं", "antenatal", {"ANC_FITS": "check"}),
    ("क्या बुखार है", "antenatal", {"ANC_FEVER": "check"}),
]


@pytest.mark.parametrize("text,vt,want", KYA_DIRECTLY_BEFORE)
def test_a_yes_no_question_directly_before_the_sign_stays_yellow(text, vt, want):
    assert flags(text, vt) == want


def test_a_condition_word_still_makes_the_sign_hypothetical():
    assert flags("अगर खून आए तो", "antenatal") == {"ANC_BLEEDING": "check"}
    assert flags("अगर बुखार आए तो क्या करें", "antenatal") == {"ANC_FEVER": "check"}


KYA_WITH_A_SUBJECT = [
    ("क्या बच्चे को झटके आ रहे हैं", "newborn", {"NB_CONVULSION": "check"}),
    ("क्या आपको खून आ रहा है", "antenatal", {"ANC_BLEEDING": "check"}),
    ("क्या सीता को खून आ रहा है", "antenatal", {"ANC_BLEEDING": "check"}),
    ("क्या बच्चे को बुखार है", "newborn", {"NB_COLD_OR_FEVER": "check"}),
]


@pytest.mark.parametrize("text,vt,want", KYA_WITH_A_SUBJECT)
def test_a_question_about_the_signs_subject_stays_yellow(text, vt, want):
    assert flags(text, vt) == want


KYA_ADVICE_WITH_A_SUBJECT = [
    ("क्या दें बच्चे को झटके आ रहे हैं", "newborn", {"NB_CONVULSION": "red"}),
    ("क्या बताएं बच्चे को झटके आ रहे हैं", "newborn", {"NB_CONVULSION": "red"}),
    ("क्या करूँ आपको खून आ रहा है", "antenatal", {"ANC_BLEEDING": "red"}),
    ("क्या हो गया बच्चे को झटके आ रहे हैं", "newborn", {"NB_CONVULSION": "red"}),
]


@pytest.mark.parametrize("text,vt,want", KYA_ADVICE_WITH_A_SUBJECT)
def test_advice_before_the_subject_keeps_the_sign_red(text, vt, want):
    assert flags(text, vt) == want
