"""Fixes to the maternal recall lane R1 after the fresh verifier's review.

The first R1 round widened the wordings of the maternal signs. A fresh review then found rows that
had to be put right, and every row below is one of them or a near neighbour:

* stiffness words (बदन, शरीर, हाथ पैर अकड़) are routine, not a seizure sign, so they raise nothing;
* single words that were too broad (ताप, हरारत, रिसाव, लीकेज, सड़ांध, सड़न, "उठा नहीं जाता",
  "बहुत कमज़ोर") now need a verb or a frame, and the relatives, house things, animals and
  containers they were heard next to are blocked;
* a stiff or still body part is not the baby (हिल नहीं रहा after कंधा, पैर, घुटना ...);
* the wordings that the first round only listed for one verb or one time word;
* a spoken advice "बच्चा हिलना बंद करे तो ..." stays a yellow check.

Each group has its positives, its quiet controls and, where a block was added, a row showing that a
real sign said in the same breath is still raised. Every phrase behind these rows is a clinical
assumption: needs clinician review.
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


FETAL = "ANC_NO_FETAL_MOVEMENT"
ABD = "ANC_SEVERE_ABD_PAIN"
HEAD = "ANC_HEADACHE_VISION"
FEVER = "ANC_FEVER"
WATER = "ANC_WATER_LEAKING"
BREATH = "ANC_BREATHLESS"
FITS = "ANC_FITS"
BLEED = "ANC_BLEEDING"
PNC_BLEED = "PNC_HEAVY_BLEEDING"
FOUL = "PNC_FOUL_DISCHARGE"

# --- stiffness is not a seizure sign -------------------------------------------------------------

STIFFNESS_ROWS = [
    *rows(
        ANC,
        {},
        "रात खाट पर सोने से सुबह बदन अकड़ गया है",
        "सर्दी में हाथ पैर अकड़ जाते हैं हर साल",
        "कमर और शरीर अकड़ गया है झुककर काम करने से",
        "बदन अकड़ा भी नहीं",
        "बहू का बदन अकड़ा भी नहीं सब ठीक है",
        "हाथ पैर अकड़ गए हैं बहू के",
        "ठंड से शरीर अकड़ गया है",
    ),
    # a seizure is still raised by its own words, with or without stiffness next to them
    *rows(
        ANC,
        red(FITS),
        "बहू को दौरा पड़ा और बदन अकड़ गया",
        "मुँह से झाग आ रहा है और शरीर अकड़ गया है",
        "हाथ पैर अकड़ गए और झटके आ रहे हैं",
    ),
]


@pytest.mark.parametrize("text,vt,want", STIFFNESS_ROWS)
def test_stiffness_alone_raises_nothing(text, vt, want):
    assert flags(text, vt) == want


# --- a regional negator next to a broad word must not raise the sign -----------------------------

DENIAL_ROWS = rows(
    ANC,
    {},
    "कोई ताप ताव कोनी गर्भवती हँसती बोलती बैठी सै",
    "पाणी की थैली अभी साबुत सै कोई रिसाव कोनी",
    "कोई ताप नहीं है",
    "कोई रिसाव नहीं है",
    "कोई लीकेज नहीं है",
    "ताप नहीं चढ़ा",
    "कोई रिसाव नहीं हुआ",
    "बहू का ताप सामान्य है",
)


@pytest.mark.parametrize("text,vt,want", DENIAL_ROWS)
def test_denials_of_the_broad_words_stay_quiet(text, vt, want):
    assert flags(text, vt) == want


# --- the single words that stay raised, now with a verb or a frame -------------------------------

KEPT_WORD_ROWS = [
    *rows(
        ANC,
        red(FEVER),
        "ताप चढ़ा है बहू को",
        "आज सुबह से ताप है इनको",
        "ताप आया है इनको",
        "तेज़ ताप है बहू को",
        "हरारत है बहू को",
        "बहू को बुखार है इसलिए बुखार की गोली दी",
    ),
    *rows(
        ANC,
        red(WATER),
        "रिसाव हो रहा है नीचे से",
        "थैली से रिसाव हो रहा है",
        "नीचे से लीकेज हो रहा है",
        "लीकेज है नीचे से",
        "लगातार पानी का रिसाव हो रहा है",
    ),
    *rows(
        ANC,
        red(BREATH),
        "बहू बहुत कमज़ोर हो रही है",
        "बहू बहुत कमज़ोर हो गई है",
        "उठा नहीं जाता इतनी कमज़ोरी है",
        "कमज़ोरी से उठा नहीं जाता बहू से",
        "कमज़ोरी इतनी है कि चला नहीं जाता",
    ),
    *rows(
        PNC,
        red(FOUL),
        "सड़ांध आ रही है नीचे से",
        "सड़ांध आ रही है स्राव में",
        "सड़ांध वाला स्राव हो रहा है",
    ),
]


@pytest.mark.parametrize("text,vt,want", KEPT_WORD_ROWS)
def test_broad_words_raise_with_a_verb_or_frame(text, vt, want):
    assert flags(text, vt) == want


# --- the same words about someone else, a thing or a place stay quiet ----------------------------

BROAD_WORD_QUIET_ROWS = [
    *rows(
        ANC,
        {},
        "सास को हरारत है बहू ठीक है",
        "मरीज़ की ननद को ताप चढ़ा है बहू ठीक है",
        "जेठानी को हरारत है",
        "देवरानी को ताप है",
        "सास को ताप चढ़ा है",
        "ननद को बुखार है",
        "गोदाम की छत में लीकेज है मरम्मत करवानी है",
        "नल में लीकेज है मिस्त्री बुलाना है",
        "छत से रिसाव हो रहा है बारिश में",
        "दीवार में लीकेज है",
        "दादी से चला नहीं जाता घुटने में दर्द है",
        "सास से उठा नहीं जाता कमर पकड़ ली है",
        "दादी का घुटना कमज़ोर है उठा नहीं जाता",
        "बहू बहुत कमज़ोर दिख रही है पर खाना खा रही है",
        "बहू कमज़ोर दिख रही है पर खाना खा रही है",
    ),
    *rows(
        PNC,
        {},
        "सड़न की बदबू नहीं है घाव ठीक है",
        "सड़ांध की बदबू नहीं है घाव ठीक है",
        "सड़ांध वाली नाली साफ़ करवाई",
        "नाली से सड़ांध आ रही है",
    ),
    # next to the woman's own sign, the look-alike changes nothing
    *rows(
        ANC,
        red(FEVER),
        "सास को हरारत है और बहू को भी बुखार है",
        "जेठानी को ताप है और बहू को ताप चढ़ा है",
    ),
    *rows(
        ANC,
        red(WATER),
        "छत में लीकेज है और नीचे से पानी रिस रहा है",
    ),
]


@pytest.mark.parametrize("text,vt,want", BROAD_WORD_QUIET_ROWS)
def test_broad_words_about_others_or_things_stay_quiet(text, vt, want):
    assert flags(text, vt) == want


# --- a body part that does not move is not the baby that does not move ---------------------------

BODY_PART_ROWS = [
    *rows(
        ANC,
        {},
        "बहू का बायाँ कंधा तीन दिन से हिल नहीं रहा",
        "कंधा तीन दिन से हिल नहीं रहा",
        "बहू का दायाँ हाथ दो दिन से हिल नहीं रहा",
        "पैर तीन दिन से हिल नहीं रहा बहुत दर्द है",
        "घुटना सुबह से हिल नहीं रहा",
        "गर्दन दो दिन से हिल नहीं रही",
        "बहू का कंधा नहीं हिल रहा",
        "बाजू हिल नहीं रहा",
    ),
    # the baby is still raised, also next to a stiff body part
    *rows(
        ANC,
        red(FETAL),
        "बहू का कंधा हिल नहीं रहा और बच्चा भी तीन दिन से हिल नहीं रहा",
        "बच्चा चार घंटे से हिल नहीं रहा है दीदी",
        "बच्चा आज दोपहर से पेट में हिल नहीं रहा",
    ),
]


@pytest.mark.parametrize("text,vt,want", BODY_PART_ROWS)
def test_a_body_part_that_does_not_move_is_not_the_baby(text, vt, want):
    assert flags(text, vt) == want


# --- fetal movement: more nouns, more time words, the verb with कर ------------------------------

FETAL_MORE_ROWS = [
    *rows(
        ANC,
        red(FETAL),
        "बच्चे की हरकत दो दिन से महसूस नहीं हो रही",
        "हलचल दो दिन से नहीं हो रही",
        "बच्चे की लात कम महसूस हो रही है",
        "बच्चे की हलचल तीन दिन से महसूस नहीं हो रही",
        "बच्चे की लात रात से महसूस नहीं हो रही",
        "मूवमेंट दो दिन से नहीं हो रहा",
        "बच्चे की हरकत कम महसूस हो रही है",
        "बेबी की किक कम महसूस हो रही है",
        "हलचल सुबह से नहीं हो रही है",
        "बच्चे की हलचल सुबह से नहीं हो रही",
        "बच्चे ने हिलना बंद कर दिया है",
    ),
    # advice in the subjunctive stays a yellow check, a denied or reversed sentence is quiet
    *rows(
        ANC,
        check(FETAL),
        "बताया है कि बच्चा हिलना बंद करे तो बताना",
        "समझाया कि बच्चा हिलना डुलना बंद करे तो फौरन आना",
        "बताया कि बच्चा लात मारना बंद करे तो अस्पताल आना",
    ),
    *rows(
        ANC,
        {},
        "बच्चा हिलना बंद नहीं करता है",
        "बच्चा हिलना बंद नहीं करे तो ठीक है",
    ),
]


@pytest.mark.parametrize("text,vt,want", FETAL_MORE_ROWS)
def test_fetal_movement_more_wordings(text, vt, want):
    assert flags(text, vt) == want


# --- bleeding: the particle तो with the other verbs, stains, full pads, red cloth ---------------

BLEED_SAMPLES = (
    "खून तो पड़ रहा है कपड़ों में",
    "खून तो टपक रहा है नीचे से",
    "खून तो रिस रहा है नीचे से",
    "खून तो दिख रहा है नीचे से",
    "खून तो दिख रहा है कपड़ों पर",
    "लाल धब्बे दिख रहे हैं कपड़े पर",
    "पैड पर लाल धब्बे दिखे",
    "पैड भर गया है खून से",
    "पैड खून से भर गया",
    "कपड़ा खून से लाल हो गया है",
    "कपड़ा गुलाबी हो गया है नीचे से",
    "चादर पर लाल धब्बे हैं",
    "कपड़ों पर लाल दाग हैं",
    "पैड भर जाता है हर घंटे",
    "पैड घंटे भर में भर जाता है",
    "खून से भरा कपड़ा है",
    "कपड़े खून से लाल हो गए हैं",
)

BLEED_QUIET = (
    "लाल धब्बे हाथ पर दिख रहे हैं",
    "पेट पर लाल धब्बे दिख रहे हैं",
    "आँखें खून से लाल हैं धूल से",
    "खून तो नहीं पड़ रहा",
    "पैड भीगा नहीं है अभी तक",
)

BLEED_FIX_ROWS = [
    *rows(ANC, red(BLEED), *BLEED_SAMPLES),
    *rows(PNC, red(PNC_BLEED), *BLEED_SAMPLES),
    *rows(
        PNC,
        red(PNC_BLEED),
        "पैड एक घंटे में भर जाता है",
        "पैड एक घंटे में भरकर निकल जाता है",
        "कपड़ा एक घंटे में भर जाता है",
        "कपड़ा एक घंटे में भीग जाता है",
        "पैड हर घंटे भर जाता है",
    ),
    *rows(ANC, {}, *BLEED_QUIET),
    *rows(PNC, {}, *BLEED_QUIET),
    # advice about a full pad stays a yellow check
    *rows(ANC, check(BLEED), "अगर पैड भर जाए तो फौरन आना"),
    *rows(PNC, check(PNC_BLEED), "अगर पैड भर जाए तो फौरन आना"),
    *rows(PNC, red(PNC_BLEED), "पैड भर जाता है", "पैड भर गए हैं सुबह से"),
]


@pytest.mark.parametrize("text,vt,want", BLEED_FIX_ROWS)
def test_bleeding_wordings_after_the_review(text, vt, want):
    assert flags(text, vt) == want


# --- abdominal pain, head, vision and water: the wordings that had only one verb or one frame ----

OWN_VARIANT_ROWS = [
    *rows(
        ANC,
        red(ABD),
        "पेट पकड़कर रात भर रोती रही दर्द सहा नहीं जा रहा",
        "पेडू में भयंकर दर्द है",
        "पेट में बहुत ज़ोर से ऐंठन हो रही है",
        "बहू का पेट बहुत ज़ोर से दर्द कर रहा है",
        "पेट पकड़कर दिन भर रोती रही",
        "पेडू में असहनीय दर्द है",
        "पेडू में बहुत ऐंठन है",
        "पेट में ज़ोर से मरोड़ उठ रही है",
        "बहू का पेट ज़ोर से दर्द कर रहा है",
    ),
    *rows(
        ANC,
        red(HEAD),
        "सर में ऐसा दर्द जैसे कोई हथौड़ा मार रहा हो",
        "नज़र के आगे तारे टिमटिमाते हैं",
        "आँखों के आगे तारे टिमटिमाते हैं",
        "आँखों में ब्लरिंग हो रही है",
        "सिर में दर्द जैसे कोई हथौड़ा मार रहा है",
        "माथे में ऐसा दर्द जैसे हथौड़ा चल रहा हो",
        "नज़र के सामने तारे दिख रहे हैं",
        "नज़रों के आगे अंधेरा छा जाता है",
        "ब्लरिंग हो रही है इनको",
        "blurry vision है दो दिन से",
    ),
    *rows(
        ANC,
        red(WATER),
        "नीचे से पानी बार बार निकल रहा है",
        "वाटर लीक हो रहा है नीचे से",
        "वाटर ब्रेक हो रहा है नीचे से",
        "नीचे से पानी बार बार रिस रहा है",
        "वॉटर ब्रेक हो गया है",
        "वाटर लीकेज हो रहा है",
        "पानी बार बार टपक रहा है नीचे से",
    ),
    # look-alikes of the new wordings
    *rows(
        ANC,
        {},
        "आसमान में तारे टिमटिमा रहे हैं",
        "नज़र के आगे घर है",
        "पेट में हल्का दर्द है",
        "सर में दर्द नहीं है",
    ),
]


@pytest.mark.parametrize("text,vt,want", OWN_VARIANT_ROWS)
def test_wordings_that_had_only_one_verb_or_frame(text, vt, want):
    assert flags(text, vt) == want


# --- look-alike blocks: a tour, a medicine on a shelf, a pot, a cut finger, a goat shed ---------

BLOCK_ROWS = [
    *rows(
        ANC,
        {},
        "मुख्यमंत्री जी का दौरा रद्द हो गया",
        "सीएम साहब का दौरा है कल",
        "प्रधानमंत्री जी का दौरा रद्द हुआ",
        "जिलाधिकारी का दौरा टल गया",
        "बुखार की गोली अलमारी में रखी है",
        "बुखार की दवा डिब्बे में रखी है",
        "बुखार की गोलियाँ पड़ी हैं किट में",
        "मटके से पानी रिस रहा है नया मटका लाना पड़ेगा",
        "घड़े से पानी रिस रहा है",
        "बाल्टी से पानी निकल रहा है",
        "सब्ज़ी काटते हुए उँगली कट गई थोड़ा खून आया पट्टी की",
        "हाथ में चोट लगी खून आया पट्टी की",
    ),
    *rows(
        PNC,
        {},
        "बकरी के बाड़े से बदबू आ रही है",
        "बकरी की बदबू आ रही है",
        "तबेले से बास आ रही है",
    ),
    # a real sign said next to the look-alike is still raised
    *rows(ANC, red(FITS), "मुख्यमंत्री जी का दौरा है और बहू को दौरे पड़ रहे हैं"),
    *rows(ANC, red(FEVER), "बुखार की गोली अलमारी में रखी है बहू को बुखार है"),
    *rows(ANC, red(BLEED), "उँगली कट गई थोड़ा खून आया पर नीचे से भी खून आ रहा है"),
    *rows(PNC, red(FOUL), "बकरी की बदबू है और स्राव में बदबू आ रही है"),
]


@pytest.mark.parametrize("text,vt,want", BLOCK_ROWS)
def test_look_alikes_are_blocked_and_real_signs_are_not(text, vt, want):
    assert flags(text, vt) == want
