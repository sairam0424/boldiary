"""Recall of the newborn danger signs on wordings the first rules never saw (G4 lane R2).

Each class is one rule, written as a list of new spoken variants plus controls that must not change:
the sign explicitly denied, a non-clinical use of the same word (a medicine, an idiom, a visit, warm
clothes), another person, a past or hypothetical mention (a yellow check, never red and never silent)
and the behaviour the earlier rounds fixed. Every sign word is an assumption: needs clinician review.
Negation-scope classes belong to lane R4 and are not tested here. The "round two" classes at the end
answer a fresh verifier: false alarms of the broad words, wider visit, relative and medicine wordings,
and a guard that no sentence of the DEV or held-out sets is copied into these tests or the goldens.
The "round three" classes answer the next verifier: a tired grown-up or a lifeless thing is no limp
baby (the word for the baby must stand next to the sign word), a fit that began in a vehicle is never
hidden, more present wordings, and a guard on shared word runs instead of whole clauses.
"""

import ast
import json
from pathlib import Path

import pytest
from app.domain.danger import detect_danger, load_signs
from app.domain.lexicon import load_lexicon
from app.domain.normalize import normalize, tokenize

SIGNS, LEX = load_signs(), load_lexicon()
NB = "newborn"
MIN_COPY_WORDS = 3  # a literal this short is a phrase of the language, not a copied sentence


def flags(text, vt=NB):
    clean = normalize(text)
    return {f.code: f.level for f in detect_danger(clean, tokenize(clean), vt, SIGNS, LEX).flags}


def own(text, code):
    """The level of one sign for a sentence, or None when it is not raised."""
    return flags(text).get(code)


def table(code, level, *texts):
    return [(text, code, level) for text in texts]


# --- class 1: a baby that will not latch, suck or take the feed (NB_NOT_FEEDING) -----------------

FEEDING_REFUSAL = table(
    "NB_NOT_FEEDING",
    "red",
    "बच्ची छाती नहीं पकड़ रही है",
    "बच्चा स्तन नहीं पकड़ पा रहा",
    "बच्चा स्तन से नहीं लग रहा",
    "नवजात माँ का स्तन नहीं ले रहा",
    "बच्चा दूध नहीं चूस रहा आज",
    "मुन्नी को दूध चूसना नहीं आता",
    "बच्चा दूध नहीं खींच पा रहा",
    "बच्चा पिलाने बैठो तो मुँह नहीं खोल रहा",
    "लल्ला दूध पीता ही नहीं है",
    "बच्ची दूध पीती नहीं है सुबह से",
    "बच्चे ने दूध पिया नहीं सुबह से",
    "बच्चा बोतल से भी नहीं पी रहा",
    "बच्चा चम्मच से भी नहीं पी रहा",
    "बच्चा दूध से मुँह फेर लेता है",
    "बच्ची ने दूध लेने से मना कर दिया",
    "बच्चा पीने से मना कर रहा है",
    "बच्चा पीना ही छोड़ बैठा है",
    "बच्चा फीड नहीं ले रहा",
    "बच्चा फीडिंग नहीं कर रहा",
    "बच्चा ब्रेस्ट नहीं पकड़ रहा",
    "बच्ची पिलाने पर भी नहीं पी रही",
    "बेबी माँ का दूध नहीं पी रहा",
    "बच्चा स्तन न पकड़े तो अस्पताल ले जाना",
)
FEEDING_REFUSAL_PRESENT = [row for row in FEEDING_REFUSAL if "तो अस्पताल" not in row[0]]

FEEDING_CONTROLS = [
    "बच्चा स्तन अच्छे से पकड़ रहा है",
    "बच्ची दूध पीती है और चूसती भी ठीक से है",
    "बच्चा दूध पी रहा है पर पानी नहीं पीता",
    "छह महीने तक बच्चे को पानी नहीं पिलाना है",
    "माँ को समझाया कि बच्चे को स्तन से ठीक से लगाकर पिलाए",
    "माँ ने बच्चे को आज तीन बार फीड कराया",
    "माँ पानी नहीं पी रही है",
    "बच्चा फीड लेकर सो गया है",
    "बच्चे का वज़न लिया और दूध ठीक पी रहा है",
]


@pytest.mark.parametrize("text,code,level", FEEDING_REFUSAL_PRESENT)
def test_refusal_wordings_raise_red(text, code, level):
    assert own(text, code) == level


def test_a_refusal_wording_in_a_condition_is_a_check_not_silence():
    assert own("बच्चा स्तन न पकड़े तो अस्पताल ले जाना", "NB_NOT_FEEDING") == "check"
    assert own("माँ को बताया कि बच्चा छाती न पकड़े तो फौरन दिखाना", "NB_NOT_FEEDING") == "check"


@pytest.mark.parametrize("text", FEEDING_CONTROLS)
def test_feeding_controls_stay_silent(text):
    assert flags(text) == {}


@pytest.mark.parametrize(
    "text",
    [
        "मम्मी ने कहा बच्ची का दूध पीना बंद नहीं हुआ",
        "बच्चा दूध पीना बंद नहीं हुआ है",
        "बच्चे ने दूध पीना छोड़ा नहीं है",
        "बच्ची ने दूध पीना छोड़ा नहीं है अभी भी पी रही है",
        "बच्चे का दूध पीना बंद नहीं करवाया है",
        "दूध पीना बंद नहीं किया बच्चे ने",
    ],
)
def test_a_denied_stopped_feeding_is_not_a_sign(text):
    assert flags(text) == {}


@pytest.mark.parametrize(
    "text",
    [
        "आज से नवजात का दूध पीना बंद है",
        "बच्चा दूध पीना छोड़ चुका है",
        "आज नवजात दूध नहीं पी रहा है",
    ],
)
def test_the_stopped_feeding_wordings_the_table_already_had_still_raise(text):
    assert own(text, "NB_NOT_FEEDING") == "red"


# --- class 3: difficulty in sucking or feeding is a negatable sign (NB_NOT_FEEDING) --------------

FEEDING_DIFFICULTY = table(
    "NB_NOT_FEEDING",
    "red",
    "बच्चे को दूध पीने में दिक्कत हो रही है",
    "बच्ची को दूध पीने में तकलीफ है",
    "बच्चे को दूध पीने में परेशानी हो रही है",
    "बच्चे को चूसने में दिक्कत आ रही है",
    "बच्ची को चूसने में तकलीफ होती है",
    "बच्चे को चूसने में परेशानी है",
    "लल्ला को स्तन पकड़ने में दिक्कत है",
    "बच्ची को छाती पकड़ने में परेशानी हो रही है",
)


@pytest.mark.parametrize("text,code,level", FEEDING_DIFFICULTY)
def test_difficulty_feeding_wordings_raise_red(text, code, level):
    assert own(text, code) == level


@pytest.mark.parametrize(
    "text",
    [
        "बच्चे को दूध पीने में दिक्कत नहीं है",
        "बच्ची को चूसने में तकलीफ नहीं है",
        "नवजात को दूध पीने में कोई परेशानी नहीं",
        "बच्चे को स्तन पकड़ने में परेशानी नहीं हो रही",
        "बच्चे को चूसने में दिक्कत नहीं होती",
    ],
)
def test_denied_difficulty_stays_silent(text):
    assert own(text, "NB_NOT_FEEDING") is None


# --- class 4: a convulsion said in the words people use (NB_CONVULSION) ---------------------------

CONVULSION_WORDINGS = table(
    "NB_CONVULSION",
    "red",
    "बच्चे को सीजर आया है",
    "बच्ची को सीज़र आ रहे हैं",
    "बच्चे को seizure आया",
    "बच्चे को seizures आ रहे हैं",
    "बच्चे को मिर्गी जैसा लग रहा है",
    "बच्चा हाथ पैर झटका मार रहा है",
    "बच्चे को झटका पड़ रहा है",
    "बच्चे का पूरा बदन ऐंठ गया",
    "बच्ची का शरीर ऐंठ रहा है",
    "बच्ची की आँखें पलट गईं",
    "बच्चे की आँखें ऊपर चढ़ गईं",
    "नवजात रह रह कर काँप उठता है",
    "बच्चा बार बार काँप जाता है",
    "बेबी को झटकियाँ आ रही हैं",
    "बच्चे को कनवल्शन हो रहा है",
    "बच्चे को convulsion हुआ",
    "बच्चे को फिट आई है",
    "बच्ची को फिट आए आज",
)


@pytest.mark.parametrize("text,code,level", CONVULSION_WORDINGS)
def test_convulsion_wordings_raise_red(text, code, level):
    assert own(text, code) == level


@pytest.mark.parametrize(
    "text",
    [
        "माँ का सीजर से ऑपरेशन हुआ था",
        "बच्चा सीजर से हुआ है माँ ठीक है",
        "बच्चा ठंड से काँप रहा है",
        "बच्चे को बार बार सर्दी लगती है",
        "आज बच्ची को कोई झटका नहीं आया",
        "बच्चे का बदन ऐंठा नहीं है",
        "बच्चे की आँखें साफ हैं पलट नहीं रहीं",
        "मुझे झटका लगा जब वज़न देखा",
        "माँ के पेट में ऐंठन हो रही है",
        "माँ के पेट में ऐंठन है",
        "मिर्गी की दवा दादा जी की चल रही है",
    ],
)
def test_convulsion_controls_stay_silent(text):
    assert own(text, "NB_CONVULSION") is None


@pytest.mark.parametrize(
    "text",
    [
        "आज नवजात को दौरा पड़ गया है",
        "बच्चे को झटके आ रहे हैं",
        "बच्चे का शरीर अकड़ गया",
        "बच्चे को फिट्स आ रहे हैं",
    ],
)
def test_the_convulsion_wordings_the_table_already_had_still_raise(text):
    assert own(text, "NB_CONVULSION") == "red"


# --- class 5: a visit is not a fit: दौरा for a round, a day or an officer (NB_CONVULSION) --------

VISIT_SENTENCES = [
    "आज सातवें दिन का दौरा पूरा किया बच्चे का वज़न लिया",
    "तीसरे दिन का दौरा कल है बच्चे को देखना है",
    "डॉक्टर साहब का दौरा सोमवार को है",
    "एएनएम दीदी का दौरा कल होगा बच्चे का टीका लगेगा",
    "ब्लॉक के अधिकारी का दौरा आज था",
    "सीएमओ साहब का दौरा है इसलिए रजिस्टर पूरा रखना",
    "मैडम का दौरा था नवजात का रिकॉर्ड दिखाया",
    "टीम का दौरा पीएचसी में है उसी दिन टीका लगवाना",
    "आज घर का दौरा किया नवजात ठीक है",
    "मोहल्ले का दौरा करके बच्चे का वज़न लिया",
    "साहब का दौरा बा हफ्ते में एक बार",
    "सुपरवाइज़र का दौरा है शुक्रवार को",
]


@pytest.mark.parametrize("text", VISIT_SENTENCES)
def test_a_visit_is_not_a_fit(text):
    assert flags(text) == {}


# --- class 6: the breathing signs in everyday and loan words (NB_BREATHING) ----------------------

BREATHING_WORDINGS = table(
    "NB_BREATHING",
    "red",
    "नवजात बहुत ज़्यादा हाँफ रहा है",
    "नवजात हाँफने लगा है",
    "बच्चे की साँस उखड़ी हुई है",
    "दम फूल रहा है नवजात का",
    "बच्चे की साँस थोड़ी तेज़ चल रही है",
    "बच्चे की साँस जल्दी जल्दी चल रही है",
    "बच्चे की नाक फूल रही है साँस लेते हुए",
    "बच्चे के नथुने फड़क रहे हैं",
    "बच्चे की छाती धँस रही है",
    "बच्चे की छाती अंदर धँस जाती है",
    "बच्चे की साँस में घरघराहट है",
    "बच्चा साँस के साथ घर्र घर्र आवाज़ करता है",
    "बच्चे की साँस में सीटी जैसी आवाज़ आ रही है",
    "बच्चे की ब्रीदिंग तेज़ है",
    "बच्चे को ब्रीदिंग में दिक्कत है",
    "बच्चे को साँस लेने में परेशानी हो रही है",
    "बच्चे को साँस लेने में ज़ोर लग रहा है",
    "बच्चे की साँस रुक रुक कर चल रही है",
    "बच्चे की साँस भारी भारी चल रही है",
    "बच्चे का पेट ऊपर नीचे हो रहा है साँस में",
    "बच्चे का दम घुट रहा है",
    "बच्चे की साँस बहुत तेज़ी से चल रही है",
)


@pytest.mark.parametrize("text,code,level", BREATHING_WORDINGS)
def test_breathing_wordings_raise_red(text, code, level):
    assert own(text, code) == level


@pytest.mark.parametrize(
    "text",
    [
        "नवजात की साँस आराम से चल रही है",
        "बच्चा हाँफ नहीं रहा है",
        "बच्चे की छाती धँस नहीं रही है",
        "बच्चे का दम फूलने जैसा कुछ नहीं है",
        "बच्चे को साँस लेने में कोई परेशानी नहीं है",
        "बच्चे की नाक बंद है पर साँस ठीक है",
        "बच्चे के नथुने फड़कते नहीं हैं",
        "बच्चे की ब्रीदिंग गिनी तो नॉर्मल निकली",
        "मैं सीढ़ी चढ़कर हाँफ गई",
        "बच्चा हाँफ नहीं रहा बिल्कुल आराम से सो रहा है",
    ],
)
def test_breathing_controls_stay_silent(text):
    assert own(text, "NB_BREATHING") is None


# --- class 7: a denied fast breath must not be read as "breath not going" (NB_BREATHING) ---------

DENIED_FAST_BREATH = [
    "बच्चे की साँस तेज़ नहीं चल रही",
    "बच्चे की साँस तेज़ नहीं चल रही है आराम से सो रहा है",
    "बच्ची की साँस बहुत तेज़ नहीं चल रही",
    "लल्ला की साँस तेज़ नहीं ले रहा है आराम से है",
    "साँस तेज़ नहीं चल रही और छाती भी नहीं धँस रही",
    "नवजात की साँस तेज़ नहीं चल रही लेकिन बच्चा सुस्त है",
]


@pytest.mark.parametrize("text", DENIED_FAST_BREATH)
def test_a_denied_fast_breath_does_not_raise_the_breathing_sign(text):
    assert own(text, "NB_BREATHING") is None


@pytest.mark.parametrize(
    "text",
    [
        "बच्चे की साँस नहीं चल रही",
        "बच्चा साँस नहीं ले पा रहा",
        "बच्चे की साँस तेज़ चल रही है",
        "बच्चे की साँस तेज़ चल रही है नहीं तो ठीक है",
    ],
)
def test_breathing_that_really_stops_or_is_fast_still_raises(text):
    assert own(text, "NB_BREATHING") == "red"


# --- class 8: fever and cold in the words of the home (NB_COLD_OR_FEVER) -------------------------

FEVER_WORDINGS = table(
    "NB_COLD_OR_FEVER",
    "red",
    "बच्चे को हरारत है",
    "बच्चे का माथा तप रहा है",
    "बच्चे का माथा गरम लग रहा है",
    "बच्चे का माथा गर्म है",
    "बच्चा बहुत गरम लग रहा है",
    "बच्ची गर्म है छूकर देखा",
    "बच्चे को ताप चढ़ा है",
    "बच्चे को तेज़ ताप है",
    "बच्चे का टेम्परेचर ज़्यादा है",
    "बच्चे का तापमान बढ़ा हुआ है",
    "बच्चे का टेम्परेचर हाई है",
    "बच्चे को fever है",
    "बच्चा छूने पर गर्म लगता है",
    "बच्चा तप रहा है",
)
COLD_WORDINGS = table(
    "NB_COLD_OR_FEVER",
    "red",
    "बच्चा छूने पर ठंडा लग रहा है",
    "बच्चे का पेट बर्फ जैसा ठंडा है",
    "बच्चे के पैर बर्फ जैसे ठंडे हैं",
    "बच्ची ठंडी पड़ गई है",
    "बच्चे के पैर ठंडे हैं",
    "बच्चे के हाथ ठंडे हैं",
    "बच्चे के तलवे ठंडे हैं",
    "बच्चा ठंड से काँप रहा है",
    "बच्चा ठंड के मारे काँप रहा है",
    "बच्चा बिल्कुल ठंडा है",
    "बच्ची छूने पर ठंडी है",
    "बच्चा ठंडा लग रहा है",
)


@pytest.mark.parametrize("text,code,level", FEVER_WORDINGS + COLD_WORDINGS)
def test_fever_and_cold_wordings_raise_red(text, code, level):
    assert own(text, code) == level


@pytest.mark.parametrize(
    "text",
    [
        "नवजात को अभी बुखार नहीं है",
        "बच्चे को हरारत नहीं है",
        "बच्चे का टेम्परेचर नॉर्मल है",
        "बच्चे का तापमान ज़्यादा नहीं है",
        "बच्चे का माथा गरम नहीं है",
        "बच्चे के पैर ठंडे नहीं हैं",
        "बच्चा न गरम है न ठंडा",
        "बच्चे को गर्म कपड़े पहनाए हैं",
        "बच्चे को गर्म कपड़े में लपेटा है",
        "बच्चे को कंगारू केयर से गरम रखो",
        "बच्चा गर्म कपड़े में लिपटा सो रहा है",
        "बच्चे के लिए गर्म पानी की बोतल नहीं रखनी",
        "बच्चे को गरम पानी से नहीं नहलाना",
        "बच्चे को ठंडे पानी से नहीं नहलाना",
        "बच्चा ठंडा नहीं लग रहा",
    ],
)
def test_fever_and_cold_controls_stay_silent(text):
    assert own(text, "NB_COLD_OR_FEVER") is None


# --- class 9: a fever word that is not this baby's fever (NB_COLD_OR_FEVER) ----------------------

NOT_THIS_BABYS_FEVER = [
    "पीएचसी पर बुखार की दवा का स्टॉक कम नहीं है",
    "बुखार की गोली खत्म हो गई है कल मँगवानी है",
    "बुखार की दवाई कम पड़ गई है",
    "अलमारी में बुखार का सिरप गिना",
    "बुखार के सिरप का स्टॉक कम है",
    "बुखार की टैबलेट खतम हो गई",
    "बुखार की गोली मंगा ली है सेंटर के लिए",
    "बुखार की दवा बाँट दी गई गाँव में",
    "गाँव में क्रिकेट का बुखार चढ़ा है",
    "पूरे गाँव पर चुनाव का बुखार चढ़ा है",
    "बच्चे के पापा पर फिल्म का बुखार चढ़ा है",
    "घर में शादी का बुखार चढ़ा है सब व्यस्त हैं",
    "मोहल्ले में आईपीएल का बुखार चढ़ा है",
    "बच्चे की नानी को बुखार है वो दूसरे गाँव में हैं",
    "बच्चे के पापा को बुखार चढ़ा है",
    "दादी को बुखार था अब ठीक हैं",
    "बच्चे के चाचा को कल से बुखार है",
    "ससुर जी को बुखार है इसलिए वो बच्चे से दूर हैं",
    "बाहर का तापमान ज़्यादा है आज",
    "कमरे का टेम्परेचर ज़्यादा है पंखा चला दिया",
]


@pytest.mark.parametrize("text", NOT_THIS_BABYS_FEVER)
def test_a_fever_word_that_is_not_this_babys_fever_is_silent(text):
    assert own(text, "NB_COLD_OR_FEVER") is None


@pytest.mark.parametrize(
    "text",
    [
        "बच्चे को बुखार है",
        "बच्चे के पापा को बुखार है और बच्चे को भी बुखार है",
        "बच्चे का बुखार नहीं उतर रहा",
        "बच्चे की माँ को बुखार है",
        "बच्चे को बुखार चढ़ा है",
        "सेंटर पर दवा है पर बच्चे को बुखार है",
        "बच्चे को बुखार की दवा दी",
        "बच्चे को बुखार की दवा दे दी है",
        "बच्चे को बुखार का सिरप पिलाया",
        "बच्चे को बुखार की गोली दी है अभी",
    ],
)
def test_a_real_fever_next_to_those_words_still_raises(text):
    assert own(text, "NB_COLD_OR_FEVER") == "red"


# --- class 10: a baby that is limp, listless or does not wake (NB_LETHARGIC_LIMP) ----------------

LETHARGY_WORDINGS = table(
    "NB_LETHARGIC_LIMP",
    "red",
    "बच्चा निढाल पड़ा है",
    "बच्ची निढाल हो गई है",
    "बच्चा बेसुध पड़ा है",
    "बच्चा बेजान सा पड़ा है",
    "बच्चा हिल नहीं रहा है",
    "बच्ची हिल ही नहीं रही",
    "बच्चे के हाथ पैर हिल भी नहीं रहे",
    "नवजात छूने पर भी कोई हरकत नहीं करता",
    "नवजात को जगाओ तब भी आँख नहीं खोलता",
    "बच्चा जगाने पर भी नहीं उठता",
    "बच्चा जगाने पर नहीं जागता",
    "बच्चा दूध के लिए भी नहीं जागता",
    "बच्चा बिल्कुल एक्टिव नहीं है",
    "बच्चे का बदन ढीला हो गया है",
    "बच्चे का शरीर ढीला है",
    "बच्चे की गर्दन लटक जाती है",
    "बच्चे के हाथ पैर लटक रहे हैं",
    "बच्चा रिएक्शन नहीं दे रहा",
    "नवजात में जान नहीं दिख रही",
    "बच्चा चुस्त नहीं है",
    "बच्ची को होश नहीं है",
)


@pytest.mark.parametrize("text,code,level", LETHARGY_WORDINGS)
def test_lethargy_wordings_raise_red(text, code, level):
    assert own(text, code) == level


@pytest.mark.parametrize(
    "text",
    [
        "नवजात एक्टिव है और हाथ पैर चला रहा है",
        "बच्चा जगाने पर तुरंत जाग गया",
        "बच्ची के हाथ पैर अच्छे से हिल रहे हैं",
        "बच्चे का बदन ढीला नहीं है टोन ठीक है",
        "बच्चा चुस्त है और दूध खींच रहा है",
        "बच्चे का लंगोट ढीला है",
        "बच्चे को ढीले कपड़े पहनाए हैं",
        "बच्चा रात को नहीं जागा आराम से सोया",
        "बच्चे ने रिएक्शन दिया टीके पर रोया",
        "बच्चे की गर्दन अभी नहीं टिकती यह सामान्य है",
    ],
)
def test_lethargy_controls_stay_silent(text):
    assert own(text, "NB_LETHARGIC_LIMP") is None


# --- class 11: a cord that is infected, said with other nouns and other words (NB_CORD_PUS) ------

CORD_WORDINGS = table(
    "NB_CORD_PUS",
    "red",
    "नाभि से पीप निकल रही है",
    "नाल में पीप भरी है",
    "ढोंढी से मवाद निकल रहा है",
    "बच्ची की ढोंढी लाल है",
    "नाभि सड़ गई है",
    "नाल पक गई है",
    "नाभि के आसपास लाली है",
    "नाल के पास लाल निशान है",
    "नाभि के चारों तरफ लाली फैल रही है",
    "नाभि पर पस है",
    "नाभि पर मवाद है बच्चे की",
    "नाभि से बदबू आ रही है",
    "नाल से बदबू आ रही है",
    "नाभि में सूजन है और लाली है",
    "नाभि में इंफेक्शन हो गया है",
    "नाल का इन्फेक्शन लग रहा है",
    "ढोंढी पक गई है",
    "नाभि की जगह लाल है",
    "नाभि सूज गई है",
)


@pytest.mark.parametrize("text,code,level", CORD_WORDINGS)
def test_cord_wordings_raise_red(text, code, level):
    assert own(text, code) == level


@pytest.mark.parametrize(
    "text",
    [
        "नाभि सूखी है और साफ़ है",
        "नाल गिर चुकी है जगह सूखी दिखती है",
        "नाभि पर मवाद नहीं है",
        "नाभि लाल नहीं है",
        "नाल से बदबू नहीं आ रही",
        "ढोंढी ठीक है कोई दिक्कत नहीं",
        "नाभि में पीप नहीं है",
        "माँ को नाभि साफ रखने को कहा",
        "नाल पर कुछ भी नहीं लगाना",
        "नाभि के आसपास की चमड़ी साफ है",
    ],
)
def test_cord_controls_stay_silent(text):
    assert own(text, "NB_CORD_PUS") is None


# --- class 12: yellow skin and eyes, said with other words (NB_JAUNDICE) -------------------------

JAUNDICE_WORDINGS = table(
    "NB_JAUNDICE",
    "red",
    "बच्चे को जॉन्डिस है",
    "बच्ची को जोंडिस हो गया",
    "बच्चे को jaundice लग रहा है",
    "बच्चे की त्वचा पीली है",
    "बच्चे की चमड़ी पीली दिख रही है",
    "बच्ची की आँख का सफेद भाग पीला दिखता है",
    "बच्चे का पूरा बदन हल्दी जैसा पीला है",
    "बच्चे के तलवे पीले दिखते हैं",
    "बच्चे की हथेली पीली है",
    "बच्चे का चेहरा पीला हो गया है",
    "पीली आँखें हैं बच्चे की",
    "बच्चे की पीली त्वचा उतर नहीं रही",
    "बच्ची की आँखें पीली दिख रही हैं",
    "बच्चे का रंग पीला है",
    "बच्चा पीला पड़ गया है",
)


@pytest.mark.parametrize("text,code,level", JAUNDICE_WORDINGS)
def test_jaundice_wordings_raise_red(text, code, level):
    assert own(text, code) == level


@pytest.mark.parametrize(
    "text",
    [
        "नवजात को अभी पीलिया नहीं है",
        "बच्चे की त्वचा पीली नहीं है",
        "बच्चे के तलवे पीले नहीं हैं",
        "बच्चे को पीला कपड़ा पहनाया",
        "पीली साड़ी में माँ आई थीं",
        "पीले रंग की दवा दी है",
        "माँ ने पीली दाल खाई",
        "पहला पीला दूध बच्चे को पिलाया",
        "बच्चे की आँखों का रंग काला है",
    ],
)
def test_jaundice_controls_stay_silent(text):
    assert own(text, "NB_JAUNDICE") is None


# --- class 13: skin spots with other nouns and plurals, a yellow check by design (NB_PUSTULES) ---

PUSTULE_WORDINGS = table(
    "NB_PUSTULES",
    "check",
    "बच्चे के बदन पर फुंसियाँ निकली हैं",
    "बच्ची के पीठ पर फफोले हैं",
    "बदन पर छाले निकल आए हैं",
    "बच्चे के बदन पर लाल चकत्ते हैं",
    "बच्चे की पीठ पर पस वाला दाना है",
    "पेट पर छोटी छोटी फुंसियां हैं",
    "बच्चे की गर्दन पर फोड़ों जैसे दाने हैं",
    "बच्चे के हाथ पर फफोला है",
    "बच्चे के पैर पर छाला है",
    "बच्चे की छाती पर फुंसिया निकल आई हैं",
    "बच्चे के बदन पर कई दानों में पीप है",
    "बच्चे की पीठ पर चकत्ता सा निकला है",
)


@pytest.mark.parametrize("text,code,level", PUSTULE_WORDINGS)
def test_pustule_wordings_raise_a_check(text, code, level):
    assert own(text, code) == level


@pytest.mark.parametrize(
    "text",
    [
        "बच्चे के बदन पर कोई फुंसी नहीं है",
        "बच्चे के बदन पर फफोले नहीं हैं",
        "बच्चे के बदन पर छाले नहीं निकले",
        "बच्चे की पीठ पर फुंसी या दाना नहीं है",
        "माँ ने आज अनाज के दाने साफ किए",
        "उसे दाना पानी देकर आई",
        "बच्चे की त्वचा साफ है",
    ],
)
def test_pustule_controls_stay_silent(text):
    assert own(text, "NB_PUSTULES") is None


# --- class 14: pus or redness in the eye, said with other words (NB_EYE_PUS) ---------------------

EYE_WORDINGS = table(
    "NB_EYE_PUS",
    "red",
    "बच्ची की सीधी आँख से पीप बह रही है",
    "बच्चे की आँख में पस है",
    "बच्चे की आँखों से पीप निकल रही है",
    "बच्ची की आँखों में पस भरा है",
    "बच्ची की आँख पक गई है",
    "बच्ची की बाईं आँख चिपक गई है",
    "बच्चे की पलकें चिपक गई हैं",
    "बच्चे की दोनों पलकें आपस में चिपक गई हैं",
    "बच्चे की आँख सूज गई है और लाल है",
    "बच्चे की आँखें लाल हैं",
    "बच्चे की आँख में लाली है",
    "बच्ची की आँखों में लाली है",
    "बच्चे की आँख आ गई है",
    "बच्चे की आँख का पीप सूखकर जम गया है",
    "बच्चे की आँख में पीला मवाद है",
    "बच्चे की आँख में हरा पस है",
    "बच्चे की आँख में पीला गाढ़ा मवाद जमा है",
    "बच्ची की आँख से हरा पीला पस आ रहा है",
    "बच्ची की आँख में गाढ़ा पीप है",
)


@pytest.mark.parametrize("text,code,level", EYE_WORDINGS)
def test_eye_wordings_raise_red(text, code, level):
    assert own(text, code) == level


@pytest.mark.parametrize(
    "text",
    [
        "बच्चे की आँख साफ है पीप नहीं है",
        "बच्चे की आँखें चिपकी नहीं हैं",
        "बच्चे की आँख में पस नहीं है",
        "बच्चे की आँख की जाँच कराई",
        "बच्चे की आँख में काजल मत लगाना",
        "बच्चे की आँख से पानी आ रहा है",
        "बच्चे की आँखें खुली हैं और साफ हैं",
        "बच्ची की आँख में लाली नहीं है",
        "माँ को आँख में दर्द है",
    ],
)
def test_eye_controls_stay_silent(text):
    assert own(text, "NB_EYE_PUS") is None


# --- class 15: new wordings spoken as past or as advice are a yellow check, never red or silent --

PAST_ROWS = [
    ("परसों बच्ची ने छाती नहीं पकड़ी थी आज ठीक पकड़ रही है", "NB_NOT_FEEDING"),
    ("पिछले हफ्ते बच्चे को सीजर आया था दवा से ठीक है", "NB_CONVULSION"),
    ("परसों बच्चे की आँखें पलट गई थीं अब ठीक है", "NB_CONVULSION"),
    ("कल बच्चा हाँफ रहा था अब ठीक है", "NB_BREATHING"),
    ("तीन दिन पहले बच्चे की साँस उखड़ी हुई थी अब ठीक है", "NB_BREATHING"),
    ("कल बच्चे को हरारत थी अब नहीं है", "NB_COLD_OR_FEVER"),
    ("पिछले हफ्ते बच्चे का टेम्परेचर बढ़ा हुआ था अब नॉर्मल है", "NB_COLD_OR_FEVER"),
    ("कल बच्चा निढाल था अब एक्टिव है", "NB_LETHARGIC_LIMP"),
    ("कल बच्चा बेसुध पड़ा था अब जाग गया", "NB_LETHARGIC_LIMP"),
    ("पिछले हफ्ते नाभि से पीप आती थी अब सूखी है", "NB_CORD_PUS"),
    ("परसों ढोंढी लाल थी अब ठीक है", "NB_CORD_PUS"),
    ("दो दिन पहले बच्चे को जॉन्डिस था अब ठीक है", "NB_JAUNDICE"),
    ("पिछले हफ्ते बच्चे की त्वचा पीली थी अब नहीं है", "NB_JAUNDICE"),
    ("परसों पीठ पर फफोले थे अब सूख गए", "NB_PUSTULES"),
    ("कल बच्ची की आँख पक गई थी दवा डाली", "NB_EYE_PUS"),
    ("पिछले हफ्ते बच्चे की आँख से पस आता था अब साफ है", "NB_EYE_PUS"),
]

CONDITION_ROWS = [
    ("बच्चा स्तन न पकड़े तो तुरंत दिखाना", "NB_NOT_FEEDING"),
    ("अगर बच्चे को सीजर आए तो फौरन अस्पताल ले जाना", "NB_CONVULSION"),
    ("अगर बच्चा हाँफने लगे तो रुकना नहीं", "NB_BREATHING"),
    ("अगर बच्चे की छाती धँसे तो तुरंत अस्पताल ले जाना", "NB_BREATHING"),
    ("अगर बच्चे को हरारत हो तो तुरंत पीएचसी बुलाना", "NB_COLD_OR_FEVER"),
    ("अगर बच्चा निढाल हो जाए तो देर मत करना", "NB_LETHARGIC_LIMP"),
    ("अगर नाभि पर पीप दिखे तो पीएचसी ले आना", "NB_CORD_PUS"),
    ("अगर ढोंढी लाल हो जाए तो दिखाना", "NB_CORD_PUS"),
    ("अगर हथेली पीली दिखे तो उसी रोज़ पीएचसी ले जाना", "NB_JAUNDICE"),
    ("अगर बदन पर फफोले निकलें तो बताना", "NB_PUSTULES"),
    ("अगर आँख से पस निकले तो देर मत करना", "NB_EYE_PUS"),
    ("अगर बच्चे की आँख पक जाए तो पीएचसी भेजना", "NB_EYE_PUS"),
]


@pytest.mark.parametrize("text,code", PAST_ROWS)
def test_new_wordings_spoken_as_past_are_a_check(text, code):
    assert own(text, code) == "check"


@pytest.mark.parametrize("text,code", CONDITION_ROWS)
def test_new_wordings_spoken_as_advice_are_a_check(text, code):
    assert own(text, code) == "check"


# --- class 16: the emphatic तो, a nipple, "did not take it" and "let go" in the feeding words ----

FEEDING_MORE = table(
    "NB_NOT_FEEDING",
    "red",
    "बच्चा दूध तो नहीं पी रहा",
    "बच्ची दूध पीती तो नहीं है",
    "लल्ली स्तन तो नहीं पकड़ रही",
    "बच्चे ने रात से निप्पल ही नहीं लिया",
    "बच्चे ने स्तन नहीं लिया आज",
    "बेबी ने ब्रेस्ट नहीं लिया सुबह से",
    "बच्ची ने फीड नहीं लिया",
    "बेटी स्तन छोड़ देती है पिलाते ही",
    "बच्चा छाती छोड़ देता है",
    "बच्चा ठीक से नहीं चूस रहा",
    "बच्ची अच्छे से नहीं पी रही",
    "बच्चा सही से नहीं पकड़ रहा",
    "बच्चा दूध लेता ही नहीं है",
    "बच्ची दूध लेती नहीं",
    "लइका नहीं पी रहा सुबह से",
    "लल्ला पी नहीं रहा दूध",
    "बच्चे ने स्तन पकड़ा नहीं",
    "बच्चा निप्पल पकड़ता ही नहीं",
)


@pytest.mark.parametrize("text,code,level", FEEDING_MORE)
def test_more_feeding_wordings_raise_red(text, code, level):
    assert own(text, code) == level


@pytest.mark.parametrize(
    "text",
    [
        "बच्चा दूध पीता है और पूरा पीकर सो जाता है",
        "बच्ची ने निप्पल अच्छे से लिया",
        "बच्चे ने स्तन ले लिया और पी रहा है",
        "बच्चा छाती से लगकर पी रहा है",
        "बच्चा दूध पिया तो सो गया",
        "बच्चे के पापा ने शराब पीना छोड़ दिया है",
        "दादी ने चाय पीना बंद कर दिया है",
        "बच्चे को पानी पीने से मना किया है छह महीने तक",
        "माँ का दूध अच्छा आ रहा है और बच्चा पी रहा है",
        "बच्चा बोतल नहीं लेता सिर्फ छाती से पीता है",
        "बच्चा बोतल से नहीं पीता माँ का दूध ही पीता है",
        "बच्चा चम्मच से नहीं पीता छाती से पी रहा है",
        "माँ ने दूध पिया नहीं आज बस चाय पी",
        "माँ दूध पीती नहीं है पर खाना ठीक खा रही है",
    ],
)
def test_more_feeding_controls_stay_silent(text):
    assert own(text, "NB_NOT_FEEDING") is None


# --- class 17: a stiff body, trembling limbs and eyes fixed to one side (NB_CONVULSION) ----------

STIFF_AND_TREMBLING = table(
    "NB_CONVULSION",
    "red",
    "बच्चे का शरीर कड़ा हो गया है",
    "बच्ची का बदन कड़ा हो जाता है बार बार",
    "बच्चे के हाथ पैर काँप रहे हैं",
    "नवजात के हाथ पैर बार बार काँपने लगे",
    "बच्चे की आँखें एक तरफ़ टिक जाती हैं",
    "बच्चा बार बार अकड़ जाता है",
    "बच्चा रह रह कर काँपता है",
    "बच्चे के बदन में ऐंठन आ जाती है",
    "बच्ची का शरीर तन गया फिर ढीला पड़ गया",
    "बच्चे को दौरे जैसा पड़ा बार बार",
)


@pytest.mark.parametrize("text,code,level", STIFF_AND_TREMBLING)
def test_stiff_or_trembling_wordings_raise_red(text, code, level):
    assert own(text, code) == level


@pytest.mark.parametrize(
    "text",
    [
        "बच्चा ठंड से हाथ पैर काँप रहा है",
        "बच्चे के हाथ पैर ठंड के मारे काँप रहे हैं",
        "बच्चे का शरीर कड़ा नहीं है ढीला भी नहीं",
        "बच्चे के हाथ पैर नहीं काँप रहे",
        "बच्चे की आँखें सीधी हैं एक तरफ़ नहीं टिकतीं",
        "माँ का बदन कड़ा नहीं हुआ बस थकान है",
    ],
)
def test_stiff_or_trembling_controls_stay_silent(text):
    assert own(text, "NB_CONVULSION") is None


# --- class 18: folk words for a burning or a cold body (NB_COLD_OR_FEVER) ------------------------

FOLK_FEVER = table(
    "NB_COLD_OR_FEVER",
    "red",
    "बच्चे का बदन भट्टी की तरह गर्म है",
    "बच्ची का शरीर तवे जैसा गरम है",
    "बच्चा आग की तरह तप रहा है",
    "बच्चे का माथा आग जैसा गर्म है",
    "बच्चे का बदन जल रहा है",
    "बच्चे का माथा जल रहा है",
    "बच्चे का जिस्म तप रहा है",
    "बच्चे को ताप आ गया है",
    "बच्चे के बदन में हरारत है",
    "बच्चे का टेम्परेचर ऊँचा आ रहा है",
)


@pytest.mark.parametrize("text,code,level", FOLK_FEVER)
def test_folk_fever_wordings_raise_red(text, code, level):
    assert own(text, code) == level


@pytest.mark.parametrize(
    "text",
    [
        "भट्टी की तरह गर्मी है बाहर आज",
        "सुबह मौसम में बहुत गर्मी है इसलिए हल्के कपड़े पहनाए",
        "बच्चे का बदन जला नहीं है बस साफ है",
        "रसोई में आग जल रही है बच्चा दूर सो रहा है",
        "बच्चे के बदन पर हल्दी का लेप लगाया है",
        "बच्चे का टेम्परेचर नॉर्मल है",
    ],
)
def test_folk_fever_controls_stay_silent(text):
    assert own(text, "NB_COLD_OR_FEVER") is None


# --- class 19: "a little" between the place and the discharge, and a cord wound (NB_CORD_PUS, NB_EYE_PUS)

DISCHARGE_WITH_QUANTITY = [
    ("बच्चे की नाभि से थोड़ा मवाद आ रहा है", "NB_CORD_PUS"),
    ("नाल में थोड़ा पस दिख रहा है", "NB_CORD_PUS"),
    ("नाभि से थोड़ी पीप निकल रही है", "NB_CORD_PUS"),
    ("बच्चे की आँख से थोड़ा मवाद आ रहा है", "NB_EYE_PUS"),
    ("बच्ची की आँख में थोड़ी पीप है", "NB_EYE_PUS"),
    ("नाभि का घाव लाल है और सूजा है", "NB_CORD_PUS"),
    ("नाल का घाव पक गया है", "NB_CORD_PUS"),
    ("नाभि के घाव से पीप आ रही है", "NB_CORD_PUS"),
    ("नाल के घाव में मवाद है", "NB_CORD_PUS"),
    ("नाभि का घाव सूज गया है", "NB_CORD_PUS"),
]


@pytest.mark.parametrize("text,code", DISCHARGE_WITH_QUANTITY)
def test_discharge_with_a_quantity_word_and_cord_wound_wordings_raise_red(text, code):
    assert own(text, code) == "red"


@pytest.mark.parametrize(
    "text,code",
    [
        ("नाभि का घाव सूख गया है", "NB_CORD_PUS"),
        ("नाभि का घाव साफ है", "NB_CORD_PUS"),
        ("नाभि से थोड़ा मवाद नहीं आ रहा", "NB_CORD_PUS"),
        ("बच्चे की आँख से थोड़ा पानी आ रहा है", "NB_EYE_PUS"),
        ("बच्चे की आँख में थोड़ी पीप नहीं है", "NB_EYE_PUS"),
    ],
)
def test_quantity_and_wound_controls_stay_silent(text, code):
    assert own(text, code) is None


# --- class 20: a baby that will not open its eyes when woken (NB_LETHARGIC_LIMP) -----------------

EYES_NOT_OPENED = [
    "बच्चा आँख नहीं खोल रहा बस सोया रहता है",
    "बच्ची आँखें नहीं खोल रही है",
    "नवजात आँख ही नहीं खोलता",
    "बच्ची को उठाओ तब भी आँख नहीं खोलती",
    "बेबी आँख नहीं खोल रहा सुबह से",
    "बच्चा दूध के लिए भी नहीं उठता",
    "बच्चा भूख से भी नहीं उठता",
    "नवजात में जान नहीं है",
]


@pytest.mark.parametrize("text", EYES_NOT_OPENED)
def test_a_baby_that_will_not_wake_or_open_its_eyes_raises_red(text):
    assert own(text, "NB_LETHARGIC_LIMP") == "red"


@pytest.mark.parametrize(
    "text",
    [
        "बच्चा आँख खोलकर इधर उधर देख रहा है",
        "बच्चे ने आँख खोली और रोने लगा",
        "बच्चा दूध के लिए जाग गया और पी रहा है",
        "बच्चा जगाने पर आँख खोलकर देखता है",
        "बच्चा खेल रहा है और हाथ पैर चला रहा है",
    ],
)
def test_awake_baby_controls_stay_silent(text):
    assert own(text, "NB_LETHARGIC_LIMP") is None


# --- class 21: the speaker's body, a mother's nipples and objects that are hot or cold ----------

SPEAKER_AND_OBJECT_USES = [
    ("माँ के निप्पल पर छाले पड़ गए हैं", "NB_PUSTULES"),
    ("माँ के स्तन पर फफोले जैसा हो गया है", "NB_PUSTULES"),
    ("चावल का दाना भी बच्चे को नहीं खिलाना है", "NB_PUSTULES"),
    ("अनाज का दाना डालकर आई", "NB_PUSTULES"),
    ("मेरे हाथ ठंडे थे इसलिए पहले गर्म किए", "NB_COLD_OR_FEVER"),
    ("मेरे हाथ पैर ठंडे हो गए थे बाहर की हवा से", "NB_COLD_OR_FEVER"),
    ("नहलाने का पानी छूने पर गर्म पानी जैसा नहीं होना चाहिए", "NB_COLD_OR_FEVER"),
    ("आज धूप का ताप बहुत है बच्चे को छाँव में रखा", "NB_COLD_OR_FEVER"),
    ("मैं हाँफ रही थी सीढ़ी चढ़कर", "NB_BREATHING"),
    ("मेरा दम फूल गया था चलकर आने में", "NB_BREATHING"),
    ("हम हाँफ गए इतनी दूर पैदल आकर", "NB_BREATHING"),
]


@pytest.mark.parametrize("text,code", SPEAKER_AND_OBJECT_USES)
def test_the_speakers_body_and_objects_do_not_raise_a_newborn_sign(text, code):
    assert own(text, code) is None


# --- class 22: a seizure word in advice without "अगर", and the look-alikes of that word ---------

ADVICE_WITHOUT_AGAR = [
    "बच्चे को सीजर आए तो घबराना मत सीधा अस्पताल आना",
    "बच्ची को फिट आए तो घबराना मत और करवट दे देना",
    "बच्चे को सीजर आया तो तुरंत फोन करना",
    "बच्चे की आँखें पलटने लगें तो देर न करना",
    "बच्चे को फिट आई तो साफ कपड़ा रखना और बुलाना",
]


@pytest.mark.parametrize("text", ADVICE_WITHOUT_AGAR)
def test_a_seizure_word_in_advice_is_a_check(text):
    assert own(text, "NB_CONVULSION") == "check"


@pytest.mark.parametrize(
    "text",
    [
        "माँ का सीजर ऑपरेशन हुआ था और टाँके ठीक हैं",
        "माँ का सीजर ऑपरेशन से बच्चा हुआ है",
        "बच्चे को कपड़े फिट आ रहे हैं",
        "बच्चे को टोपी फिट आ गई है",
        "बच्चे के मोज़े फिट आ रहे हैं",
        "बच्चे को ड्रेस फिट आ गई",
    ],
)
def test_a_c_section_or_fitting_clothes_is_no_seizure(text):
    assert own(text, "NB_CONVULSION") is None


# --- class 23: regional nouns for the milk and the body that keep the standard negator -----------

REGIONAL_NOUNS = [
    ("लइका दूधवा नहीं पी रहा", "NB_NOT_FEEDING"),
    ("बचवा दुधवा नहीं पी रहा सुबह से", "NB_NOT_FEEDING"),
    ("लल्ला दूधवा पी नहीं रहा", "NB_NOT_FEEDING"),
    ("लइका दूधवा नहीं ले रहा", "NB_NOT_FEEDING"),
    ("बचवा दूधवा नहीं चूस रहा", "NB_NOT_FEEDING"),
    ("लइका के देह गरम बा", "NB_COLD_OR_FEVER"),
    ("बचवा के देह गर्म लग रहा", "NB_COLD_OR_FEVER"),
    ("लल्ला के देह तप रहा है", "NB_COLD_OR_FEVER"),
    ("बचवा के देह ठंडी पड़ गई", "NB_COLD_OR_FEVER"),
    ("लइका के देह ठंडा हो गया", "NB_COLD_OR_FEVER"),
]


@pytest.mark.parametrize("text,code", REGIONAL_NOUNS)
def test_regional_nouns_with_a_standard_negator_raise_red(text, code):
    assert own(text, code) == "red"


@pytest.mark.parametrize(
    "text,code",
    [
        ("लइका दूधवा ठीक से पी रहा है", "NB_NOT_FEEDING"),
        ("बचवा दूधवा पी रहा है आराम से", "NB_NOT_FEEDING"),
        ("लइका के देह गरम नहीं बा", "NB_COLD_OR_FEVER"),
        ("बचवा के देह नॉर्मल बा", "NB_COLD_OR_FEVER"),
        ("लइका के देह ठंडा नहीं है", "NB_COLD_OR_FEVER"),
    ],
)
def test_regional_noun_controls_stay_silent(text, code):
    assert own(text, code) is None


# --- class 24: food and drink that "went cold" is no cold baby (NB_COLD_OR_FEVER) ----------------


@pytest.mark.parametrize(
    "text",
    [
        "खाना ठंडा पड़ गया था इसलिए गर्म किया",
        "दूध ठंडा पड़ गया तो फिर से गुनगुना कर लिया",
        "चाय ठंडी पड़ गई बातों में",
        "दाल ठंडी पड़ गई थी माँ ने गर्म की",
        "रोटी ठंडी पड़ गई है",
        "पानी ठंडा पड़ गया नहलाने के लिए गर्म किया",
        "मेरा दम घुट रहा था कमरे की गर्मी से",
    ],
)
def test_cooled_food_and_drink_is_no_cold_baby(text):
    assert flags(text) == {}


@pytest.mark.parametrize(
    "text",
    ["बच्चा ठंडा पड़ गया है", "बच्ची ठंडी पड़ गई है", "बच्चे के हाथ ठंडे पड़ गए हैं"],
)
def test_a_baby_gone_cold_still_raises(text):
    assert own(text, "NB_COLD_OR_FEVER") == "red"


# --- round two, class 25: the broad words of round one must not fire on grain, a blister or sleep -

NOT_A_PUSTULE = [
    "चिड़िया को दाना डाला",
    "कबूतरों को दाना डाल दिया सुबह",
    "मुर्गियों को दाना डालकर आई फिर बच्चे को देखा",
    "गाय को दाना खिलाकर घर आई",
    "तोते को दाना बिखेर दिया छत पर",
    "माँ के पैर में छाला पड़ गया है बच्चा ठीक है",
    "माँ के हाथ पर छाला है चूल्हे से",
    "मेरे पाँव में छाला पड़ गया है चलकर आने से",
    "माँ के चेहरे पर पिंपल हैं बच्चा ठीक है",
    "चावल के दानों से बच्चे को दूर रखना",
]


@pytest.mark.parametrize("text", NOT_A_PUSTULE)
def test_grain_for_birds_and_a_blister_on_an_adult_are_no_pustule(text):
    assert flags(text) == {}


@pytest.mark.parametrize(
    "text",
    [
        "बच्चे की पीठ पर एक दाना निकल आया है",
        "बच्चे के गाल पर दाना निकला है",
        "बच्चे के पैर में छाला पड़ गया है",
        "नवजात के हाथ पर छाला है",
    ],
)
def test_a_grain_or_blister_word_for_the_baby_is_still_a_check(text):
    assert own(text, "NB_PUSTULES") == "check"


@pytest.mark.parametrize(
    "text",
    [
        "माँ बेसुध होकर सो गई थी बच्चा बगल में ठीक था",
        "रात भर जागकर थकान से बेसुध सो गई थी मैं बच्चा ठीक है",
        "मैं बेसुध सो गई थी बच्चा रोया तब उठी",
        "बेजान चीज़ें बच्चे के मुँह में नहीं डालनी",
        "बेजान खिलौने बच्चे से दूर रखना",
        "माँ निढाल होकर बैठ गई थी बच्चा ठीक है",
        "मैं निढाल हो गई थी चलकर आने से",
    ],
)
def test_a_tired_mother_and_lifeless_objects_are_no_limp_baby(text):
    assert flags(text) == {}


@pytest.mark.parametrize(
    "text",
    ["बच्चा बेसुध सा पड़ा है", "बच्ची बेजान सी लग रही है", "बच्चा बेसुध होकर सोता रहता है उठता नहीं"],
)
def test_a_limp_baby_said_with_the_same_words_still_raises(text):
    assert own(text, "NB_LETHARGIC_LIMP") == "red"


# --- round two, class 26: advice with "A or B, then ..." about the eye is a check, never red -------

EYE_ADVICE_WITH_OR = [
    "बच्चे की आँख चिपके या मवाद आए तो साफ रुई से पोंछकर दिखाना",
    "आँख सूजे या पस निकले तो पीएचसी बुलाना",
    "आँखें चिपकें या पीप आए तो गीले कपड़े से साफ करना और बताना",
    "आँख लाल हो या पीप निकले तो घर पर मत रुकना",
    "आँख चिपकने लगे या पीप आए तो साफ करना",
    "पलकें चिपकें या आँख लाल हो तो दिखाना",
]


@pytest.mark.parametrize("text", EYE_ADVICE_WITH_OR)
def test_eye_advice_with_an_or_is_a_check_not_red(text):
    assert flags(text) == {"NB_EYE_PUS": "check"}


@pytest.mark.parametrize(
    "text",
    [
        "बच्चे की आँख चिपकी है और पीप आ रही है",
        "बच्ची की आँखें चिपक गई हैं और मवाद निकल रहा है",
        "बच्चे की आँख लाल है और पीप भी आ रही है",
    ],
)
def test_the_same_eye_words_said_as_a_present_fact_stay_red(text):
    assert own(text, "NB_EYE_PUS") == "red"


# --- round two, class 27: a visit is not a fit, whoever visits and however it is said -------------

MORE_VISITS = [
    "आशा बहन का आज गाँव में दौरा हुआ",
    "सरपंच का दौरा हुआ आज",
    "प्रधान जी का दौरा आज रहा बच्चे का वज़न लिया",
    "बीडीओ साहब का दौरा है इसलिए रजिस्टर साफ रखना",
    "कलेक्टर साहब का गाँव में दौरा था",
    "मेरा दौरा आज हुआ",
    "मेरा दौरा आज चार घरों में हुआ बच्चा ठीक है",
    "हमारा दौरा कल पूरा हुआ सब नवजात ठीक हैं",
    "आज मेरा दौरा था सात घरों में गई सब बच्चे ठीक हैं",
    "गाँव में दौरा हुआ आज पाँच घर देखे",
    "जिले के अधिकारी का दौरा खत्म हुआ बच्चा ठीक है",
    "दौरा दर्ज किया रजिस्टर में बच्चा ठीक है",
]


@pytest.mark.parametrize("text", MORE_VISITS)
def test_more_visit_wordings_are_not_a_fit(text):
    assert flags(text) == {}


@pytest.mark.parametrize(
    "text",
    [
        "बच्चे को दौरा पड़ा है आज सुबह",
        "मिर्गी का दौरा पड़ा बच्चे को",
        "गाँव में बच्चे को दौरा पड़ा",
        "बच्चे को दौरा हुआ अभी",
        "बच्ची को दौरा आ रहा है",
        "बच्चे का दौरा पड़ा",
        "झटकों का दौरा पड़ा बच्चे को",
    ],
)
def test_a_fit_said_with_the_word_dauraa_still_raises(text):
    assert own(text, "NB_CONVULSION") == "red"


@pytest.mark.parametrize(
    "text",
    [
        "आज का दौरा पिछली बार से लंबा था बच्चे को",
        "कल का दौरा बहुत लंबा था बच्चे का",
    ],
)
def test_a_past_fit_told_with_a_day_before_dauraa_is_a_check_never_silent(text):
    assert own(text, "NB_CONVULSION") == "check"


# --- round two, class 28: clothes and shoes that fit, with a word between "fit" and the noun ------

CLOTHES_THAT_FIT_MORE = [
    "बच्चे के कपड़े ठीक फिट आ रहे हैं",
    "नवजात को स्वेटर सही फिट आ गया",
    "जूते अच्छे से फिट आ गए बच्चे को",
    "टोपी बिल्कुल सही फिट आ रही है नवजात को",
    "नया झबला आराम से फिट आ गया",
    "डायपर फिट आ रहा है इसलिए यही लेना",
]


@pytest.mark.parametrize("text", CLOTHES_THAT_FIT_MORE)
def test_clothes_that_fit_are_no_seizure(text):
    assert flags(text) == {}


@pytest.mark.parametrize(
    "text",
    [
        "बच्चे को एकदम से फिट आया",
        "बच्चे को एकदम फिट आ गया",
        "बच्ची को फिट आ रहे हैं",
        "नवजात को पूरा फिट आया बदन अकड़ गया",
        "बच्चा झटके से हाथ पैर मार रहा है",
    ],
)
def test_a_baby_with_a_fit_still_raises_next_to_the_clothes_words(text):
    assert own(text, "NB_CONVULSION") == "red"


@pytest.mark.parametrize(
    "text",
    [
        "गाड़ी के झटके से माँ को थोड़ी तकलीफ़ हुई",
        "बस के झटके में बच्चे की माँ का सिर टकराया",
        "ट्रैक्टर के झटके लगे तो माँ को दर्द हुआ",
        "बस में झटके लगते हैं माँ ने बताया",
    ],
)
def test_a_jolt_of_a_vehicle_or_a_sudden_move_is_no_seizure(text):
    assert flags(text) == {}


# --- round two, class 29: somebody else who does not drink milk, and milk that is not to be given -

OTHER_PERSON_AND_MILK_ADVICE = [
    "बच्चे की माँ आजकल दूध नहीं पीती",
    "दादी दूध नहीं पीतीं उन्हें चाय पसंद है",
    "नानी आजकल दूध नहीं पी रहीं सिर्फ़ चाय लेती हैं",
    "मौसी ने दूध नहीं पिया सुबह से चाय ली",
    "माँ ने बच्चे को बोतल से दूध नहीं पिलाया सिर्फ़ स्तनपान कराया",
    "ऊपर का दूध नहीं पिलाना है सिर्फ़ माँ का दूध देना",
    "बच्चे को गाय का दूध नहीं पिलाना",
    "पापा दूध नहीं पीते उन्हें चाय पसंद है",
    "नानी ने बच्चे को बोतल से दूध नहीं पिलाया",
]


@pytest.mark.parametrize("text", OTHER_PERSON_AND_MILK_ADVICE)
def test_another_person_or_milk_not_to_be_given_is_no_feeding_refusal(text):
    assert flags(text) == {}


@pytest.mark.parametrize(
    "text",
    [
        "बच्चा आजकल दूध नहीं पी रहा",
        "बच्ची ने सुबह से दूध नहीं पिया",
        "माँ कहती है बच्चा दूध नहीं पी रहा",
        "दादी बोलीं कि बच्चा दूध नहीं पी रहा है",
    ],
)
def test_the_baby_that_does_not_drink_still_raises_after_the_mother_or_grandmother_spoke(text):
    assert own(text, "NB_NOT_FEEDING") == "red"


# --- round two, class 30: a fever of somebody else, and fever medicine that is not for this baby --

OTHER_PERSONS_FEVER = [
    "बच्चे के मामा को तेज़ बुखार है",
    "बच्चे के चाचा को हल्का बुखार है पर बच्चे से दूर हैं",
    "बच्चे की मौसी को थोड़ा बुखार है इसलिए नहीं आईं",
    "बच्चे के फूफा को बुखार है",
    "पड़ोसन को बुखार है वो बच्चे से दूर रहेंगी",
    "बच्चे की दादी को हल्का बुखार है अलग कमरे में हैं",
    "बड़े बच्चे को बुखार है नवजात ठीक है",
    "पड़ोस के बच्चे को बुखार है",
    "आज बाहर बहुत ताप है बच्चे को छाँव में रखा",
]
MEDICINE_NOT_FOR_THIS_BABY = [
    "बच्चे को बुखार की दवा नहीं देनी है डॉक्टर से पूछना है",
    "बुखार की गोली घर में रखी है पर बच्चे को ज़रूरत नहीं है",
    "बुखार का सिरप रखा है पर बच्चे को अभी नहीं देना",
    "बुखार की दवाई घर में है माँ ने बच्चे को नहीं दी",
]


@pytest.mark.parametrize("text", OTHER_PERSONS_FEVER + MEDICINE_NOT_FOR_THIS_BABY)
def test_a_relatives_fever_and_unused_fever_medicine_are_no_fever_of_this_baby(text):
    assert own(text, "NB_COLD_OR_FEVER") is None


@pytest.mark.parametrize(
    "text",
    [
        "बच्चे को हल्का बुखार है",
        "बच्चे को बुखार है और मामा को भी बुखार है",
        "बच्चे को बुखार है पर बुखार की दवा नहीं दी",
        "बच्चे की माँ को हल्का बुखार है",
    ],
)
def test_a_fever_of_this_baby_or_its_mother_still_raises_next_to_those_words(text):
    assert own(text, "NB_COLD_OR_FEVER") == "red"


# --- round two, class 31: misses on near wordings of classes 1, 3, 4 and 12 ------------------------

FEEDING_MISSES = table(
    "NB_NOT_FEEDING",
    "red",
    "नवजात को स्तन से दूध खींचने में मुश्किल हो रही है",
    "बच्चे को स्तन से दूध खींचने में दिक्कत है",
    "बच्चे को दूध लेने में परेशानी है",
    "बच्चे को पीने में मुश्किल हो रही है",
    "बच्ची ने दूध पीना एकदम बंद कर दिया",
    "बच्ची ने दूध पीना अचानक बंद कर दिया है",
    "नवजात ने स्तनपान नहीं किया आज",
)
CORD_WATER = table(
    "NB_CORD_PUS",
    "red",
    "बच्चे की नाभि से पानी निकल रहा है",
    "बच्चे की नाभि से पीला पानी निकल रहा है",
    "नाल से पानी रिस रहा है",
    "ढोंढी से पीला पानी आ रहा है",
)


@pytest.mark.parametrize("text,code,level", FEEDING_MISSES + CORD_WATER)
def test_near_wordings_of_feeding_trouble_and_a_wet_cord_raise_red(text, code, level):
    assert own(text, code) == level


def test_not_having_breastfed_since_yesterday_is_never_silent():
    assert own("बच्चे ने कल से स्तनपान नहीं किया", "NB_NOT_FEEDING") in {"red", "check"}


@pytest.mark.parametrize(
    "text",
    [
        "बच्चे को स्तन से दूध खींचने में दिक्कत नहीं है",
        "बच्चे को दूध लेने में कोई परेशानी नहीं",
        "बच्ची ने दूध पीना एकदम बंद नहीं किया",
        "बच्चे ने स्तनपान किया है ठीक से",
        "नाभि से पानी नहीं निकल रहा",
        "नाभि सूखी है कोई पानी नहीं निकल रहा",
        "नाभि को पानी से नहीं भिगोना है",
    ],
)
def test_the_denials_of_those_near_wordings_stay_silent(text):
    assert flags(text) == {}


# --- round three, class 33: a tired grown-up and lifeless things are no limp baby -----------------
# The words निढाल, बेसुध and बेजान say nothing about who is limp, so they raise the sign only when a
# word for the baby stands right before or after them. Without that anchor the sentence is as silent
# as it was before round one (a limp baby said with no subject is the known price of this rule).

NOT_THE_BABYS_LIMPNESS = [
    "माँ थकी हुई है और बेसुध सो रही है",
    "मम्मी रात भर जागकर निढाल हैं",
    "मैं रात भर जागकर निढाल हो गई",
    "माँ बहुत थकी हुई है बेसुध सोती है",
    "बेजान गुड़िया को उठाकर रख दिया",
    "बेजान पत्थर जैसा सामान पड़ा है",
    "दादी दिन भर खेत में काम करके बेसुध हो गईं",
    "सास की तबीयत खराब थी रात भर निढाल रहीं",
    "बहू बहुत थक गई है निढाल होकर लेटी है",
    "पति रात की ड्यूटी से आए और बेसुध सो गए",
    "बड़ी बेटी स्कूल से आकर निढाल पड़ी है",
    "मौसी सफर से थककर बेसुध हैं",
    "ननद को नींद आ रही थी बेसुध पड़ी रही",
    "बेजान पेड़ की सूखी डाल पड़ी है",
    "दीवार पर बेजान सी पुरानी तस्वीर टंगी है",
    "बेजान मिट्टी का खिलौना टूट गया",
    "बेजान सा चेहरा लेकर वह घर आया",
    "बच्चे की माँ निढाल है उसे आराम चाहिए",
    "बच्चे की दादी बेसुध सो रही हैं",
    "बच्चे के पापा थककर निढाल हैं",
    "मरा सा मुँह लेकर बैठा रहा",
    "वह मुर्दे जैसा सफेद पड़ गया था डर से",
]
LIMP_BABY_WITH_THOSE_WORDS = [
    "बच्चा बेसुध है",
    "बच्चा निढाल पड़ा है",
    "नवजात एकदम बेजान लग रहा है",
    "बच्ची एकदम बेसुध है",
    "बेबी बेजान सा पड़ा है",
    "नवजात पूरी तरह निढाल है",
    "बच्ची रात से निढाल पड़ी है",
    "बच्चा रात से बेसुध पड़ा है",
    "बेजान बच्चे को गोद में उठाकर लाई",
    "निढाल नवजात को लेकर माँ आई",
    "बच्चा मुर्दे जैसा पड़ा है",
    "बच्ची मरी सी लग रही है",
    "बच्चा कल रात से बेसुध है",
    "बच्चा एकदम निढाल हो गया है",
    "बच्ची गोद में निढाल हो गई",
    "पोता निढाल पड़ा है",
    "बिटिया बेसुध है",
    "लल्ला बेजान सा पड़ा है",
    "पोती निढाल हो गई है",
]


@pytest.mark.parametrize("text", NOT_THE_BABYS_LIMPNESS)
def test_a_tired_grown_up_or_a_lifeless_thing_is_no_limp_baby_in_any_wording(text):
    assert own(text, "NB_LETHARGIC_LIMP") is None


@pytest.mark.parametrize("text", LIMP_BABY_WITH_THOSE_WORDS)
def test_a_limp_baby_said_with_those_words_and_a_word_for_the_baby_raises_red(text):
    assert own(text, "NB_LETHARGIC_LIMP") == "red"


@pytest.mark.parametrize("text", ["बच्चा निढाल नहीं है बिल्कुल ठीक है", "नवजात बेसुध नहीं है जाग रहा है"])
def test_a_denied_limpness_stays_silent(text):
    assert own(text, "NB_LETHARGIC_LIMP") is None


# "Does not move" and "stopped moving" (हिल नहीं, हिलना बंद) stay without an anchor on purpose: a baby
# that is said to be still is nearly always the baby, the earlier base phrases (हिलता नहीं) are bare
# too, and an object that "does not move" is the known price of that (not tested, not hidden).
NOT_A_BABY_THAT_DOES_NOT_MOVE_OR_REACT = [
    "पट्टी ढीली पड़ गई है",
    "रस्सी ढीली पड़ गई",
    "कपड़े ढीले पड़ गए",
    "माँ आज बिल्कुल एक्टिव नहीं है",
    "मैं चुस्त नहीं रहती आजकल",
    "बड़ा लड़का पढ़ाई में चुस्त नहीं है",
    "मैं रिएक्शन नहीं दे पाई",
    "सरकारी लोग रिस्पॉन्स नहीं दे रहे",
    "अफसर प्रतिक्रिया नहीं दे रहे",
    "माँ को आज बिल्कुल जान नहीं है",
    "मेरे हाथ पैर में जान नहीं है",
]
BABY_THAT_DOES_NOT_MOVE_OR_REACT = [
    "बच्ची ढीली पड़ गई है",
    "नवजात ढीला पड़ गया है",
    "बच्चा हिलना बंद कर चुका है",
    "नवजात चुस्त नहीं दिख रहा",
    "बेबी रिस्पॉन्स नहीं दे रहा",
    "बच्ची रिएक्शन नहीं दे रही",
    "बच्चे में बिल्कुल जान नहीं दिख रही",
    "नवजात हिलता डुलता नहीं",
    "बच्चे के हाथ पैर हिलना बंद हो गए",
    "बच्चे के हाथ पैर हिलते नहीं",
]


@pytest.mark.parametrize("text", NOT_A_BABY_THAT_DOES_NOT_MOVE_OR_REACT)
def test_a_thing_or_a_grown_up_that_is_loose_still_or_does_not_react_is_no_limp_baby(text):
    assert own(text, "NB_LETHARGIC_LIMP") is None


@pytest.mark.parametrize("text", BABY_THAT_DOES_NOT_MOVE_OR_REACT)
def test_a_baby_that_is_loose_still_or_does_not_react_raises_red(text):
    assert own(text, "NB_LETHARGIC_LIMP") == "red"


# --- round three, class 34: feed for birds and animals, said with any verb or animal --------------

FEED_FOR_ANIMALS = [
    "तोते को दाना दे दो",
    "मुर्गियों को दाना दे दिया",
    "बकरी को दाना देना बाकी है",
    "बत्तख को दाने दे दो",
    "पशुओं को दाना खिला दिया",
    "मछलियों को दाना डाल दो",
    "घोड़े को दाना दे दिया",
    "गिलहरी को दाने दे आओ",
    "चूज़ों को दाना देना है",
    "कौवे को दाना डालकर आई",
    "भैंस को दाना देकर आती हूँ",
]


@pytest.mark.parametrize("text", FEED_FOR_ANIMALS)
def test_feed_for_an_animal_is_no_pustule(text):
    assert own(text, "NB_PUSTULES") is None


@pytest.mark.parametrize(
    "text",
    [
        "बच्चे को दाने निकल आए हैं",
        "बच्ची के चेहरे पर दाने हैं",
        "नवजात की पीठ पर लाल दाने दिख रहे हैं",
        "बच्चे के बदन पर दाना निकला है",
    ],
)
def test_a_grain_word_for_the_baby_is_still_a_check_next_to_the_animal_words(text):
    assert own(text, "NB_PUSTULES") == "check"


# --- round three, class 35: refusals, foam, wheeze, a wet cord and a sealed eye in more words -------

REFUSAL_MISSES = table(
    "NB_NOT_FEEDING",
    "red",
    "बच्चा सुबह से कुछ भी नहीं ले रहा",
    "नवजात रात से कुछ नहीं ले रही",
    "बच्ची आज कुछ भी नहीं ले रही है",
    "बच्ची कल रात से कुछ भी नहीं ले रही",
    "बच्चा कुछ नहीं ले रहा बस रोता है",
    "नवजात स्तन से लगते ही छोड़ देता है",
    "बच्ची छाती लगाते ही छोड़ देती है",
    "बच्चा स्तन पकड़ते ही छोड़ देता है",
    "बच्चा मुँह बंद रखता है",
    "बच्ची मुँह बंद रखती है",
    "नवजात मुँह बंद रखता है और दूध नहीं लेता",
)
FOAM_AT_THE_MOUTH = table(
    "NB_CONVULSION",
    "red",
    "बच्चे के मुँह से झाग निकलने लगा",
    "बच्ची के मुँह से सफेद झाग निकल रहा है",
    "नवजात के मुँह से झाग आ गया",
    "बच्चा काँपने लगा और उसके मुँह से झाग आने लगा",
    "बच्चे के होंठों से झाग निकल रहा है",
    "बच्ची के मुँह से फेन आ रहा है",
    "बच्चे के मुँह के किनारे झाग है",
)
BREATH_AND_WHEEZE = table(
    "NB_BREATHING",
    "red",
    "साँस लेने में बच्चे को बहुत तकलीफ है",
    "साँस लेने में बच्ची को दिक्कत हो रही है",
    "साँस लेने में नवजात को परेशानी है",
    "साँस लेने में बच्चे को मुश्किल आ रही है",
    "बच्चे की छाती में घरघर की आवाज़ आ रही है",
    "बच्चे की साँस में घरघर आवाज़ आती है",
    "बच्ची की छाती से घरघर की आवाज़ आ रही है",
    "बच्चे की साँस के साथ घरघर आवाज़ आती है",
)
CORD_ALL_AROUND = table(
    "NB_CORD_PUS",
    "red",
    "नाल के आसपास पीप दिख रही है",
    "नाभि के चारों ओर मवाद है",
    "ढोंढी के पास पस आ रहा है",
    "नाल के चारों तरफ पीप जमी है",
    "नाभि के आसपास मवाद आ रहा है",
    "बच्चे की ढोंढी के आसपास पस दिख रही है",
)
EYE_SEALED_BY_PUS = table(
    "NB_EYE_PUS",
    "red",
    "बच्ची की आँख पीप से बंद हो गई है",
    "बच्चे की आँखें पस से चिपकी हुई हैं",
    "बच्चे की पलकें मवाद से चिपक गई हैं",
    "बच्चे की आँख से पीला पीप निकल रहा है",
    "बच्ची की आँख में हरा पीप आ रहा है",
    "पीप से आँखें बंद हो गई हैं बच्चे की",
    "बच्ची की आँखें पीप से बंद हैं",
)


@pytest.mark.parametrize(
    "text,code,level",
    REFUSAL_MISSES + FOAM_AT_THE_MOUTH + BREATH_AND_WHEEZE + CORD_ALL_AROUND + EYE_SEALED_BY_PUS,
)
def test_round_three_wordings_raise_red(text, code, level):
    assert own(text, code) == level


@pytest.mark.parametrize(
    "text",
    [
        "माँ कुछ भी नहीं ले रही सिर्फ़ पानी पी रही है",
        "दादी कुछ नहीं ले रहीं उनका उपवास है",
        "बच्चा सब कुछ ले रहा है ठीक से पी रहा है",
        "बच्चा स्तन से लगते ही दूध पीने लगता है",
        "फोन लगाते ही छोड़ दिया उन्होंने",
        "बच्चा मुँह बंद रखकर नाक से साँस लेता है",
        "बच्चे के मुँह से झाग नहीं आ रहा है",
        "बर्तन धोते समय बहुत झाग बना",
        "दूध उबलकर झाग आ गया",
        "पंखे की घरघर आवाज़ आ रही है",
        "मोटर से घरघर आवाज़ आ रही थी",
        "साँस लेने में बच्चे को कोई तकलीफ नहीं है",
        "साँस लेने में बच्ची को दिक्कत नहीं है",
        "नाल के आसपास की चमड़ी ठीक है कोई पीप नहीं है",
        "नाभि के पास पस नहीं है सूखी है",
        "नाल के आसपास पाउडर नहीं लगाना",
        "बच्चा आँखें बंद करके सो रहा है",
        "बच्चे की आँखें नींद से बंद हैं",
        "बच्चे की आँख से पानी निकल रहा है",
        "बच्चे की आँख में पीप नहीं है साफ है",
    ],
)
def test_round_three_look_alikes_stay_silent(text):
    assert flags(text) == {}


# --- round three, class 36: relatives who do not drink milk, officers who visit, clothes that fit --

OTHER_RELATIVES_AND_MILK = [
    "ससुर दूध नहीं पीते हैं",
    "ननद आजकल दूध नहीं पी रही",
    "बड़ा बेटा दूध नहीं पीता है",
    "देवर ने दूध नहीं पिया",
    "जेठानी दूध नहीं पीतीं",
    "भाभी आजकल दूध नहीं पी रही",
    "बड़ी बेटी दूध नहीं पीती",
    "मामा दूध नहीं पीते उन्हें चाय पसंद है",
    "बड़े बच्चे दूध नहीं पीते",
    "बड़ी बहन ने दूध नहीं पिया",
    "पड़ोसन दूध नहीं पीती",
]
OFFICER_VISITS = [
    "ब्लॉक अफसर का दौरा बुधवार को है",
    "साहब का दौरा आज गाँव में हुआ",
    "अधिकारियों का दौरा कल है",
    "डॉक्टर मैडम का दौरा हुआ था",
    "जाँच टीम का दौरा होने वाला है",
    "सीएमओ साहब का दौरा सोमवार को",
    "सुपरवाइज़र का दौरा आज है",
]
CLOTHES_AND_VEHICLES = [
    "नई टोपी बच्चे को फिट आ गई",
    "मोज़े नवजात को फिट आ गए",
    "जूते बच्चे को फिट आ गए",
    "टोपी फिट आ गई",
    "कुर्ता बच्ची को फिट आ गया",
    "पजामा फिट आ गया",
    "टेम्पो के झटके लगते रहे रास्ते भर",
    "ट्रक के झटके से नींद खुल गई",
    "जीप में झटके लग रहे थे",
    "रिक्शा के झटके खाकर आई",
    "एंबुलेंस में झटके लग रहे थे",
]


@pytest.mark.parametrize("text", OTHER_RELATIVES_AND_MILK)
def test_another_relative_who_does_not_drink_milk_is_no_feeding_refusal(text):
    assert own(text, "NB_NOT_FEEDING") is None


@pytest.mark.parametrize("text", OFFICER_VISITS + CLOTHES_AND_VEHICLES)
def test_an_officers_visit_clothes_that_fit_and_a_jolting_vehicle_are_no_seizure(text):
    assert own(text, "NB_CONVULSION") is None


@pytest.mark.parametrize(
    "text,code",
    [
        ("ससुर बोले बच्चा दूध नहीं पी रहा", "NB_NOT_FEEDING"),
        ("ननद ने बताया कि बच्ची दूध नहीं पी रही", "NB_NOT_FEEDING"),
        ("बड़े बच्चे ने खेला पर नवजात दूध नहीं पी रहा", "NB_NOT_FEEDING"),
        ("बच्चे को फिट आ गई", "NB_CONVULSION"),
        ("बच्ची को फिट आया आज सुबह", "NB_CONVULSION"),
        ("नवजात को टोपी पहनाते समय फिट आ गया", "NB_CONVULSION"),
        ("बच्चे को दौरा पड़ा टेम्पो में", "NB_CONVULSION"),
        ("अफसर आए थे तब बच्चे को झटके आ रहे थे", "NB_CONVULSION"),
    ],
)
def test_the_baby_that_does_not_drink_or_has_a_fit_still_raises_next_to_those_words(text, code):
    assert own(text, code) in {"red", "check"}


@pytest.mark.parametrize(
    "text",
    [
        "बस में झटके आने लगे",
        "ऑटो में बच्चे को झटके आए",
        "रास्ते में झटके आ गए बच्चे को",
        "ट्रक में झटके आने लगे",
        "एंबुलेंस में बच्चे को झटके आ रहे थे",
        "गाड़ी में बच्ची को झटके पड़ने लगे",
        "टेम्पो में झटके आए और आँखें पलट गईं",
        "बच्चे की आँख पर पट्टी बाँधी तो बच्चे को झटके आए",
    ],
)
def test_a_fit_that_began_in_a_vehicle_is_never_hidden_by_the_jolt_words(text):
    assert own(text, "NB_CONVULSION") in {"red", "check"}


@pytest.mark.parametrize(
    "text",
    [
        "बच्चे की पीठ पर दाना देखा",
        "बच्ची के बदन पर दाने देखे थे",
        "नवजात के चेहरे पर दाने देखकर माँ घबरा गई",
        "बच्चे की गर्दन पर दाना दिखा",
    ],
)
def test_a_grain_word_for_the_baby_next_to_the_verb_to_see_is_still_a_check(text):
    assert own(text, "NB_PUSTULES") in {"red", "check"}


# --- round three, class 37: fever medicine in a shop, a centre or a cupboard is no fever -----------

MEDICINE_IN_STOCK = [
    "बुखार की दवा घर पर रखी है",
    "बुखार का सिरप सेंटर में आ गया",
    "बुखार की गोली दुकान पर मिल जाती है",
    "बुखार की दवाई सेंटर पर पहुँच गई",
    "बुखार की टैबलेट खत्म हो गई",
    "बुखार की दवा अलमारी में है",
    "बुखार की दवा आ गई है कल बाँटेंगे",
    "बुखार की गोली बची है",
]


@pytest.mark.parametrize("text", MEDICINE_IN_STOCK)
def test_fever_medicine_in_stock_is_no_fever_of_this_baby(text):
    assert own(text, "NB_COLD_OR_FEVER") is None


@pytest.mark.parametrize(
    "text",
    [
        "बच्चे को बुखार की दवा दी है",
        "बच्चे को बुखार है दवा खत्म हो गई",
        "बच्ची को बुखार की दवा पिलाई",
        "बच्चे को बुखार की दवा मिलाकर दी",
        "बच्चे को बुखार की दवा मिली तो पिलाई",
    ],
)
def test_a_fever_that_was_treated_or_is_there_still_raises_next_to_the_medicine_words(text):
    assert own(text, "NB_COLD_OR_FEVER") in {"red", "check"}


# --- round two, class 32: no sentence of the DEV or held-out sets is copied into these tests -------


def _eval_token_runs():
    root = Path(__file__).resolve().parents[2]
    runs = []
    for name in ("nlu-dev", "nlu-heldout"):
        data = json.loads((root / "fixtures" / "eval" / f"{name}.json").read_text(encoding="utf-8"))
        runs.extend(normalize(case["text"]).split() for case in data["cases"])
    return root, runs


def _hindi_literals(source):
    docstrings = {
        id(node.body[0].value)
        for node in ast.walk(source)
        if isinstance(node, ast.Module | ast.FunctionDef)
        and node.body
        and isinstance(node.body[0], ast.Expr)
    }
    return [
        node.value
        for node in ast.walk(source)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
        and any("ऀ" <= char <= "ॿ" for char in node.value)
    ]


def _copied_from(literal, runs):
    words = normalize(literal).split()
    size = len(words)
    return size >= MIN_COPY_WORDS and any(
        run[i : i + size] == words for run in runs for i in range(len(run) - size + 1)
    )


def test_no_literal_of_these_tests_or_goldens_is_a_clause_of_an_eval_case():
    root, runs = _eval_token_runs()
    literals = _hindi_literals(ast.parse(Path(__file__).read_text(encoding="utf-8")))
    for path in sorted((root / "fixtures" / "golden").glob("3[4-6][0-9]-*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        literals.extend(case[key] for key in ("transcript", "prev_transcript") if key in case)
    assert len(literals) > 500
    assert [lit for lit in literals if _copied_from(lit, runs)] == []


# Round three: the clause test above is evaded by one swapped word ("बच्चे" for "बच्ची") or one added
# prefix, so a literal also counts as copied when it shares MIN_SHARED_RUN words in a row with any
# DEV or held-out case. The shortest sign phrases are five words, which a test must be free to use.
MIN_SHARED_RUN = 6


def _word_runs(words, size):
    return {tuple(words[i : i + size]) for i in range(len(words) - size + 1)}


def _shares_a_long_run(literal, eval_runs):
    return bool(_word_runs(normalize(literal).split(), MIN_SHARED_RUN) & eval_runs)


def test_no_literal_of_these_tests_or_goldens_shares_a_long_run_with_an_eval_case():
    root, runs = _eval_token_runs()
    eval_runs = set().union(*(_word_runs(run, MIN_SHARED_RUN) for run in runs))
    literals = _hindi_literals(ast.parse(Path(__file__).read_text(encoding="utf-8")))
    for path in sorted((root / "fixtures" / "golden").glob("3[4-6][0-9]-*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        literals.extend(case[key] for key in ("transcript", "prev_transcript") if key in case)
    assert len(literals) > 500
    assert [lit for lit in literals if _shares_a_long_run(lit, eval_runs)] == []


def test_an_eval_clause_with_a_swapped_first_word_or_a_prefix_is_caught_by_the_run_guard():
    _, runs = _eval_token_runs()
    eval_runs = set().union(*(_word_runs(run, MIN_SHARED_RUN) for run in runs))
    clause = next(run for run in runs if len(run) >= MIN_SHARED_RUN + 2)
    assert _shares_a_long_run(" ".join(clause), eval_runs)
    assert _shares_a_long_run(" ".join(["ज़रूर", *clause[1:]]), eval_runs)
    assert _shares_a_long_run(" ".join(["माँ", "बोली", "कि", *clause]), eval_runs)
    assert not _shares_a_long_run("आज शाम को बच्चे को नहलाकर कपड़े पहनाए", eval_runs)
