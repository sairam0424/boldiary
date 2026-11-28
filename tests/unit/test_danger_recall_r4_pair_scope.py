"""Recall lane R4, safety property (second fix round): a sign that is stated as present is never
lowered or silenced by the "न ... न" rules or by a warning word.

A fresh reviewer found three ways the R4 rules did that:
  * a pair whose first phrase goes on to say that the sign persists ("न तो झटके बंद हुए न ...",
    "न बुखार उतर रहा न ...") closed the sign as denied over its own persistence verb;
  * a sentence-final tag न or ना after a word that is no verb ("दौरे आने लगे ना", "फॉलो अप कल ना")
    was taken for the second न of an unrelated earlier pair ("न कुछ खाया न पिया ..."), and so was
    a न that starts the next clause after a finished predicate ("सूजन बढ़ रही है न दवा ली");
  * a warning word after a bare noun sign that carries a value, a day or a pronoun ("बुखार चार सौ
    डिग्री यह खतरनाक है") made the sentence counselling.
Each row below is a stated sign and must be as loud as it was before R4. The neighbours that the
rules were written for stay as they were (test_danger_recall_r4_correlative_verb.py and
test_danger_recall_r4_hypothetical.py).
"""

import pytest
from app.domain.danger import detect_danger, load_signs
from app.domain.lexicon import load_lexicon
from app.domain.normalize import normalize, tokenize

SIGNS, LEX = load_signs(), load_lexicon()


def flags(text, vt):
    clean = normalize(text)
    return {f.code: f.level for f in detect_danger(clean, tokenize(clean), vt, SIGNS, LEX).flags}


PERSISTENCE_RED_ROWS = [  # the verb after the first phrase says the sign is still there
    ("न तो झटके बंद हुए न बच्चा होश में आया", "child", "CH_CONVULSION"),
    ("न तो झटके थम गए न बच्चा होश में आया", "child", "CH_CONVULSION"),
    ("न तो बुखार उतर रहा और न ही खून रुक रहा", "antenatal", "ANC_FEVER"),
    ("न तो बुखार कम हुआ न सूजन", "antenatal", "ANC_FEVER"),
    ("न तो झटके रुके न बुखार उतरा", "antenatal", "ANC_FITS"),
    ("न तो झटके रुके न बुखार उतरा", "antenatal", "ANC_FEVER"),
    ("न तो सूजन घट रही न बुखार उतरा", "antenatal", "ANC_SWELLING"),
    ("न तो पानी रिसना बंद हुआ न बुखार उतरा", "antenatal", "ANC_WATER_LEAKING"),
]


@pytest.mark.parametrize("text,vt,code", PERSISTENCE_RED_ROWS)
def test_a_pair_over_a_persistence_verb_leaves_the_sign_red(text, vt, code):
    assert flags(text, vt).get(code) == "red"


PERSISTENCE_FLAGGED_ROWS = [  # yellow before R4 too: the point is that it is never silent
    ("न झटके रुक रहे न बच्चा आँख खोल रहा", "child", "CH_CONVULSION"),
    ("न बुखार उतर रहा न सूजन घट रही", "antenatal", "ANC_FEVER"),
    ("न बुखार उतर रहा न सूजन घट रही", "antenatal", "ANC_SWELLING"),
    ("न सूजन घट रही न पानी रिस रहा", "antenatal", "ANC_SWELLING"),
]


@pytest.mark.parametrize("text,vt,code", PERSISTENCE_FLAGGED_ROWS)
def test_a_pair_over_a_persistence_verb_never_silences_the_sign(text, vt, code):
    assert flags(text, vt).get(code) in ("red", "check")


UNRELATED_PAIR_PREFIXES = [  # two negated verbs that have nothing to do with the sign after them
    "न कुछ खाया न पिया ",
    "न दवा ली न आराम किया ",
    "ना खाया ना पिया ",
    "न तो खाया न ही पिया ",
    "न रोई न हिली ",
]
FINAL_TAG_CLAUSES = [  # a sign, then a न or ना that asks for agreement after a word that is no verb
    ("दौरे आने लगे ना", "antenatal", "ANC_FITS"),
    ("दौरे पड़ने लगे ना दीदी", "antenatal", "ANC_FITS"),
    ("खून आया फॉलो अप कल ना", "antenatal", "ANC_BLEEDING"),
    ("बुखार फॉलो अप परसों ना।", "antenatal", "ANC_FEVER"),
    ("बच्चे को फिट आया बिना बुखार के ना", "child", "CH_CONVULSION"),
    ("बुखार चार सौ डिग्री ना", "newborn", "NB_COLD_OR_FEVER"),
    ("बुखार फॉलो अप कल ना जी", "antenatal", "ANC_FEVER"),
    ("बुखार फॉलो अप कल न", "antenatal", "ANC_FEVER"),
    ("बुखार फॉलो अप कल न और खून भी आया", "antenatal", "ANC_FEVER"),
    ("बुखार है दवा नहीं ली ना", "antenatal", "ANC_FEVER"),
]
FINAL_TAG_ROWS = [
    (prefix + clause, vt, code)
    for prefix in UNRELATED_PAIR_PREFIXES
    for clause, vt, code in FINAL_TAG_CLAUSES
]


@pytest.mark.parametrize("text,vt,code", FINAL_TAG_ROWS)
def test_a_final_tag_after_an_unrelated_pair_leaves_the_sign_red(text, vt, code):
    assert flags(text, vt).get(code) == "red"


@pytest.mark.parametrize("clause,vt,code", FINAL_TAG_CLAUSES)
def test_the_same_clause_alone_is_red(clause, vt, code):
    assert flags(clause, vt).get(code) == "red"


NEXT_CLAUSE_ROWS = [  # a न that starts the next clause after a finished predicate
    ("न कुछ खाया न पिया सूजन बढ़ रही है न दवा ली", "antenatal", "ANC_SWELLING"),
    ("न कुछ खाया न पिया झटके आ रहे न दवा ली", "child", "CH_CONVULSION"),
    ("न कुछ खाया न पिया बुखार रात से है न दवा ली", "antenatal", "ANC_FEVER"),
    ("न कुछ खाया न पिया सूजन बहुत है न दवा ली", "antenatal", "ANC_SWELLING"),
]


@pytest.mark.parametrize("text,vt,code", NEXT_CLAUSE_ROWS)
def test_a_na_that_starts_the_next_clause_does_not_close_an_earlier_sign(text, vt, code):
    assert flags(text, vt).get(code) == "red"


WARNING_ROWS = [  # a value, a day or a pronoun that points back: a remark on a stated sign
    ("बुखार चार सौ डिग्री यह खतरनाक है", "newborn", "NB_COLD_OR_FEVER"),
    ("बुखार चार सौ डिग्री यह खतरे की बात है", "newborn", "NB_COLD_OR_FEVER"),
    ("बुखार चार सौ डिग्री खतरा है", "newborn", "NB_COLD_OR_FEVER"),
    ("बुखार फॉलो अप परसों यह खतरनाक है", "antenatal", "ANC_FEVER"),
    ("बुखार फॉलो अप परसों खतरनाक है", "antenatal", "ANC_FEVER"),
    ("बुखार चार सौ डिग्री वो खतरनाक है", "newborn", "NB_COLD_OR_FEVER"),
]


@pytest.mark.parametrize("text,vt,code", WARNING_ROWS)
def test_a_warning_after_a_value_or_a_day_leaves_the_sign_red(text, vt, code):
    assert flags(text, vt).get(code) == "red"


WARNING_NEIGHBOURS = [  # counselling that names the sign directly, or through its own verb group
    ("सूजन बढ़ना बड़ी चेतावनी है", "antenatal", "ANC_SWELLING"),
    ("तेज बुखार होना बहुत खतरनाक होता है", "antenatal", "ANC_FEVER"),
    ("बच्ची का सुस्त हो जाना खतरे का लक्षण है", "child", "CH_LETHARGIC"),
    ("बुखार वो खतरनाक है", "antenatal", "ANC_FEVER"),
]


@pytest.mark.parametrize("text,vt,code", WARNING_NEIGHBOURS)
def test_counselling_that_names_the_sign_directly_is_still_a_yellow_check(text, vt, code):
    assert flags(text, vt).get(code) == "check"


PAIR_CONTROLS = [  # the neither-nor denials of R4 stay: opener right before the phrase, one predicate
    ("न तो पैर में सूजन है न बुखार है", "antenatal", {"ANC_FEVER": "check"}),
    ("न तो सूजन बढ़ रही है न बुखार है", "antenatal", {"ANC_FEVER": "check"}),
    ("न तो पानी निकल रहा है न सूजन बढ़ रही है", "antenatal", {"ANC_SWELLING": "check"}),
    ("न तो बहू को सांस फूल रही है न झटके आ रहे हैं", "antenatal", {"ANC_FITS": "check"}),
]


@pytest.mark.parametrize("text,vt,want", PAIR_CONTROLS)
def test_a_neither_nor_pair_with_its_own_verb_still_denies_the_first_phrase(text, vt, want):
    assert flags(text, vt) == want
