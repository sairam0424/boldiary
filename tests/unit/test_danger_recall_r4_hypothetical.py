"""Recall lane R4, class 1: a sign named only as a what-if or as counselling is a yellow check,
never red and never silent.

Four frames, each with its own rule and its own controls:
  1. a condition that lists several alternatives and is closed by "तो" after a verb in the
     subjunctive ("A लगे या B जाए तो"), also with the verb forms of a dialect or of "कर दे";
  2. "अगर" or "यदि" that stands more than five words before the sign;
  3. a counselling sentence that only calls the sign a warning ("X खतरे की निशानी है");
  4. "ऐसा हो तो": the sign is named, and a closing "if so" makes it a what-if.
The controls are the neighbours that must not change: a sign that is stated as present stays red.
"""

import pytest
from app.domain.danger import detect_danger, load_signs
from app.domain.lexicon import load_lexicon
from app.domain.normalize import normalize, tokenize

SIGNS, LEX = load_signs(), load_lexicon()


def flags(text, vt):
    clean = normalize(text)
    return {f.code: f.level for f in detect_danger(clean, tokenize(clean), vt, SIGNS, LEX).flags}


def red(*codes):
    return dict.fromkeys(codes, "red")


def check(*codes):
    return dict.fromkeys(codes, "check")


# --- 1. a list of alternatives closed by "तो" after a subjunctive --------------------------------

LIST_CONDITION_ROWS = [
    ("पेट में तेज दर्द हो या पानी निकलने लगे तो फौरन अस्पताल जाना", "antenatal",
     check("ANC_SEVERE_ABD_PAIN", "ANC_WATER_LEAKING")),
    ("सूजन बढ़ने लगे या सिर में दर्द हो तो बताना", "antenatal", check("ANC_SWELLING")),
    ("बुखार या झटके आएं तो एंबुलेंस बुलाना", "antenatal", check("ANC_FEVER", "ANC_FITS")),
    ("सांस फूलने लगे या चक्कर आए तो अस्पताल जाना", "antenatal", check("ANC_BREATHLESS")),
    ("खून जाए या झटके आएं तो एंबुलेंस बुलाना", "antenatal", check("ANC_BLEEDING", "ANC_FITS")),
    ("बच्ची दूध पीना छोड़ दे तो उसी वक्त दिखाना", "child", check("CH_CANNOT_DRINK")),
    ("बच्चा बार बार उल्टी करे तो अस्पताल लाना", "child", check("CH_VOMITS_EVERYTHING")),
    ("झटके आएं या बच्चा बेहोश हो जाए तो एंबुलेंस बुलाना", "child",
     check("CH_CONVULSION", "CH_LETHARGIC")),
    ("बहू को बता दिया कि बुखार आवै तो पीएचसी में दिखाना", "antenatal", check("ANC_FEVER")),
    ("खून आवै या पानी रिसे तो फौरन फोन करना", "antenatal",
     check("ANC_BLEEDING", "ANC_WATER_LEAKING")),
    ("बच्चे को तेज बुखार हो जाए या झटके पड़ने लगें तो गाड़ी बुलाना", "newborn",
     check("NB_COLD_OR_FEVER", "NB_CONVULSION")),
    ("पसली चलने लगे या बच्चा दूध छोड़ दे तो उसी दिन दिखाना", "newborn", check("NB_BREATHING")),
    ("तेज बुखार चढ़ जाए या पेट में बच्चे की हलचल बंद हो जाए तो पीएचसी चलना", "antenatal",
     check("ANC_FEVER", "ANC_NO_FETAL_MOVEMENT")),
    ("आँखों के आगे अँधेरा छाने लगे या पैरों में सूजन बढ़ जाए तो पीएचसी बताना", "antenatal",
     check("ANC_HEADACHE_VISION", "ANC_SWELLING")),
    ("पानी रिसने लगे या तेज दर्द उठे तो अस्पताल चलना", "antenatal", check("ANC_WATER_LEAKING")),
    ("बच्चे को पीलापन दिखे या नाभि से पस आए तो दिखाना", "newborn",
     check("NB_JAUNDICE", "NB_CORD_PUS")),
    ("बच्चा सुस्त पड़ जाए या दूध न पिए तो फौरन अस्पताल", "child",
     check("CH_LETHARGIC", "CH_CANNOT_DRINK")),
    ("सूजन आ जाए या सांस फूले तो पीएचसी", "antenatal", check("ANC_SWELLING", "ANC_BREATHLESS")),
]  # fmt: skip


@pytest.mark.parametrize("text,vt,want", LIST_CONDITION_ROWS)
def test_every_sign_in_a_condition_closed_by_to_is_a_yellow_check(text, vt, want):
    assert flags(text, vt) == want


LIST_CONDITION_CONTROLS = [  # a present sign stays red, whatever "तो" follows
    ("बुखार है तो पीएचसी ले जा रहे हैं", "antenatal", red("ANC_FEVER")),
    ("खून आ रहा है तो अस्पताल जाओ", "antenatal", red("ANC_BLEEDING")),
    ("बच्चे को झटके आ रहे हैं तो एंबुलेंस बुला ली", "antenatal", red("ANC_FITS")),
    ("बुखार तो है पर खांसी नहीं", "antenatal", red("ANC_FEVER")),
    ("सांस फूल रही है इसलिए अस्पताल ले जा रहे हैं", "antenatal", red("ANC_BREATHLESS")),
    ("सूजन है और पानी रिस रहा है तो ले जा रहे हैं", "antenatal",
     red("ANC_SWELLING", "ANC_WATER_LEAKING")),
    ("बच्चा बार बार उल्टी कर रहा है तो अस्पताल ले जा रहे हैं", "child",
     red("CH_VOMITS_EVERYTHING")),
    ("बहू को बुखार आया और खून भी आया", "antenatal", red("ANC_FEVER", "ANC_BLEEDING")),
    ("बुखार है और झटके आए तो भी बताना", "antenatal",  # only the sign inside the condition
     {"ANC_FEVER": "red", "ANC_FITS": "check"}),
    ("नवजात को बहुत तेज बुखार है", "newborn", red("NB_COLD_OR_FEVER")),
]  # fmt: skip


@pytest.mark.parametrize("text,vt,want", LIST_CONDITION_CONTROLS)
def test_a_present_sign_beside_a_to_stays_red(text, vt, want):
    assert flags(text, vt) == want


# --- 2. "अगर" or "यदि" far in front of the sign --------------------------------------------------

FAR_IF_ROWS = [
    ("अगर कभी रात में बहू को अचानक बहुत तेज बुखार आ जाता है तो पैरासिटामोल देना", "antenatal",
     check("ANC_FEVER")),
    ("अगर आज रात बहू को अचानक सांस फूलना शुरू हो जाता है तो फोन करना", "antenatal",
     check("ANC_BREATHLESS")),
    ("अगर किसी भी दिन बहू को सुबह उठते ही आँखों के आगे अँधेरा आता है तो पीएचसी बताना",
     "antenatal", check("ANC_HEADACHE_VISION")),
    ("अगर इस हफ्ते किसी भी रात बहू को अचानक झटके आने लगते हैं तो एंबुलेंस बुलाना", "antenatal",
     check("ANC_FITS")),
    ("अगर कभी रात में बच्चे को अचानक बहुत तेज दौरा पड़ने लगता है तो सीधे अस्पताल", "child",
     check("CH_CONVULSION")),
    ("यदि कभी किसी भी रात बहू के पैरों में अचानक सूजन चढ़ने लगती है तो पीएचसी बताना",
     "antenatal", check("ANC_SWELLING")),
    ("अगर बहू को कभी भी आराम करते हुए अचानक खून जाने लगता है तो फोन करना", "antenatal",
     check("ANC_BLEEDING")),
    ("अगर कभी रात में बहू को अचानक बहुत तेज बुखार है तो पैरासिटामोल देना", "antenatal",
     check("ANC_FEVER")),
    ("अगर कभी भी रात को बच्चे को अचानक बहुत तेज बुखार हो जाता है तो दिखाना", "newborn",
     check("NB_COLD_OR_FEVER")),
    ("यदि कभी भी किसी रात बहू को अचानक तेज बुखार चढ़ता है तो बताना", "antenatal",
     check("ANC_FEVER")),
    ("अगर कभी भी दिन में बहू को अचानक झटके पड़ने लगते हैं तो पीएचसी चलना", "antenatal",
     check("ANC_FITS")),
    ("अगर रात के समय अचानक बच्चे की नाभि से पस आने लगता है तो दिखाना", "newborn",
     check("NB_CORD_PUS")),
    ("अगर कभी भी बहू के पैरों में रात को अचानक सूजन आ जाती है तो पीएचसी बताना", "antenatal",
     check("ANC_SWELLING")),
]  # fmt: skip


@pytest.mark.parametrize("text,vt,want", FAR_IF_ROWS)
def test_a_far_if_makes_the_sign_a_yellow_check(text, vt, want):
    assert flags(text, vt) == want


FAR_IF_CONTROLS = [  # the "if" ended, or the sign is stated as present
    ("अगर दवा खत्म हो गई है तो सीधे पीएचसी जाना और बहू को बहुत तेज बुखार आ रहा है",
     "antenatal", red("ANC_FEVER")),
    ("अगर चाहो तो बाद में आना बहू को अभी तेज बुखार है", "antenatal", red("ANC_FEVER")),
    ("अगर आप बोलें तो मैं ठहरूँ बहू को दो दिन से बहुत बुखार है", "antenatal",
     red("ANC_FEVER")),
    ("अगर समय मिले तो आइए बहू के पैरों में बहुत सूजन है", "antenatal", red("ANC_SWELLING")),
    ("अगर बात करनी है तो पूछ लो बहू को तेज बुखार आ रहा है", "antenatal", red("ANC_FEVER")),
    ("अगर चाहें तो ले जाइए बच्चे को झटके आ रहे हैं", "child", red("CH_CONVULSION")),
    ("बहू को तेज बुखार है अगर आप आ सकें तो देख लीजिए", "antenatal", red("ANC_FEVER")),
    ("यदि जाँच हो गई हो तो सुनिए बहू के पैरों में बहुत सूजन है", "antenatal",
     red("ANC_SWELLING")),
]  # fmt: skip


@pytest.mark.parametrize("text,vt,want", FAR_IF_CONTROLS)
def test_an_if_that_has_ended_does_not_reach_a_present_sign(text, vt, want):
    assert flags(text, vt) == want


# --- 3. a counselling sentence that only calls the sign a warning --------------------------------

WARNING_ROWS = [
    ("खून ज्यादा जाना खतरे की निशानी है", "newborn", check("PNC_HEAVY_BLEEDING")),
    ("तेज बुखार होना खतरे का संकेत है", "antenatal", check("ANC_FEVER")),
    ("झटके आना बहुत खतरनाक होता है", "child", check("CH_CONVULSION")),
    ("पानी रिसना खतरे की निशानी है इसका ध्यान रखना", "antenatal", check("ANC_WATER_LEAKING")),
    ("बच्चे का सुस्त पड़ जाना बड़ी चेतावनी है", "newborn", check("NB_LETHARGIC_LIMP")),
    ("पेट में तेज दर्द खतरे की निशानी है", "antenatal", check("ANC_SEVERE_ABD_PAIN")),
    ("झटके आना खतरे का लक्षण है", "antenatal", check("ANC_FITS")),
    ("सांस फूलना खतरनाक है इसलिए ध्यान रखना", "antenatal", check("ANC_BREATHLESS")),
    ("खून आना बड़ी चेतावनी है", "antenatal", check("ANC_BLEEDING")),
    ("बच्चे का बेहोश हो जाना खतरे की निशानी है", "child", check("CH_LETHARGIC")),
    ("नाभि से पस आना खतरे का संकेत है", "newborn", check("NB_CORD_PUS")),
    ("सांस फूलना खतरे का लक्षण है ऐसा हो तो पीएचसी बताना", "antenatal", check("ANC_BREATHLESS")),
    ("खून ज्यादा जाना खतरे की निशानी है ऐसा दिखे तो गाड़ी बुलाना", "newborn",
     check("PNC_HEAVY_BLEEDING")),
    ("झटके आना या सांस फूलना ऐसा दिखे तो फौरन पीएचसी", "antenatal",
     check("ANC_FITS", "ANC_BREATHLESS")),
    ("तेज बुखार और सिरदर्द ऐसा लगे तो देर मत करना", "antenatal", check("ANC_FEVER")),
]  # fmt: skip


@pytest.mark.parametrize("text,vt,want", WARNING_ROWS)
def test_a_sign_named_as_a_warning_is_a_yellow_check(text, vt, want):
    assert flags(text, vt) == want


WARNING_CONTROLS = [  # a present sign that is also called dangerous, or a danger that is denied
    ("बच्चे को झटके आ रहे हैं यह खतरे की निशानी है", "child", red("CH_CONVULSION")),
    ("बुखार है खतरनाक है", "antenatal", red("ANC_FEVER")),
    ("बच्चे को बेहोशी है खतरे की निशानी है", "child", red("CH_LETHARGIC")),
    ("तेज बुखार है और बहू ने कहा कि अब खतरे की कोई बात नहीं", "antenatal", red("ANC_FEVER")),
    ("बुखार खतरनाक नहीं है", "antenatal", red("ANC_FEVER")),
    ("खून आ रहा है खतरे की बात है", "antenatal", red("ANC_BLEEDING")),
    ("सूजन बनी हुई है यह खतरनाक है", "antenatal", red("ANC_SWELLING")),
    ("बच्चे की पसली तेज चल रही है खतरे का संकेत है", "newborn", red("NB_BREATHING")),
    ("बच्चे को झटके आए हैं खतरे की निशानी है", "child", red("CH_CONVULSION")),
]  # fmt: skip


@pytest.mark.parametrize("text,vt,want", WARNING_CONTROLS)
def test_a_present_sign_is_not_softened_by_a_warning_word(text, vt, want):
    assert flags(text, vt) == want


# --- 4. "ऐसा हो तो": a closing "if so" about the sign just named ---------------------------------

IF_SO_ROWS = [
    ("बच्चे को झटके आ सकते हैं ऐसा हो तो एंबुलेंस बुलाना", "antenatal", check("ANC_FITS")),
    ("खून ज्यादा जा सकता है ऐसा दिखे तो गाड़ी बुलाना", "newborn", check("PNC_HEAVY_BLEEDING")),
    ("पानी रिसना शुरू हो जाता है ऐसा हो तो देर मत करना", "antenatal", check("ANC_WATER_LEAKING")),
    ("तेज बुखार चढ़ता है ऐसा लगे तो पीएचसी बताना", "antenatal", check("ANC_FEVER")),
    ("सांस फूलती है ऐसा हो तो फोन करना", "antenatal", check("ANC_BREATHLESS")),
    ("सूजन आ जाती है ऐसा दिखे तो बताना", "antenatal", check("ANC_SWELLING")),
    ("नाभि से पस आता है ऐसा हो तो दिखाना", "newborn", check("NB_CORD_PUS")),
    ("बच्चा सुस्त हो जाता है ऐसा लगे तो उसी दिन दिखाओ", "child", check("CH_LETHARGIC")),
    ("झटके आते हैं ऐसा हो तो फौरन अस्पताल जाना", "antenatal", check("ANC_FITS")),
    ("पेट में तेज दर्द रहता है ऐसा हो तो अस्पताल चलना", "antenatal", check("ANC_SEVERE_ABD_PAIN")),
    ("बहू बेहोश हो जाती है ऐसा हो तो एंबुलेंस बुलाना", "antenatal", check("ANC_FITS")),
    ("खून जाता है ऐसा हो तो फौरन फोन करना", "antenatal", check("ANC_BLEEDING")),
    ("पानी निकलता है ऐसा हो तो अस्पताल चलना", "antenatal", check("ANC_WATER_LEAKING")),
    ("बच्चे की पसली चलती है ऐसा हो तो उसी दिन दिखाना", "newborn", check("NB_BREATHING")),
]  # fmt: skip


@pytest.mark.parametrize("text,vt,want", IF_SO_ROWS)
def test_a_closing_if_so_makes_the_named_sign_a_yellow_check(text, vt, want):
    assert flags(text, vt) == want


IF_SO_CONTROLS = [  # "ऐसा" without a subjunctive and तो, and reports of what happened
    ("बच्चे को झटके आ रहे हैं ऐसा पहली बार हुआ है", "child", red("CH_CONVULSION")),
    ("खून आ रहा है ऐसा बताया बहू ने", "antenatal", red("ANC_BLEEDING")),
    ("बहू को बुखार है ऐसा पहली बार हुआ है", "antenatal", red("ANC_FEVER")),
    ("बुखार है और ऐसा ही रहा तो अगले दिन बताना", "antenatal", red("ANC_FEVER")),
    ("बुखार है ऐसा हो गया तो", "antenatal", red("ANC_FEVER")),
    ("बच्चा बेहोश हो गया यह खतरनाक है", "child", red("CH_LETHARGIC")),
    ("बच्चे को झटके आए यह खतरनाक है", "child", red("CH_CONVULSION")),
    ("बच्चे को सांस फूलने लगी खतरे की बात है", "antenatal", red("ANC_BREATHLESS")),
    ("बच्चा दूध नहीं पी रहा यह खतरे की निशानी है", "child", red("CH_CANNOT_DRINK")),
    ("बहू को बुखार चढ़ गया खतरे की बात है", "antenatal", red("ANC_FEVER")),
]  # fmt: skip


@pytest.mark.parametrize("text,vt,want", IF_SO_CONTROLS)
def test_a_report_of_what_happened_is_not_softened_by_an_if_so_or_a_warning(text, vt, want):
    assert flags(text, vt) == want
