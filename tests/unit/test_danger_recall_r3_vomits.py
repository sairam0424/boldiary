"""Recall of CH_VOMITS_EVERYTHING (lane R3): wordings the table never saw, and the routine sentences
the new wordings must leave alone.

Each group is one CLASS (a word family or a grammatical frame) with at least ten new variants that
must raise the sign, and nearby controls that must stay as they were: the sign denied, an object
that is turned over, a single vomit, a stomach that keeps its food. All sign words are
assumptions: needs clinician review.
"""

import pytest
from app.domain.danger import detect_danger, load_signs
from app.domain.lexicon import load_lexicon
from app.domain.normalize import normalize, tokenize

SIGNS, LEX = load_signs(), load_lexicon()
CODE = "CH_VOMITS_EVERYTHING"


def flags(text):
    clean = normalize(text)
    found = detect_danger(clean, tokenize(clean), "child", SIGNS, LEX)
    return {f.code: f.level for f in found.flags}


# --- a quantifier with a vomiting verb ------------------------------------------------------

EVERYTHING_ROWS = [
    "बच्चा जो भी पीता है सब उलट देता है",
    "बच्ची सब कुछ उलट देती है",
    "बच्चा जो खाता है उलट देता है",
    "बच्चा दूध पीते ही उलट देता है",
    "बच्चा जो भी पीता है उगल देता है",
    "बच्चे ने खाया पिया सब उगल दिया",
    "बच्चा जो भी पिलाओ सब पलट देता है",
    "बच्चा सब बाहर निकाल देता है",
    "बच्चे का सब कुछ बाहर आ जाता है",
    "बच्ची जो भी खाती है सब बाहर निकल आता है",
    "बच्चा जो कुछ खाता है सब निकाल देता है",
    "बच्ची पानी भी उलट देती है",
    "बच्चे ने सब उलट दिया",
    "बच्ची ने सब कुछ उलट दिया है",
    "बच्चे का खाया पिया सब निकल जाता है",
]

EVERYTHING_CONTROLS = [
    "बच्चा थाली उलट देता है",
    "बच्चा खिलौने उलट देता है",
    "बच्चे ने गिलास उलट दिया",
    "बच्चा सब पचा लेता है",
    "बच्चा सब खा लेता है",
    "बच्चा सब कुछ पी जाता है",
    "बच्चे ने उल्टी नहीं की",
    "बच्चा दूध पीकर उलटी नहीं करता",
    "बच्चा बाल्टी उलट देता है और खेलता है",
    "बच्चा बर्तन उलट देता है और हँसता है",
    "बच्चा दवा उगल देता है",
    "बच्चा सिरप उगल देता है",
    "बच्चा गोली उगल देता है",
    "बच्चा निप्पल उगल देता है",
    "बच्ची चूसनी उगल देती है",
]


@pytest.mark.parametrize("text", EVERYTHING_ROWS)
def test_everything_comes_back_up_is_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", EVERYTHING_CONTROLS)
def test_overturning_an_object_or_not_vomiting_is_silent(text):
    assert flags(text) == {}


# --- nothing stays in the stomach ------------------------------------------------------------

STAYS_ROWS = [
    "बच्चे के पेट में कुछ नहीं रुकता",
    "बच्चे के पेट में दूध नहीं टिकता",
    "बच्ची का पेट कुछ नहीं रखता",
    "बच्चे के पेट में पानी नहीं ठहरता",
    "बच्ची के पेट में कुछ भी नहीं टिक रहा",
    "बच्चे को दो घूँट भी पेट में नहीं रुकते",
    "बच्चा जो पीता है कुछ अंदर नहीं रुकता",
    "बच्चे के अंदर कुछ भी नहीं टिकता",
    "बच्चे को पानी तक नहीं टिक रहा",
    "बच्चे को दूध नहीं टिक रहा",
    "बच्ची के पेट में नहीं रुकता कुछ",
    "बच्चे के पेट में खाना नहीं टिक रहा",
    "बच्चे के पेट में रुकता नहीं कुछ",
    "बच्चे के पेट में दूध रुकता ही नहीं",
    "बच्ची के पेट में पानी टिकता नहीं",
    "बच्चे के पेट में कुछ भी रुक नहीं रहा",
]

STAYS_CONTROLS = [
    "बच्चे के पेट में दूध रुक रहा है",
    "बच्चे के पेट में सब टिक रहा है",
    "बच्चे का पेट ठीक है कोई दिक्कत नहीं",
    "बच्चे को खाना पच रहा है",
    "बच्चा गोद में नहीं टिक रहा",
    "बच्चे का बुखार नहीं रुक रहा",
    "बच्चे के पेट में कीड़े नहीं हैं",
]


@pytest.mark.parametrize("text", STAYS_ROWS)
def test_nothing_staying_in_the_stomach_is_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", STAYS_CONTROLS)
def test_a_stomach_that_keeps_food_and_a_restless_child_stay_silent(text):
    assert flags(text) == {}


# --- spellings (उलटी), कै, वमन, repetition ---------------------------------------------------

SPELLING_ROWS = [
    "बच्ची हर बार उलटी कर देती है",
    "बच्ची को रात भर कै पर कै होती रही",
    "बच्चे को उलटी पर उलटी हो रही है",
    "बच्चे को उल्टी पर उल्टी हो रही है",
    "बच्चा बार बार उलटी कर रहा है",
    "बच्चे को बार बार उल्टियाँ हो रही हैं",
    "बच्चे को हर बार उल्टी हो जाती है",
    "बच्ची को लगातार उलटियाँ हो रही हैं",
    "बच्चा सब उलटी कर देता है",
    "बच्चा सब कुछ उलटी में निकाल देता है",
    "बच्चे को बार बार वमन हो रहा है",
    "बच्चे को लगातार उल्टी आ रही है",
    "बच्चा खाते ही उलटी कर देता है",
    "बच्चे को उल्टी ही उल्टी हो रही है",
]

SPELLING_CONTROLS = [
    "बच्चे को उलटी नहीं हुई",
    "बच्चे को उल्टी की शिकायत नहीं है",
    "बच्चा उलटी नहीं कर रहा",
    "बच्चे को कै नहीं हो रही",
    "बच्चे को हर बार दस्त नहीं हुआ",
    "बच्चे को एक बार उलटी हुई थी",
    "बच्चे ने बार बार उलटी नहीं की",
]


@pytest.mark.parametrize("text", SPELLING_ROWS)
def test_spelling_and_regional_variants_of_repeated_vomiting_are_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", SPELLING_CONTROLS)
def test_a_denied_or_single_vomit_stays_below_red(text):
    assert flags(text).get(CODE) != "red"


# --- vomiting that does not stop, and the habitual "feed then vomit" -------------------------

HABITUAL_ROWS = [
    "बच्चे को उल्टी बंद नहीं हो रही",
    "बच्चे की उल्टी रुक नहीं रही",
    "बच्ची की उलटी नहीं रुक रही",
    "बच्चे को उलटी बंद नहीं हुई",
    "बच्चे को खाते ही उल्टी हो जाती है",
    "बच्ची को दूध पीते ही उलटी हो जाती है",
    "बच्चे को पिलाते ही उल्टी हो जाती है",
    "बच्चे को तुरंत उल्टी हो जाती है",
    "बच्चे को उसी वक्त उलटी हो जाती है",
    "बच्ची को खाते उलटी हो जाती है",
    "बच्चे की उल्टी अभी भी रुक नहीं रही",
]

HABITUAL_CONTROLS = [
    "बच्चे की उल्टी रुक गई है",
    "बच्चे को उल्टी बंद हो गई है",
    "बच्चे को उल्टी नहीं हो रही",
    "बच्चे को खाते ही नींद आ जाती है",
    "बच्चे को दूध पीते ही डकार आ जाती है",
    "बच्चे को तुरंत आराम मिल गया",
]


@pytest.mark.parametrize("text", HABITUAL_ROWS)
def test_vomiting_that_does_not_stop_or_follows_every_feed_is_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", HABITUAL_CONTROLS)
def test_vomiting_that_stopped_or_never_started_stays_silent(text):
    assert flags(text) == {}


# --- cannot hold anything down (रोक नहीं पाना) ----------------------------------------------------

HOLD_ROWS = [
    "बच्चा पानी नहीं रोक पा रहा",
    "बच्ची दूध नहीं रोक पाती",
    "बच्चा कुछ भी नहीं रोक पा रहा",
    "बच्चा पानी रोक नहीं पा रहा",
    "बच्ची दूध रोक नहीं पाती",
    "बच्चा कुछ रोक नहीं पाता",
    "बच्चे का पेट कुछ भी नहीं रोक पा रहा",
    "बच्चा पानी तक नहीं रोक पा रहा",
    "बच्ची एक घूँट भी पानी नहीं रोक पा रही",
    "बच्चा दूध भी नहीं रोक पा रहा",
]

HOLD_CONTROLS = [
    "बच्चा पानी रोक पा रहा है",
    "बच्चा आँसू नहीं रोक पा रहा था और रो रहा था",
    "बच्चा हँसी नहीं रोक पाता",
    "बच्चे ने दूध रोक लिया",
    "बच्चे ने पानी पिया और रोक लिया",
]


@pytest.mark.parametrize("text", HOLD_ROWS)
def test_not_holding_a_drink_down_is_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", HOLD_CONTROLS)
def test_holding_things_down_or_back_stays_silent(text):
    assert flags(text) == {}


# --- the loanword वोमिट (and वॉमिट), and "everything out" frames ------------------------------------

LOANWORD_ROWS = [
    "बच्चा बार बार वोमिट कर रहा है",
    "बच्चा सब वोमिट कर देता है",
    "बच्चा सब कुछ वोमिट कर देता है",
    "बच्ची वोमिट कर देती है",
    "बच्चा बार बार वॉमिट करता है",
    "बच्चा हर बार वोमिट कर देता है",
    "बच्चा लगातार वोमिट कर रहा है",
    "बच्ची सारा दूध वोमिट कर देती है",
    "बच्चे को वोमिटिंग बार बार हो रही है",
    "बच्चा सब वॉमिट कर देता है",
    "बच्चा सब कुछ बाहर निकाल देता है",
    "बच्ची जो भी पीती है सब बाहर निकाल देती है",
    "बच्चे ने जो पिया सब बाहर आ गया",
    "बच्ची को पानी पिलाया तो सब कुछ बाहर आ गया",
    "बच्चे ने जो खाया वह सब वापस आ गया",
    "बच्चा जो भी पीता है सब वापस आ जाता है",
]

LOANWORD_CONTROLS = [
    "बच्चे ने वोमिट नहीं किया",
    "बच्चे को वोमिटिंग की शिकायत नहीं है",
    "बच्चा कचरा बाहर निकाल देता है",
    "बच्चा खिलौने सब बाहर निकाल देता है",
    "बच्चा सामान सब बाहर निकाल देता है",
    "बच्चा खिलौने फेंक देता है",
    "सब लोग बाहर आ गए",
    "मीटिंग खत्म हुई तो सब बाहर आ गए",
    "बच्चा घर से बाहर आ गया",
    "बच्चे के पापा बाहर से वापस आ गए",
    "बच्चे ने पानी पिया और सब हजम कर लिया",
]


@pytest.mark.parametrize("text", LOANWORD_ROWS)
def test_the_loanword_for_vomiting_and_everything_out_are_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", LOANWORD_CONTROLS)
def test_a_denied_vomit_and_a_toddler_emptying_a_box_stay_silent(text):
    assert flags(text) != {CODE: "red"}


# --- past and hypothetical mentions are a yellow check, never silent ------------------------------

CHECK_ROWS = [
    "पिछले हफ्ते बच्चा सब उलट देता था",
    "कल रात बच्चे के पेट में कुछ नहीं टिकता था",
    "अगर बच्ची जो कुछ पिए सब उलट दे तो पीएचसी चलना",
    "अगर बच्चे के पेट में कुछ न रुके तो देर मत करना",
    "परसों बच्ची को कै पर कै होती रही थी",
    "पिछले हफ्ते बच्ची ने सब उगल दिया था",
    "अगर बच्चा सब कुछ उगल दे तो फौरन दिखाना",
    "पिछली बार बच्चे को बार बार उलटी हुई थी",
    "अगर बच्चा हर बार उलटी कर दे तो पीएचसी जाना",
    "अगर बच्चे को कै पर कै हो तो गाड़ी बुलाना",
    "पिछले हफ्ते बच्चे की उल्टी रुक नहीं रही थी",
    "अगर बच्चा पानी भी न रोक पाए तो अस्पताल जाना",
]


@pytest.mark.parametrize("text", CHECK_ROWS)
def test_a_past_or_hypothetical_vomit_everything_is_a_yellow_check(text):
    assert flags(text) == {CODE: "check"}
