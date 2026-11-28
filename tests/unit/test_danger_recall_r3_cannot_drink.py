"""Recall of CH_CANNOT_DRINK (lane R3): wordings the table never saw, and the routine sentences the
new wordings must leave alone.

Each group is one CLASS (a word family or a grammatical frame) with at least ten new variants that
must raise the sign, and nearby controls that must stay as they were: the sign denied, a
non-clinical use of the same word, another person, a medicine or an object. A recall fix that only
raises more flags, or only hides more, fails one side. All sign words are assumptions: needs
clinician review.
"""

import pytest
from app.domain.danger import detect_danger, load_signs
from app.domain.lexicon import load_lexicon
from app.domain.normalize import normalize, tokenize

SIGNS, LEX = load_signs(), load_lexicon()
CODE = "CH_CANNOT_DRINK"


def flags(text):
    clean = normalize(text)
    found = detect_danger(clean, tokenize(clean), "child", SIGNS, LEX)
    return {f.code: f.level for f in found.flags}


# --- does not latch, suck or take the breast ---------------------------------------------------

LATCH_ROWS = [
    "बच्चा दूध नहीं पकड़ रहा",
    "बच्ची छाती नहीं पकड़ रही है",
    "बच्चा स्तन नहीं पकड़ता",
    "बच्चा दूध पकड़ ही नहीं पा रहा",
    "बच्चा माँ का दूध पकड़ नहीं रहा",
    "बच्चा चूसता नहीं है",
    "बच्ची चूसती ही नहीं",
    "बच्चा चूस नहीं पा रहा",
    "बच्चे ने चूसना छोड़ दिया है",
    "बच्चा चूसना भूल गया है",
    "बच्चा अब चूसना बंद कर चुका है",
    "बच्ची आज सुबह से स्तन नहीं ले रही",
    "बच्चा छाती नहीं ले रहा",
    "बच्चे ने दूध पकड़ना बंद कर दिया है",
    "बच्ची दूध पकड़ती नहीं है",
]

LATCH_CONTROLS = [
    "बच्चा दूध पकड़ लेता है",
    "बच्चा आराम से चूसता है",
    "बच्चा अंगूठा चूसता नहीं है",
    "बच्चे ने अंगूठा चूसना बंद कर दिया है",
    "बच्चा खिलौना नहीं पकड़ता",
    "बच्चे ने दूध पकड़ना बंद नहीं किया",
    "बच्चे ने चूसना नहीं छोड़ा",
    "बच्चे ने दूध पकड़ना नहीं छोड़ा है",
    "बच्चा छाती पकड़ लेता है और दूध पी रहा है",
]


@pytest.mark.parametrize("text", LATCH_ROWS)
def test_not_latching_or_sucking_is_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", LATCH_CONTROLS)
def test_latching_sucking_denials_and_thumbs_stay_silent(text):
    assert flags(text) == {}


# --- cannot swallow, nothing goes down -------------------------------------------------------

SWALLOW_ROWS = [
    "बच्चे से कुछ निगला नहीं जा रहा",
    "बच्ची कुछ निगल नहीं पा रही",
    "बच्चा पानी निगल नहीं पाता",
    "बच्चे से पानी निगला नहीं जाता",
    "बच्चे के पेट में कुछ नहीं जा रहा",
    "बच्ची घूँट नहीं ले पा रही",
    "बच्चा घूँट भी नहीं निगल पा रहा",
    "बच्चे के अंदर कुछ भी नहीं जाता",
    "बच्चे से एक घूँट भी पिया नहीं जा रहा",
    "बच्ची से कुछ भी नीचे नहीं उतर रहा",
    "बच्चे के गले से पानी नीचे नहीं उतरता",
    "बच्ची ने एक घूँट भी नहीं पिया",
]

SWALLOW_CONTROLS = [
    "बच्चा दवा आराम से निगल लेता है",
    "बच्चा गोली नहीं निगल पाता",
    "बच्चे से टैबलेट निगली नहीं जाती",
    "बच्चा कैप्सूल निगल नहीं पाता",
    "बच्चे को घर के अंदर नहीं जाने दिया",
    "बच्चा पानी निगल लेता है और खेल रहा है",
]


@pytest.mark.parametrize("text", SWALLOW_ROWS)
def test_not_swallowing_is_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", SWALLOW_CONTROLS)
def test_swallowing_a_pill_or_going_indoors_is_silent(text):
    assert flags(text) == {}


# --- refuses or stops milk and water, will not open the mouth --------------------------------

REFUSE_ROWS = [
    "बच्चा पानी पीने से मना कर रहा है",
    "बच्ची दूध पीने से मना कर रही है",
    "बच्चा दूध पीने से इनकार कर रहा है",
    "बच्चा स्तनपान से इनकार कर रहा है",
    "बच्चा स्तनपान से मना कर रहा है",
    "बच्चा मुँह नहीं खोल रहा",
    "बच्ची दूध के लिए मुँह नहीं खोलती",
    "बच्चे ने दूध लेना बंद कर दिया है",
    "बच्चा दूध लेना छोड़ चुका है",
    "बच्चे ने पानी पीना बंद कर दिया है",
    "बच्चे ने पानी पीना छोड़ दिया है",
    "बच्ची पानी पीने से इनकार कर रही है",
    "बच्चा दूध लेने से मना कर रहा है",
    "बच्चा दूध पीना भूल गया है",
]

REFUSE_CONTROLS = [
    "डॉक्टर ने दूध पीने से मना किया है",
    "बच्चा दवा पीने से मना कर रहा है",
    "बच्चे ने दूध लेना बंद नहीं किया",
    "बच्चे ने पानी पीना बंद नहीं किया",
    "बच्चे ने स्तनपान से इनकार नहीं किया",
    "बच्चा मुँह खोलकर हँस रहा है",
    "बच्चा मुँह खोलता है और दूध पीता है",
    "बच्चा दवा देने पर मुँह नहीं खोलता और शहद खा लेता है",
    "बच्ची सिरप के समय मुँह नहीं खोलती",
]


@pytest.mark.parametrize("text", REFUSE_ROWS)
def test_refusing_or_stopping_milk_and_water_is_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", REFUSE_CONTROLS)
def test_a_forbidden_drink_a_refused_medicine_and_denials_stay_silent(text):
    assert flags(text) == {}


# --- the passive "पिया नहीं जा रहा", "not taken" (लिया) and "not even a sip" -----------------

PASSIVE_ROWS = [
    "बच्चे से दूध पिया नहीं जा रहा",
    "बच्ची से पानी पिया ही नहीं जाता",
    "बच्चे ने कल रात से दूध पिया नहीं है",
    "बच्ची ने सुबह से पानी पिया नहीं",
    "बच्चे ने आज कुछ पिया नहीं",
    "बच्चे से एक घूँट पिया नहीं जाता",
    "बच्ची ने एक बूँद भी नहीं पी",
    "बच्ची से दोपहर से पानी पिया नहीं जाता",
    "बच्ची ने सुबह से माँ का दूध पिया नहीं",
    "बच्चे से कुछ पिया नहीं जाता",
    "बच्चे ने सुबह से दूध नहीं लिया",
    "बच्चा चम्मच से भी पानी नहीं ले रहा",
    "बच्चे ने आज सुबह से कुछ भी मुँह में नहीं लिया",
    "बच्ची ने छाती नहीं ली",
    "बच्चा पानी तक नहीं पी रहा",
    "बच्चे ने दूध तक नहीं पिया",
]

PASSIVE_CONTROLS = [
    "बच्चे ने दूध भी पिया और खाना भी खाया",
    "बच्ची ने पानी पिया और उल्टी नहीं की",
    "बच्चे ने दूध पिया फिर नहीं रोया",
    "बच्चे से दूध पिया जा रहा है",
    "आज बच्चे ने सब पिया कोई दिक्कत नहीं",
    "बच्चे ने दूध लिया और डकार भी ली",
]


@pytest.mark.parametrize("text", PASSIVE_ROWS)
def test_the_passive_and_perfective_forms_of_not_drinking_are_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", PASSIVE_CONTROLS)
def test_a_child_that_drank_stays_silent(text):
    assert flags(text) == {}


# --- a girl, a son or another child noun, and the colloquial ना or the spelling पाणी ---------

SUBJECT_ROWS = [
    "बच्ची नहीं पी रही",
    "बेटी पी नहीं रही",
    "बिटिया नहीं पी रही है",
    "लड़का नहीं पी रहा",
    "लल्ला नहीं पी रहा",
    "मुन्ना पी नहीं रहा",
    "बालक नहीं पी रहा",
    "बेबी नहीं पी रहा",
    "छोरी नहीं पी रही",
    "लइका नहीं पी रहा",
    "लड़की पी नहीं रही",
    "बेटा नहीं पी रहा",
    "बच्चा दूध ना पी रहा",
    "बच्चा पानी ना पी रहा",
    "छोरी पाणी नहीं पी रही",
    "बच्ची पाणी ना पीवै",
]

SUBJECT_CONTROLS = [
    "सास चाय नहीं पी रही",
    "माँ चाय नहीं पीती",
    "बच्ची दूध पी रही है",
    "बेटी ने पानी पिया",
    "लड़का आराम से पी रहा है",
    "छोरा पाणी पी रया सै",
    "बालक दूध पीवै सै",
    "कुएँ का पानी बच्चे नहीं पीते क्योंकि वह खारा है",
    "लड़के नहीं पीते यह पानी",
    "बेटे नहीं पीते वह दवा",
]


@pytest.mark.parametrize("text", SUBJECT_ROWS)
def test_a_girl_or_another_child_noun_not_drinking_is_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", SUBJECT_CONTROLS)
def test_a_grown_up_not_drinking_and_a_child_drinking_stay_silent(text):
    assert flags(text) == {}


# --- the carer cannot make the child drink, the eating-and-drinking idiom ------------------

CARER_ROWS = [
    "बच्ची को पानी भी नहीं पिला पा रहे",
    "माँ बच्चे को दूध पिला नहीं पा रही",
    "हम बच्चे को पानी नहीं पिला पा रहे",
    "बच्चे ने खाना पीना छोड़ दिया है",
    "बच्चा खाना पीना बंद कर चुका है",
    "बच्ची का खाना पीना बंद हो गया है",
    "बच्चा खाना पीना नहीं ले रहा",
    "बच्ची खाना पीना बिल्कुल नहीं कर रही",
    "बच्चा पीने में असमर्थ है",
    "बच्ची दूध पीने में असक्षम है",
    "बच्चा चम्मच से भी नहीं पी रहा",
]

CARER_CONTROLS = [
    "बच्चे का खाना पीना ठीक है",
    "बच्चा खाना पीना बंद नहीं किया है",
    "बच्चे को दूध पिला दिया और वह सो गया",
    "माँ बच्चे को आराम से पानी पिला रही है",
    "बच्चे को पीने में दिक्कत नहीं है",
    "बच्ची को पीने में कोई परेशानी नहीं है",
]


@pytest.mark.parametrize("text", CARER_ROWS)
def test_a_carer_who_cannot_make_the_child_drink_is_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", CARER_CONTROLS)
def test_a_child_who_eats_and_drinks_stays_silent(text):
    assert flags(text) == {}


# --- "does not want to drink" ---------------------------------------------------------------

UNWILLING_ROWS = [
    "बच्चा दूध पीना ही नहीं चाहता",
    "बच्ची पानी पीना नहीं चाहती",
    "बच्चा दूध लेना नहीं चाहता",
    "बच्चा छाती लेना ही नहीं चाहता",
    "बच्ची स्तनपान करना नहीं चाहती",
    "बच्चा दूध पीना बिल्कुल नहीं चाहता",
    "बच्चा अब दूध पीना नहीं चाह रहा",
    "बच्ची आज दूध पीना ही नहीं चाह रही",
    "बच्चा पानी पीना भी नहीं चाहता",
    "बच्चा सुबह से दूध पीना नहीं चाहता",
]

UNWILLING_CONTROLS = [
    "बच्चा गाय का दूध पीना नहीं चाहता",
    "बच्चा दवा पीना नहीं चाहता",
    "बच्चा स्कूल जाना नहीं चाहता",
    "बच्चा दूध पीना चाहता है",
    "बच्चा खाना खाना नहीं चाहता",
    "बच्चा पीना चाहता है और हाथ बढ़ा रहा है",
]


@pytest.mark.parametrize("text", UNWILLING_ROWS)
def test_not_wanting_to_drink_milk_or_water_is_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", UNWILLING_CONTROLS)
def test_a_dislike_of_cow_milk_medicine_or_school_stays_silent(text):
    assert flags(text) == {}


# --- "not properly" (ठीक से) -----------------------------------------------------------------

PROPERLY_ROWS = [
    "बच्चा दूध ठीक से नहीं पकड़ रहा",
    "बच्ची दूध ठीक से नहीं पी रही",
    "बच्ची छाती ठीक से नहीं पकड़ती",
    "बच्चा स्तन ठीक से नहीं पकड़ता",
    "बच्ची माँ का दूध अब भी ठीक से नहीं पकड़ती",
    "बच्चा दूध ठीक से नहीं पी पाता",
    "बच्ची छाती ठीक से नहीं पकड़ती",
    "बच्चा दूध बिल्कुल ठीक से नहीं पी पाता",
    "बच्चा दूध अब भी ठीक से नहीं पी रहा",
    "बच्ची स्तन ठीक से नहीं पकड़ रही",
]

PROPERLY_CONTROLS = [
    "बच्चा दूध ठीक से पी रहा है",
    "बच्चा दूध ठीक से पकड़ लेता है",
    "बच्ची छाती ठीक से पकड़ती है",
    "बच्चा खिलौना ठीक से नहीं पकड़ता",
    "बच्चे के कपड़े ठीक से नहीं सिले",
]


@pytest.mark.parametrize("text", PROPERLY_ROWS)
def test_not_latching_or_drinking_properly_is_red(text):
    assert flags(text) == {CODE: "red"}


@pytest.mark.parametrize("text", PROPERLY_CONTROLS)
def test_latching_properly_and_other_things_done_badly_stay_silent(text):
    assert flags(text) == {}


# --- the denial of stopping is no sign ---------------------------------------------------------

DENIAL_ROWS = [
    "बच्ची ने कभी दूध पीना बंद नहीं किया",
    "बच्चे ने माँ का दूध पीना बंद नहीं किया",
    "बच्चा दूध पीना नहीं छोड़ रहा",
    "बच्चे ने दूध पीना नहीं छोड़ा",
    "बच्चे ने दूध पीना छोड़ा नहीं है",
    "बच्ची ने दूध पीना छोड़ा नहीं",
    "बच्चा दूध पीना बंद नहीं कर रहा",
    "बच्चे ने कल भी दूध पीना बंद नहीं किया था",
]

DENIAL_STILL_RAISED = [
    "बच्ची ने कल से दूध पीना बंद कर दिया है",
    "बच्चे ने अब दूध पीना छोड़ दिया है",
    "बच्चा अब दूध पीना बंद कर चुका है",
    "बच्ची ने दूध पीना छोड़ दिया",
    "बच्चा कल से दूध पीना बंद कर चुका है",
]


@pytest.mark.parametrize("text", DENIAL_ROWS)
def test_not_having_stopped_drinking_milk_is_silent(text):
    assert flags(text) == {}


@pytest.mark.parametrize("text", DENIAL_STILL_RAISED)
def test_having_stopped_drinking_milk_is_still_red(text):
    assert flags(text) == {CODE: "red"}


# --- past and hypothetical mentions are a yellow check, never silent ------------------------------

CHECK_ROWS = [
    "बच्चे ने कल दूध पकड़ना बंद कर दिया था",
    "पिछले हफ्ते बच्चा चूसता नहीं था",
    "कल रात बच्चे से कुछ निगला नहीं जा रहा था",
    "परसों बच्चा दूध पीने से मना कर रहा था",
    "पिछले हफ्ते बच्ची से पानी पिया नहीं जा रहा था",
    "अगर बच्चा दूध न पिए तो अस्पताल ले जाना",
    "अगर बच्चा छाती नहीं पकड़े तो तुरंत बताना",
    "अगर बच्चे से कुछ निगला न जाए तो एएनएम को बताओ",
    "अगर बच्चा दूध पीने से मना करे तो फौरन अस्पताल जाना",
    "अगर बच्चा पानी भी न पिए तो देर मत करना",
    "पिछली बार बच्ची नहीं पी रही थी फिर ठीक हो गई",
    "अगर बच्चा चूसे नहीं तो समझ लेना कि खतरा है",
    "पिछले हफ्ते बच्चे ने खाना पीना छोड़ दिया था",
    "अगर बच्चा खाना पीना बंद कर दे तो देर मत करना",
]


@pytest.mark.parametrize("text", CHECK_ROWS)
def test_a_past_or_hypothetical_not_drinking_is_a_yellow_check(text):
    assert flags(text) == {CODE: "check"}
