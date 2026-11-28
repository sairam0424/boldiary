"""Recall of the maternal danger signs on wordings the first rules never saw (G4 lane R1).

Each group is one CLASS found by the held-out and DEV measurements, written as a rule, with at least
ten new spoken variants of its own and, next to them, nearby sentences that must stay quiet (the
sign denied, a non-clinical use of the word, a medicine, another person, the old fixes). A sign
spoken in a condition, an advice or the past stays a yellow check, so those rows expect "check".
Every phrase behind these rows is a clinical assumption: needs clinician review.
"""

import pytest
from app.domain.danger import detect_danger, load_signs
from app.domain.lexicon import load_lexicon
from app.domain.normalize import normalize, tokenize

SIGNS, LEX = load_signs(), load_lexicon()
ANC, PNC = "antenatal", "newborn"


def flags(text, vt):
    clean = normalize(text)
    return {f.code: f.level for f in detect_danger(clean, tokenize(clean), vt, SIGNS, LEX).flags}


def red(*codes):
    return dict.fromkeys(codes, "red")


def check(*codes):
    return dict.fromkeys(codes, "check")


def rows(vt, want, *texts):
    return [(text, vt, want) for text in texts]


def assert_rows(text, vt, want):
    assert flags(text, vt) == want


FETAL = "ANC_NO_FETAL_MOVEMENT"
ABD = "ANC_SEVERE_ABD_PAIN"
HEAD = "ANC_HEADACHE_VISION"
SWELL = "ANC_SWELLING"
FEVER = "ANC_FEVER"
WATER = "ANC_WATER_LEAKING"
BREATH = "ANC_BREATHLESS"
FITS = "ANC_FITS"
BLEED = "ANC_BLEEDING"
PNC_BLEED = "PNC_HEAVY_BLEEDING"
FOUL = "PNC_FOUL_DISCHARGE"

# --- fetal movement: the verb with time or place words between the baby and the verb ---------------

FETAL_VERB_ROWS = [
    *rows(
        ANC,
        red(FETAL),
        "बच्चा आज दोपहर से पेट में हिल नहीं रहा",
        "बहू बता रही है कि रात से बच्चा अंदर हिला नहीं",
        "सुबह से पेट में बच्चा हिला नहीं है",
        "पेट के अंदर बच्चा बहुत देर से हिल नहीं रहा",
        "आज दिन भर बच्चा हिला ही नहीं",
        "बच्चा चार घंटे से हिल नहीं रहा है दीदी",
        "पेट में लात मार नहीं रहा बच्चा आज",
        "बच्चा तीन घंटे से नहीं हिला है",
        "मेरी बहू का बच्चा आज बिल्कुल नहीं हिल रहा",
        "पेट में बच्चे ने हिलना छोड़ दिया है",
        "बच्चे का हिलना बंद है दो घंटे से",
        "बच्चा हिलना डुलना बंद कर चुका है आज",
        "बच्चे ने लात मारना बंद कर दिया है सुबह से",
        "पेट में बच्चा आज हिलता ही नहीं",
    ),
    # controls: the baby moves, the sign is denied, or another body part does not move
    *rows(
        ANC,
        {},
        "बच्चा पेट में रोज हिलता है आराम से",
        "बहू का हाथ हिल नहीं रहा सुन्न पड़ गया है",
        "बहू का पैर हिल नहीं रहा बहुत भारी है",
        "बच्चा हिलना बंद नहीं हुआ है ठीक चल रहा है",
        "बच्चे ने लात मारना बंद नहीं किया है",
        "बच्चा पेट में हिल रहा है और लात भी मार रहा है",
        "बहू का हाथ नहीं हिला सुबह उठकर",
    ),
]


@pytest.mark.parametrize("text,vt,want", FETAL_VERB_ROWS)
def test_fetal_movement_verb_frames(text, vt, want):
    assert_rows(text, vt, want)


# --- fetal movement: a noun of movement (हलचल, हरकत, मूवमेंट, फड़कन) that is absent, reduced or gone ---

FETAL_NOUN_ROWS = [
    *rows(
        ANC,
        red(FETAL),
        "बच्चे की हलचल कम हो गई है आज",
        "पेट में हलचल महसूस नहीं हो रही",
        "आज बच्चे की कोई हरकत महसूस नहीं हुई",
        "बच्चे की हरकत बहुत कम है तीन दिन से",
        "बेबी का मूवमेंट नहीं हो रहा दो दिन से",
        "बच्चे का मूवमेंट बहुत कम हो गया है",
        "मूवमेंट बंद हो गया है पेट में",
        "पेट में बच्चे का मूवमेंट महसूस नहीं होता",
        "आज फड़कन बिल्कुल नहीं है पेट में",
        "बच्चे की फड़कन कम हो गई है",
        "पेट शांत है कोई हरकत नहीं है",
        "बच्चे की लात महसूस नहीं हो रही",
        "बच्चे ने लात मारना कम कर दिया है",
        "बच्चे की हरकत बंद है सुबह से",
    ),
    *rows(
        ANC,
        {},
        "बच्चे की हलचल बिल्कुल ठीक है",
        "बच्चे का मूवमेंट रोज महसूस होता है",
        "हलचल कम नहीं हुई है बच्चा ठीक है",
        "फड़कन कम नहीं है बच्चा लात मार रहा है",
        "मूवमेंट नॉर्मल है पेट में",
        "बच्चे की हरकत कम नहीं हुई",
        "गाँव में आज बहुत हलचल थी चुनाव है",
        "हरकत बंद नहीं हुई बच्चा ठीक है",
    ),
]


@pytest.mark.parametrize("text,vt,want", FETAL_NOUN_ROWS)
def test_fetal_movement_noun_frames(text, vt, want):
    assert_rows(text, vt, want)


# --- fetal movement in a condition, advice or past sentence stays a yellow check -----------------

FETAL_CONTEXT_ROWS = rows(
    ANC,
    check(FETAL),
    "अगर बच्चा हिलना बंद कर दे तो फौरन अस्पताल आना",
    "अगर हलचल कम लगे तो बताना",
    "पिछली बार बच्चे ने हिलना छोड़ दिया था फिर हिलने लगा",
    "कल बच्चा हिला नहीं था अब हिल रहा है",
    "हलचल कम हुई थी पर अब ठीक है",
    "समझाया है कि बच्चे की हरकत कम लगे तो तुरंत आना",
)


@pytest.mark.parametrize("text,vt,want", FETAL_CONTEXT_ROWS)
def test_fetal_movement_condition_and_past_are_yellow(text, vt, want):
    assert_rows(text, vt, want)


# --- abdominal pain: strong-pain wordings in standard Hindi and the loanword spellings -------------

ABD_ROWS = [
    *rows(
        ANC,
        red(ABD),
        "बहू के पेट में ज़ोर का दर्द उठ रहा है",
        "पेट में भयंकर दर्द हो रहा है इनको",
        "पेट में असहनीय दर्द है आज सुबह से",
        "पेट का दर्द बहुत तेज़ है और रुक नहीं रहा",
        "पेट दर्द बहुत ज़्यादा है इनको",
        "पेट में लगातार दर्द बना हुआ है",
        "पेट के निचले हिस्से में तेज़ दर्द उठ रहा है",
        "पेट के ऊपरी हिस्से में बहुत दर्द है",
        "बहू पेट पकड़कर रो रही है",
        "गर्भवती पेट पकड़ के चिल्ला रही है",
        "पेट में तेज़ मरोड़ उठ रही है आधी रात से",
        "पेट बहुत दुख रहा है आज",
        "पसलियों के नीचे ज़ोर का दर्द है इनको",
        "पेट का तेज़ दर्द अभी भी चल रहा है",
        "तेज़ पेट दर्द हो रहा है",
        "पेट में दर्द सहा नहीं जा रहा है बहू से",
    ),
    *rows(
        ANC,
        {},
        "पेट में हल्का दर्द है",
        "पेट में दर्द नहीं है",
        "पेट में तेज़ दर्द नहीं है",
        "पेट का दर्द बहुत नहीं है आज",
        "पेट दर्द की गोली दी है",
        "पेट में बच्चा रोज हिलता है",
        "पेट पकड़कर हँस रही थी बहू",
        "पेट बहुत बड़ा हो गया है आठवाँ महीना है",
        "हिस्से में कोई दर्द नहीं है",
    ),
]


@pytest.mark.parametrize("text,vt,want", ABD_ROWS)
def test_severe_abdominal_pain_wordings(text, vt, want):
    assert_rows(text, vt, want)


ABD_CONTEXT_ROWS = rows(
    ANC,
    check(ABD),
    "अगर पेट में ज़ोर का दर्द उठे तो अस्पताल आना",
    "दो दिन पहले पेट का दर्द बहुत था अब ठीक है",
    "अगर पेट पकड़कर रोने लगे तो फौरन बताना",
    "पिछले हफ्ते पेट में असहनीय दर्द था अस्पताल में दिखाया",
)


@pytest.mark.parametrize("text,vt,want", ABD_CONTEXT_ROWS)
def test_abdominal_pain_condition_and_past_are_yellow(text, vt, want):
    assert_rows(text, vt, want)


# --- severe headache: other head words and other pain verbs ------------------------------------------

HEAD_ROWS = [
    *rows(
        ANC,
        red(HEAD),
        "इनके माथे में असहनीय दर्द है",
        "माथे में बहुत तेज़ दर्द हो रहा है",
        "माथा बहुत दुख रहा है आज सुबह से",
        "सर फट रहा है बहू का",
        "सिर फटा जा रहा है दर्द से",
        "माथा फटने जैसा दर्द है",
        "सर में ज़्यादा दर्द रहता है इनको",
        "सिर में हथौड़े जैसा दर्द चल रहा है",
        "सिर में भयंकर दर्द है",
        "सिर में बहुत ज़ोर से दर्द हो रहा है",
        "सिर बहुत दुख रहा है बहू का",
        "सिर में असहनीय पीड़ा है",
        "माथे का दर्द बहुत ज़्यादा है",
    ),
    *rows(
        ANC,
        {},
        "सिर में हल्का दर्द है",
        "सिर दर्द की गोली ली है",
        "सिर में दर्द नहीं है",
        "माथा बहुत दुख नहीं रहा",
        "सिर में ज़ोर का दर्द नहीं है",
        "माथा फट गया था चोट से",
        "तारे गिनते रहे रात भर",
        "सर हिलाकर हाँ बोली बहू",
    ),
]


@pytest.mark.parametrize("text,vt,want", HEAD_ROWS)
def test_severe_headache_wordings(text, vt, want):
    assert_rows(text, vt, want)


# --- blurred vision, flashes, spots and double vision -----------------------------------------------

VISION_ROWS = [
    *rows(
        ANC,
        red(HEAD),
        "आँखों के सामने तारे नाच रहे हैं",
        "आँखों के सामने काले धब्बे दिखते हैं",
        "आँखों में अंधेरा छा जाता है",
        "आँख के आगे अँधेरा आ जाता है",
        "सब कुछ धुंधला लग रहा है",
        "आँखों से धुंधली दिखाई देती है",
        "साफ़ दिखाई नहीं दे रहा इनको",
        "ठीक से नहीं दिख रहा बहू को",
        "साफ़ नहीं दिख रहा आँखों से",
        "दो दो दिख रहे हैं आँखों से",
        "आँखों के आगे चमक दिख रही है",
        "धुंधलापन आ गया है आँखों में",
        "आँखों के सामने चिंगारियाँ उड़ रही हैं",
    ),
    *rows(
        ANC,
        {},
        "आँखों के सामने साफ़ दिखता है",
        "आँखों से सब साफ़ दिख रहा है",
        "आँखों के आगे अंधेरा नहीं आता",
        "धुंधलापन नहीं है",
        "आज मौसम धुंधला है कोहरा पड़ रहा है",
        "आँखों में काजल लगाया है",
        "आँखों में अंधेरा नहीं है",
        "तारे साफ़ दिख रहे थे रात को",
    ),
    *rows(
        ANC,
        check(HEAD),
        "अगर आँखों के सामने तारे दिखें तो बताना",
        "अगर माथा फटने जैसा दर्द हो तो तुरंत बताना",
        "अगर साफ़ नहीं दिख रहा हो तो आना",
        "पिछले हफ्ते माथा बहुत दुख रहा था अब ठीक है",
    ),
]


@pytest.mark.parametrize("text,vt,want", VISION_ROWS)
def test_vision_trouble_wordings(text, vt, want):
    assert_rows(text, vt, want)


# --- swelling: more body parts, more verbs, the word edema ------------------------------------------

SWELLING_ROWS = [
    *rows(
        ANC,
        red(SWELL),
        "मुँह फूल गया है इनका सुबह से",
        "आँखें सूजी हुई हैं सुबह से",
        "हाथ फूल गए हैं अंगूठी नहीं उतर रही",
        "पाँव फूल रहे हैं शाम को",
        "टखने फूल गए हैं बहू के",
        "एड़ियाँ सूज गई हैं",
        "पूरा शरीर सूज गया है",
        "सूजे हुए पैर दिख रहे हैं",
        "पैरों में एडीमा दिख रहा है",
        "पलकें सूज गई हैं सुबह उठने पर",
        "फूला हुआ चेहरा दिखा सुबह",
        "पूरा बदन फूल गया है",
        "तलवे सूज गए हैं इनके",
        "मुँह भी फूला हुआ दिख रहा है",
    ),
    *rows(
        ANC,
        {},
        "सूजी का हलवा बनाया आज",
        "बहू मुँह फुलाकर बैठी है",
        "पैर नहीं सूजे हैं",
        "आँखें सूजी नहीं हैं",
        "मसूड़े सूज गए हैं दाँत में",
        "फूल चढ़ाने मंदिर गई थी",
        "चोट लगने से घुटना सूज गया",
        "पेट फूल गया है गैस से",
    ),
    *rows(
        ANC,
        check(SWELL),
        "अगर आँखें सूज जाएं तो बताना",
        "पिछले हफ्ते टखने फूल गए थे अब ठीक हैं",
    ),
]


@pytest.mark.parametrize("text,vt,want", SWELLING_ROWS)
def test_swelling_wordings(text, vt, want):
    assert_rows(text, vt, want)


# --- fever: the words ताप and हरारत, a hot forehead or body, and the loanwords --------------------

FEVER_ROWS = [
    *rows(
        ANC,
        red(FEVER),
        "ताप चढ़ा हुआ है दो दिन से",
        "आज सुबह से ताप है इनको",
        "माथा तप रहा है बहू का",
        "माथा गरम है और बदन टूट रहा है",
        "बदन तवे जैसा गरम है",
        "शरीर जल रहा है सुबह से",
        "देह गरम है इनकी",
        "टेम्परेचर बढ़ा हुआ है इनका",
        "fever है दो दिन से",
        "हरारत सी लग रही है बदन में",
        "बदन जल रहा है",
        "बदन भट्टी जैसा गरम है",
        "शरीर आग जैसा गरम है",
        "टेंपरेचर ज़्यादा है बहू का",
    ),
    *rows(
        ANC,
        check(FEVER),
        "परसों ताप आया था अब नहीं है",
        "अगर ताप चढ़े तो पीएचसी आना",
    ),
    *rows(
        ANC,
        {},
        "बुखार नहीं है",
        "ताप नहीं है आज",
        "माथा गरम नहीं है",
        "तापमान नापा नॉर्मल है",
        "टेम्परेचर देखा नॉर्मल है",
    ),
]


@pytest.mark.parametrize("text,vt,want", FEVER_ROWS)
def test_fever_wordings(text, vt, want):
    assert_rows(text, vt, want)


# --- fever words that are not the woman's fever: a medicine, an idiom, another person ----------------

FEVER_TRAP_ROWS = [
    *rows(
        ANC,
        {},
        "बुखार की गोली खत्म हो गई है किट में",
        "आशा किट के लिए बुखार की दवा मंगवाई",
        "चुनाव का बुखार चढ़ा है पूरे गाँव में",
        "क्रिकेट का बुखार हर घर में है",
        "सास को बुखार है उनकी दवा लेनी है",
        "पड़ोस की काकी को बुखार चढ़ा है",
        "ससुर जी को बुखार है अस्पताल ले गए",
        "बुखार का इंजेक्शन किट में रखा है",
        "सास के लिए बुखार की गोली पीएचसी से मँगवाई है",
        "धूप का ताप बहुत है आज",
    ),
    # the blocks hide only the look-alike words, never the woman's own fever
    *rows(
        ANC,
        red(FEVER),
        "बहू को बुखार है इसलिए बुखार की गोली दी",
        "सास को बुखार है और बहू को भी बुखार है",
        "बहू को बुखार की दवा दी है",
        "बुखार की गोली खिलाई बहू को",
        "बच्चे को बुखार है पर बहू ठीक है",
    ),
]


@pytest.mark.parametrize("text,vt,want", FEVER_TRAP_ROWS)
def test_fever_look_alikes_are_blocked(text, vt, want):
    assert_rows(text, vt, want)


# --- water leaking: dripping, slipping out, the membrane, the noun रिसाव and the loanword leak ----

WATER_ROWS = [
    *rows(
        ANC,
        red(WATER),
        "नीचे से पानी टपक रहा है बहू के",
        "झिल्ली फट गई है शायद",
        "पानी छूट गया है इनका सुबह",
        "लगातार पानी का रिसाव हो रहा है",
        "पानी बहे जा रहा है नीचे से",
        "नीचे से पानी आ रहा है बार बार",
        "पानी चू रहा है नीचे से",
        "थैली टूट गई है शायद इनकी",
        "पानी लीक हो रहा है नीचे से",
        "पानी रुक नहीं रहा कपड़े भीग रहे हैं",
        "लीकेज हो रहा है नीचे से",
        "पानी थम नहीं रहा बहू का",
        "नीचे से पानी की धार टपक रही है",
    ),
    *rows(
        ANC,
        check(WATER),
        "अगर पानी टपकने लगे तो फौरन पीएचसी आना",
        "दो दिन पहले पानी छूट गया था अब नहीं है",
    ),
]


@pytest.mark.parametrize("text,vt,want", WATER_ROWS)
def test_water_leaking_wordings(text, vt, want):
    assert_rows(text, vt, want)


WATER_TRAP_ROWS = rows(
    ANC,
    {},
    "नल से पानी टपक रहा है",
    "नाक से पानी बह रहा है सर्दी है",
    "आँखों से पानी निकल रहा है धूल से",
    "छत से पानी टपक रहा है बारिश में",
    "खेत में पानी छूट गया है नहर से",
    "मुँह से पानी निकल रहा है नींद में",
    "पानी की थैली अभी साबुत है",
    "पानी नहीं टपक रहा कपड़े सूखे हैं",
    "रिसाव नहीं है कोई",
    "पाइप में रिसाव हो गया है मिस्त्री आया",
    "टंकी में लीकेज है नल से पानी कम आ रहा",
    "बारिश का पानी बह रहा है आँगन में",
)


@pytest.mark.parametrize("text,vt,want", WATER_TRAP_ROWS)
def test_water_look_alikes_and_denials_stay_quiet(text, vt, want):
    assert_rows(text, vt, want)


# --- breathlessness, palpitations and severe weakness ----------------------------------------------

BREATH_ROWS = [
    *rows(
        ANC,
        red(BREATH),
        "सीढ़ी चढ़ते ही दम चढ़ने लगता है",
        "साँस उखड़ रही है बहू की",
        "साँस ठीक से नहीं आ रही",
        "साँस पूरी नहीं आ रही इनको",
        "साँस लेने में प्रॉब्लम हो रही है",
        "साँस की तकलीफ बढ़ गई है",
        "साँस लेना मुश्किल हो गया है",
        "दिल बहुत धड़क रहा है इनका",
        "धड़कन बढ़ गई है",
        "छाती धक धक कर रही है",
        "ज़्यादा कमज़ोरी है बहू को",
        "बहू बहुत कमज़ोर हो गई है",
        "उठा नहीं जाता इतनी कमज़ोरी है",
        "साँस भर आती है थोड़ा चलने पर",
        "साँस घुट रही है कमरे में",
        "साँस तेज़ तेज़ चल रही है",
    ),
    *rows(
        ANC,
        {},
        "साँस की तकलीफ नहीं है",
        "कमज़ोरी की दवा ली है",
        "बहुत कमज़ोर नहीं है अब",
        "सास ने खाना बनाया है",
        "धड़कन सामान्य है",
        "साँस सामान्य चल रही है",
        "दिल बहुत अच्छा है इनका",
        "आज दम की बिरयानी बनी थी",
    ),
]


@pytest.mark.parametrize("text,vt,want", BREATH_ROWS)
def test_breathlessness_wordings(text, vt, want):
    assert_rows(text, vt, want)


# --- fits: froth, clenched teeth, rolled eyes, stiffness, lost senses and the loanwords ------------

FITS_ROWS = [
    *rows(
        ANC,
        red(FITS),
        "मुँह से झाग आ रहा है और आँखें चढ़ गई हैं",
        "दाँती लग गई है बहू को",
        "मिर्गी आ गई है अभी",
        "convulsion हो रहे हैं अभी",
        "seizure आया है बहू को",
        "हाथ पैर अकड़ गए हैं बहू के",
        "होश नहीं है इनको",
        "बेसुध पड़ी है बहू",
        "अचेत हो गई हैं गर्भवती",
        "मूर्छित हो गई है अभी",
        "झटका पड़ा है बहू को",
        "मुँह से फेन निकल रहा है",
        "आँखें पलट गई हैं बहू की",
        "होश में नहीं हैं इनको",
        "कन्वल्सन हो रहा है",
    ),
    *rows(
        ANC,
        {},
        "सीजर करना पड़ेगा डॉक्टर बोले",
        "मिर्गी की दवा चल रही है",
        "होश में है बात कर रही है",
        "फिट रहने के लिए टहलना है",
        "आँखें चढ़ाकर देखा सास ने",
    ),
]


@pytest.mark.parametrize("text,vt,want", FITS_ROWS)
def test_fits_wordings(text, vt, want):
    assert_rows(text, vt, want)


FITS_TRAP_ROWS = [
    *rows(
        ANC,
        {},
        "सरपंच का दौरा था गाँव में आज",
        "डीएम साहब का दौरा है कल",
        "मंत्री जी का दौरा कार्यक्रम तय हुआ",
        "गाँव में दौरा चल रहा है अधिकारी का",
        "सरकारी दौरा था इसलिए देर हुई",
        "विधायक जी का दौरा आज गाँव में है",
        "एमओ साहब का दौरा आया था",
        "अफसर का दौरा हुआ था उस दिन",
    ),
    # a real seizure is still raised, also next to a tour and also in a village
    *rows(
        ANC,
        red(FITS),
        "सरपंच का दौरा है और बहू को दौरे पड़ रहे हैं",
        "गाँव में दौरा पड़ा बहू को",
        "गाँव में बहू को दौरे आ रहे हैं",
    ),
]


@pytest.mark.parametrize("text,vt,want", FITS_TRAP_ROWS)
def test_official_tour_is_not_a_seizure(text, vt, want):
    assert_rows(text, vt, want)


# --- bleeding in pregnancy: more verbs, the particle तो, clots, pads, stains, loanwords --------------

BLEED_ROWS = [
    *rows(
        ANC,
        red(BLEED),
        "खून तो आ रहा है पर थोड़ा सा",
        "नीचे से खून पड़ रहा है",
        "कपड़े पर खून दिखा सुबह उठकर",
        "खून टपक रहा है थोड़ा थोड़ा",
        "नीचे से खून रिस रहा है",
        "ब्लड आ रहा है नीचे से",
        "bleeding हो रही है इनको",
        "पैड खून से भीग गया है",
        "सैनिटरी पैड बार बार भीग रहा है",
        "खून के थक्के आ रहे हैं",
        "बड़ा थक्का निकला नीचे से",
        "कपड़ों पर खून के धब्बे दिख रहे हैं",
        "खून थोड़ा थोड़ा आ रहा है",
        "रक्त बह रहा है नीचे से",
        "खून छूट गया है अचानक",
    ),
    *rows(
        ANC,
        {},
        "खून जांचवाने पीएचसी गई थीं",
        "खून की जाँच कराई है",
        "खून दिखाने पीएचसी गई है",
        "ब्लड प्रेशर नापा एक सौ बीस अस्सी",
        "ब्लड टेस्ट कराया है",
        "खून तो नहीं आ रहा",
        "रक्तदान शिविर में गई थी",
        "खून बढ़ाने वाला खाना दिया है",
        "खून चढ़ाना पड़ा था पिछली बार",
        "बारिश में कपड़े भीग गए",
    ),
]


@pytest.mark.parametrize("text,vt,want", BLEED_ROWS)
def test_bleeding_in_pregnancy_wordings(text, vt, want):
    assert_rows(text, vt, want)


# --- heavy bleeding after delivery ------------------------------------------------------------------

PNC_BLEED_ROWS = [
    *rows(
        PNC,
        red(PNC_BLEED),
        "खून तो बहुत जा रहा है इनका",
        "पैड हर घंटे भीग जाता है",
        "कपड़ा हर घंटे बदलना पड़ रहा है",
        "बड़े बड़े थक्के गिर रहे हैं",
        "ब्लड बहुत जा रहा है इनका",
        "खून से भीग गया बिस्तर पूरा",
        "दो घंटे में तीन पैड भीग गए",
        "पैड पूरा भीग गया है",
        "खून से सना है कपड़ा",
        "खून बह गया बहुत सारा",
        "खून के थक्के निकल रहे हैं",
        "पैड बार बार बदलना पड़ रहा है",
    ),
    *rows(
        PNC,
        {},
        "खून की जाँच हुई है",
        "खून चढ़ाया गया था",
        "पैड बदल दिया दाई ने",
        "थक्के नहीं गिरे",
        "पैड भीगा नहीं है अभी तक",
        "खून तो नहीं जा रहा",
        "बारिश में कपड़े भीग गए",
        "खून जांचवाने आए हैं",
    ),
    *rows(
        PNC,
        check(PNC_BLEED),
        "अगर थक्के गिरने लगें तो तुरंत अस्पताल जाना",
        "कल रात बड़े थक्के गिरे थे अब बंद है",
    ),
]


@pytest.mark.parametrize("text,vt,want", PNC_BLEED_ROWS)
def test_heavy_bleeding_after_delivery_wordings(text, vt, want):
    assert_rows(text, vt, want)


# --- foul-smelling discharge: smell words with a discharge word, and smell verbs --------------------

FOUL_ROWS = [
    *rows(
        PNC,
        red(FOUL),
        "नीचे से बदबूदार पानी आ रहा है",
        "बदबूदार डिस्चार्ज हो रहा है इनको",
        "बहुत बास मार रहा है नीचे से",
        "सड़ा हुआ स्राव निकल रहा है",
        "सफेद पानी बदबू के साथ आ रहा है",
        "नीचे से दुर्गंध आ रही है इनके",
        "दुर्गंध वाला डिस्चार्ज हो रहा है",
        "बदबू वाला स्राव है बहू को",
        "बास वाला पानी आ रहा है नीचे से",
        "बदबू वाला डिस्चार्ज आ रहा है",
        "सड़ांध आ रही है नीचे से",
        "स्राव में गंदी बास है",
        "स्राव से सड़ी गंध आ रही है",
        "बदबू मार रहा है स्राव",
        "बदबू इतनी है कि पास बैठा नहीं जाता",
    ),
    *rows(
        PNC,
        {},
        "बदबू नहीं आ रही",
        "बदबू वाला डिस्चार्ज नहीं है",
        "नाली की बदबू आ रही है घर के बाहर",
        "गोबर की बदबू आ रही है आँगन में",
        "बच्चे के मुँह से बदबू आ रही है",
        "पसीने की बदबू आती है",
        "शौचालय से बदबू आ रही है",
        "कचरे की बदबू आ रही है",
    ),
    *rows(
        PNC,
        check(FOUL),
        "अगर बदबूदार पानी आए तो छुपाना मत",
        "तीन दिन पहले बदबूदार डिस्चार्ज हुआ था अब नहीं",
        "अगर बदबू वाला स्राव हो तो आशा को बताना",
    ),
]


@pytest.mark.parametrize("text,vt,want", FOUL_ROWS)
def test_foul_discharge_wordings(text, vt, want):
    assert_rows(text, vt, want)


# --- the earlier fixes still hold next to the new phrases --------------------------------------------

EARLIER_FIX_ROWS = [
    ("बुखार नहीं है लेकिन सूजन है", ANC, red(SWELL)),
    ("ना तो बुखार है ना खांसी", ANC, {}),
    ("पिछले हफ्ते बुखार था", ANC, check(FEVER)),
    ("खून नहीं रुक रहा", ANC, red(BLEED)),
    ("दौरे नहीं रुक रहे", ANC, red(FITS)),
    ("पेट में बच्चा हिल नहीं रहा", ANC, red(FETAL)),
    ("पानी की थैली फट गई", ANC, red(WATER)),
    ("बदबू वाला पानी आ रहा है", PNC, red(FOUL)),
]


@pytest.mark.parametrize("text,vt,want", EARLIER_FIX_ROWS)
def test_earlier_behaviour_is_unchanged(text, vt, want):
    assert_rows(text, vt, want)


# --- second wave: stains and colour words for blood, reduced movement, pain frames, smell frames ---

WAVE2_ROWS = [
    *rows(
        ANC,
        red(BLEED),
        "नीचे से लाल पानी आ रहा है इनको",
        "सुबह चादर पर खून लगा हुआ मिला",
        "पैड में खून लगा हुआ है",
        "कपड़ों में खून के दाग हैं",
        "खून की बूंदें गिर रही हैं",
        "खून का बहाव ज़्यादा है",
        "खून का रिसाव हो रहा है नीचे से",
        "गुलाबी पानी आ रहा है नीचे से",
        "खूनी पानी आ रहा है इनको",
        "खून की धार सी जा रही है",
        "पैड तुरंत भीग जाता है इनका",
    ),
    *rows(
        PNC,
        red(PNC_BLEED),
        "पैड तुरंत भीग जा रहा है",
        "कपड़े घंटे भर में भीग जाते हैं",
        "पैड एक घंटे में भीग जाता है",
        "लाल पानी जा रहा है बहुत",
        "खून का बहाव बहुत ज़्यादा है",
        "खून की धार जैसा जा रहा है",
    ),
    *rows(
        ANC,
        red(FETAL),
        "बच्चा कम हिल रहा है आजकल",
        "पेट में बच्चा कम हिल रहा है",
        "बच्चा पेट में हिलता डुलता नहीं है",
        "बच्चे की चाल महसूस नहीं हो रही",
        "बच्चे की लात नहीं लग रही आज",
        "बच्चा पेट में उछल कूद नहीं कर रहा",
        "बच्चे का हिलना कम हो गया है",
    ),
    *rows(
        ANC,
        red(HEAD),
        "सिर दर्द इतना तेज़ है कि बहू रो रही है",
        "माथा दर्द से फट रहा है",
        "सिर का दर्द सहन नहीं हो रहा है",
        "आँखों में रोशनी चमक रही है",
        "आँखों के आगे बिजली सी कौंधती है",
    ),
    *rows(
        ANC,
        red(SWELL),
        "पैरों में गड्ढा पड़ रहा है अब",
        "दबाने पर गड्ढा बन जाता है पैर में",
    ),
    *rows(
        ANC,
        red(ABD),
        "पेट में बहुत ज़ोर से दर्द उठता है",
        "पेट में दर्द रुक ही नहीं रहा",
        "पेट के बीच में तेज़ दर्द है",
        "पेट में ऐंठन के साथ तेज़ दर्द है",
        "पेडू में तेज़ दर्द हो रहा है",
        "पेट का दर्द इतना है कि बैठा नहीं जाता",
        "दाहिने हिस्से में तेज़ दर्द है",
    ),
    *rows(
        ANC,
        red(WATER),
        "पानी की धार निकल गई अचानक",
        "पानी की धार बह रही है नीचे से",
    ),
    *rows(ANC, red(BREATH), "साँस भारी हो रही है", "साँस भारी लग रही है इनको"),
    *rows(
        PNC,
        red(FOUL),
        "स्राव में बहुत बदबू है",
        "नीचे से सड़ी हुई महक आ रही है",
        "बदबू भरा डिस्चार्ज हो रहा है",
        "स्राव से बास आ रही है",
        "बुरी बदबू आ रही है स्राव से",
    ),
    *rows(
        ANC,
        check(HEAD),
        "सिर का दर्द सहन नहीं हो रहा था पिछले साल",
        "कल रात माथा दर्द से फट रहा था अब ठीक है",
    ),
    # controls: the stain is not blood, the word is an idiom, the pain is denied, or another thing is moved
    *rows(
        ANC,
        {},
        "बहू बिस्तर से हिली नहीं सारा दिन बैठी रही",
        "सास खाट से हिली नहीं सुबह से",
        "बहू की आँखों में चमक थी बात करते समय",
        "पैड बाँटने का काम पूरा किया आज",
        "पैड बदला दाई ने कल",
        "गुलाबी साड़ी पहनी है बहू ने",
        "लाल साड़ी में बहू बैठी थी",
        "सिर दर्द इतना नहीं है कि गोली लूँ",
        "गैस रिसाव की खबर आई थी गाँव में",
    ),
]


@pytest.mark.parametrize("text,vt,want", WAVE2_ROWS)
def test_second_wave_wordings(text, vt, want):
    assert_rows(text, vt, want)


# --- loanwords and medical terms said in Hindi letters or in Latin letters ------------------------

LOANWORD_ROWS = [
    *rows(
        ANC,
        red(WATER),
        "वाटर ब्रेक हो गया है इनका",
        "फ्लूइड लीक हो रहा है नीचे से",
        "पानी की थैली फूट गई सुबह",
        "योनि से तरल पदार्थ निकल रहा है",
    ),
    *rows(
        ANC,
        red(BREATH),
        "ब्रीदिंग प्रॉब्लम हो रही है इनको",
        "हार्ट बीट तेज़ है बहू की",
        "पल्स तेज़ चल रही है",
    ),
    *rows(
        ANC,
        red(HEAD),
        "ब्लर दिख रहा है आँखों से",
        "ब्लर विज़न हो रहा है इनको",
        "हेडेक बहुत है सुबह से",
    ),
    *rows(ANC, red(SWELL), "पैरों में एडिमा है", "swelling हो गई है चेहरे पर"),
    *rows(ANC, red(ABD), "पेट में बहुत पेन हो रहा है", "पेट में तेज़ पेन उठ रहा है"),
    *rows(
        ANC,
        red(FETAL),
        "किक नहीं मार रहा बच्चा आज",
        "किक काउंट कम है बहू बोली",
        "बेबी की किक महसूस नहीं हो रही",
    ),
    *rows(ANC, red(BLEED), "ब्लडिंग हो रही है इनको", "हैमरेज जैसा लग रहा है नीचे से"),
    *rows(PNC, red(PNC_BLEED), "पीपीएच हो गया लगता है", "ब्लड लॉस बहुत हुआ है"),
    # controls: the term is denied, normal or from another field
    *rows(
        ANC,
        {},
        "swelling नहीं है कहीं",
        "पल्स नॉर्मल है सामान्य है",
        "हार्ट बीट सामान्य है आज",
        "वाटर ब्रेक नहीं हुआ है अभी",
        "ब्रीदिंग प्रॉब्लम नहीं है",
        "एडिमा नहीं है पैरों में",
        "ब्लर तस्वीर आई थी फोन में",
        "किक मारकर बच्चे खेल रहे थे आँगन में",
        "वाटर टैंक साफ़ करवाया है घर का",
    ),
]


@pytest.mark.parametrize("text,vt,want", LOANWORD_ROWS)
def test_loanword_and_medical_term_wordings(text, vt, want):
    assert_rows(text, vt, want)
