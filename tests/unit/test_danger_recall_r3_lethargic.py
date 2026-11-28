"""Recall of CH_LETHARGIC (lane R3): wordings the table never saw, and the routine sentences the new
wordings must leave alone.

Each group is one CLASS (a word family or a grammatical frame) with at least ten new variants that
must raise the sign, and nearby controls that must stay as they were: the sign denied, a child who
answers, an anaesthetic, loose clothes, normal sleep. All sign words are assumptions: needs
clinician review.
"""

import pytest
from app.domain.danger import detect_danger, load_signs
from app.domain.lexicon import load_lexicon
from app.domain.normalize import normalize, tokenize

SIGNS, LEX = load_signs(), load_lexicon()
CODE = "CH_LETHARGIC"


def flags(text):
    clean = normalize(text)
    found = detect_danger(clean, tokenize(clean), "child", SIGNS, LEX)
    return {f.code: f.level for f in found.flags}


# --- will not open the eyes, lies with them closed or half-open ----------------------------------

EYES_ROWS = [
    "बच्चा आँखें नहीं खोल रहा",
    "बच्ची आँख नहीं खोलती",
    "बच्चा हिलाने पर भी आँख नहीं खोलता",
    "बच्चा आँखें बंद किए पड़ा है",
    "बच्चा आँखें मूँदे पड़ा रहता है",
    "बच्ची आँख बंद करके पड़ी है",
    "बच्चे की आँखें अधखुली रहती हैं",
    "बच्ची की आँखें अधखुली सी हैं",
    "बच्चा उठाओ तो भी आँखें नहीं खोलता",
    "बच्चा आँख नहीं खोल रहा है और बहुत शांत है",
    "बच्चा सुबह से आँखें नहीं खोलता है",
    "बच्ची आँख मूँदे पड़ी है",
    "बच्चे ने आज आँखें नहीं खोली",
]

EYES_CONTROLS = [
    "बच्चा आँखें खोलकर देख रहा है",
    "बच्चा आँख मलता हुआ उठा",
    "बच्चे की आँख लाल है पर वह देख रहा है",
    "बच्चा आँख बंद करके सो रहा है",
    "बच्चा आँखें नहीं खोल पा रहा आँख चिपक गई है",
    "बच्चा आँखें खोल रहा है और बोल रहा है",
]


@pytest.mark.parametrize("text", EYES_ROWS)
def test_not_opening_the_eyes_is_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", EYES_CONTROLS)
def test_open_eyes_a_sleeping_child_and_stuck_eyes_stay_silent(text):
    assert flags(text) == {}


# --- does not wake or answer to a shake, a call or a voice ------------------------------------

WAKE_ROWS = [
    "बच्चा जगाने से भी नहीं जागता",
    "बच्चा उठाने पर भी नहीं उठता",
    "बच्चा हिलाने पर भी नहीं उठता",
    "बच्चा पुकारने पर कोई जवाब नहीं देता",
    "बच्चा बुलाने पर भी नहीं बोलता",
    "बच्चे को जगाना मुश्किल पड़ रहा है",
    "बच्ची हिलाने पर भी नहीं जागती",
    "बच्चा आवाज़ देने पर कोई जवाब नहीं देता",
    "बच्चा उठाओ तो नहीं उठता",
    "बच्ची जगाओ तो भी नहीं जागती",
    "बच्चे को जगाने में बहुत मुश्किल हो रही है",
    "बच्चा हिलाने पर कोई हरकत नहीं करता",
    "बच्ची आवाज़ लगाने पर भी नहीं बोलती",
    "बच्चा उठाओ तो भी जवाब नहीं देता",
    "बच्चा आवाज़ देने पर भी प्रतिक्रिया नहीं देता",
    "बच्चा बुलाने पर कोई असर नहीं दिखाता",
    "बच्चे को उठाना मुश्किल है",
    "बच्चा दूध के लिए नहीं जागता",
    "बच्चा आवाज़ पर कोई प्रतिक्रिया नहीं देता",
    "बच्ची आवाज़ पर कोई जवाब नहीं देती",
    "बच्चा आवाज़ पर कोई असर नहीं दिखाता",
    "बच्चा आवाज़ पर जवाब नहीं देता",
    "बच्चा हिलाने पर भी कुछ नहीं करता",
    "बच्चा पुकारने पर कुछ नहीं करता",
    "बच्ची आवाज़ देने पर भी कुछ नहीं करती",
    "बच्चा बुलाने पर कुछ नहीं करता",
]

WAKE_CONTROLS = [
    "बच्चा आवाज़ पर पलटकर देखता है",
    "बच्चा आवाज़ देने पर पलटकर देखता है",
    "बच्चा जगाने पर तुरंत उठ जाता है",
    "बच्चा बुलाने पर जवाब देता है",
    "बच्चे को जगाना आसान है",
    "बच्चा उठाने पर नहीं रोता",
    "बच्चा सुबह देर तक नहीं उठता",
    "बच्चे को उठाया नहीं",
    "कोई हरकत नहीं मैडम हम कल आ जाएँगे",
    "बच्चे को खाने के लिए नहीं उठाया सोने दिया",
    "बच्चे को दूध के लिए नहीं उठाया माँ ने सोने दिया",
]


@pytest.mark.parametrize("text", WAKE_ROWS)
def test_not_waking_or_answering_a_stimulus_is_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", WAKE_CONTROLS)
def test_a_child_that_answers_or_a_late_riser_stays_silent(text):
    assert flags(text) == {}


# --- limp or unaware words -------------------------------------------------------------------------

LIMP_ROWS = [
    "बच्चा निढाल पड़ा है",
    "बच्ची निढाल हो गई है",
    "बच्चे का शरीर ढीला पड़ गया है",
    "बच्चा गोद में लटक जाता है",
    "बच्ची बेसुध पड़ी है",
    "बच्चा अचेत पड़ा है",
    "बच्चा होश में नहीं है",
    "बच्ची को होश नहीं आ रहा",
    "बच्चा होश खो बैठा है",
    "बच्चा बेजान सा पड़ा है",
    "बच्चा मूर्छित हो गया है",
    "बच्ची के हाथ पैर ढीले पड़ गए हैं",
    "बच्चे की गर्दन लटक रही है",
    "बच्चे के शरीर में कोई हरकत नहीं दिख रही",
    "बच्चा ढीला पड़ गया है",
    "बच्ची ढीली हो गई है",
]

LIMP_CONTROLS = [
    "बच्चा होश में है",
    "बच्चा पूरे होश में है और बात कर रहा है",
    "बच्चा निढाल नहीं है",
    "बच्चा बेहोश नहीं है",
    "बच्चे के कपड़े ढीले हो गए हैं",
    "बच्चे को ढीले कपड़े पहनाओ",
    "बच्चा गोद में नहीं टिक रहा",
    "बच्चा होश में आ गया और दूध पी रहा है",
]


@pytest.mark.parametrize("text", LIMP_ROWS)
def test_limp_or_unaware_words_are_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", LIMP_CONTROLS)
def test_a_child_who_is_aware_and_loose_clothes_stay_silent(text):
    assert flags(text) == {}


# --- does not know its mother, loanwords for unconscious ------------------------------------------

UNAWARE_ROWS = [
    "बच्चा माँ को नहीं पहचान रहा",
    "बच्ची माँ को भी नहीं पहचानती",
    "बच्चा मम्मी को नहीं पहचान रहा",
    "बच्चा किसी को नहीं पहचान रहा",
    "बच्ची किसी को भी पहचान नहीं रही",
    "बच्चा unconscious है",
    "बच्चा अनकॉन्शियस हो गया है",
    "बच्ची कोमा में है",
    "बच्चा सेमी कॉन्शियस लग रहा है",
    "बच्चा गश खाकर गिर गया",
    "बच्चा lethargic दिख रहा है",
    "बच्चा बस पड़ा रहता है",
]

UNAWARE_CONTROLS = [
    "बच्चे ने मुझे नहीं पहचाना और रोने लगा",
    "बच्चा माँ को पहचानता है और हँसता है",
    "बच्चा सबको पहचान रहा है",
    "बच्चा conscious है और बात कर रहा है",
    "मैं बच्चे को नहीं पहचान पाई क्योंकि वह बहुत बड़ा हो गया",
]


@pytest.mark.parametrize("text", UNAWARE_ROWS)
def test_not_knowing_the_mother_or_an_unconscious_loanword_is_red(text):
    assert CODE in flags(text)


@pytest.mark.parametrize("text", UNAWARE_CONTROLS)
def test_a_child_who_knows_people_stays_silent(text):
    assert flags(text) == {}


# --- does nothing but sleep ----------------------------------------------------------------------

SLEEP_ROWS = [
    "बच्चा बस सोया रहता है",
    "बच्चा सारा दिन सोता रहता है",
    "बच्ची दिन भर सोई रहती है",
    "बच्चा बस सोता रहता है",
    "बच्ची बस सोती रहती है",
    "बच्चा दिन भर सोया रहता है",
    "बच्ची सारा दिन सोई रहती है",
    "बच्चा आज बस सोया ही रहा",
    "बच्चा बस पड़ा रहता है और कुछ नहीं करता",
    "बच्ची बस पड़ी रहती है",
    "बच्चा लगातार सोया रहता है",
    "बच्चा बहुत ज्यादा सो रहा है",
    "बच्चा बहुत सोया रहता है",
    "बच्ची बहुत सोती रहती है",
    "बच्चा लगातार सोता रहता है",
    "बच्ची लगातार सोई रहती है",
]

SLEEP_CONTROLS = [
    "बच्चा रात को आराम से सोता है",
    "बच्चा दिन में दो घंटे सोता है",
    "बच्चा सोकर उठा तो खेल रहा है",
    "बच्चा बस खेलता रहता है",
    "माँ दिन भर सोचती रहती है",
    "बच्चा रात भर सोया और सुबह उठकर हँसा",
    "बच्चा बहुत खेलता है",
    "बच्चा बहुत सो चुका है अब खेल रहा है",
    "बच्चा सो रहा है और ठीक से साँस ले रहा है",
]


@pytest.mark.parametrize("text", SLEEP_ROWS)
def test_a_child_who_only_sleeps_is_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", SLEEP_CONTROLS)
def test_normal_sleep_stays_silent(text):
    assert flags(text) == {}


# --- anaesthesia is no sign ------------------------------------------------------------------------

ANAESTHESIA_ROWS = [
    "ऑपरेशन के लिए बेहोशी की दवा दी गई",
    "डॉक्टर ने बेहोशी का इंजेक्शन लगाया था",
    "बच्चे को बेहोश करके टाँके लगाए गए",
    "बेहोश करने की दवा से बच्चा सोया",
    "बेहोशी की सुई लगाई गई",
    "बच्चे को बेहोश करने के बाद ऑपरेशन किया",
    "दाँत निकालने से पहले बेहोशी की दवा दी",
    "बेहोश कर दिया था ताकि दर्द न हो",
    "छोटे ऑपरेशन में बेहोशी का टीका लगता है",
    "डॉक्टर ने बेहोशी वाली दवा दी थी",
]

ANAESTHESIA_CONTROLS = [
    "बच्चा बेहोश पड़ा है",
    "बच्चा बेहोश हो गया है",
    "बच्चा बेहोशी की हालत में है",
    "बच्चा सुस्त पड़ा है",
    "बच्चा बेहोश सा लग रहा है",
]


@pytest.mark.parametrize("text", ANAESTHESIA_ROWS)
def test_an_anaesthetic_is_silent(text):
    assert flags(text) == {}


@pytest.mark.parametrize("text", ANAESTHESIA_CONTROLS)
def test_a_child_who_is_unconscious_is_still_red(text):
    assert flags(text) == {CODE: "red"}


# --- past and hypothetical mentions are a yellow check, never silent ---------------------------------

CHECK_ROWS = [
    "कल बच्चा हिलाने पर भी नहीं जागता था",
    "परसों बच्चे को जगाना मुश्किल था",
    "पिछले हफ्ते बच्चा निढाल पड़ा था",
    "अगर बच्चा जगाने पर न जागे तो अस्पताल ले जाना",
    "अगर बच्चा निढाल दिखे तो फौरन दिखाना",
    "अगर बच्चा आँखें न खोले तो देर मत करना",
    "अगर बच्चा होश में न आए तो एंबुलेंस बुलाना",
    "पिछले हफ्ते बच्चे ने आँखें नहीं खोली थीं",
    "कल बच्ची दिन भर सोई रहती थी",
    "अगर बच्चा उठाने पर भी न उठे तो गाड़ी बुलाना",
    "परसों बच्चा माँ को नहीं पहचान रहा था",
    "अगर बच्चा बेसुध हो जाए तो तुरंत अस्पताल जाना",
]


@pytest.mark.parametrize("text", CHECK_ROWS)
def test_a_past_or_hypothetical_lethargy_is_a_yellow_check(text):
    assert flags(text) == {CODE: "check"}
