"""Negation scope, tense and false-alarm rows added after the G3 review (lane X).

Every group has the inputs the review found plus nearby controls that must not change: a fix that
only raises more flags, or only hides more, would fail one side of its group.
"""

import pytest
from app.domain.danger import detect_danger, load_signs
from app.domain.lexicon import load_lexicon
from app.domain.normalize import normalize, tokenize

SIGNS, LEX = load_signs(), load_lexicon()


def detect(text, vt, also=()):
    clean = normalize(text)
    return detect_danger(clean, tokenize(clean), vt, SIGNS, LEX, also_types=also)


def flags(text, vt, also=()):
    return {f.code: f.level for f in detect(text, vt, also).flags}


def reasons(text, vt):
    return {f.code: f.reason for f in detect(text, vt).flags}


def red(*codes):
    return dict.fromkeys(codes, "red")


def check(*codes):
    return dict.fromkeys(codes, "check")


# --- a negator that belongs to something else never hides the sign (findings 1, 25, 49) --------

ORPHAN_NEGATOR_ROWS = [
    ("खून आ रहा है अस्पताल नहीं गई", "antenatal", red("ANC_BLEEDING")),
    ("बुखार है दवा नहीं ली", "antenatal", red("ANC_FEVER")),
    ("बुखार है और खून नहीं आ रहा", "antenatal", red("ANC_FEVER")),
    ("बुखार है तो खून नहीं आ रहा", "antenatal", red("ANC_FEVER")),
    ("बुखार है वैसे खून नहीं आ रहा", "antenatal", red("ANC_FEVER")),
    ("पानी निकल रहा है दर्द नहीं है", "antenatal", red("ANC_WATER_LEAKING")),
    ("पानी निकल रहा है गाड़ी नहीं मिली", "antenatal", red("ANC_WATER_LEAKING")),
    ("सूजन है बीपी चेक नहीं हुआ", "antenatal", red("ANC_SWELLING")),
    ("साँस फूल रही है आराम नहीं मिल रहा", "antenatal", red("ANC_BREATHLESS")),
    ("बच्चा सुस्त है और खेल नहीं रहा", "newborn", red("NB_LETHARGIC_LIMP")),
    ("खून आ रहा है दर्द नहीं है", "antenatal", red("ANC_BLEEDING")),
    ("सूजन है दर्द नहीं है", "antenatal", red("ANC_SWELLING")),
    ("साँस फूल रही है खाना नहीं खा रही", "antenatal", red("ANC_BREATHLESS")),
    ("बच्चे का बदन गरम है रो नहीं रहा", "newborn", red("NB_COLD_OR_FEVER")),
    ("बच्चा सुस्त है कुछ नहीं खा रहा", "child", red("CH_LETHARGIC")),
    ("बुखार है खून नहीं आ रहा", "antenatal", red("ANC_FEVER")),
    ("साँस फूल रही है खाना नहीं खा पा रही", "antenatal", red("ANC_BREATHLESS")),
    ("पेट में तेज़ दर्द है खून नहीं आया", "antenatal", red("ANC_SEVERE_ABD_PAIN")),
    ("बेहोश हुई खून नहीं आया", "antenatal", red("ANC_FITS")),
    ("सूजन है चल नहीं पा रही", "antenatal", red("ANC_SWELLING")),
    ("बच्चा सुस्त है भूख नहीं लग रही", "child", red("CH_LETHARGIC")),
    ("बच्चे को बुखार है खाना नहीं खा रहा", "newborn", red("NB_COLD_OR_FEVER")),
    ("पैरों में सूजन है पर दर्द नहीं है", "antenatal", red("ANC_SWELLING")),
]


@pytest.mark.parametrize("text,vt,want", ORPHAN_NEGATOR_ROWS)
def test_an_unrelated_negator_does_not_hide_a_sign(text, vt, want):
    assert flags(text, vt) == want


ATTRIBUTED_NEGATION_ROWS = [  # controls: a negator that does belong to the sign still hides it
    ("बुखार नहीं है", "antenatal", {}),
    ("बुखार बिल्कुल नहीं है", "antenatal", {}),
    ("बुखार भी नहीं है", "antenatal", {}),
    ("बुखार तो नहीं है", "antenatal", {}),
    ("बुखार अब नहीं है", "antenatal", {}),
    ("बुखार नहीं आया", "antenatal", {}),
    ("बुखार और खांसी नहीं है", "antenatal", {}),
    ("बुखार या खांसी नहीं है", "antenatal", {}),
    ("बुखार खांसी नहीं है", "antenatal", {}),
    ("बुखार नहीं खून नहीं सब ठीक", "antenatal", {}),  # finding 49c: both denied, nothing yellow
    ("बुखार नहीं है खून आ रहा है", "antenatal", red("ANC_BLEEDING")),
    ("बुखार जैसा कुछ नहीं है", "antenatal", {}),
    ("बुखार वगैरह नहीं है", "antenatal", {}),
    ("कोई बुखार नहीं है", "antenatal", {}),
    ("बुखार नहीं खांसी नहीं है", "antenatal", {}),
]


@pytest.mark.parametrize("text,vt,want", ATTRIBUTED_NEGATION_ROWS)
def test_a_negator_that_belongs_to_the_sign_still_negates(text, vt, want):
    assert flags(text, vt) == want


CHAIN_ROWS = [
    ("खून आया बुखार नहीं है", "antenatal", red("ANC_BLEEDING")),
    ("पानी निकला खांसी नहीं है", "antenatal", red("ANC_WATER_LEAKING")),
    ("मिर्गी का दौरा खांसी नहीं है", "antenatal", red("ANC_FITS")),
    ("खून आया और बुखार नहीं है", "antenatal", check("ANC_BLEEDING")),
    ("बुखार खून आया नहीं है", "antenatal", red("ANC_FEVER")),
]


@pytest.mark.parametrize("text,vt,want", CHAIN_ROWS)
def test_a_chain_never_runs_through_a_verb_or_a_non_symptom_noun(text, vt, want):
    assert flags(text, vt) == want


def test_a_chain_through_a_verb_by_and_is_yellow_negation_unclear():
    assert reasons("खून आया और बुखार नहीं है", "antenatal") == {"ANC_BLEEDING": "negation_unclear"}


def test_a_न_that_starts_the_next_phrase_does_not_negate_the_sign_before_it():
    assert flags("बुखार है न खांसी", "antenatal") == red("ANC_FEVER")
    assert flags("खून आ रहा है न बुखार है", "antenatal") == {
        "ANC_BLEEDING": "red",
        "ANC_FEVER": "check",
    }
    assert flags("न बुखार है न खांसी", "antenatal") == {}  # न ... न: neither fever nor cough


def test_a_negator_just_before_a_sign_after_another_negation_is_yellow():
    assert flags("न बुखार है न खून आ रहा है", "antenatal") == check("ANC_BLEEDING")
    assert flags("आयरन की गोली नहीं ली और पैरों में सूजन है", "antenatal") == red("ANC_SWELLING")


# --- the sign is still there: persistence with a negator (findings 2 and 26) ---------------------

PERSISTENCE_ROWS = [
    ("बुखार ठीक नहीं हो रहा", "antenatal", red("ANC_FEVER")),
    ("बुखार ठीक नहीं हुआ", "antenatal", red("ANC_FEVER")),
    ("बुखार घट नहीं रहा", "antenatal", red("ANC_FEVER")),
    ("बुखार बंद नहीं हुआ", "antenatal", red("ANC_FEVER")),
    ("बुखार गया नहीं", "antenatal", red("ANC_FEVER")),
    ("बुखार जा नहीं रहा", "antenatal", red("ANC_FEVER")),
    ("खून आ रहा है बंद नहीं हो रहा", "antenatal", red("ANC_BLEEDING")),
    ("खून आना बंद नहीं हुआ", "antenatal", red("ANC_BLEEDING")),
    ("ब्लीडिंग बंद नहीं हो रही", "antenatal", red("ANC_BLEEDING")),
    ("झटके बंद नहीं हो रहे", "antenatal", red("ANC_FITS")),
    ("झटके ठीक नहीं हुए", "antenatal", red("ANC_FITS")),
    ("सूजन ठीक नहीं हुई", "antenatal", red("ANC_SWELLING")),
    ("सूजन घटी नहीं", "antenatal", red("ANC_SWELLING")),
    ("साँस फूल रही है ठीक नहीं हो रही", "antenatal", red("ANC_BREATHLESS")),
    ("पानी निकलना बंद नहीं हुआ", "antenatal", red("ANC_WATER_LEAKING")),
    ("बच्चे को बुखार है ठीक नहीं हो रहा", "newborn", red("NB_COLD_OR_FEVER")),
    ("बुखार अभी तक नहीं गया", "antenatal", red("ANC_FEVER")),
    ("बुखार छूट नहीं रहा", "antenatal", red("ANC_FEVER")),
    ("बुखार से राहत नहीं मिल रही", "antenatal", red("ANC_FEVER")),
    ("सूजन गई नहीं है", "antenatal", red("ANC_SWELLING")),
    ("खून रुक नहीं रहा", "antenatal", red("ANC_BLEEDING")),
    ("दौरा पड़ना बंद नहीं हुआ", "antenatal", red("ANC_FITS")),
    ("सूजन ठीक नहीं हुई", "antenatal", red("ANC_SWELLING")),
    ("बुखार अब भी नहीं गया", "antenatal", red("ANC_FEVER")),
    ("खून आना बंद नहीं हो रहा", "antenatal", red("ANC_BLEEDING")),
    ("बुखार कम हुआ नहीं", "antenatal", red("ANC_FEVER")),
    ("खून आना बंद हुआ नहीं", "antenatal", red("ANC_BLEEDING")),
    ("बुखार नहीं है सब ठीक है", "antenatal", {}),  # control: ठीक after the clause, not a persistence
]


@pytest.mark.parametrize("text,vt,want", PERSISTENCE_ROWS)
def test_a_sign_that_has_not_stopped_is_present(text, vt, want):
    assert flags(text, vt) == want


# --- the negator is part of the sign, in any word order (finding 3) ------------------------------

INHERENT_ROWS = [
    ("बच्चा दूध पी नहीं रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा दूध बिल्कुल नहीं पी रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा दूध ठीक से नहीं पी रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा दूध भी नहीं पी रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा दूध अब नहीं पी रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा दूध पी नहीं पा रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा कल से कुछ नहीं पी रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा दूध नहीं ले रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा स्तनपान नहीं कर रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चा छाती से नहीं लग रहा", "newborn", red("NB_NOT_FEEDING")),
    ("बच्चे की साँस नहीं चल रही", "newborn", red("NB_BREATHING")),
    ("बच्चा पानी भी नहीं पी रहा", "child", red("CH_CANNOT_DRINK")),
    ("बच्चा कुछ भी नहीं पी रहा", "child", red("CH_CANNOT_DRINK")),
    ("बच्चा पानी पी नहीं रहा", "child", red("CH_CANNOT_DRINK")),
    ("खून रुकता नहीं", "antenatal", red("ANC_BLEEDING")),
    ("खून का बहना रुक नहीं रहा", "antenatal", red("ANC_BLEEDING")),
    ("पेट में बच्चा हिल डुल नहीं रहा", "antenatal", red("ANC_NO_FETAL_MOVEMENT")),
    ("पेट में बच्चा हिलता नहीं", "antenatal", red("ANC_NO_FETAL_MOVEMENT")),
    ("पेट में बच्चे की हरकत नहीं", "antenatal", red("ANC_NO_FETAL_MOVEMENT")),
    (
        "बच्चा बुखार है दूध बिल्कुल नहीं पी रहा",
        "newborn",
        red("NB_COLD_OR_FEVER", "NB_NOT_FEEDING"),
    ),
    ("बच्चा दूध पी रहा है", "newborn", {}),  # control: feeding normally
    ("बच्चा दूध पी रहा है नहीं तो", "newborn", {}),
]


@pytest.mark.parametrize("text,vt,want", INHERENT_ROWS)
def test_inherent_negation_phrases_take_any_ordinary_word_order(text, vt, want):
    assert flags(text, vt) == want


def test_the_quote_of_a_filler_split_phrase_is_a_piece_of_the_text():
    result = detect("बच्चा दूध बिल्कुल नहीं पी रहा", "newborn")
    assert result.flags[0].source_quote == "दूध बिल्कुल नहीं पी"


# --- tag question न and ना (findings 4, 27, 50) ------------------------------------------------

TAG_ROWS = [
    ("बुखार है न", "antenatal", red("ANC_FEVER")),
    ("खून आ रहा है न", "antenatal", red("ANC_BLEEDING")),
    ("बुखार आ रहा है न", "antenatal", red("ANC_FEVER")),
    ("बुखार आ रहा ना", "antenatal", red("ANC_FEVER")),
    ("बुखार है न मैडम", "antenatal", red("ANC_FEVER")),
    ("बुखार हो गया ना", "antenatal", red("ANC_FEVER")),
    ("सूजन आ गई ना", "antenatal", red("ANC_SWELLING")),
    ("बुखार आ गया ना मैडम", "antenatal", red("ANC_FEVER")),
    ("खून आया ना", "antenatal", red("ANC_BLEEDING")),
    ("दौरा पड़ा ना", "antenatal", red("ANC_FITS")),
    ("पानी निकला ना", "antenatal", red("ANC_WATER_LEAKING")),
    ("बच्चे को झटके आए ना", "newborn", red("NB_CONVULSION")),
    ("बुखार है ना", "antenatal", red("ANC_FEVER")),
    ("बुखार ना", "antenatal", {}),  # controls: a bare न or ना right after the sign is "no"
    ("बुखार न", "antenatal", {}),
    ("बुखार नहीं है न", "antenatal", {}),
    ("बुखार ना हो", "antenatal", {}),
    ("न बुखार है न खांसी", "antenatal", {}),
]


@pytest.mark.parametrize("text,vt,want", TAG_ROWS)
def test_a_tag_question_is_not_a_negation(text, vt, want):
    assert flags(text, vt) == want


# --- regional negators are only ever yellow (finding 10) -----------------------------------------


@pytest.mark.parametrize("text", ["बुखार नाहीं है", "बुखार नाही", "बुखार नइखे", "बुखार नई है", "बुखार नै है"])
def test_a_regional_negator_gives_a_yellow_check_never_red_never_silence(text):
    assert flags(text, "antenatal") == check("ANC_FEVER")
    assert reasons(text, "antenatal") == {"ANC_FEVER": "dialect"}


def test_new_and_ergative_ne_are_not_negators():
    assert flags("बुखार है नई दवा ली", "antenatal") == red("ANC_FEVER")
    assert flags("सीता ने बताया बुखार है", "antenatal") == red("ANC_FEVER")
    assert flags("बुखार नहि है", "antenatal") == {}


# --- फिर and दोबारा after the sign are not scope boundaries (finding 6) ---------------------------

AGAIN_ROWS = [
    ("झटके फिर नहीं आए", "antenatal", {}),
    ("बुखार फिर नहीं आया", "antenatal", {}),
    ("बुखार फिर से नहीं आया", "antenatal", {}),
    ("बुखार दोबारा नहीं आया", "antenatal", {}),
    ("बुखार के बाद फिर कोई दिक्कत नहीं", "antenatal", check("ANC_FEVER")),
    ("बुखार नहीं है फिर बुखार है", "antenatal", red("ANC_FEVER")),  # control: new clause
    ("डिलीवरी के बाद बुखार है", "antenatal", red("ANC_FEVER")),  # control: बाद before the sign
]


@pytest.mark.parametrize("text,vt,want", AGAIN_ROWS)
def test_phir_is_an_adverb_not_a_boundary_after_the_sign(text, vt, want):
    assert flags(text, vt) == want


# --- tense: resolved, past events, and ongoing durations (findings 5, 7, 35) ---------------------

RESOLVED_ROWS = [
    ("खून आना बंद हो गया", "antenatal", check("ANC_BLEEDING")),
    ("खून आना रुक गया", "antenatal", check("ANC_BLEEDING")),
    ("झटके बंद हो गए", "antenatal", check("ANC_FITS")),
    ("पानी निकलना बंद हो गया", "antenatal", check("ANC_WATER_LEAKING")),
    ("बुखार उतर गया", "antenatal", check("ANC_FEVER")),
    ("बुखार ठीक हो गया", "antenatal", check("ANC_FEVER")),
    ("सूजन कम हो गई", "antenatal", check("ANC_SWELLING")),
    ("कल बुखार आया", "antenatal", check("ANC_FEVER")),
    ("परसों बुखार आया", "antenatal", check("ANC_FEVER")),
    ("पिछली बार बुखार आया", "antenatal", check("ANC_FEVER")),
    ("बीते हफ्ते बुखार आया", "antenatal", check("ANC_FEVER")),
    ("पिछली बार गर्भावस्था में खून आया", "antenatal", check("ANC_BLEEDING")),
    ("पिछली प्रेगनेंसी में झटके आए", "antenatal", check("ANC_FITS")),
    ("पिछले हफ्ते बुखार आया", "antenatal", check("ANC_FEVER")),
    ("बुखार आया", "antenatal", red("ANC_FEVER")),  # controls: a bare past verb is not a marker
    ("बुखार हो गया", "antenatal", red("ANC_FEVER")),
    ("सूजन आ गई", "antenatal", red("ANC_SWELLING")),
    ("खून आ रहा है", "antenatal", red("ANC_BLEEDING")),
]


@pytest.mark.parametrize("text,vt,want", RESOLVED_ROWS)
def test_resolved_and_past_event_statements_are_yellow_not_red(text, vt, want):
    assert flags(text, vt) == want


ONGOING_ROWS = [
    ("पिछले दो दिन से झटके आ रहे हैं", "newborn", red("NB_CONVULSION")),
    ("पिछले तीन दिन से बुखार आ रहा है", "antenatal", red("ANC_FEVER")),
    ("पिछले हफ्ते से खून आ रहा है अभी भी", "antenatal", red("ANC_BLEEDING")),
    ("खून आ रहा है पिछले दो दिन से", "antenatal", red("ANC_BLEEDING")),
    ("पिछले दो दिन से बुखार नहीं उतर रहा", "antenatal", red("ANC_FEVER")),
    ("पहले से ज़्यादा खून आ रहा है", "antenatal", red("ANC_BLEEDING")),
    ("पहले से ज़्यादा झटके आ रहे हैं", "newborn", red("NB_CONVULSION")),
    ("खून आ रहा है पहले नहीं आता था", "antenatal", red("ANC_BLEEDING")),
    ("पिछले तीन दिन से बुखार है", "antenatal", red("ANC_FEVER")),
    ("पिछले दो दिन से खून आ रहा है", "antenatal", red("ANC_BLEEDING")),
    ("खून आ रहा है पहले ही", "antenatal", red("ANC_BLEEDING")),
    ("कल से बुखार है", "antenatal", red("ANC_FEVER")),
    ("आयरन की गोली नहीं ली और पैरों में सूजन है", "antenatal", red("ANC_SWELLING")),
    ("कल से कुछ नहीं खाया और खून आ रहा है", "antenatal", red("ANC_BLEEDING")),
    ("बच्चा कुछ नहीं खा रहा और बच्चे को झटके आ रहे हैं", "child", red("CH_CONVULSION")),
    ("दवा दी थी और बुखार है", "antenatal", red("ANC_FEVER")),
    # controls: a real past marker still downgrades
    ("पिछले दो दिन से बुखार", "antenatal", check("ANC_FEVER")),
    ("पिछले हफ्ते बुखार था", "antenatal", check("ANC_FEVER")),
    ("पहले बुखार नहीं है", "antenatal", check("ANC_FEVER")),
    ("बुखार नहीं था", "antenatal", check("ANC_FEVER")),
    ("बच्चा दूध नहीं पी रहा था", "newborn", check("NB_NOT_FEEDING")),
    ("खून आ रहा था", "antenatal", check("ANC_BLEEDING")),
]


@pytest.mark.parametrize("text,vt,want", ONGOING_ROWS)
def test_an_ongoing_duration_stays_red_and_a_real_past_stays_yellow(text, vt, want):
    assert flags(text, vt) == want


# --- hypothetical, conditional and advice sentences (finding 9) ----------------------------------

HYPOTHETICAL_ROWS = [
    ("अगर बुखार आए तो अस्पताल जाना", "antenatal", check("ANC_FEVER")),
    ("बुखार हो तो पीएचसी जाना", "antenatal", check("ANC_FEVER")),
    ("मैंने बताया कि खून आए तो तुरंत अस्पताल आना", "antenatal", check("ANC_BLEEDING")),
    ("झटके आएँ तो फौरन बुलाना", "antenatal", check("ANC_FITS")),
    ("झटके आएँ तो एंबुलेंस बुलाना", "newborn", check("NB_CONVULSION")),
    ("खून आने पर 108 पर फोन करना", "antenatal", check("ANC_BLEEDING")),
    ("साँस फूले तो बताना", "antenatal", check("ANC_BREATHLESS")),
    ("पानी निकले तो अस्पताल जाना", "antenatal", check("ANC_WATER_LEAKING")),
    ("बच्चे को बुखार हो तो बताना", "newborn", check("NB_COLD_OR_FEVER")),
    ("क्या खून आ रहा है", "antenatal", check("ANC_BLEEDING")),
    ("बुखार तो है", "antenatal", red("ANC_FEVER")),  # controls: statements stay red
    ("बुखार है तो अस्पताल गई", "antenatal", red("ANC_FEVER")),
    ("खून आ रहा है", "antenatal", red("ANC_BLEEDING")),
    ("झटके आ रहे हैं", "antenatal", red("ANC_FITS")),
]


@pytest.mark.parametrize("text,vt,want", HYPOTHETICAL_ROWS)
def test_conditional_and_advice_sentences_are_yellow_not_red(text, vt, want):
    assert flags(text, vt) == want


def test_a_hypothetical_hit_says_so():
    assert reasons("अगर बुखार आए तो अस्पताल जाना", "antenatal") == {"ANC_FEVER": "hypothetical"}


# --- narrow block phrases for look-alikes (findings 12, 36, 59) ---------------------------------

LOOKALIKE_ROWS = [
    ("खून जांच के लिए भेजा", "antenatal", {}),
    ("खून जाँच के लिए भेजा", "antenatal", {}),
    ("खून आज देना है जाँच के लिए", "antenatal", {}),
    ("खून आगे बढ़ाने के लिए गोली दी", "antenatal", {}),
    ("पानी जा रहा है पीने के लिए रसोई में", "antenatal", {}),
    ("आज सीता देवी के घर दौरा किया", "antenatal", {}),
    ("गाँव का दौरा करके आई", "antenatal", {}),
    ("दौरा किया सब ठीक है", "newborn", {}),
    ("दौरा किया सब ठीक है", "child", {}),
    ("मैंने बच्चे को उठाया नहीं", "child", {}),
    ("बच्चा उठाया नहीं", "child", {}),
    ("बच्चा गाय का दूध नहीं पीता", "child", {}),
    # controls: the real signs still raise
    ("खून जा रहा है", "antenatal", red("ANC_BLEEDING")),
    ("खून आ रहा है", "antenatal", red("ANC_BLEEDING")),
    ("खून आज आ रहा है", "antenatal", red("ANC_BLEEDING")),
    ("पानी जा रहा है", "antenatal", red("ANC_WATER_LEAKING")),
    ("दौरा पड़ा", "antenatal", red("ANC_FITS")),
    ("मिर्गी का दौरा", "antenatal", red("ANC_FITS")),
    ("गाँव में दौरा पड़ा", "antenatal", red("ANC_FITS")),
    ("बच्चा उठता नहीं", "child", red("CH_LETHARGIC")),
    ("बच्चा उठ नहीं रहा", "child", red("CH_LETHARGIC")),
    ("बच्चा दूध नहीं पी रहा", "child", red("CH_CANNOT_DRINK")),
    ("बच्चा पानी नहीं पी रहा", "child", red("CH_CANNOT_DRINK")),
    ("माँ को खून जा रहा है", "newborn", red("PNC_HEAVY_BLEEDING")),
]


@pytest.mark.parametrize("text,vt,want", LOOKALIKE_ROWS)
def test_look_alike_phrases_are_blocked_narrowly(text, vt, want):
    assert flags(text, vt) == want


def test_a_blocked_look_alike_is_not_a_symptom_either():
    assert detect("खून आज देना है जाँच के लिए", "antenatal").symptoms == ()
    assert [s.id for s in detect("खून की कमी है", "antenatal").symptoms] == ["anaemia"]


# --- the sign table is the union of the card category and the spoken one (findings 31, 48) -------


def test_signs_apply_to_every_given_visit_type():
    assert flags("बच्चा दूध नहीं पी रहा", "antenatal") == {
        "CH_CANNOT_DRINK": "check",
        "NB_NOT_FEEDING": "check",
    }
    assert flags("बच्चा दूध नहीं पी रहा", "antenatal", ("newborn",)) == red("NB_NOT_FEEDING")
    assert flags("खून आ रहा है", "child", ("antenatal",)) == red("ANC_BLEEDING")
    assert flags("खून आ रहा है", "child") == {}
