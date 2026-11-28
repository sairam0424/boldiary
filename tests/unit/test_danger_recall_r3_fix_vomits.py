"""Fix round for CH_VOMITS_EVERYTHING (lane R3): a toddler's habits are no vomiting, and the holding
and keeping forms the first R3 wordings missed.

A fresh check found "सब निकाल देता" and "उगल देता" raised red on a toddler emptying a bag or
spitting out a vegetable. A spit or an emptying counts only next to a feed (a drink, a meal, a
"जो भी पिलाओ"); the rows below go through the real extractor, as the evaluation does. All sign words
are assumptions: needs clinician review.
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


# --- a toddler empties a bag or spits out food it dislikes ---------------------------------------

TODDLER_CONTROLS = [
    "बच्चा थैले से सब निकाल देता है",
    "बच्चा खाना मुँह में रखकर उगल देता है",
    "बच्चा सब्ज़ी मुँह से उगल देता है",
    "बच्चा दाल मुँह में रखकर उगल देता है",
    "बच्ची सब्ज़ी देखते ही मुँह बनाकर उगल देती है",
    "बच्चा खाना खाते खाते ठुनकता है और थोड़ा उगल देता है",
    "बच्चा दवा का स्वाद बुरा लगे तो उगल देता है",
    "बच्चा गोली मुँह में रखकर उगल देता है",
    "बच्चा अलमारी से सब कपड़े निकाल देता है",
    "बच्ची डिब्बे से सारे बिस्किट निकाल देती है",
    "बच्चा सब कुछ पलट देता है और हँसता है",
    "बच्चा सारी किताबें पलट देता है",
    "बच्चा सब निकाल देता है और फिर हँसता है",
    "बच्चा खाने में नखरे करता है और खाते ही उगल देता है",
    "बच्चा जो भी देते हैं उगल देता है और हँसता है",
    "बच्चा खाते खाते खाना निकाल देता है प्लेट से बाहर",
    "बच्चा पानी सब निकाल देता है बाल्टी से",
    "माँ दूध सब निकाल देती है पंप से",
    "बच्चा मुँह से बिस्किट निकाल देता है",
    "बच्चा बक्से से सब कुछ निकाल देता है",
    "बच्ची झोले से सब निकाल देती है",
    "बच्चा चावल मुँह में भरकर उगल देता है",
]

FEED_THEN_SPIT_ROWS = [
    "बच्चा जो भी पीता है सब उगल देता है",
    "बच्चा पीते ही सब उगल देता है",
    "बच्ची दूध पिलाते ही सब उगल देती है",
    "बच्चा जो भी खाता है सब निकाल देता है",
    "बच्ची खाते ही सब निकाल देती है",
    "बच्चा जो भी पिलाओ उगल देता है",
    "बच्ची दूध सब उगल देती है",
    "बच्चा जो भी पिलाओ सब पलट देता है",
    "बच्ची जो भी खिलाओ सब उगल देती है",
    "बच्चा खाते ही सब उगल देता है",
    "बच्ची पिलाते ही सब कुछ उगल देती है",
    "बच्चा जो भी देते हैं सब निकाल देता है",
    "बच्चा दूध पानी जो भी दो सब उगल देता है",
    "बच्चे ने जो पिया सब उगल दिया",
    "बच्चा जो पीता है तुरंत बाहर कर देता है",
    "बच्ची दूध पीते ही सारा उगल देती है",
    "बच्ची जो कुछ पीती है तुरंत उगल देती है",
]


@pytest.mark.parametrize("text", TODDLER_CONTROLS)
def test_a_toddler_emptying_a_bag_or_spitting_food_is_not_red(text):
    assert flags(text).get(CODE) != "red"


@pytest.mark.parametrize("text", FEED_THEN_SPIT_ROWS)
def test_everything_fed_coming_back_out_is_red(text):
    assert flags(text).get(CODE) == "red"


# --- past and hypothetical mentions with a feed named are a yellow check, never silent ----------------

CHECK_ROWS = [
    "पिछले हफ्ते बच्चा जो भी पिलाओ सब निकाल देता था",
    "अगर बच्ची जो पिए सब निकाल दे तो फौरन दिखाना",
    "कल बच्ची दूध पिलाते ही सब निकाल देती थी",
    "अगर बच्ची जो पिए उगल दे तो पीएचसी चलना",
]


@pytest.mark.parametrize("text", CHECK_ROWS)
def test_a_past_or_hypothetical_spit_of_a_feed_is_a_yellow_check(text):
    assert flags(text) == {CODE: "check"}


# --- the stomach does not keep it, the child cannot hold it in ---------------------------------------

KEEP_ROWS = [
    "बच्चे का पेट दूध नहीं रख पा रहा",
    "बच्ची पानी भी अंदर रोक नहीं पा रही",
    "बच्चे का पेट पानी नहीं रख पाता",
    "बच्चे का पेट खाना नहीं रख पा रहा",
    "बच्चा दूध अंदर नहीं रोक पा रहा",
    "बच्ची कुछ भी अंदर रोक नहीं पा रही",
    "बच्चे का पेट दूध रख नहीं पा रहा",
    "बच्चा पानी पेट में रोक नहीं पा रहा",
    "बच्ची का पेट पानी तक नहीं रख रहा",
    "बच्चे का पेट कुछ भी रख नहीं पा रहा",
]

KEEP_CONTROLS = [
    "बच्चा अपने आँसू अंदर रोक नहीं पाता",
    "बच्चा हँसी अंदर रोक नहीं पाता",
    "बच्चे का पेट दूध पचा लेता है",
    "बच्चे का पेट भरा हुआ है और दूध पेट में टिक रहा है",
    "बच्चा पानी अंदर रोक पा रहा है",
    "बच्चे का पेट दूध रख लेता है",
]


@pytest.mark.parametrize("text", KEEP_ROWS)
def test_a_stomach_that_cannot_keep_a_drink_is_red(text):
    assert flags(text).get(CODE) == "red"


@pytest.mark.parametrize("text", KEEP_CONTROLS)
def test_holding_back_tears_and_a_stomach_that_keeps_food_stay_silent(text):
    assert flags(text) == {}
