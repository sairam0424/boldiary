"""Second fix round for CH_VOMITS_EVERYTHING (lane R3): "nothing stays" about a hand or a pan, and
"told everything" are no vomiting, and the "comes straight back out" wordings the table missed.

A fresh check found "कुछ नहीं टिकता" raised red for a hand that holds nothing and "दूध नहीं टिकता"
for milk that turns in the heat, and "सब उगल दीं" raised red for a child that told its mother
everything. A "nothing stays" counts only next to the child, the stomach or a feed; the rows below go
through the real extractor. All sign words are assumptions: needs clinician review.
"""

import pytest
from app.domain.beneficiaries import load_roster
from app.domain.extract import extract
from tests.support.clock import NOW

ROSTER = load_roster()
CODE = "CH_VOMITS_EVERYTHING"


def flags(text):
    record = extract(text, NOW, "child", ROSTER, None, None)
    return {f.code: f.level for f in record.danger_signs}


# --- "nothing stays" about a hand, a pan or milk in the heat --------------------------------------------

NOT_THE_STOMACH_ROWS = [
    "बच्चे के हाथ में कुछ नहीं टिकता",
    "गर्मी में दूध नहीं टिकता फट जाता है",
    "बारिश में छत पर पानी नहीं टिकता",
    "बच्चे के पास पैसे कुछ नहीं टिकते",
    "इस बर्तन में पानी नहीं टिकता",
]

STOMACH_ROWS = [
    "बच्चे को कुछ नहीं टिकता",
    "बच्चे को दूध नहीं टिकता",
    "बच्ची को खाया पिया कुछ नहीं टिकता",
    "बच्चे के पेट में कुछ नहीं टिकता",
    "बच्चे के पेट में दूध नहीं टिकता",
    "बच्ची जो पीती है कुछ नहीं टिकता",
]


@pytest.mark.parametrize("text", NOT_THE_STOMACH_ROWS)
def test_nothing_stays_in_a_hand_or_a_pan_stays_silent(text):
    assert flags(text) == {}


@pytest.mark.parametrize("text", STOMACH_ROWS)
def test_nothing_stays_for_the_child_or_in_its_stomach_is_red(text):
    assert flags(text).get(CODE) == "red"


# --- "told everything" ---------------------------------------------------------------------------------

IDIOM_ROWS = [
    "बच्चे ने स्कूल की सारी बातें माँ को सब उगल दीं",
    "बच्चा सारे राज़ पापा को सब उगल देता है",
    "बच्ची ने टीचर को सारी बात सब उगल दी",
    "बच्चे ने सारे राज़ सब उगल दिए",
    "बच्चा सारी कहानी सब उगल देता है",
]

STILL_VOMITS_ROWS = [
    "बच्ची जो पीती है सब उगल देती है",
    "बच्चे ने दूध सब उगल दिया",
    "बच्ची दूध पिलाते ही सब उगल देती है",
]


@pytest.mark.parametrize("text", IDIOM_ROWS)
def test_a_child_that_blabs_everything_stays_silent(text):
    assert flags(text) == {}


@pytest.mark.parametrize("text", STILL_VOMITS_ROWS)
def test_a_child_that_throws_up_everything_stays_red(text):
    assert flags(text).get(CODE) == "red"


# --- comes straight back out ---------------------------------------------------------------------------

BACK_OUT_ROWS = [
    "बच्चे को कुछ भी पिलाओ तुरंत बाहर निकल आता है",
    "बच्चे को चम्मच से पानी दो तो उगल देता है सब",
    "बच्ची को दूध पिलाओ तुरंत बाहर निकल आता है",
    "बच्चे को कुछ भी खिलाओ तुरंत बाहर आ जाता है",
    "बच्चे को पानी दो तो सब उगल देती है",
]

BACK_OUT_CONTROLS = [
    "बच्चा खेल के बाद तुरंत बाहर निकल आता है",
    "बच्चे को कुछ भी पिलाओ तो खुशी से पी लेता है",
    "बच्चे को चम्मच से पानी दो तो पी लेता है",
]


@pytest.mark.parametrize("text", BACK_OUT_ROWS)
def test_what_is_given_coming_straight_back_out_is_red(text):
    assert flags(text).get(CODE) == "red"


@pytest.mark.parametrize("text", BACK_OUT_CONTROLS)
def test_a_child_that_keeps_the_drink_down_stays_silent(text):
    assert flags(text) == {}
