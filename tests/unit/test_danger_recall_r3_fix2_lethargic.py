"""Second fix round for CH_LETHARGIC (lane R3): tiredness after any exertion, a shy child and another
person's faint are no lethargy, and the call, shake and stillness wordings the table still missed.

A fresh check found "निढाल हो गया" raised red after exertion verbs the block list did not name, a shy
child that does not answer a call, and a patient who could not be brought round raised red for a
child. Those rows must stay silent, and the same words next to a real stimulus must stay red. All
sign words are assumptions: needs clinician review; the rows go through the real extractor.
"""

import pytest
from app.domain.beneficiaries import load_roster
from app.domain.extract import extract
from tests.support.clock import NOW

ROSTER = load_roster()
CODE = "CH_LETHARGIC"


def flags(text):
    record = extract(text, NOW, "child", ROSTER, None, None)
    return {f.code: f.level for f in record.danger_signs}


# --- "exhausted after <anything>" is tiredness, whatever the verb -------------------------------------

EXERTION_ROWS = [
    "बच्चा पूरे दिन पतंग उड़ाकर निढाल हो गया",
    "बच्चा नाचकर निढाल हो गया",
    "बच्ची तैरकर निढाल हो गई और खाना खाकर सो गई",
    "बच्चा स्कूल से पैदल चलकर निढाल हो गया",
    "बच्चा धूप में घूमकर निढाल हो गया पानी पिलाया तो ठीक हो गया",
    "बच्चा कूदकर निढाल हो गया फिर पानी पीकर सो गया",
    "बच्ची खेल कूद करके निढाल हो गई",
    "बच्चा चिल्लाकर निढाल हो गया",
    "बच्चा साइकिल चलाकर निढाल हो गया",
    "बच्ची सीढ़ियाँ चढ़कर निढाल हो गई",
    "बच्चा मेले में घूम घूमकर निढाल हो गया",
    "बच्चा काम करके निढाल हो गया",
    "बच्चा भाग दौड़ करके निढाल हो गया",
    "बच्चा हँसकर निढाल हो गया",
    "बच्चा गेंद उछालकर निढाल हो गया",
    "बच्ची झूला झूलकर निढाल हो गई",
    "बच्चा पूरे दिन गाना गाकर निढाल हो गया",
    "बच्चे दिन भर लड़कर निढाल हो गए",
    "बच्ची दौड़ लगाकर निढाल हो गई",
    "बच्चा नाचने के बाद निढाल हो गया",
    "बच्ची तैरने के बाद निढाल हो गई",
    "बच्चा पैदल चलने के बाद निढाल हो गया",
]

STILL_LIMP_ROWS = [
    "बच्चा अचानक निढाल हो गया",
    "बच्ची बाँहों में निढाल हो गई है",
    "बच्चा बुखार में निढाल हो गया",
    "बच्चे को उठाया तो निढाल हो गया",
    "बच्चा दस्त के बाद निढाल हो गया",
    "बच्ची एकदम निढाल हो गई है",
]


@pytest.mark.parametrize("text", EXERTION_ROWS)
def test_tired_out_after_any_exertion_stays_silent(text):
    assert flags(text) == {}


@pytest.mark.parametrize("text", STILL_LIMP_ROWS)
def test_going_limp_with_no_exertion_before_it_is_red(text):
    assert flags(text).get(CODE) == "red"


# --- a shy child that does not answer a call ----------------------------------------------------------

SHY_ROWS = [
    "बच्चा बुलाओ तो भी नहीं बोलता बहुत शर्मीला है",
    "बच्चा बुलाने पर नहीं बोलता क्योंकि वह शर्मीला है",
    "बच्ची आवाज़ देने पर नहीं बोलती क्योंकि वह शर्मीली है",
    "बच्चा पुकारो तो नहीं बोलता शर्माता है",
    "बच्ची आवाज़ लगाने पर भी नहीं बोलती बहुत शर्मीली है",
    "बच्चा शर्मीला है बुलाने पर नहीं बोलता",
    "बच्चे को बुलाओ तो जवाब नहीं देता क्योंकि वह शर्मीला है",
    "बच्ची को पुकारने पर कोई जवाब नहीं देती क्योंकि वो शर्माती है",
]

CALL_ROWS = [
    "बच्चे को बुलाओ तो जवाब नहीं देता",
    "बच्चे को पुकारो तो जवाब नहीं देता",
    "बच्चे को आवाज़ दो तो जवाब नहीं देता",
    "बच्ची को बुलाओ तो कोई जवाब नहीं देती",
    "बच्चा बुलाने पर नहीं बोलता और हिलता भी नहीं",
]


@pytest.mark.parametrize("text", SHY_ROWS)
def test_a_shy_child_that_does_not_answer_a_call_stays_silent(text):
    assert flags(text) == {}


@pytest.mark.parametrize("text", CALL_ROWS)
def test_no_answer_to_a_call_with_no_shyness_is_red(text):
    assert flags(text).get(CODE) == "red"


# --- "not brought round" said about a grown-up --------------------------------------------------------

OTHER_PERSON_ROWS = [
    "मरीज़ को होश में नहीं लाया जा सका दादाजी का मामला",
    "दादी को होश में नहीं लाया जा सका",
    "बुज़ुर्ग को होश में नहीं लाया जा सका",
    "पड़ोसन को होश नहीं आया अस्पताल ले गए",
    "नानी को अब तक होश में नहीं लाया जा सका",
]

CHILD_FAINT_ROWS = [
    "बच्चे को होश नहीं आ रहा",
    "बच्ची को होश में नहीं लाया जा सका",
    "बच्चे को होश नहीं आया",
]


@pytest.mark.parametrize("text", OTHER_PERSON_ROWS)
def test_a_grown_up_who_cannot_be_brought_round_is_not_the_childs_sign(text):
    assert flags(text) == {}


@pytest.mark.parametrize("text", CHILD_FAINT_ROWS)
def test_a_child_that_cannot_be_brought_round_stays_flagged(text):
    assert CODE in flags(text)


# --- shaken or still, with the verb before the negator ------------------------------------------------

STILL_ROWS = [
    "बच्ची को हिलाया पर वो हिली नहीं",
    "बच्चे को जगाया पर वह हिला नहीं",
    "बच्ची को झकझोरा तो वो हिली नहीं",
    "बच्चा बिल्कुल हिलता डुलता नहीं",
    "बच्ची हिलती डुलती नहीं",
    "बच्चा ज़रा भी हिलता डुलता नहीं है",
]

STILL_CONTROLS = [
    "बच्चे को हिलाया तो वह हँसने लगा",
    "बच्ची को झकझोरा नहीं बस आवाज़ दी तो उठ गई",
    "बच्चा हिलता डुलता है और खेलता है",
]


@pytest.mark.parametrize("text", STILL_ROWS)
def test_a_child_that_does_not_stir_when_shaken_or_at_all_is_red(text):
    assert flags(text).get(CODE) == "red"


@pytest.mark.parametrize("text", STILL_CONTROLS)
def test_a_child_that_stirs_stays_silent(text):
    assert flags(text) == {}
