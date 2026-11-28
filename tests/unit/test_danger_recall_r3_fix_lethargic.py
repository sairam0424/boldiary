"""Fix round for CH_LETHARGIC (lane R3): ordinary sleep, light and shyness are no lethargy, and the
wake-on-a-stimulus forms the first R3 wordings missed.

A fresh check found a child who keeps its eyes shut in bright light, sleeps after a feed, is tired
out after play, or knows only its mother raised red. A sign that cannot be told from that needs a
stimulus beside it (a shake, a call, a long span of hours) to be red; the rows below go through the
real extractor, as the evaluation does. All sign words are assumptions: needs clinician review.
"""

import pytest
from app.domain.beneficiaries import load_roster
from app.domain.extract import extract
from tests.support.clock import NOW

ROSTER = load_roster()
CODE = "CH_LETHARGIC"


def flags(text):
    record = extract(text, NOW, "child", ROSTER, None, None)
    return {f.code: f.level for f in record.danger_signs}


# --- eyes shut in the light, in sleep or from shyness; sleep, tiredness and shyness -------------------

ORDINARY_CONTROLS = [
    "तेज़ रोशनी में बच्चा आँख नहीं खोलता",
    "बच्चा सोते वक़्त आँख नहीं खोलता",
    "बच्चा नींद में आँख नहीं खोलता और फिर सो जाता है",
    "बच्चा धूप में आँख नहीं खोल पाता",
    "बच्ची सोते हुए आँखें नहीं खोलती",
    "बच्चा शर्म से आँख नहीं खोलता और मुँह छिपा लेता है",
    "बच्चा दूध पीकर बस सोता रहता है",
    "बच्चा आजकल बहुत सो रहा है",
    "बच्चा दिन भर सोता रहता है रात को जागता है",
    "बच्चा दिन भर सोया रहता है फिर शाम को खूब खेलता है",
    "बच्चा बुखार उतरने के बाद बहुत सो रहा है और माँ को पहचानता है",
    "बच्चा खेलकर थक गया और निढाल होकर सो गया",
    "बच्चा थककर निढाल हो गया और सो गया",
    "बच्चा खेलकर निढाल हो गया फिर दूध पीकर सो गया",
    "बच्ची दौड़ भाग करके निढाल होकर गिर पड़ी और हँस पड़ी",
    "बच्चा किसी को नहीं पहचानता पर माँ को पहचानता है",
    "बच्चा किसी को नहीं पहचानता सिर्फ माँ को पहचानता है",
    "बच्चा किसी को नहीं पहचान रहा पर माँ को पहचान रहा है",
    "बच्चा अजनबियों को नहीं पहचानता और रोने लगता है",
    "बच्चा दादा जी को नहीं पहचानता क्योंकि वे पहली बार आए हैं",
    "दादा जी माँ को पहचान नहीं पा रहे",
    "नाना जी मम्मी को नहीं पहचानते उनकी याददाश्त कमज़ोर है",
    "दादी माँ को नहीं पहचान रहीं उन्हें भूलने की बीमारी है",
    "बच्चा सिर्फ सोता ही रहता है",
    "बच्ची दिन भर सोती रहती है और शाम को खेलती है",
    "बच्ची आँख नहीं खोलती",
    "बच्चा बस सोया रहता है",
    "बच्चा सारा दिन सोता रहता है",
    "बच्ची दिन भर सोई रहती है",
    "बच्चा बस सोता रहता है",
    "बच्ची बस सोती रहती है",
    "बच्चा दिन भर सोया रहता है",
    "बच्ची सारा दिन सोई रहती है",
    "बच्चा आज बस सोया ही रहा",
    "बच्चा लगातार सोया रहता है",
    "बच्चा बहुत ज्यादा सो रहा है",
    "बच्चा बहुत सोया रहता है",
    "बच्चा लगातार सोता रहता है",
    "बच्ची लगातार सोई रहती है",
    "कल बच्ची दिन भर सोई रहती थी",
    "बच्चा बस पड़ा रहता है और कुछ नहीं करता",
    "बच्चा खेलने के बाद निढाल है और सो गया",
    "बच्चा सुबह से आँख नहीं खोल पा रहा आँख चिपक गई है",
    "बच्ची दो दिन से आँख नहीं खोलती आँख में पीप है",
    "बच्ची बस पड़ी रहती है",
    "बच्चा बस पड़ा रहता है",
    "बच्चा झूले में बस पड़ा रहता है और हँसता है",
]

LETHARGY_WITH_A_STIMULUS = [
    "बच्चा सुबह से आँख नहीं खोल रहा",
    "बच्चा रात से आँखें नहीं खोल रहा",
    "बच्चे को जगाओ तो भी आँखें नहीं खोलता",
    "बच्चे को हिलाओ तो भी आँखें नहीं खोलता",
    "बच्ची को जगाने पर भी आँखें नहीं खोलती",
    "बच्चा निढाल पड़ा है",
    "बच्चा आज सुबह से निढाल है",
    "बच्ची निढाल सी लग रही है",
    "बच्चा माँ को नहीं पहचान रहा",
    "बच्चा किसी को नहीं पहचान रहा",
    "बच्ची किसी को भी पहचान नहीं रही",
    "बच्चा दिन भर सोया रहा और जगाने पर भी नहीं जागा",
]


@pytest.mark.parametrize("text", ORDINARY_CONTROLS)
def test_ordinary_sleep_light_shyness_and_an_elder_are_not_red(text):
    assert flags(text).get(CODE) != "red"


@pytest.mark.parametrize("text", LETHARGY_WITH_A_STIMULUS)
def test_the_same_words_next_to_a_stimulus_or_a_span_are_red(text):
    assert flags(text).get(CODE) == "red"


# --- does not wake or answer: a subject between the stimulus and the verb, a past verb, an order -----

WAKE_VARIANT_ROWS = [
    "बच्चा आवाज़ देने पर नहीं जागता",
    "बच्चा आवाज़ देने पर भी नहीं जागता",
    "बच्ची को आवाज़ दो तो भी नहीं जागती",
    "बच्चे को झकझोरा पर जवाब नहीं दिया",
    "हिलाने पर भी बच्चा नहीं उठ रहा",
    "बच्चा पुकारने पर भी नहीं उठता",
    "बच्चा झकझोरने पर भी नहीं जागता",
    "बच्ची को पुकारो तो भी नहीं उठती",
    "बच्चे को हिलाया पर वह नहीं जागा",
    "जगाने पर भी बच्ची नहीं उठी",
    "आवाज़ लगाने पर भी बच्चा नहीं जागा",
    "बच्चे को जगाया तो भी नहीं जागा",
    "बच्ची को झिंझोड़ा तो भी कोई हरकत नहीं हुई",
    "उठाने पर भी बच्चा जवाब नहीं देता",
    "बच्चे को बुलाओ तो भी बच्चा नहीं बोलता",
    "बच्चे को थपथपाया पर वह नहीं उठा",
    "आवाज़ देने पर भी बच्ची कोई जवाब नहीं देती",
    "बच्चे को हिलाओ तो भी वह नहीं उठता",
    "बच्ची को जगाने की कोशिश की पर नहीं जागी",
    "बच्चे को कई बार आवाज़ दी पर वह नहीं उठा",
    "बच्चा झकझोरने पर भी नहीं हिलता",
    "बच्ची को कितना भी हिलाओ नहीं उठती",
    "बच्चे को कितना भी जगाओ नहीं जागता",
    "बच्चा आवाज़ लगाने पर भी आँख नहीं खोलता",
    "बच्चा बिल्कुल हिल नहीं रहा",
    "बच्चे में कोई हरकत नहीं है",
]

WAKE_VARIANT_CONTROLS = [
    "बच्चा आवाज़ देने पर तुरंत जाग जाता है",
    "बच्चे को झकझोरा नहीं बस आवाज़ दी तो उठ गया",
    "हिलाने पर बच्चा हँसने लगता है",
    "बच्चा आवाज़ देने पर पलटकर देखता है और मुस्कुराता है",
    "बच्ची को जगाया तो उठकर खेलने लगी",
    "बच्चे को पुकारो तो जवाब देता है",
    "पड़ोसी को आवाज़ दी तो कोई जवाब नहीं आया",
    "बच्चा पुकारने पर पलटकर हँसता है",
    "बच्चा हिलाने पर रोने लगता है",
]


@pytest.mark.parametrize("text", WAKE_VARIANT_ROWS)
def test_not_waking_to_a_voice_or_a_shake_in_other_word_orders_is_red(text):
    assert flags(text).get(CODE) == "red"


@pytest.mark.parametrize("text", WAKE_VARIANT_CONTROLS)
def test_a_child_that_wakes_or_answers_stays_silent(text):
    assert flags(text) == {}


# --- limp with an adverb in between ------------------------------------------------------------------

LIMP_VARIANT_ROWS = [
    "बच्चा एकदम ढीला पड़ा है",
    "बच्चा पूरा ढीला पड़ गया है",
    "बच्ची एकदम ढीली पड़ी है",
    "बच्चा पूरी तरह ढीला पड़ा है",
    "बच्ची पूरी तरह से ढीली हो गई है",
    "बच्चा एकदम ढीला हो गया है",
]

LIMP_VARIANT_CONTROLS = [
    "बच्चे के कपड़े एकदम ढीले हो गए हैं",
    "रस्सी एकदम ढीली पड़ गई",
    "बच्चे का पजामा पूरा ढीला हो गया है",
]


@pytest.mark.parametrize("text", LIMP_VARIANT_ROWS)
def test_a_limp_child_with_an_adverb_is_red(text):
    assert flags(text).get(CODE) == "red"


@pytest.mark.parametrize("text", LIMP_VARIANT_CONTROLS)
def test_loose_clothes_and_a_loose_rope_stay_silent(text):
    assert flags(text) == {}
