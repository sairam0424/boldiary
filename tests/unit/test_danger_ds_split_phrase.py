"""Lane DS, D1: a sign phrase split by words no filler list foresees is a yellow check, never silence.

"खून चार दिन से आ रहा है" says what "खून आ रहा है" says, but a duration stands between the noun and
its verb. The exact phrase table cannot list every wedge, so a phrase whose words all occur in
order in one clause, with at most `MAX_SPLIT_WORDS` (six) other words between them, is raised as a
yellow "check" with the reason `split_phrase`. The controls are the neighbours that must not
change: a denied sign, a blood test or donation, a wedge that crosses a clause, and a present sign
the rules already raise red. `test_danger_ds_open_wedge.py` covers words that no list foresees.
"""

import pytest
from app.domain.danger import MAX_SPLIT_WORDS, detect_danger, load_signs
from app.domain.extract import extract
from app.domain.lexicon import load_lexicon
from app.domain.normalize import normalize, tokenize
from app.domain.readback import build_readback
from tests.support.clock import NOW

SIGNS, LEX = load_signs(), load_lexicon()


def found(text, vt):
    clean = normalize(text)
    result = detect_danger(clean, tokenize(clean), vt, SIGNS, LEX)
    return {f.code: (f.level, f.reason) for f in result.flags}


SPLIT = ("check", "split_phrase")

SPLIT_ROWS = [
    ("खून चार दिन से आ रहा है", "antenatal", {"ANC_BLEEDING": SPLIT}),
    ("बहू को खून दो हफ्ते से आ रहा है", "antenatal", {"ANC_BLEEDING": SPLIT}),
    ("खून बहुत कम निकल रहा है", "antenatal", {"ANC_BLEEDING": SPLIT}),
    ("खून तीन बार आया", "antenatal", {"ANC_BLEEDING": SPLIT}),
    ("खून हर रोज आ रहा है", "antenatal", {"ANC_BLEEDING": SPLIT}),
    ("खून शाम से आ रहा है", "antenatal", {"ANC_BLEEDING": SPLIT}),
    ("खून कभी कभी आ जाता है", "antenatal", {"ANC_BLEEDING": SPLIT}),
    ("खून रुक रुक कर निकल रहा है", "antenatal", {"ANC_BLEEDING": SPLIT}),
    ("खून पूरा दिन आ रहा है", "antenatal", {"ANC_BLEEDING": SPLIT}),
    ("इनको खून सुबह से दो बार आया", "antenatal", {"ANC_BLEEDING": SPLIT}),
    ("दौरे तीन बार आए", "antenatal", {"ANC_FITS": SPLIT}),
    ("सिर में दो दिन से बहुत दर्द है", "antenatal", {"ANC_HEADACHE_VISION": SPLIT}),
    ("सिर में रात से बहुत दर्द है", "antenatal", {"ANC_HEADACHE_VISION": SPLIT}),
    ("पेट में दो दिन से तेज दर्द है", "antenatal", {"ANC_SEVERE_ABD_PAIN": SPLIT}),
    ("बच्चा दूध ठीक तरह से नहीं पी रहा", "newborn", {"NB_NOT_FEEDING": SPLIT}),
    ("बच्चा दूध सुबह से नहीं पी रहा", "newborn", {"NB_NOT_FEEDING": SPLIT}),
    ("बच्चा दूध ठीक तरह से नहीं पी रहा", "child", {"CH_CANNOT_DRINK": SPLIT}),
    ("बच्चा दूध दो दिन से नहीं ले रहा", "child", {"CH_CANNOT_DRINK": SPLIT}),
]


@pytest.mark.parametrize("text,vt,want", SPLIT_ROWS)
def test_a_phrase_split_by_other_words_is_a_split_phrase_check(text, vt, want):
    assert found(text, vt) == want


UNCHANGED_ROWS = [  # nothing is wedged, or the rules already decide: the same answer as before
    ("खून आ रहा है", "antenatal", {"ANC_BLEEDING": ("red", "")}),
    ("इनको एक हफ्ते से खून आ रहा है", "antenatal", {"ANC_BLEEDING": ("red", "")}),
    ("खून कल से आ रहा है", "antenatal", {"ANC_BLEEDING": ("red", "")}),
    ("बुखार तीन दिन से है", "antenatal", {"ANC_FEVER": ("red", "")}),
    ("बच्चा कल से दूध नहीं पी रहा", "newborn", {"NB_NOT_FEEDING": ("red", "")}),
]


@pytest.mark.parametrize("text,vt,want", UNCHANGED_ROWS)
def test_a_present_sign_the_rules_already_raise_keeps_its_level(text, vt, want):
    assert found(text, vt) == want


CONTROL_ROWS = [
    ("खून तीन दिन से नहीं आ रहा है", "antenatal"),  # denied: the negator is wedged in
    ("खून तीन दिन से नहीं आया", "antenatal"),
    ("खून अब तीन दिन से बंद है", "antenatal"),  # no verb of the phrase
    ("खून की रिपोर्ट आ गई है", "antenatal"),  # a blood test
    ("खून की जाँच कल आनी है", "antenatal"),
    ("खून का टेस्ट आज आया है", "antenatal"),
    ("खून देने के लिए दो लोग आए हैं", "antenatal"),  # blood donation
    ("खून के सैंपल की रिपोर्ट आई है", "antenatal"),
    ("खून दिखाया पर माँ आ रही है", "antenatal"),  # the wedge crosses a clause
    ("बच्चे ने पानी पिया फिर नहीं सोया", "child"),  # फिर starts a new clause
    ("खून की रिपोर्ट आई तब बहू का वज़न लिया", "antenatal"),  # a noun in the wedge
    ("बच्चे की दादी को मिर्गी आती है", "child"),  # another person in the wedge
    ("सिर में दो दिन से दर्द है", "antenatal"),  # not a severe headache
    ("बच्चा दूध पी रहा है", "newborn"),
    ("पेट में दर्द है और दो दिन से तेज बुखार नहीं है", "antenatal"),
    ("ब्लड प्रेशर नब्बे बटा साठ आ रहा है", "antenatal"),  # blood pressure, not blood
    ("ब्लड प्रेशर आज सुबह से कम आ रहा है", "antenatal"),
    ("खून तीन दिन से आ रहा नहीं है", "antenatal"),  # a negator after the verb denies it
    ("गर्भ में शिशु हिल रहा है तो बुखार नहीं है", "antenatal"),  # the न of another sign is not borrowed
    ("शिशु सुस्त नहीं है दूध पी रहा है और बुखार नहीं है", "newborn"),
]


@pytest.mark.parametrize("text,vt", CONTROL_ROWS)
def test_neighbours_that_are_no_sign_stay_silent(text, vt):
    assert found(text, vt) == {}


@pytest.mark.parametrize(
    "text,vt",
    [
        ("गर्भ में शिशु हिल रहा है तो बुखार नहीं है", "antenatal"),
        ("शिशु सुस्त नहीं है दूध पी रहा है और बुखार नहीं है", "newborn"),
    ],
)
def test_a_split_phrase_never_takes_the_negator_of_another_sign(text, vt):
    clean = normalize(text)
    symptoms = detect_danger(clean, tokenize(clean), vt, SIGNS, LEX).symptoms
    assert [(s.id, s.negated, s.uncertain) for s in symptoms] == [("fever", True, False)]


DOUBT_ROWS = [  # the older doubts keep their own reason: a split is only the last resort
    ("अगर खून दो दिन से आए तो बताना", "antenatal", {"ANC_BLEEDING": ("check", "hypothetical")}),
    ("खून तीन दिन पहले आया था", "antenatal", {"ANC_BLEEDING": ("check", "past")}),
    ("खून चार दिन से आ रहा है और बुखार नहीं है", "antenatal", {"ANC_BLEEDING": SPLIT}),
]


@pytest.mark.parametrize("text,vt,want", DOUBT_ROWS)
def test_a_split_phrase_keeps_the_reason_of_an_older_doubt(text, vt, want):
    assert found(text, vt) == want


def test_more_than_the_allowed_number_of_words_is_no_split_phrase():
    wedge = " ".join(["एक", "दो", "तीन", "चार", "पाँच", "छह", "सात"][: MAX_SPLIT_WORDS + 1])
    assert found(f"खून {wedge} आ रहा है", "antenatal") == {}


def test_a_split_check_is_read_back_like_any_other_check():
    record = extract("खून चार दिन से आ रहा है", NOW, "antenatal")
    assert [(f.code, f.level) for f in record.danger_signs] == [("ANC_BLEEDING", "check")]
    text = build_readback(record, NOW.date()).text
    assert text.startswith("जाँचिए: ") and "ख़तरे का संकेत" not in text


def test_a_split_phrase_names_the_words_it_was_taken_from():
    record = extract("बहू को खून चार दिन से आ रहा है", NOW, "antenatal")
    assert record.danger_signs[0].source_quote == "खून चार दिन से आ"
    assert record.danger_signs[0].source_quote in record.transcript
