"""Fix round for CH_CANNOT_DRINK (lane R3): wordings with no object, a carer who cannot make the child
drink, and "not properly", which the first R3 phrases (all with an object) missed.

A fresh check found "बच्चा पीना नहीं चाहता", "पिलाओ तो पीता ही नहीं" and "ठीक से नहीं पी रहा" silent.
The rows below go through the real extractor, as the evaluation does; the controls keep a juice, a
tea, a medicine, an adult and a toy out of the sign. All sign words are assumptions: needs
clinician review.
"""

import pytest
from app.domain.beneficiaries import load_roster
from app.domain.extract import extract
from tests.support.clock import NOW

ROSTER = load_roster()
CODE = "CH_CANNOT_DRINK"


def flags(text):
    record = extract(text, NOW, "child", ROSTER, None, None)
    return {f.code: f.level for f in record.danger_signs}


# --- does not want to drink, with no object named -----------------------------------------------------

UNWILLING_ROWS = [
    "बच्चा पीना नहीं चाहता",
    "बच्चे का दूध पीने का मन नहीं करता",
    "बच्चे को पीने की इच्छा ही नहीं है",
    "बच्ची पीना नहीं चाहती",
    "बच्चा पीना ही नहीं चाहता",
    "बच्ची का पीने का मन नहीं करता",
    "बच्चे को दूध पीने की इच्छा नहीं है",
    "बच्चे का पानी पीने का मन नहीं करता",
    "बेटी पीना नहीं चाहती",
    "बच्चा अब पीना नहीं चाह रहा",
    "बच्चे का पीने का मन ही नहीं करता",
    "बिटिया पीना नहीं चाहती है",
    "बच्चे की पीने की इच्छा नहीं है",
    "बच्चा दूध पीने से मुँह फेर लेता है",
    "बच्चे को दूध पिलाने की कोशिश करो तो भी नहीं पीता",
    "बच्चा आज बिल्कुल पीना नहीं चाहता",
    "बच्चे का खाने पीने का मन नहीं करता",
]

UNWILLING_CONTROLS = [
    "बच्चा चाय पीना नहीं चाहता",
    "बच्चा जूस पीना नहीं चाहता पर दूध पीता है",
    "बच्चा काढ़ा पीना नहीं चाहता",
    "बच्चा दवा पीना नहीं चाहता",
    "बच्चा गाय का दूध पीना नहीं चाहता",
    "मेरा चाय पीने का मन नहीं करता",
    "बच्चा पीना चाहता है",
    "बच्चे का दूध पीने का मन करता है और वह रोता है",
    "बच्चा सिरप पीना नहीं चाहता",
    "बच्चे का दवा पीने का मन नहीं करता",
    "बच्चा दवा पीने से मुँह फेर लेता है",
    "बच्चा काढ़ा पीने से मुँह फेर लेता है",
]


@pytest.mark.parametrize("text", UNWILLING_ROWS)
def test_not_wanting_to_drink_with_no_object_is_red(text):
    assert flags(text).get(CODE) == "red"


@pytest.mark.parametrize("text", UNWILLING_CONTROLS)
def test_a_dislike_of_tea_juice_or_medicine_and_an_adult_stay_silent(text):
    assert flags(text) == {}


# --- the carer cannot make the child drink ---------------------------------------------------------------

CARER_ROWS = [
    "बच्चे को कितना भी पिलाओ पीता ही नहीं",
    "बच्चा पिलाने पर भी नहीं पीता",
    "बच्ची को पिलाओ तो भी नहीं पीती",
    "बच्चा पिलाओ तो पीता ही नहीं है",
    "बच्ची को पिलाने से भी नहीं पीती",
    "बच्चा पिलाते हैं तो भी नहीं पीता",
    "बच्चे को पिलाओ पर वह नहीं पीता",
    "बच्ची पिलाने पर नहीं पीती",
    "हम पिलाते हैं पर बच्चा पीता नहीं",
    "बच्चे को कितनी बार पिलाओ बच्चा पीता नहीं है",
]

CARER_CONTROLS = [
    "बच्चे को पिलाओ तो खुशी से पी लेता है",
    "बच्चे को पानी भी पिलाओ तो पी लेता है",
    "पापा शराब नहीं पीते",
    "बच्चे के पापा चाय पीते नहीं हैं",
    "मैं चाय नहीं पीती",
    "बच्चा पानी को छोड़कर कुछ भी पीता नहीं",
    "बच्चे को दवा पिलाओ तो वह नहीं पीता पर शहद में मिलाकर पी लेता है",
    "बच्चे को काढ़ा पिलाओ तो नहीं पीता कड़वा लगता है",
    "दादा जी को चाय पिलाओ तो नहीं पीते",
    "माँ बच्चे को पिलाओ पिलाओ कहकर दूध देती है",
]


@pytest.mark.parametrize("text", CARER_ROWS)
def test_a_child_that_will_not_drink_what_is_offered_is_red(text):
    assert flags(text).get(CODE) == "red"


@pytest.mark.parametrize("text", CARER_CONTROLS)
def test_a_child_that_drinks_and_a_grown_up_who_does_not_stay_silent(text):
    assert flags(text) == {}


# --- "not properly", and "nothing at all" -------------------------------------------------------------

PROPERLY_ROWS = [
    "बच्चा ठीक से नहीं पी रहा",
    "बच्चा कुछ भी पी नहीं रहा",
    "बच्ची ठीक से नहीं पी पा रही",
    "बच्चा अच्छे से नहीं पी रहा",
    "बच्चा सही से नहीं पी रहा",
    "बच्चा आज कुछ भी पी नहीं रहा",
    "बच्ची कुछ पी नहीं रही",
    "बच्चा ठीक से पी नहीं रहा",
    "बच्चा ठीक से नहीं पी पाता",
]

PROPERLY_CONTROLS = [
    "बच्चा ठीक से नहीं बैठ पा रहा",
    "बच्चा ठीक से नहीं चल पा रहा है",
    "बच्चा कुछ भी बोल नहीं रहा पर खेल रहा है",
    "बच्चा ठीक से नहीं पकड़ता खिलौना",
    "बच्चा ठीक से नहीं सो पा रहा है पर दूध पी रहा है",
    "बच्चा कुछ पी नहीं सकता क्योंकि डॉक्टर ने मना किया है",
    "बच्चा कुछ भी खा नहीं रहा पर दूध पी रहा है",
]


@pytest.mark.parametrize("text", PROPERLY_ROWS)
def test_not_drinking_properly_or_not_drinking_anything_is_red(text):
    assert flags(text).get(CODE) == "red"


@pytest.mark.parametrize("text", PROPERLY_CONTROLS)
def test_other_things_done_badly_stay_silent(text):
    assert flags(text) == {}
