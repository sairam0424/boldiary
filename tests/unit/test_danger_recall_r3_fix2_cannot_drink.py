"""Second fix round for CH_CANNOT_DRINK (lane R3): a grown-up not buying milk, weaning and a refused
bottle are no inability to drink, and the "if offered it, still not drinking", "wants no drink",
"neither milk nor water", chest and latch wordings the table still missed.

A fresh check found "दूध नहीं लिया" raised red for a father who did not buy milk, and weaning raised
red on the first release too. Those rows must stay silent, and the same words said of the child must
stay red. All sign words are assumptions: needs clinician review; the rows go through the real
extractor.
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


# --- "did not take milk" said of a grown-up who did not buy it ----------------------------------------

BOUGHT_ROWS = [
    "पापा ने बच्चे के लिए दूध नहीं लिया",
    "माँ ने आज दुकान से दूध नहीं लिया",
    "दादी ने सुबह डेयरी से दूध नहीं लिया",
    "मैंने बाज़ार से दूध नहीं लिया",
    "हमने इस महीने पैकेट का दूध नहीं लिया",
    "पापा ने घर के लिए दूध नहीं लिया",
]

TOOK_ROWS = [
    "बच्चे ने दूध नहीं लिया",
    "बच्ची ने आज दूध नहीं लिया",
    "बच्ची दूध नहीं ले पा रही",
    "बच्चे ने आज छाती से दूध नहीं लिया",
]


@pytest.mark.parametrize("text", BOUGHT_ROWS)
def test_a_grown_up_not_buying_milk_stays_silent(text):
    assert flags(text) == {}


@pytest.mark.parametrize("text", TOOK_ROWS)
def test_a_child_that_did_not_take_milk_is_red(text):
    assert flags(text).get(CODE) == "red"


# --- weaning and a refused bottle ---------------------------------------------------------------------

WEANING_ROWS = [
    "बच्चा अब माँ का दूध नहीं पीता छह महीने के बाद ऊपर का खाना खाता है",
    "बच्चे ने दूध पीना छोड़ दिया क्योंकि अब वो रोटी खाता है",
    "बच्चा अब बोतल से दूध नहीं पीता कटोरी चम्मच से पीता है",
    "बच्ची अब बोतल का दूध नहीं पीती कटोरी से पीती है",
    "बच्चा अब छाती का दूध नहीं पीता ऊपर का खाना खाता है",
    "बच्चा अब दूध नहीं पीता सिर्फ खाना खाता है",
    "बच्ची ने दूध पीना छोड़ दिया क्योंकि अब वह दाल चावल खाती है",
]

NOT_WEANING_ROWS = [
    "बच्चा अब दूध नहीं पी रहा",
    "बच्चे ने दूध पीना छोड़ दिया क्योंकि उसे उल्टी हो रही है",
    "बच्ची अब पानी नहीं पी पा रही",
    "बच्चा अब माँ का दूध नहीं पी रहा",
]


@pytest.mark.parametrize("text", WEANING_ROWS)
def test_weaning_and_a_changed_way_of_drinking_stay_silent(text):
    assert flags(text) == {}


@pytest.mark.parametrize("text", NOT_WEANING_ROWS)
def test_a_child_that_is_not_drinking_now_stays_flagged(text):
    assert flags(text).get(CODE) == "red"


# --- still not drinking when it is given, wants no drink, neither milk nor water ---------------------

GIVEN_ROWS = [
    "बच्चे को चम्मच से दूध दो तो भी नहीं पी रहा",
    "बच्ची को कटोरी से पानी दो तो भी नहीं पीती",
    "बच्चे को दूध दो तो नहीं पीता",
    "बच्चे को पानी देने पर नहीं पीता",
]

WANTS_NO_DRINK_ROWS = [
    "बच्चा सुबह से कुछ भी पीना नहीं चाहता",
    "बच्ची कुछ भी पीना नहीं चाहती",
    "बच्ची बोतल से भी पीना नहीं चाहती",
    "बच्चा पानी भी पीना नहीं चाहता",
    "बच्ची दूध भी पीना नहीं चाहती",
]

NEITHER_ROWS = [
    "बच्चा न दूध ले रहा है न पानी",
    "बच्चा न पानी पी रहा है न दूध",
    "बच्चा न दूध पीता है न पानी",
]

CHEST_AND_LATCH_ROWS = [
    "बच्चा छाती नहीं पी रहा",
    "बच्ची स्तन नहीं पी रही",
    "बच्चा ठीक से नहीं पकड़ पा रहा",
    "बच्ची ठीक से नहीं पकड़ पा रही",
    "बच्चा मुँह से दूध बाहर निकाल देता है पीता नहीं",
]

MISSED_ROWS = GIVEN_ROWS + WANTS_NO_DRINK_ROWS + NEITHER_ROWS + CHEST_AND_LATCH_ROWS

MISSED_CONTROLS = [
    "बच्चे को दूध दो तो पी लेता है",
    "बच्चा बोतल से पीना नहीं चाहता चम्मच से पी लेता है",
    "बच्चा न रोता है न हँसता है बस खेलता है",
    "बच्चा न खिलौना लेता है न किताब",
    "बच्चा ठीक से नहीं पकड़ता खिलौना",
    "बच्चा छाती नहीं छोड़ता",
]


@pytest.mark.parametrize("text", MISSED_ROWS)
def test_the_wordings_the_table_missed_are_red(text):
    assert flags(text).get(CODE) == "red"


@pytest.mark.parametrize("text", MISSED_CONTROLS)
def test_a_child_that_drinks_or_other_neither_nor_wordings_stay_silent(text):
    assert flags(text) == {}
