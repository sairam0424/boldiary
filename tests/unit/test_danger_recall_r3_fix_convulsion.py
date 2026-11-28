"""Fix round for CH_CONVULSION (lane R3): routine behaviour the first R3 wordings raised red.

A fresh check found that ordinary child behaviour (a tantrum, a bath, a shiver, a grind of the
teeth), a relative's epilepsy and a garment that "fits" were raised red, where the earlier table
was silent. These rows go through the real extractor, as the evaluation does. A wording that cannot
be told from ordinary behaviour is not red (it needs a yellow "check", which the table cannot give
a child sign yet: see `test_dialect_forms_are_only_ever_yellow`). All sign words are assumptions:
needs clinician review.
"""

import pytest
from app.domain.beneficiaries import load_roster
from app.domain.extract import extract
from tests.support.clock import NOW

ROSTER = load_roster()
CODE = "CH_CONVULSION"


def flags(text):
    record = extract(text, NOW, "child", ROSTER, None, None)
    return {f.code: f.level for f in record.danger_signs}


# --- a tantrum, a bath, a stretch, a shiver and a grind of the teeth are no fit -----------------

ORDINARY_BODY_CONTROLS = [
    "बच्चा गुस्से में हाथ पैर पटकता है",
    "बच्चा ज़िद में ज़मीन पर लेटकर हाथ पैर पटकता है",
    "बच्चा नहाते समय हाथ पैर झटकता है",
    "बच्चा झूले में हाथ पैर तानता है",
    "बच्ची शरीर तानकर अंगड़ाई लेती है",
    "ठंड से बच्चे के हाथ पैर काँप रहे हैं",
    "बच्चा सोते समय दाँत भींचता है",
    "बच्ची रोते हुए हाथ पैर पटकती है और फिर चुप हो जाती है",
    "बच्चा गोद में आते ही हाथ पैर झटकने लगता है और हँसता है",
    "बच्चा बिस्तर पर लेटे लेटे हाथ पैर तानता है और जम्हाई लेता है",
    "ठंडे पानी से नहलाया तो बच्चे के हाथ पैर काँपने लगे",
    "बच्चा गुस्से में दाँत भींच लेता है",
    "बच्ची रात को दाँत भींचकर सोती है",
    "बच्ची सुबह उठकर शरीर तानती है",
    "बच्चा खाना न मिलने पर हाथ पैर पटक कर रोता है",
    "बच्चे ने दाँत भींच लिए हैं",
    "बच्चे ने हाथ पैर तान लिए",
    "बच्चा हाथ पैर पटक रहा है",
    "बच्चे के हाथ पैर काँपने लगे",
    "बच्चा हाथ पैर झटक रहा है",
    "परसों बच्चे के हाथ पैर काँपने लगे थे",
]

BODY_WITH_A_REAL_SIGN = [
    "बच्चा हाथ पैर पटक रहा है फिर आँखें पलट गईं",
    "बच्चा हाथ पैर झटक रहा है मुँह में झाग भर गया",
    "बच्चे के हाथ पैर काँपने लगे और आँखें ऊपर चढ़ गईं",
    "बच्चे ने दाँत भींच लिए और मुँह से झाग निकला",
    "बच्चा शरीर तानकर अकड़ गया और आँख पथरा गई",
    "बच्चे को झटके आ रहे हैं और वह हाथ पैर पटक रहा है",
]


@pytest.mark.parametrize("text", ORDINARY_BODY_CONTROLS)
def test_a_tantrum_a_stretch_a_shiver_and_a_grind_are_not_red(text):
    assert flags(text).get(CODE) != "red"


@pytest.mark.parametrize("text", BODY_WITH_A_REAL_SIGN)
def test_the_same_body_words_next_to_a_real_sign_are_still_red(text):
    assert flags(text).get(CODE) == "red"


# --- a relative's or a neighbour's epilepsy is no sign for the child -------------------------------

RELATIVE_CONTROLS = [
    "बच्चे के दादा को मिर्गी आती है",
    "बच्चे की दादी को मिर्गी आती है",
    "बच्चे के पिताजी को मिर्गी आती है",
    "बच्चे की माँ को मिर्गी आती है",
    "बच्चे के नाना को मिर्गी का दौरा पड़ता है",
    "बच्चे के चाचा को मिर्गी का दौरा पड़ता है",
    "पड़ोसी को मिर्गी का दौरा पड़ा",
    "बच्चे की नानी को मिर्गी आती है और दवा चल रही है",
    "बच्चे की मौसी को मिर्गी आती थी अब ठीक है",
    "बच्चे के मामा को मिर्गी के दौरे पड़ते हैं",
    "पड़ोस की औरत को मिर्गी का दौरा पड़ा तो बच्चा डर गया",
    "बच्चे की बुआ को मिर्गी आती है",
    "बच्चे की दादी को भी मिर्गी आती है",
    "बच्चे के पापा को मिर्गी आती है",
    "बच्चे की मम्मी को मिर्गी के दौरे पड़ते हैं",
    "बच्चे की सास को मिर्गी आ गई",
    "बच्चे के ताऊ को मिर्गी का दौरा पड़ा था",
    "बच्चे के दादा जी को मिर्गी आती है",
    "पड़ोसन को मिर्गी आ गई",
]

CHILD_OWN_WITH_A_RELATIVE_NEAR = [
    "बच्चे को मिर्गी आती है",
    "बच्ची को मिर्गी आ गई है",
    "माँ के सामने बच्चे को मिर्गी आ गई",
    "बच्चे को मिर्गी आती है और दादा को भी मिर्गी आती है",
    "बच्चे की दादी को मिर्गी है और बच्चे को आज मिर्गी आ गई",
    "दादा के पास बच्चे को मिर्गी का दौरा पड़ गया",
]


@pytest.mark.parametrize("text", RELATIVE_CONTROLS)
def test_a_relatives_epilepsy_is_silent_for_the_child(text):
    assert flags(text) == {}


@pytest.mark.parametrize("text", CHILD_OWN_WITH_A_RELATIVE_NEAR)
def test_the_childs_own_epilepsy_with_a_relative_named_is_still_red(text):
    assert flags(text).get(CODE) == "red"


# --- a garment, a shoe or a cap that "fits" (फिट आना) is no fit ----------------------------------------

GARMENT_CONTROLS = [
    "कुर्ता बच्चे को ठीक फिट आता है",
    "यह जूता बच्चे को फिट आया",
    "यह कुर्ता बच्चे को फिट आ गया",
    "यह स्वेटर बच्चे को बिल्कुल फिट आता है",
    "नई फ्रॉक बच्ची को फिट आ गई",
    "जूते बच्चे को फिट आ गए",
    "मोज़े बच्ची को ठीक फिट आते हैं",
    "यह पैंट बच्चे को फिट आई",
    "टोपी बच्चे को सही फिट आती है",
    "यह शर्ट बच्चे को पूरा फिट आता है",
    "बच्चे को यह कमीज़ एकदम फिट आती है",
    "चप्पल बच्ची को फिट आ गई",
    "डायपर बच्चे को अच्छी तरह फिट आता है",
    "पुराना झबला बच्चे को अब फिट आता है",
]

FIT_STILL_RAISED = [
    "बच्चे को फिट आया",
    "बच्ची को फिट आ रहा है",
    "बच्चे को बहुत बुखार में फिट आता है",
    "बच्चे को आज दो बार फिट आई",
    "कपड़े बदलते समय बच्चे को फिट आया",
    "जूता पहनाते समय बच्चे को फिट आ गया",
]


@pytest.mark.parametrize("text", GARMENT_CONTROLS)
def test_clothes_that_fit_are_silent(text):
    assert flags(text) == {}


@pytest.mark.parametrize("text", FIT_STILL_RAISED)
def test_a_childs_fit_next_to_clothes_is_still_red(text):
    assert flags(text).get(CODE) == "red"
