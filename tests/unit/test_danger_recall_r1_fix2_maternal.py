"""Second round of fixes to the maternal recall lane R1, after the fresh verifier's findings.

The first fix round left classes that a list of single sentences cannot close. Each group below is a
class, with its positives and the nearby sentences that must stay quiet:

* a verb alone ("हिल नहीं रहा") says nothing about WHO does not move, so it raises the fetal sign
  only next to the baby or the belly, never after a door, a fan, a lip or a jaw;
* the regional negator कोनी is not tied to a bare noun: हरारत and रिसाव need a verb after them;
* another adult's ताप or हरारत (भाभी, चाची, मौसी ...), a smell in a cow shed, a red colour spilled on
  cloth, a pad that fills in half an hour, a hammering head, a blur without "-ing", a water leak that
  stops and starts, a tub or a small pot that leaks, a fever medicine in an आलमारी;
* advice "बच्चा हिलना बंद कर दे तो बताना" is a yellow check, never red.

Every phrase behind these rows is a clinical assumption: needs clinician review.
"""

import pytest
from app.domain import lexicon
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


FETAL = "ANC_NO_FETAL_MOVEMENT"
HEAD = "ANC_HEADACHE_VISION"
FEVER = "ANC_FEVER"
WATER = "ANC_WATER_LEAKING"
BLEED = "ANC_BLEEDING"
PNC_BLEED = "PNC_HEAVY_BLEEDING"
FOUL = "PNC_FOUL_DISCHARGE"

# --- a verb alone does not say who does not move -----------------------------------------------

NOT_THE_BABY = (
    "बहू की कोहनी", "कलाई", "जबड़ा", "उँगली", "टखना", "दरवाज़ा", "पंखा", "ताला", "पहिया",
    "अंगूठा", "पीठ", "एड़ी", "बाजू", "कूल्हा", "जाँघ", "पिंडली", "होंठ", "आँख", "ज़ुबान",
    "सिर", "पलक", "छाती", "टाँग", "कंधा", "गर्दन", "कमर", "घुटना", "पैर", "हाथ", "खिड़की",
    "गेट", "मशीन", "झूला", "पत्ता", "दाँत", "कान", "नाक", "गाल", "ठुड्डी",
)  # fmt: skip
NOT_THE_BABY_PREDICATES = (
    "{} दो दिन से हिल नहीं रहा",
    "{} सुबह से हिल नहीं रही",
    "{} तीन दिन से नहीं हिल रही",
    "{} कल से नहीं हिल रहा",
    "{} आज हिला नहीं",
    "{} रात से हिली नहीं है",
)
NOT_THE_BABY_ROWS = [
    (predicate.format(subject), ANC, {})
    for subject in NOT_THE_BABY
    for predicate in NOT_THE_BABY_PREDICATES
] + rows(ANC, {}, "दरवाज़ा हिल नहीं रहा जाम है", "बहू की कोहनी दो दिन से हिल नहीं रही")


@pytest.mark.parametrize("text,vt,want", NOT_THE_BABY_ROWS)
def test_a_verb_alone_after_any_other_subject_is_quiet(text, vt, want):
    assert flags(text, vt) == want


BABY_TIMES = (
    "आज", "सुबह से", "रात से", "दोपहर से", "शाम से", "दिन भर", "देर से", "दो दिन से",
    "तीन दिन से", "कई दिन से", "तीन घंटे से", "चार घंटे से", "कई घंटे से", "आज सुबह से",
)  # fmt: skip
BABY_SHAPES = (
    "बच्चा {} हिल नहीं रहा",
    "बच्चा {} नहीं हिल रहा है",
    "बच्चा {} हिला नहीं",
    "बच्चा पेट में {} हिल नहीं रहा",
    "पेट में बच्चा {} नहीं हिला है",
    "पेट में {} हिल नहीं रहा",
)
BABY_ROWS = [
    (shape.format(time), ANC, red(FETAL)) for time in BABY_TIMES for shape in BABY_SHAPES
] + rows(
    ANC,
    red(FETAL),
    "पेट में हिल नहीं रहा",
    "बच्चा अंदर हिला नहीं",
    "गर्भ में हिल नहीं रहा",
    "बच्चा बहुत देर से हिल नहीं रहा",
    "बच्चा आज बिल्कुल नहीं हिल रहा",
    "बच्चा कल से हिला नहीं",
    "बहू का कंधा हिल नहीं रहा और बच्चा भी तीन दिन से हिल नहीं रहा",
)


@pytest.mark.parametrize("text,vt,want", BABY_ROWS)
def test_a_verb_next_to_the_baby_or_the_belly_still_raises(text, vt, want):
    assert flags(text, vt) == want


# --- the regional negator is not tied to a bare noun ---------------------------------------------

REGIONAL_QUIET = (
    "नीचे से रिसाव कोनी हो रयो सै",
    "नीचे से रिसाव कोनी हो रहा",
    "थैली से रिसाव कोनी हो रहा",
    "पानी का रिसाव कोनी हो रहा",
    "नीचे से लीकेज कोनी हो रहा",
    "हरारत कोनी है",
    "हरारत कोनी बहू को अब",
    "बहू को हरारत कोनी",
    "बहू को हरारत कोनी सै",
    "रिसाव नहीं हो रहा है",
    "बहू को हरारत नहीं है",
)
REGIONAL_ROWS = [
    *rows(ANC, {}, *REGIONAL_QUIET),
    *rows(ANC, red(WATER), "नीचे से रिसाव हो रहा है", "थैली से रिसाव हो रहा है", "रिसाव हो रहा है"),
    *rows(ANC, red(FEVER), "बहू को हरारत है", "हरारत है", "हरारत सी लग रही है", "हरारत हो रही है"),
]


@pytest.mark.parametrize("text,vt,want", REGIONAL_ROWS)
def test_regional_negator_next_to_a_bare_noun_raises_nothing(text, vt, want):
    assert flags(text, vt) == want


# --- another adult's ताप or हरारत ------------------------------------------------------------------

RELATIVES = (
    "भाभी", "चाची", "चाचा", "ताई", "ताऊ", "मौसी", "मौसा", "बुआ", "फूफा", "दादा", "नानी", "नाना",
    "मामी", "मामा", "बहन", "भाई", "माँ", "पिता", "पापा", "पड़ोसन", "पड़ोसी", "साली", "साला",
    "सहेली", "बेटा", "बेटी", "पोता", "पोती", "मेहमान", "रिश्तेदार", "पड़ोस की चाची",
)  # fmt: skip
RELATIVE_ROWS = [
    *[(f"{who} को ताप चढ़ा है", ANC, {}) for who in RELATIVES],
    *[(f"{who} को हरारत है", ANC, {}) for who in RELATIVES],
    *rows(
        ANC,
        red(FEVER),
        "भाभी को हरारत है और बहू को भी ताप चढ़ा है",
        "चाची को ताप चढ़ा है बहू को बुखार है",
        "बहू को ताप चढ़ा है",
    ),
]


@pytest.mark.parametrize("text,vt,want", RELATIVE_ROWS)
def test_another_adults_fever_word_is_not_the_patients(text, vt, want):
    assert flags(text, vt) == want


# --- a smell that is not the woman's -------------------------------------------------------------

FOUL_QUIET = (
    "गाय के कोठे में सड़ांध है",
    "कोठे में सड़ांध आ रही है",
    "भैंस के बाड़े से सड़न आ रही है",
    "रसोई में सड़ांध मार रही है",
    "गौशाला से सड़ांध आ रही है",
    "कमरे में सड़ांध उठ रही है",
    "कचरे के ढेर में सड़ांध है",
)
FOUL_ROWS = [
    *rows(PNC, {}, *FOUL_QUIET),
    *rows(
        PNC,
        red(FOUL),
        "सड़ांध आ रही है नीचे से",
        "नीचे से सड़ांध आ रही है",
        "स्राव में सड़ांध है",
        "स्राव से सड़ांध आ रही है",
        "टाँके से सड़ांध आ रही है",
        "सड़ांध आती है नीचे से",
        "सड़ांध आ रही है स्राव में",
        "कोठे में सड़ांध है और स्राव में बदबू आ रही है",
    ),
]


@pytest.mark.parametrize("text,vt,want", FOUL_ROWS)
def test_a_smell_word_needs_the_discharge_it_belongs_to(text, vt, want):
    assert flags(text, vt) == want


# --- a red colour on cloth -----------------------------------------------------------------------

COLOURS = ("रस", "जूस", "पीक", "पान", "सिंदूर", "रंग", "गुलाल", "चटनी", "सॉस", "मेहंदी", "कुमकुम")
SPILLS = (
    "{} गिरा था कपड़े पर लाल दाग लग गया",
    "{} गिरा कपड़ों पर लाल दाग लग गया",
    "{} गिर गया कपड़े पर लाल दाग हैं",
    "{} कपड़े पर लाल दाग लग गया",
    "{} लगा कपड़े पर लाल दाग हैं",
    "{} से कपड़े पर लाल दाग पड़ गया",
)
STAIN_ROWS = [
    *[
        (spill.format(colour), vt, {})
        for colour in COLOURS
        for spill in SPILLS
        for vt in (ANC, PNC)
    ],
    *rows(ANC, {}, "अनार का रस गिरा था कपड़े पर लाल दाग लग गया"),
    *rows(PNC, {}, "अनार का रस गिरा था कपड़े पर लाल दाग लग गया"),
    *rows(ANC, red(BLEED), "कपड़ों पर लाल दाग हैं", "चादर पर लाल धब्बे हैं", "रंग गिरा पर नीचे से खून आ रहा है"),
    *rows(PNC, red(PNC_BLEED), "कपड़ों पर लाल दाग हैं", "चादर पर लाल धब्बे हैं"),
]


@pytest.mark.parametrize("text,vt,want", STAIN_ROWS)
def test_a_spilled_colour_on_cloth_is_not_bleeding(text, vt, want):
    assert flags(text, vt) == want


# --- a pad that fills within the hour ------------------------------------------------------------

PAD_RED = (
    "पैड आधे घंटे में भर गया",
    "पैड आधे घंटे में भर जाता है",
    "पैड हर आधे घंटे में भर रहा है",
    "पैड आधा घंटा भी नहीं चलता भर जाता है",
    "एक घंटे में पैड बदलना पड़ता है पूरा भीग जाता है",
    "पैड तीस मिनट में भर गया",
    "पैड पंद्रह मिनट में भीग जाता है",
    "पैड बीस मिनट में पूरा भर गया",
    "पैड हर आधे घंटे में भीग जाता है",
    "आधे घंटे में पैड बदलना पड़ा",
    "हर आधे घंटे पैड बदलना पड़ता है",
)
PAD_ROWS = [
    *rows(PNC, red(PNC_BLEED), *PAD_RED),
    *rows(ANC, red(BLEED), *PAD_RED),
    *rows(PNC, {}, "हर चार घंटे में पैड बदलना पड़ता है सब ठीक है", "पैड बदल दिया है रात को"),
]


@pytest.mark.parametrize("text,vt,want", PAD_ROWS)
def test_a_pad_that_fills_in_half_an_hour_is_heavy_bleeding(text, vt, want):
    assert flags(text, vt) == want


# --- head, vision and water: the wordings the first rounds missed --------------------------------

MORE_WORDINGS_ROWS = [
    *rows(
        ANC,
        red(HEAD),
        "सिर में ऐसा लगता है हथौड़े पड़ रहे हैं",
        "माथे में ऐसा लगता है जैसे हथौड़े पड़ रहे हैं",
        "सर में हथौड़े पड़ रहे हैं",
        "आँखों में ब्लर हो रहा है",
        "आँख में ब्लर लग रहा है",
        "आँखों में ब्लरिंग हो रही है",
    ),
    *rows(
        ANC,
        red(WATER),
        "नीचे से पानी रुक रुक कर बार बार निकल रहा है",
        "नीचे से पानी रुक रुक कर निकल रहा है",
        "पानी रह रह कर निकल रहा है",
        "पानी रुक रुक कर बह रहा है",
        "पानी रुक रुक कर रिस रहा है",
        "पानी बार बार रुक रुक कर निकल रहा है",
    ),
    *rows(ANC, {}, "फ़ोटो ब्लर हो गई है", "कैमरा ब्लर कर दिया", "हथौड़े पड़ रहे हैं दीवार पर"),
]


@pytest.mark.parametrize("text,vt,want", MORE_WORDINGS_ROWS)
def test_wordings_the_first_rounds_missed(text, vt, want):
    assert flags(text, vt) == want


# --- advice with the verb "कर दे" is a yellow check ---------------------------------------------

ADVICE_ROWS = [
    *rows(
        ANC,
        check(FETAL),
        "बताया कि बच्चा हिलना बंद कर दे तो बताना",
        "बताया कि बच्चा लात मारना बंद कर दे तो फ़ौरन आना",
        "बताया कि बच्चा हिलना छोड़ दे तो आना",
        "बताया कि बच्चा हिलना बंद करे तो बताना",
        "बताया कि बच्चा हिलना डुलना बंद कर दे तो आना",
        "बताया कि बच्चा हिलना कम कर दे तो आना",
        "बताया कि बच्चा किक मारना बंद कर दे तो आना",
        "बताया कि बच्चा हिलना बंद कर दें तो दिखाना",
    ),
    # said as a fact it is still red
    *rows(
        ANC,
        red(FETAL),
        "बच्चे ने हिलना बंद कर दिया है",
        "बच्चा हिलना बंद कर चुका है",
        "बच्चा आज हिलना बंद कर रहा है",
    ),
]


@pytest.mark.parametrize("text,vt,want", ADVICE_ROWS)
def test_advice_with_kar_de_is_a_check_never_red(text, vt, want):
    assert flags(text, vt) == want


# --- more look-alike blocks ----------------------------------------------------------------------

CONTAINERS = (
    "मटकी", "टब", "जग", "मग", "लोटे", "लोटा", "गिलास", "कटोरी", "कटोरे", "थाली", "ड्रम", "कैन",
    "गमले", "हौद", "हौदी", "कुंड", "पतीले", "भगोने", "कड़ाही", "केतली", "फ्रिज", "गीज़र",
    "फव्वारे", "शावर", "तसले", "परात", "कनस्तर",
)  # fmt: skip
BLOCK2_ROWS = [
    *[(f"{pot} से पानी निकल रहा है", ANC, {}) for pot in CONTAINERS],
    *[(f"{pot} से पानी रिस रहा है", ANC, {}) for pot in CONTAINERS],
    *rows(
        ANC,
        {},
        "बुखार की गोलियाँ आलमारी में हैं",
        "बुखार की गोली आलमारी में रखी है",
        "बुखार की दवा आलमारी में रखी है",
        "बुखार की दवाई आलमारी में पड़ी है",
        "आलमारी में बुखार की गोलियाँ रखी हैं",
        "मटकी से पानी रिस रहा है",
        "टब से पानी निकल रहा है",
    ),
    *rows(ANC, red(WATER), "टब से पानी निकल रहा है और नीचे से भी पानी निकल रहा है"),
    *rows(ANC, red(FEVER), "बुखार की गोली आलमारी में है बहू को बुखार है"),
]


@pytest.mark.parametrize("text,vt,want", BLOCK2_ROWS)
def test_more_look_alikes_are_blocked_and_real_signs_are_not(text, vt, want):
    assert flags(text, vt) == want


# --- the phrase compiler is cached ---------------------------------------------------------------


def test_phrase_compile_is_cached():
    first = lexicon._compile("ANC_BLEEDING|hi", "खून आ*")
    assert first is not None
    assert lexicon._compile("ANC_BLEEDING|hi", "खून आ*") is first
