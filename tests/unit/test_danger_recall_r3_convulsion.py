"""Recall of CH_CONVULSION (lane R3): wordings the table never saw, and the routine sentences the new
wordings must leave alone.

Each group is one CLASS (a word family or a grammatical frame) with at least ten new variants that
must raise the sign, and nearby controls that must stay as they were: the sign denied, an official
tour, a grown-up's epilepsy, a cramp, a caesarean, a healthy "fit" child. All sign words are
assumptions: needs clinician review.
"""

import pytest
from app.domain.danger import detect_danger, load_signs
from app.domain.lexicon import load_lexicon
from app.domain.normalize import normalize, tokenize

SIGNS, LEX = load_signs(), load_lexicon()
CODE = "CH_CONVULSION"


def flags(text):
    clean = normalize(text)
    found = detect_danger(clean, tokenize(clean), "child", SIGNS, LEX)
    return {f.code: f.level for f in found.flags}


# --- the body described instead of named ---------------------------------------------------------

BODY_ROWS = [
    "बच्चे के हाथ पैर तन गए",
    "बच्चे का शरीर तन गया है",
    "बच्चे के हाथ पैर ऐंठ गए",
    "बच्चे के शरीर में ऐंठन हो रही है",
    "बच्चे के बदन में ऐंठन आ गई",
    "बच्ची के हाथ पैर ऐंठने लगे",
    "बच्चे का बदन तन गया",
    "बच्चे ने दाँत भींच लिए हैं",
    "बच्ची का शरीर ऐंठ गया है",
    "बच्चे के हाथ पैर तनने लगे",
    "बच्चे ने हाथ पैर तान लिए",
    "बच्चा हाथ पैर पटक रहा है",
    "बच्चे के हाथ पैर काँपने लगे",
    "बच्ची की गर्दन तन गई है",
    "बच्चे को ऐंठन होने लगी",
    "बच्ची को ऐंठन आई",
    "बच्चे को आज तीन बार ऐंठन हुई",
    "बच्चे को ऐंठन हो रही है",
    "बच्चा हाथ पैर झटक रहा है",
]

BODY_CONTROLS = [
    "बच्चे के पेट में ऐंठन हो रही है",
    "बच्चे के पैर में ऐंठन है",
    "बच्चा हाथ पैर चला रहा है और खेल रहा है",
    "बच्चे का शरीर ठंडा है",
    "बच्चे के कपड़े तंग हैं",
    "बच्चे ने खाना खाते समय दाँत से चम्मच काटा",
    "बच्चा ठंड से काँप रहा है",
    "बच्चे के हाथ पैर नहीं काँप रहे",
    "बच्चे के हाथ पैर गरम हैं",
    "बच्चे के पेट की ऐंठन से उसे दर्द हो रहा है",
    "बच्चे के पैरों में ऐंठन हो रही है",
    "बच्चे की पिंडली में ऐंठन हुई थी",
    "बच्चे के पेट में ऐंठन हुई और दस्त आए",
]


@pytest.mark.parametrize("text", BODY_ROWS)
def test_a_stiff_or_jerking_body_is_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", BODY_CONTROLS)
def test_a_stomach_cramp_a_leg_cramp_cold_and_play_stay_silent(text):
    assert flags(text) == {}


# --- eyes rolling up, froth at the mouth -------------------------------------------------------

EYE_ROWS = [
    "बच्चे की आँखें पलट गईं",
    "बच्ची की आँख ऊपर चढ़ गई है",
    "बच्चे की आँखें उलट गईं",
    "बच्ची के मुँह से झाग बह रहा है",
    "बच्ची के मुँह में झाग आ गया",
    "बच्चे के मुँह से फेन निकल रहा है",
    "बच्ची की आँख पलट गई",
    "बच्चे की आँखें पथरा गईं",
    "बच्चे के मुँह में फेन आ गया",
    "बच्चे के मुँह से झाग निकलने लगा",
    "बच्चे की आँखें चढ़ गईं",
    "बच्चे के मुँह से लार और झाग निकल रहा है",
    "बच्ची के मुँह से झाग और लार आ रही है",
]

EYE_CONTROLS = [
    "बच्चे की आँखें लाल हैं",
    "बच्चे की आँखें सामान्य हैं और वह देख रहा है",
    "साबुन का झाग हाथ पर लगाकर हाथ धोए",
    "बच्चे की आँखों में पीप है",
    "बच्चे का मुँह साफ है",
    "बच्चे के मुँह से झाग नहीं आ रहा",
    "बच्चे की आँखें पलट नहीं रहीं",
    "बच्चे की आँखें ऊपर की ओर देखती हैं जब वह गुब्बारा देखता है",
    "बच्चे के मुँह से लार टपक रही है",
    "बच्चा दाँत निकलने से लार टपकाता है",
]


@pytest.mark.parametrize("text", EYE_ROWS)
def test_eyes_rolling_or_froth_is_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", EYE_CONTROLS)
def test_red_eyes_soap_foam_and_denials_stay_silent(text):
    assert flags(text) == {}


# --- other names of the fit and its verb forms ------------------------------------------------------

NAME_ROWS = [
    "बच्चे को मिर्गी आ गई",
    "बच्चे को मिर्गी पड़ी",
    "बच्चे को seizure आया",
    "बच्चे को कन्वल्शन हुआ",
    "बच्चे को convulsions हो रहे हैं",
    "बच्चे को फिट आने लगे",
    "बच्चे को झटका आने लगा",
    "बच्चे को झटका आता है",
    "बच्चे को सीजर आया",
    "बच्चे को fit आया",
    "बच्चे को fits हो रहे हैं",
    "बच्ची को झटके मारने लगे",
    "बच्चे को सीजर्स आ रहे हैं",
    "बच्चे को आक्षेप हो रहे हैं",
]

NAME_CONTROLS = [
    "बच्चा सीजर से हुआ था",
    "बच्चा बिल्कुल फिट है",
    "बच्चा फिट और स्वस्थ है",
    "बच्चा आज फिट दिख रहा है",
    "बच्चे को झटका नहीं आया",
    "माँ का सीजर हुआ था",
    "बच्चे के पापा को मिर्गी है",
]


@pytest.mark.parametrize("text", NAME_ROWS)
def test_another_name_or_verb_form_of_a_fit_is_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", NAME_CONTROLS)
def test_a_caesarean_a_fit_child_and_a_denied_jerk_stay_silent(text):
    assert flags(text) == {}


# --- past and hypothetical mentions are a yellow check, never silent --------------------------------

CHECK_ROWS = [
    "कल बच्चे के हाथ पैर तन गए थे",
    "पिछले हफ्ते बच्चे की आँखें पलट गई थीं",
    "अगर बच्चे की आँखें पलट जाएँ तो तुरंत अस्पताल जाना",
    "अगर बच्चे के मुँह से झाग आए तो देर मत करना",
    "परसों बच्चे को सीजर आया था",
    "अगर बच्चे को झटका आने लगे तो करवट लिटाना",
    "पिछले महीने बच्चे को मिर्गी आई थी",
    "अगर बच्चे का शरीर तन जाए तो एंबुलेंस बुलाना",
    "कल बच्चे के मुँह से फेन आया था",
    "पिछली बार बच्चे को कन्वल्शन हुआ था",
    "अगर बच्चे के हाथ पैर ऐंठने लगें तो फौरन दिखाना",
    "परसों बच्चे के हाथ पैर काँपने लगे थे",
]


@pytest.mark.parametrize("text", CHECK_ROWS)
def test_a_past_or_hypothetical_convulsion_is_a_yellow_check(text):
    assert flags(text) == {CODE: "check"}


# --- an official's tour is no fit ----------------------------------------------------------------------

TOUR_ROWS = [
    "तहसीलदार साहब का दौरा आज स्कूल में है",
    "डॉक्टर साहब का दौरा सोमवार को है",
    "अफसर का दौरा था इसलिए देर हुई",
    "मंत्री का दौरा कल है",
    "अधिकारी का दौरा होने वाला है",
    "मैडम का दौरा आज आंगनबाड़ी में था",
    "सरपंच जी का दौरा था",
    "कलेक्टर का दौरा होने से सड़क बंद थी",
    "विधायक का दौरा आज है",
    "स्वास्थ्य विभाग की टीम का दौरा हुआ",
    "डॉक्टर का दौरा हर सोमवार को होता है",
    "मुख्य चिकित्सा अधिकारी का दौरा आज गाँव में था",
]

TOUR_CONTROLS = [
    "बच्ची को दौरा पड़ गया है",
    "बच्चे को मिर्गी का दौरा पड़ा है",
    "बच्चे को दौरे पड़ रहे हैं",
    "साहब के जाने के बाद बच्चे को दौरा पड़ा",
    "बच्चे को आज दौरा आया",
]


@pytest.mark.parametrize("text", TOUR_ROWS)
def test_an_official_visit_is_silent(text):
    assert flags(text) == {}


@pytest.mark.parametrize("text", TOUR_CONTROLS)
def test_a_childs_fit_is_still_raised(text):
    assert CODE in flags(text)


# --- an adult relative's epilepsy is no sign for the child --------------------------------------------

ELDER_ROWS = [
    "दादा जी को मिर्गी का दौरा पड़ता है",
    "नाना जी को मिर्गी का दौरा पड़ता है उनकी दवा चल रही है",
    "पापा को मिर्गी का दौरा पड़ता है",
    "दादी को मिर्गी का दौरा पड़ता है",
    "नानी को मिर्गी का दौरा पड़ा था",
    "सास को मिर्गी का दौरा पड़ता है",
    "ससुर को मिर्गी का दौरा आता है",
    "पिता जी को मिर्गी का दौरा पड़ता है",
    "नाना जी नै मिर्गी का दौरा पड़ता है",
    "पापा नै मिर्गी का दौरा पड़ता है",
    "दादा जी को मिर्गी के दौरे पड़ते हैं",
    "पापा को मिर्गी के दौरे पड़ते हैं",
]

ELDER_CONTROLS = [
    "बच्चे को मिर्गी का दौरा पड़ता है",
    "दादा जी के सामने बच्चे को दौरा पड़ा",
    "बच्चे को मिर्गी जैसा दौरा पड़ा",
    "पापा के सामने बच्चे को दौरे पड़ रहे थे",
    "दादी की गोद में बच्चे को दौरा पड़ा",
]


@pytest.mark.parametrize("text", ELDER_ROWS)
def test_an_elders_epilepsy_is_silent_for_the_child(text):
    assert flags(text) == {}


@pytest.mark.parametrize("text", ELDER_CONTROLS)
def test_a_childs_own_epilepsy_with_an_elder_nearby_is_still_raised(text):
    assert CODE in flags(text)
