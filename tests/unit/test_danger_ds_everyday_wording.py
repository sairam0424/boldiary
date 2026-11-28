"""Lane DS, third round: everyday wordings that stayed silent, and one denial that raised a check.

The wedge of a split sign phrase (see `test_danger_ds_open_wedge.py`) stopped at two words that
mean something else elsewhere: "बीती" is a spoken blood-pressure cue, but "बीती रात" is last night;
and the के of "रुक रुक के" is the कर of "रुक रुक कर", not a genitive. Both are now yellow checks.
A simple past after "है नहीं" ("बुखार है नहीं उठा") is the speaker's own verb, like the forms the
second round already handled. A split phrase that the second न of "न X न Y" introduces is denied,
as the first one is. The controls are the neighbours that must not change.
"""

import pytest
from app.domain.danger import detect_danger, load_signs
from app.domain.extract import extract
from app.domain.lexicon import load_lexicon
from app.domain.normalize import normalize, tokenize
from tests.support.clock import NOW

SIGNS, LEX = load_signs(), load_lexicon()
SPLIT = ("check", "split_phrase")
UNCLEAR = ("check", "negation_unclear")


def read(text, vt):
    clean = normalize(text)
    return detect_danger(clean, tokenize(clean), vt, SIGNS, LEX)


def flags_of(text, vt):
    return {f.code: (f.level, f.reason) for f in read(text, vt).flags}


def chips_of(text, vt):
    return [(s.id, s.negated, s.uncertain) for s in read(text, vt).symptoms]


WORDING_ROWS = [
    ("खून बीती रात से आ रहा है", "antenatal", {"ANC_BLEEDING": SPLIT}),
    ("खून बीती रात से निकल रहा है", "antenatal", {"ANC_BLEEDING": SPLIT}),
    ("खून बीती रात दो बार आया", "antenatal", {"ANC_BLEEDING": SPLIT}),
    ("खून बीती शाम से आ रहा है", "antenatal", {"ANC_BLEEDING": SPLIT}),
    ("दौरे बीती रात तीन बार आए", "child", {"CH_CONVULSION": SPLIT}),
    ("खून रुक रुक के निकल रहा है", "antenatal", {"ANC_BLEEDING": SPLIT}),
    ("खून दो दिन से रुक रुक के आ रहा है", "antenatal", {"ANC_BLEEDING": SPLIT}),
    ("खून थम थम के आ रहा है", "antenatal", {"ANC_BLEEDING": SPLIT}),
]


@pytest.mark.parametrize("text,vt,want", WORDING_ROWS)
def test_an_everyday_wedge_is_a_yellow_check_and_not_silence(text, vt, want):
    assert flags_of(text, vt) == want


@pytest.mark.parametrize("text", [row[0] for row in WORDING_ROWS if row[1] == "antenatal"])
def test_an_everyday_wedge_gives_the_bleeding_chip(text):
    assert chips_of(text, "antenatal") == [("bleeding", False, True)]


def test_the_split_quote_names_the_words_it_was_taken_from():
    record = extract("खून बीती रात से आ रहा है", NOW, "antenatal")
    assert [(f.code, f.level) for f in record.danger_signs] == [("ANC_BLEEDING", "check")]
    assert record.danger_signs[0].source_quote == "खून बीती रात से आ"


STOP_ROWS = [  # a stop that stays a stop: another sentence, nothing is raised
    ("खून बीती एक सौ बीस बटा अस्सी आया", "antenatal"),  # "बीती" before a number is the BP cue
    ("खून बीती 120/80 आया", "antenatal"),
    ("खून माँ के साथ आ रहा है", "antenatal"),  # a genitive after a noun
    ("खून की जाँच के लिए माँ आ रही है", "antenatal"),
]


@pytest.mark.parametrize("text,vt", STOP_ROWS)
def test_a_stop_that_means_something_else_still_keeps_the_sentence_silent(text, vt):
    assert flags_of(text, vt) == {}


def test_a_denial_next_to_the_everyday_wedge_is_not_a_check():
    assert flags_of("खून बीती रात से नहीं आ रहा है", "antenatal") == {}
    assert flags_of("खून रुक रुक के आ नहीं रहा है", "antenatal") == {}


PAST_FORMS = (  # the finished forms of the verbs a sign uses to occur, as in `scope._OCCURRED_FORMS`
    "उठा उठी उठे आया आई आए आये हुआ हुई हुए पड़ा पड़ी पड़े दिखा दिखी दिखे निकला निकली निकले "
    "बहा बही बहे चढ़ा चढ़ी चढ़े लगा लगी लगे"
).split()


@pytest.mark.parametrize("verb", PAST_FORMS)
def test_a_simple_past_after_a_copula_and_a_negator_is_the_speakers_own_verb(verb):
    text = f"बुखार है नहीं {verb}"
    assert flags_of(text, "antenatal") == {"ANC_FEVER": UNCLEAR}
    assert chips_of(text, "antenatal") == [("fever", True, True)]


@pytest.mark.parametrize("tail", ["सब ठीक है", "बस", "फिर खांसी है", "और खांसी है", "पर खांसी है"])
def test_a_clause_word_after_the_denial_still_ends_it(tail):
    assert flags_of(f"बुखार है नहीं {tail}", "antenatal") == {}


PAIR_ROWS = [  # "न X न Y": the second न denies Y as well as X, split or not
    ("न थक्का निकला न कपड़ा दो बार भीगा", "newborn"),
    ("न थक्का निकला न कपड़ा सुबह से भीगा", "newborn"),
    ("न बुखार है न खून चार दिन से आ रहा है", "antenatal"),
    ("न तो बुखार है न ही खून चार दिन से आ रहा है", "antenatal"),
]


@pytest.mark.parametrize("text,vt", PAIR_ROWS)
def test_the_second_item_of_a_denied_pair_is_denied_when_it_is_split(text, vt):
    assert flags_of(text, vt) == {}


def test_a_denied_pair_shows_both_symptoms_as_denied():
    text = "न बुखार है न खून चार दिन से आ रहा है"
    assert chips_of(text, "antenatal") == [("fever", True, False), ("bleeding", True, False)]


def test_a_split_phrase_after_a_lone_negator_stays_a_doubtful_check():
    assert flags_of("नहीं कपड़ा दो बार भीगा", "newborn") == {"PNC_HEAVY_BLEEDING": UNCLEAR}


def test_a_split_phrase_after_a_न_that_closes_no_pair_stays_a_doubtful_check():
    """The first sign is there, so the न is no second of a pair: it denies nothing."""
    want = {"ANC_FEVER": ("red", ""), "ANC_BLEEDING": UNCLEAR}
    assert flags_of("बुखार है न खून चार दिन से आ रहा है", "antenatal") == want


def test_the_exact_phrase_in_a_denied_pair_keeps_its_doubt():
    """An earlier round pinned it: the exact second item is a yellow check, only a split one is not."""
    assert flags_of("न थक्का निकला न कपड़ा भीगा", "newborn") == {"PNC_HEAVY_BLEEDING": UNCLEAR}


def test_a_blood_pressure_reading_with_a_verb_is_read_and_raises_no_bleeding():
    """Golden case 477 states the raised flags only (a value would make it a speech-corpus case)."""
    record = extract("ब्लड प्रेशर नब्बे बटा साठ आ रहा है", NOW, "antenatal")
    assert record.danger_signs == ()
    assert (record.bp.value.sys, record.bp.value.dia) == (90, 60)
