"""Lane DS, D2: a negator right after a copula, followed by a verb of its own, denies nothing.

"बुखार है नहीं खाया" says the fever is there and the patient has not eaten: the नहीं belongs to
the verb that follows it. It was read as "no fever" and the sign vanished with no check at all. It
is now a yellow check with the reason `negation_unclear`. The controls are the neighbours that must
not change: a denial that ends the sentence or goes on to a copula or a particle, a negator in front
of the sign, and the progressive forms that already raise red.
"""

import pytest
from app.domain.danger import detect_danger, load_signs
from app.domain.lexicon import load_lexicon
from app.domain.normalize import normalize, tokenize

SIGNS, LEX = load_signs(), load_lexicon()


def found(text, vt):
    clean = normalize(text)
    result = detect_danger(clean, tokenize(clean), vt, SIGNS, LEX)
    return {f.code: (f.level, f.reason) for f in result.flags}


UNCLEAR = ("check", "negation_unclear")

NEXT_VERB_ROWS = [
    ("बहू को बुखार है नहीं खाया", "antenatal", {"ANC_FEVER": UNCLEAR}),
    ("बहू को बुखार है नहीं पी पा रही", "antenatal", {"ANC_FEVER": UNCLEAR}),
    ("बुखार है नहीं उठ पाई", "antenatal", {"ANC_FEVER": UNCLEAR}),
    ("तेज बुखार है नहीं सो पाई", "antenatal", {"ANC_FEVER": UNCLEAR}),
    ("बुखार है नहीं पिया", "antenatal", {"ANC_FEVER": UNCLEAR}),
    ("पैरों में सूजन है नहीं चल पाती", "antenatal", {"ANC_SWELLING": UNCLEAR}),
    ("पैर सूज गए नहीं चल पा रही", "antenatal", {"ANC_SWELLING": UNCLEAR}),
    ("खून आ रहा है नहीं बोल पाई", "antenatal", {"ANC_BLEEDING": UNCLEAR}),
    ("माथे में बहुत दर्द है नहीं खा पाई", "antenatal", {"ANC_HEADACHE_VISION": UNCLEAR}),
    ("साँस फूल रही है नहीं खा पाई", "antenatal", {"ANC_BREATHLESS": UNCLEAR}),
    ("बच्चे को बुखार है नहीं पिया", "newborn", {"NB_COLD_OR_FEVER": UNCLEAR}),
    ("बच्चे को बुखार है नहीं पी पा रहा", "newborn", {"NB_COLD_OR_FEVER": UNCLEAR}),
    ("बच्चे को झटके आए नहीं खाया", "child", {"CH_CONVULSION": UNCLEAR}),
    ("बच्चे को झटके आए नहीं पिया", "child", {"CH_CONVULSION": UNCLEAR}),
    ("बच्चा सुस्त है नहीं हँस पा रहा", "child", {"CH_LETHARGIC": UNCLEAR}),
]


@pytest.mark.parametrize("text,vt,want", NEXT_VERB_ROWS)
def test_a_negator_that_starts_its_own_verb_does_not_deny_the_sign_before_it(text, vt, want):
    assert found(text, vt) == want


@pytest.mark.parametrize("text,vt,want", NEXT_VERB_ROWS)
def test_the_symptom_is_no_longer_a_clean_negation(text, vt, want):
    clean = normalize(text)
    symptoms = detect_danger(clean, tokenize(clean), vt, SIGNS, LEX).symptoms
    assert all(s.uncertain for s in symptoms if s.negated)


DENIAL_ROWS = [  # a denial: the sign is absent, nothing is raised
    ("बुखार है ही नहीं", "antenatal"),
    ("बुखार नहीं है", "antenatal"),
    ("बुखार है नहीं", "antenatal"),
    ("बुखार है नहीं तो ठीक है", "antenatal"),
    ("बुखार है नहीं बिल्कुल", "antenatal"),
    ("बुखार है नहीं है", "antenatal"),
    ("बुखार है नहीं दीदी", "antenatal"),
    ("बुखार है नहीं और खांसी है", "antenatal"),
    ("बुखार है नहीं पर खांसी है", "antenatal"),
    ("खून आया नहीं है", "antenatal"),
    ("खून आया नहीं", "antenatal"),
    ("बच्चा दूध पी रहा है नहीं तो", "newborn"),
]


@pytest.mark.parametrize("text,vt", DENIAL_ROWS)
def test_a_denial_that_ends_the_sentence_or_goes_on_to_a_copula_stays_hidden(text, vt):
    assert found(text, vt) == {}


STILL_RED_ROWS = [
    ("बुखार है नहीं खा रही", "antenatal", {"ANC_FEVER": ("red", "")}),
    ("बहू को बुखार है नहीं पी रही", "antenatal", {"ANC_FEVER": ("red", "")}),
    ("बुखार है, खाना नहीं खा रही", "antenatal", {"ANC_FEVER": ("red", "")}),
    ("बुखार है और पानी नहीं पी पा रही", "antenatal", {"ANC_FEVER": ("red", "")}),
    ("खून आ रहा है", "antenatal", {"ANC_BLEEDING": ("red", "")}),
]


@pytest.mark.parametrize("text,vt,want", STILL_RED_ROWS)
def test_a_present_sign_that_the_rules_already_raise_red_stays_red(text, vt, want):
    assert found(text, vt) == want
