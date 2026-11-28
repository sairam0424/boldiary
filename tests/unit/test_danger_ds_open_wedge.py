"""Lane DS, D1, second round: a word that no list foresees may make a yellow check, never silence.

The wedge of a split sign phrase is no closed list. A word that says when, how long, how often, how
much, how it looks or where from, and a number, cost nothing; one other word may stand in the wedge
too, but only in a phrase that ends in a verb and holds no negator of its own. The words that start
another clause or link the sign noun to another noun or verb stop it: a negator, a genitive, a
copula, a measurement, a test. A symptom term that is split gets its chip as well ("सिर में दो दिन से
दर्द है" is a headache), so the banner and the chips agree.
"""

import pytest
from app.domain.danger import MAX_UNKNOWN_WEDGE, detect_danger, load_signs
from app.domain.extract import extract
from app.domain.lexicon import load_lexicon
from app.domain.normalize import normalize, tokenize
from tests.support.clock import NOW

SIGNS, LEX = load_signs(), load_lexicon()
SPLIT = ("check", "split_phrase")


def read(text, vt):
    clean = normalize(text)
    return detect_danger(clean, tokenize(clean), vt, SIGNS, LEX)


def flags_of(text, vt):
    return {f.code: (f.level, f.reason) for f in read(text, vt).flags}


def chips_of(text, vt):
    return [(s.id, s.negated, s.uncertain) for s in read(text, vt).symptoms]


BLEEDING = {"ANC_BLEEDING": SPLIT}
BLEEDING_CHIP = [("bleeding", False, True)]

NATURAL_BLEEDING = [  # the wordings a reviewer found silent: each is bleeding with a word wedged in
    "खून अचानक आ रहा है",
    "खून दोबारा आ रहा है",
    "खून लगभग रोज आ रहा है",
    "खून हर दूसरे दिन आ रहा है",
    "खून काला आ रहा है",
    "खून हल्का सा आ रहा है",
    "खून फिर से आ रहा है",
    "खून लाल लाल आ रहा है",
    "खून नीचे से आ रहा है",
    "खून थक्कों में आ रहा है",
    "खून बहू को आ रहा है",
    "खून बहुत ही गहरा काला आ रहा है",
]


@pytest.mark.parametrize("text", NATURAL_BLEEDING)
def test_natural_bleeding_with_a_word_wedged_in_is_a_yellow_check(text):
    assert flags_of(text, "antenatal") == BLEEDING
    assert chips_of(text, "antenatal") == BLEEDING_CHIP


def test_a_denial_inside_the_wedge_is_not_a_check():
    assert flags_of("खून अचानक नहीं आ रहा है", "antenatal") == {}


def test_the_newborn_not_feeding_by_the_second_day_is_a_yellow_check():
    text = "बच्चा दूध दूसरे दिन से नहीं पी रहा"
    assert flags_of(text, "newborn") == {"NB_NOT_FEEDING": SPLIT}


def test_a_word_no_list_knows_makes_a_check_and_not_silence():
    """The made-up word is in no list: one such word in the wedge is allowed."""
    assert MAX_UNKNOWN_WEDGE >= 1
    assert flags_of("खून ज़ुमरू आ रहा है", "antenatal") == BLEEDING
    assert chips_of("खून ज़ुमरू आ रहा है", "antenatal") == BLEEDING_CHIP


def test_more_unknown_words_than_the_budget_stay_silent():
    """The price of an open wedge is false alarms, so unknown words are limited to a few."""
    words = " ".join(["ज़ुमरू", "तिलकू", "हेमकू", "फ़ुलकू"][: MAX_UNKNOWN_WEDGE + 1])
    assert flags_of(f"खून {words} आ रहा है", "antenatal") == {}


CHILD_DIGESTED = "आज घर जाकर देखा तो जेठानी की बिटिया ने जो पिया सब पचा लिया उल्टी एक बार भी नहीं हुई"

STOP_ROWS = [  # a stop in the wedge or beside it: another sentence, nothing is raised
    ("खून की रिपोर्ट आ गई है", "antenatal"),  # a genitive and a test
    ("खून जाँच के लिए गया आ रहा है", "antenatal"),  # a test
    ("खून है और माँ आ रही है", "antenatal"),  # a copula and a joiner
    ("खून माँ ने देखा आ रही है", "antenatal"),  # an ergative
    ("खून दिखाया पर माँ आ रही है", "antenatal"),  # a clause word
    ("खून अचानक नहीं आ रहा है", "antenatal"),  # a negator
    ("ब्लड प्रेशर 120/80 आया", "antenatal"),  # a blood pressure is not blood
    ("ब्लड प्रेशर एक सौ बीस बटा अस्सी आया", "antenatal"),
    ("ब्लड प्रेशर 180 बटे एक सौ बीस आया", "antenatal"),
    ("खून में हीमोग्लोबिन नौ आया", "antenatal"),  # a measurement
    (CHILD_DIGESTED, "child"),  # two unknown words wedged in a negated sentence
]


@pytest.mark.parametrize("text,vt", STOP_ROWS)
def test_a_stop_word_keeps_the_sentence_silent(text, vt):
    assert flags_of(text, vt) == {}


@pytest.mark.parametrize("text,vt", [r for r in STOP_ROWS if r[0] != CHILD_DIGESTED])
def test_a_stop_word_gives_no_bleeding_chip(text, vt):
    assert ("bleeding", False, True) not in chips_of(text, vt)
    assert ("bleeding", False, False) not in chips_of(text, vt)


GUARD_ROWS = [  # where an unknown word may NOT sit: the price of an open wedge is a false alarm
    ("बेजान ज़ुमरू बच्चे को दूध दिया", "newborn"),  # the phrase ends in a noun
    ("बच्चा ज़ुमरू पीना नहीं चाहता", "child"),  # the phrase holds a negator of its own
    ("बच्चा ज़ुमरू पी नहीं रहा", "child"),
    ("बहू का ताप सामान्य है", "antenatal"),  # "normal" stops the wedge
    ("नीचे से रिसाव कोनी हो रहा", "antenatal"),  # a regional negator stops it
]


@pytest.mark.parametrize("text,vt", GUARD_ROWS)
def test_an_unknown_word_where_it_would_make_another_phrase_stays_silent(text, vt):
    assert flags_of(text, vt) == {}


def test_a_split_that_reuses_the_words_of_another_exact_sign_is_not_raised():
    """ "लाल पानी आ रहा है" is bleeding by itself; the water-leak phrase "पानी आ" must not borrow it."""
    assert flags_of("नीचे से लाल पानी आ रहा है इनको", "antenatal") == {"ANC_BLEEDING": ("red", "")}


HEADACHE_ROWS = [  # (text, chips): the term "सिर में दर्द" split by a time is still a headache
    ("सिर में दो दिन से दर्द है", [("headache", False, True)]),
    ("सिर में रात से दर्द है", [("headache", False, True)]),
    ("सर में दो दिन से दर्द है", [("headache", False, True)]),
    ("सिर में दर्द है", [("headache", False, False)]),
    ("बहू को दो दिन से सिर में दर्द है", [("headache", False, False)]),
    ("सिर में दो दिन से दर्द नहीं है", [("headache", True, False)]),
]


@pytest.mark.parametrize("text,chips", HEADACHE_ROWS)
def test_a_split_symptom_term_gets_its_chip(text, chips):
    assert chips_of(text, "antenatal") == chips


def test_a_split_headache_chip_is_uncertain_and_raises_no_sign():
    assert flags_of("सिर में दो दिन से दर्द है", "antenatal") == {}


def test_the_split_chip_reaches_the_record_with_its_own_words():
    record = extract("सिर में दो दिन से दर्द है", NOW, "antenatal")
    assert [(s.id, s.negated, s.uncertain) for s in record.symptoms] == [("headache", False, True)]
    assert record.symptoms[0].source_quote == "सिर में दो दिन से दर्द"
    assert record.symptoms[0].source_quote in record.transcript


def test_a_split_bleeding_chip_goes_with_the_check():
    record = extract("खून काला आ रहा है", NOW, "antenatal")
    assert [(f.code, f.level) for f in record.danger_signs] == [("ANC_BLEEDING", "check")]
    assert [(s.id, s.negated, s.uncertain) for s in record.symptoms] == BLEEDING_CHIP


def test_a_blood_pressure_reading_gives_no_bleeding_chip_in_the_record():
    record = extract("ब्लड प्रेशर एक सौ बीस बटा अस्सी आया", NOW, "antenatal")
    assert record.danger_signs == ()
    assert [s.id for s in record.symptoms] == []
