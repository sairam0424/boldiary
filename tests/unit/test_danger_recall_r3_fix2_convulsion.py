"""Second fix round for CH_CONVULSION (lane R3): another person's epilepsy and a jolting vehicle are no
child's fit, and the oblique "son" and "boy" wordings the table missed.

A fresh check found "बड़े भैया को मिर्गी के दौरे" and "बहन को मिर्गी का दौरा" raised for a child, and a car
that jolts on a bad road. Those rows must stay silent, and the same words said of the child must stay
red. All sign words are assumptions: needs clinician review; the rows go through the real extractor.
"""

import pytest
from app.domain.beneficiaries import load_roster
from app.domain.extract import extract
from tests.support.clock import NOW

ROSTER = load_roster()
CODE = "CH_CONVULSION"


def flags(text):
    record = extract(text, NOW, "child", ROSTER, None, None)
    return {f.code: f.level for f in record.danger_signs}


# --- another person's epilepsy -------------------------------------------------------------------------

OTHER_PERSON_ROWS = [
    "बड़े भैया को मिर्गी के दौरे पड़ते हैं",
    "बच्चे की बड़ी बहन को मिर्गी का दौरा पड़ा था",
    "दीदी को मिर्गी का दौरा पड़ता है",
    "जीजा जी को मिर्गी के दौरे पड़ते हैं",
    "भैया को मिर्गी का दौरा पड़ा",
    "बच्चे के चचेरे भाई को मिर्गी के दौरे पड़ते हैं",
    "बच्चे के पड़ोसी को मिर्गी का दौरा पड़ा",
]

THE_CHILDS_ROWS = [
    "बच्चे को मिर्गी का दौरा पड़ा",
    "बच्ची को मिर्गी के दौरे पड़ते हैं",
    "मेरे बेटे को मिर्गी का दौरा पड़ा",
]


@pytest.mark.parametrize("text", OTHER_PERSON_ROWS)
def test_another_persons_epilepsy_stays_silent(text):
    assert flags(text) == {}


@pytest.mark.parametrize("text", THE_CHILDS_ROWS)
def test_the_childs_epilepsy_stays_red(text):
    assert flags(text).get(CODE) == "red"


# --- a vehicle that jolts ------------------------------------------------------------------------------

VEHICLE_ROWS = [
    "बच्चे की कार में झटके लग रहे थे सड़क खराब थी",
    "बस में बहुत झटके लग रहे थे",
    "ट्रैक्टर में झटके लगे सड़क ऊबड़ खाबड़ है",
    "ऑटो में झटके लग रहे थे बच्चा हँस रहा था",
    "गाड़ी में झटके लगते हैं सड़क खराब है",
]

JERKS_ROWS = [
    "बच्चे को झटके आ रहे हैं",
    "बच्चे के हाथ पैर में झटके आए",
    "बच्ची को नींद में झटके आए और हाथ पैर अकड़ गए",
]


@pytest.mark.parametrize("text", VEHICLE_ROWS)
def test_a_jolting_vehicle_stays_silent(text):
    assert flags(text) == {}


@pytest.mark.parametrize("text", JERKS_ROWS)
def test_jerks_of_the_child_stay_flagged(text):
    assert CODE in flags(text)


# --- the oblique "son" and "boy" -----------------------------------------------------------------------

OBLIQUE_ROWS = [
    "मेरे बेटे को मिर्गी आती है",
    "हमारे लड़के को मिर्गी आती है",
    "छोटे बेटे को मिर्गी पड़ती है",
    "पोते को मिर्गी आती है",
    "मेरे बेटे को मिर्गी आ गई",
]


@pytest.mark.parametrize("text", OBLIQUE_ROWS)
def test_epilepsy_said_of_a_son_or_a_boy_is_red(text):
    assert flags(text).get(CODE) == "red"
