"""Recall of the common spoken wordings of the danger signs (G3 findings 8, 28, 29, 30, 33, 34, 51).

Every positive group sits next to controls that must not change: a look-alike sentence that stays
unflagged, a negated sentence that stays hidden, or the sentence the old table already handled. All
sign words are assumptions: needs clinician review.
"""

import pytest
from app.domain.danger import detect_danger, load_signs
from app.domain.lexicon import load_lexicon, match_phrases
from app.domain.normalize import normalize, tokenize

SIGNS, LEX = load_signs(), load_lexicon()
FILLERS = ("बहुत", "भी", "अभी", "लगातार", "कल से")


def detect(text, vt):
    clean = normalize(text)
    return detect_danger(clean, tokenize(clean), vt, SIGNS, LEX)


def flags(text, vt):
    return {f.code: f.level for f in detect(text, vt).flags}


def symptoms(text, vt):
    return {s.id: s.negated for s in detect(text, vt).symptoms}


def red(*codes):
    return dict.fromkeys(codes, "red")


def check(*codes):
    return dict.fromkeys(codes, "check")


# --- the matcher: at most two filler words between the words of a phrase -------------------------


def spans(text, phrase, fillers=FILLERS):
    clean = normalize(text)
    found = match_phrases(tokenize(clean), {"k": [phrase]}, fillers=fillers)
    return [(h.start_tok, h.end_tok, clean[h.start : h.end]) for h in found]


def test_phrase_words_must_be_adjacent_unless_fillers_are_given():
    assert match_phrases(tokenize(normalize("खून बहुत आ रहा")), {"k": ["खून आ*"]}) == []
    assert spans("खून आ रहा", "खून आ*", fillers=()) == [(0, 2, "खून आ")]


def test_one_or_two_fillers_between_phrase_words_still_match():
    assert spans("खून बहुत आ रहा है", "खून आ*") == [(0, 3, "खून बहुत आ")]
    assert spans("खून अभी भी आ रहा है", "खून आ*") == [(0, 4, "खून अभी भी आ")]
    assert spans("खून लगातार आ रहा है", "खून आ*") == [(0, 3, "खून लगातार आ")]


def test_a_gap_of_three_fillers_does_not_match():
    assert spans("खून अभी भी बहुत आ रहा है", "खून आ*") == []
    assert spans("खून बहुत अभी लगातार आ रहा है", "खून आ*") == []


def test_कल_से_is_one_filler_word_and_counts_once():
    assert spans("खून कल से आ रहा है", "खून आ*") == [(0, 4, "खून कल से आ")]
    assert spans("खून कल से बहुत आ रहा है", "खून आ*") == [(0, 5, "खून कल से बहुत आ")]
    assert spans("खून कल से बहुत भी आ रहा है", "खून आ*") == []
    assert spans("खून कल आ रहा है", "खून आ*") == []  # a lone कल is not a filler


def test_a_word_that_is_not_a_filler_never_bridges_a_gap():
    assert spans("खून की रिपोर्ट आ गई", "खून आ*") == []
    assert spans("खून बहुत कम आ रहा है", "खून आ*") == []


def test_fillers_at_the_edge_of_a_phrase_are_not_part_of_the_hit():
    assert spans("बहुत खून आ रहा है", "खून आ*") == [(1, 3, "खून आ")]
    assert spans("दूध नहीं पी रहा बहुत", "दूध नहीं पी*") == [(0, 3, "दूध नहीं पी")]


def test_a_phrase_that_contains_a_filler_word_matches_that_word_itself():
    assert spans("सिर में बहुत दर्द है", "सिर में बहुत दर्द") == [(0, 4, "सिर में बहुत दर्द")]
    assert spans("सिर में बहुत ही दर्द है", "सिर में बहुत दर्द") == []


# --- bleeding (findings 8, 28, 34, 51) -----------------------------------------------------------

BLEEDING_ROWS = [
    ("खून आ रहा है", "antenatal", red("ANC_BLEEDING")),  # the old table already had this one
    ("खून निकल रहा है", "antenatal", red("ANC_BLEEDING")),
    ("खून बह रहा है", "antenatal", red("ANC_BLEEDING")),
    ("खून बहता है", "antenatal", red("ANC_BLEEDING")),
    ("खून गिर रहा है", "antenatal", red("ANC_BLEEDING")),
    ("बहुत खून गया", "antenatal", red("ANC_BLEEDING")),
    ("खून बहुत आ रहा है", "antenatal", red("ANC_BLEEDING")),
    ("खून अभी भी आ रहा है", "antenatal", red("ANC_BLEEDING")),
    ("खून लगातार आ रहा है", "antenatal", red("ANC_BLEEDING")),
    ("खून लगातार बह रहा है", "antenatal", red("ANC_BLEEDING")),
    ("खून कल से निकल रहा है", "antenatal", red("ANC_BLEEDING")),
    ("खून ज़्यादा आ रहा है", "antenatal", red("ANC_BLEEDING")),
    ("खून काफ़ी जा रहा है", "antenatal", red("ANC_BLEEDING")),
    ("रक्त स्राव हो रहा है", "antenatal", red("ANC_BLEEDING")),
    ("स्पॉटिंग हो रही है", "antenatal", red("ANC_BLEEDING")),
    ("spotting हो रही है", "antenatal", red("ANC_BLEEDING")),
    ("माँ को खून जा रहा है", "newborn", red("PNC_HEAVY_BLEEDING")),
    ("माँ का खून बह रहा है", "newborn", red("PNC_HEAVY_BLEEDING")),
    ("माँ का खून बहुत जा रहा है", "newborn", red("PNC_HEAVY_BLEEDING")),
    ("माँ को खून निकल रहा है", "newborn", red("PNC_HEAVY_BLEEDING")),
    ("माँ को रक्त स्राव हो रहा है", "newborn", red("PNC_HEAVY_BLEEDING")),
    ("प्रसव के बाद ज़्यादा खून", "newborn", red("PNC_HEAVY_BLEEDING")),
    # controls: not bleeding, blood drawn for a test, or the sign denied
    ("खून बहुत कम है", "antenatal", {}),
    ("खून की रिपोर्ट आ गई", "antenatal", {}),
    ("जाँच के लिए खून निकलवाया", "antenatal", {}),
    ("जाँच के लिए खून निकलवाया", "newborn", {}),
    ("ज़्यादा खून की कमी है", "newborn", {}),
    ("ज़्यादा खून चढ़ाना पड़ा", "newborn", {}),
    ("खून चढ़ाना पड़ा", "newborn", {}),
    ("खून नहीं बह रहा", "antenatal", {}),
    ("खून बह रहा नहीं है", "antenatal", {}),
    ("खून बह रहा है पर स्राव नहीं है", "antenatal", red("ANC_BLEEDING")),
    ("खून निकल रहा था", "antenatal", check("ANC_BLEEDING")),
]


@pytest.mark.parametrize("text,vt,want", BLEEDING_ROWS)
def test_bleeding_wordings(text, vt, want):
    assert flags(text, vt) == want


def test_a_negated_blood_word_is_hidden_but_recorded_as_negated():
    assert symptoms("खून बह रहा नहीं है", "antenatal") == {"bleeding": True}
    assert symptoms("खून बह रहा है", "antenatal") == {"bleeding": False}


# --- fits (findings 8, 29, 51) -------------------------------------------------------------------

FITS_ROWS = [
    ("दौरे पड़ रहे हैं", "antenatal", red("ANC_FITS")),
    ("दौरे आ रहे हैं", "antenatal", red("ANC_FITS")),
    ("मरीज़ को दौरे पड़ते हैं", "antenatal", red("ANC_FITS")),
    ("बार बार दौरे पड़ रहे हैं", "antenatal", red("ANC_FITS")),
    ("फिट आ गया", "antenatal", red("ANC_FITS")),
    ("झटके आ रहे हैं", "antenatal", red("ANC_FITS")),
    ("झटका आया", "antenatal", red("ANC_FITS")),
    ("बच्चे को दौरे पड़ रहे हैं", "newborn", red("NB_CONVULSION")),
    ("बच्चे को दौरे आ रहे हैं", "newborn", red("NB_CONVULSION")),
    ("बच्चे को झटका आया", "newborn", red("NB_CONVULSION")),
    ("बच्चे को फिट आया", "newborn", red("NB_CONVULSION")),
    ("बच्चे को फिट आ गया", "newborn", red("NB_CONVULSION")),
    ("बच्चे को दौरे पड़ रहे हैं", "child", red("CH_CONVULSION")),
    ("बच्चे को दौरे आ रहे हैं", "child", red("CH_CONVULSION")),
    ("बच्चे को झटका आया", "child", red("CH_CONVULSION")),
    ("बच्चे को फिट आया", "child", red("CH_CONVULSION")),
    ("बच्चे को फिट आ गया", "child", red("CH_CONVULSION")),
    # controls: a village tour, a healthy "fit", a sign that stopped, a sign denied
    ("गाँव के दौरे पर जाना है", "antenatal", {}),
    ("गाँव के दौरे पर गई थी", "newborn", {}),
    ("बच्चा फिट है", "child", {}),
    ("बच्चा बिल्कुल फिट है", "newborn", {}),
    ("बच्चे को दौरे पर ले गई", "child", {}),
    ("बच्चे को दौरे पर ले गई", "newborn", {}),
    ("दौरे पड़ना बंद हो गया", "antenatal", check("ANC_FITS")),
    ("पिछले साल दौरे पड़ते थे", "antenatal", check("ANC_FITS")),
    ("दौरे नहीं पड़ रहे", "antenatal", {}),
]


@pytest.mark.parametrize("text,vt,want", FITS_ROWS)
def test_fit_wordings(text, vt, want):
    assert flags(text, vt) == want


# --- breathing (findings 28, 29, 51) -------------------------------------------------------------

BREATHING_ROWS = [
    ("साँस चढ़ रही है", "antenatal", red("ANC_BREATHLESS")),
    ("सांस चढ़ रही है", "antenatal", red("ANC_BREATHLESS")),
    ("साँस लेने में दिक्कत है", "antenatal", red("ANC_BREATHLESS")),
    ("सांस लेने में दिक्कत है", "antenatal", red("ANC_BREATHLESS")),
    ("साँस लेने में तकलीफ है", "antenatal", red("ANC_BREATHLESS")),
    ("साँस लेने में बहुत दिक्कत है", "antenatal", red("ANC_BREATHLESS")),
    ("साँस बहुत फूल रही है", "antenatal", red("ANC_BREATHLESS")),
    ("दम फूल रहा है", "antenatal", red("ANC_BREATHLESS")),
    ("पसलियाँ चल रही हैं", "newborn", red("NB_BREATHING")),
    ("पसलियां चल रही हैं", "newborn", red("NB_BREATHING")),
    ("पसलियाँ धँस रही हैं", "newborn", red("NB_BREATHING")),
    ("बच्चे की पसलियाँ बहुत चल रही हैं", "newborn", red("NB_BREATHING")),
    ("साँस चढ़ रही है", "newborn", red("NB_BREATHING")),
    ("साँस लेने में दिक्कत है", "newborn", red("NB_BREATHING")),
    ("तेज़ साँस चल रही है", "newborn", red("NB_BREATHING")),
    ("साँस बहुत तेज़ चल रही है", "newborn", red("NB_BREATHING")),
    ("मुश्किल साँस आ रही है", "newborn", red("NB_BREATHING")),
    # controls
    ("साँस की दवा ली", "antenatal", {}),
    ("साँस लेने में दिक्कत नहीं है", "antenatal", {}),
    ("साँस तेज़ नहीं है", "newborn", {}),
    ("पसली में दर्द है", "newborn", {}),
    ("बच्चे की साँस ठीक है", "newborn", {}),
]


@pytest.mark.parametrize("text,vt,want", BREATHING_ROWS)
def test_breathing_wordings(text, vt, want):
    assert flags(text, vt) == want


# --- headache and vision (findings 28, 33, 51) ---------------------------------------------------

HEADACHE_ROWS = [
    ("तेज़ सिरदर्द है", "antenatal", red("ANC_HEADACHE_VISION")),
    ("तेज़ सिर दर्द है", "antenatal", red("ANC_HEADACHE_VISION")),
    ("तेज सिर दर्द है", "antenatal", red("ANC_HEADACHE_VISION")),
    ("तेज सरदर्द है", "antenatal", red("ANC_HEADACHE_VISION")),
    ("सिर में तेज़ दर्द है", "antenatal", red("ANC_HEADACHE_VISION")),
    ("सिर में तेज दर्द है", "antenatal", red("ANC_HEADACHE_VISION")),
    ("सर में तेज दर्द है", "antenatal", red("ANC_HEADACHE_VISION")),
    ("सर में बहुत दर्द है", "antenatal", red("ANC_HEADACHE_VISION")),
    ("सिर दर्द बहुत ज़्यादा है", "antenatal", red("ANC_HEADACHE_VISION")),
    ("सिर-दर्द बहुत तेज है", "antenatal", red("ANC_HEADACHE_VISION")),
    ("कम दिखाई दे रहा है", "antenatal", red("ANC_HEADACHE_VISION")),
    ("कम दिखता है", "antenatal", red("ANC_HEADACHE_VISION")),
    ("नज़र धुंधली हो गई है", "antenatal", red("ANC_HEADACHE_VISION")),
    ("नजर धुंधली हो गई है", "antenatal", red("ANC_HEADACHE_VISION")),
    ("धुंधला सा दिख रहा है", "antenatal", red("ANC_HEADACHE_VISION")),
    ("आँखों के सामने अंधेरा छा जाता है", "antenatal", red("ANC_HEADACHE_VISION")),
    # controls: a mild headache is a symptom, not an alarm; denied; unrelated "तेज़"
    ("सिर में हल्का दर्द है", "antenatal", {}),
    ("सिर में दर्द है", "antenatal", {}),
    ("सिर दर्द नहीं है", "antenatal", {}),
    ("तेज सिर दर्द नहीं है", "antenatal", {}),
    ("दवा बहुत तेज़ है", "antenatal", {}),
    ("दर्द कम है", "antenatal", {}),
]


@pytest.mark.parametrize("text,vt,want", HEADACHE_ROWS)
def test_headache_and_vision_wordings(text, vt, want):
    assert flags(text, vt) == want


def test_a_headache_that_is_not_severe_is_still_recorded_as_a_symptom():
    assert symptoms("तेज सिर दर्द है", "antenatal") == {"headache": False}
    assert symptoms("सिर में तेज दर्द है", "antenatal") == {"headache": False}
    assert symptoms("सिर में दर्द है", "antenatal") == {"headache": False}
    assert symptoms("सिर दर्द नहीं है", "antenatal") == {"headache": True}


# --- feeding and drinking (findings 30, 51) ------------------------------------------------------

FEEDING_ROWS = [
    ("बच्चा दूध नहीं पी रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा दूध कल से नहीं पी रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा दूध भी नहीं पी रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा अभी भी दूध नहीं पी रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा दूध लगातार नहीं पी रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा दूध बिल्कुल नहीं पी रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा दूध पी नहीं रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा नहीं पी रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा पी नहीं रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चे ने नहीं पिया", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा स्तनपान नहीं कर रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा दूध नहीं ले रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चे ने दूध पीना बंद कर दिया", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा चूसता नहीं है", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा कुछ भी नहीं पी रहा", "child", red("CH_CANNOT_DRINK")),
    ("बच्चा पी नहीं रहा है", "child", red("CH_CANNOT_DRINK")),
    ("बच्चा नहीं पी रहा", "child", red("CH_CANNOT_DRINK")),
    ("बच्चा पानी कल से नहीं पी रहा", "child", red("CH_CANNOT_DRINK")),
    ("बच्चा दूध भी नहीं पी रहा", "child", red("CH_CANNOT_DRINK")),
    ("बच्चा दूध नहीं ले रहा", "child", red("CH_CANNOT_DRINK")),
    ("बच्चा स्तनपान नहीं कर रहा", "child", red("CH_CANNOT_DRINK")),
    ("बच्चे ने दूध पीना बंद कर दिया", "child", red("CH_CANNOT_DRINK")),
    ("बच्चा जगाने पर भी नहीं उठता", "child", red("CH_LETHARGIC")),
    ("बच्चा जगाने पर नहीं जागता", "child", red("CH_LETHARGIC")),
    ("बच्चा जग नहीं रहा", "child", red("CH_LETHARGIC")),
    # controls: the mother, a feeding child, cow's milk, a word order that means something else
    ("माँ पानी नहीं पी रही", "newborn", {}),
    ("बच्चा दूध पी रहा है", "newborn", {}),
    ("बच्चा दूध ठीक से पी रहा है", "newborn", {}),
    ("बच्चा पानी पी रहा है", "child", {}),
    ("बच्चा गाय का दूध नहीं पी रहा", "child", {}),
    ("बच्चा खाने के लिए नहीं उठा", "child", {}),
    ("बच्चा जगाने पर उठ जाता है", "child", {}),
]


@pytest.mark.parametrize("text,vt,want", FEEDING_ROWS)
def test_feeding_and_drinking_wordings(text, vt, want):
    assert flags(text, vt) == want


# --- fever and temperature (findings 28, 34, 51) -------------------------------------------------

FEVER_ROWS = [
    ("बदन गरम है", "antenatal", red("ANC_FEVER")),
    ("बदन गर्म है", "antenatal", red("ANC_FEVER")),
    ("बदन बहुत गरम है", "antenatal", red("ANC_FEVER")),
    ("शरीर गरम है", "antenatal", red("ANC_FEVER")),
    ("शरीर तप रहा है", "antenatal", red("ANC_FEVER")),
    ("बोखार है", "antenatal", red("ANC_FEVER")),
    ("फीवर है", "antenatal", red("ANC_FEVER")),
    ("बच्चे को फीवर है", "newborn", red("NB_COLD_OR_FEVER")),
    ("बच्चे को बोखार है", "newborn", red("NB_COLD_OR_FEVER")),
    ("बच्चे का शरीर गरम है", "newborn", red("NB_COLD_OR_FEVER")),
    ("बच्चे का बदन गर्म है", "newborn", red("NB_COLD_OR_FEVER")),
    ("बच्चे का शरीर तप रहा है", "newborn", red("NB_COLD_OR_FEVER")),
    ("बच्चे का शरीर ठंडा है", "newborn", red("NB_COLD_OR_FEVER")),
    ("बच्चे का बदन बहुत ठंडा है", "newborn", red("NB_COLD_OR_FEVER")),
    ("बच्चा ठंडा पड़ गया", "newborn", red("NB_COLD_OR_FEVER")),
    # controls
    ("बदन गर्म नहीं है", "antenatal", {}),
    ("शरीर गरम नहीं है", "antenatal", {}),
    ("बच्चे का शरीर ठंडा नहीं है", "newborn", {}),
    ("गरम पानी से नहाया", "antenatal", {}),
    ("शरीर में दर्द है", "antenatal", {}),
]


@pytest.mark.parametrize("text,vt,want", FEVER_ROWS)
def test_fever_and_temperature_wordings(text, vt, want):
    assert flags(text, vt) == want


# --- swelling and water (findings 28, 34, 51) ----------------------------------------------------

SWELLING_WATER_ROWS = [
    ("चेहरा सूज गया है", "antenatal", red("ANC_SWELLING")),
    ("पैर सूज गया है", "antenatal", red("ANC_SWELLING")),
    ("पाँव सूज गए", "antenatal", red("ANC_SWELLING")),
    ("पैर बहुत सूज गए हैं", "antenatal", red("ANC_SWELLING")),
    ("चेहरा फूल गया है", "antenatal", red("ANC_SWELLING")),
    ("पानी की थैली फट गई", "antenatal", red("ANC_WATER_LEAKING")),
    ("पानी की थैली फट गयी", "antenatal", red("ANC_WATER_LEAKING")),
    ("पानी बह रहा है", "antenatal", red("ANC_WATER_LEAKING")),
    ("पानी बहुत निकल रहा है", "antenatal", red("ANC_WATER_LEAKING")),
    ("पानी लगातार रिस रहा है", "antenatal", red("ANC_WATER_LEAKING")),
    ("पानी लगातार बह रहा है", "antenatal", red("ANC_WATER_LEAKING")),
    # controls
    ("पैर में दर्द है", "antenatal", {}),
    ("चेहरा धोया", "antenatal", {}),
    ("पैर नहीं सूजे", "antenatal", {}),
    ("पानी बहुत पीती हूँ", "antenatal", {}),
    ("पानी की थैली नहीं फटी", "antenatal", {}),
    ("पानी की बोतल रखी है", "antenatal", {}),
    ("नल से पानी बह रहा है", "antenatal", {}),
    ("नल का पानी निकल रहा है", "antenatal", {}),
    ("बारिश का पानी बह रहा है", "antenatal", {}),
]


@pytest.mark.parametrize("text,vt,want", SWELLING_WATER_ROWS)
def test_swelling_and_water_wordings(text, vt, want):
    assert flags(text, vt) == want


def test_a_swollen_limb_is_recorded_as_the_swelling_symptom_too():
    assert symptoms("पैर सूज गया है", "antenatal") == {"swelling": False}
    assert symptoms("चेहरा सूज गया है", "antenatal") == {"swelling": False}


# --- newborn cord, eyes, colour and movement (findings 28, 34, 51) -------------------------------

NEWBORN_ROWS = [
    ("नाल से पस है", "newborn", red("NB_CORD_PUS")),
    ("नाल में पस है", "newborn", red("NB_CORD_PUS")),
    ("नाभि में पस है", "newborn", red("NB_CORD_PUS")),
    ("नाभि से पस निकल रहा है", "newborn", red("NB_CORD_PUS")),
    ("नाल लाल है", "newborn", red("NB_CORD_PUS")),
    ("नाल से मवाद है", "newborn", red("NB_CORD_PUS")),
    ("आँखों में मवाद है", "newborn", red("NB_EYE_PUS")),
    ("आँखों से मवाद आ रहा है", "newborn", red("NB_EYE_PUS")),
    ("पीला दिख रहा है", "newborn", red("NB_JAUNDICE")),
    ("शरीर बहुत पीला है", "newborn", red("NB_JAUNDICE")),
    ("आँखें बहुत पीली हैं", "newborn", red("NB_JAUNDICE")),
    ("बदन पीला है", "newborn", red("NB_JAUNDICE")),
    ("बच्चा पीला पड़ गया", "newborn", red("NB_JAUNDICE")),
    ("बच्चा हिलता नहीं", "newborn", red("NB_LETHARGIC_LIMP")),
    ("बच्चा हिल नहीं रहा", "newborn", red("NB_LETHARGIC_LIMP")),
    ("बच्चा नहीं हिल रहा", "newborn", red("NB_LETHARGIC_LIMP")),
    ("बच्चा हिलता डुलता नहीं", "newborn", red("NB_LETHARGIC_LIMP")),
    ("बच्चे का बदन ठंडा पड़ गया", "newborn", red("NB_COLD_OR_FEVER")),
    # controls
    ("नाल गिर गई", "newborn", {}),
    ("नाल सूख गई", "newborn", {}),
    ("पीला कपड़ा पहनाया", "newborn", {}),
    ("शरीर पीला नहीं है", "newborn", {}),
    ("आँखों में काजल लगाया", "newborn", {}),
    ("बच्चा खूब हिल रहा है", "newborn", {}),
    ("बच्चा हिल रहा है", "newborn", {}),
]


@pytest.mark.parametrize("text,vt,want", NEWBORN_ROWS)
def test_newborn_wordings(text, vt, want):
    assert flags(text, vt) == want


FETAL_MOVEMENT_ROWS = [
    ("बच्चा हिल नहीं रहा", "antenatal", red("ANC_NO_FETAL_MOVEMENT")),  # the old table had this
    ("बच्चा नहीं हिल रहा", "antenatal", red("ANC_NO_FETAL_MOVEMENT")),
    ("बच्चा हिलता नहीं", "antenatal", red("ANC_NO_FETAL_MOVEMENT")),
    ("बच्चा खूब हिल रहा है", "antenatal", {}),
    ("बच्चा हिल रहा है", "antenatal", {}),
]


@pytest.mark.parametrize("text,vt,want", FETAL_MOVEMENT_ROWS)
def test_fetal_movement_wordings(text, vt, want):
    assert flags(text, vt) == want


# --- every sign answers to its own label (finding 29) --------------------------------------------


def _label_cases():
    return [
        pytest.param(sign.label_hi, vt, sign.id, sign.lvl, id=f"{sign.id}-{vt}")
        for sign in SIGNS.signs
        if sign.rule is None  # a blood-pressure rule has no words
        for vt in sign.vt
    ]


@pytest.mark.parametrize("label,vt,code,level", _label_cases())
def test_the_label_of_a_sign_raises_that_sign(label, vt, code, level):
    assert flags(label, vt).get(code) == level
