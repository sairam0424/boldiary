"""Lane D3: a sign of another visit type is a yellow check, never dropped and never red.

With a visit-type button or a household card the signs of that type stay as they were (red stays
red). A sign that belongs to a DIFFERENT type ("बच्चे की आँख से पीप आ रही है" said in an antenatal
visit) used to be dropped silently; it is now a yellow check with the reason `other_visit_type`.

The over-flagging guard: a sign that has wording of its own (nothing in the table says it alike:
"नाभि से मवाद", "पानी की थैली फट गई") is raised whoever the sentence is about; a sign that other
signs say alike (bleeding, fits, fever, breathing, lethargy, feeding) is raised only when the
sentence names its person (the baby in an antenatal visit, the mother in a child or newborn visit);
the baby's signs of the other age (a newborn's in a child visit) stay silent as the earlier rounds
pinned them; and wording that two types share is no sign of the other type ("खून आ रहा है" in an
antenatal visit is the antenatal bleeding sign and nothing else). The controls pin that, a denied
sign, a blood test, an unscoped visit, the number rule for blood pressure, and the DEV set.
"""

import json
from pathlib import Path

import pytest
from app.domain.beneficiaries import load_roster
from app.domain.confirm import interpret_reply
from app.domain.correct import apply_command
from app.domain.danger import detect_danger, load_signs
from app.domain.extract import extract
from app.domain.lexicon import load_lexicon
from app.domain.normalize import normalize, tokenize
from app.domain.readback import build_readback, reply_speech
from tests.support.clock import NOW

SIGNS, LEX = load_signs(), load_lexicon()
ROSTER = load_roster()
CARDS = {"antenatal": "B01", "newborn": "B04", "child": "B08"}
OTHER = "other_visit_type"


def levels(text, vt):
    """code -> level of the signs `detect_danger` raises for `text` under the type `vt`."""
    clean = normalize(text)
    result = detect_danger(clean, tokenize(clean), vt, SIGNS, LEX)
    return {f.code: f.level for f in result.flags}


def reasons(text, vt):
    clean = normalize(text)
    result = detect_danger(clean, tokenize(clean), vt, SIGNS, LEX)
    return {f.code: f.reason for f in result.flags}


def record_levels(record):
    return {f.code: f.level for f in record.danger_signs}


def reply(record, text):
    command = interpret_reply(text, record, allow_confirm=True, roster=ROSTER)
    return command, apply_command(record, command)


def added(command):
    return {f.code: f.level for f in command.added_flags}


# --- a sign of another type is a yellow check ---------------------------------------------------

FOREIGN_ROWS = [  # (sentence, visit type, signs raised: all yellow, none red)
    ("बच्चे की नाभि से मवाद निकल रहा है", "antenatal", {"NB_CORD_PUS": "check"}),
    ("बच्चे की आँख से पीप आ रही है", "antenatal", {"NB_EYE_PUS": "check"}),
    ("बच्चे की आँखें पीली हो गई हैं", "antenatal", {"NB_JAUNDICE": "check"}),
    ("बच्चा बहुत ठंडा पड़ गया है", "antenatal", {"NB_COLD_OR_FEVER": "check"}),
    ("बच्चा खाया पिया सब उल्टी कर देता है", "antenatal", {"CH_VOMITS_EVERYTHING": "check"}),
    (
        "बच्चा माँ का दूध नहीं पी रहा",
        "antenatal",
        {"CH_CANNOT_DRINK": "check", "NB_NOT_FEEDING": "check"},
    ),
    ("माँ की योनि से बदबूदार पानी आ रहा है", "antenatal", {"PNC_FOUL_DISCHARGE": "check"}),
    ("बहू के पानी निकल रहा है", "newborn", {"ANC_WATER_LEAKING": "check"}),
    ("बहू के पैर सूज गए हैं", "newborn", {"ANC_SWELLING": "check"}),
    ("बहू को आँखों के आगे अँधेरा छा रहा है", "newborn", {"ANC_HEADACHE_VISION": "check"}),
    ("बहू के पेट में बहुत तेज दर्द है", "newborn", {"ANC_SEVERE_ABD_PAIN": "check"}),
    ("बहू के पैर सूज गए हैं", "child", {"ANC_SWELLING": "check"}),
    ("बहू के पेट में बहुत तेज दर्द है", "child", {"ANC_SEVERE_ABD_PAIN": "check"}),
]


@pytest.mark.parametrize("text,vt,want", FOREIGN_ROWS)
def test_a_sign_of_another_visit_type_is_a_yellow_check(text, vt, want):
    assert levels(text, vt) == want


@pytest.mark.parametrize("text,vt,want", FOREIGN_ROWS)
def test_the_reason_is_other_visit_type(text, vt, want):
    assert reasons(text, vt) == {code: OTHER for code in want}


MIXED_ROWS = [  # the visit's own sign stays red, the foreign one is yellow beside it
    (
        "बहू को खून आ रहा है और बच्चे की आँख से पीप आ रही है",
        "antenatal",
        {"ANC_BLEEDING": "red", "NB_EYE_PUS": "check"},
    ),
    (
        "बच्चा लगातार उल्टी कर रहा है और माँ के पैर सूज गए हैं",
        "child",
        {"CH_VOMITS_EVERYTHING": "red", "ANC_SWELLING": "check"},
    ),
    (
        "बच्चे की नाभि से मवाद निकल रहा है और बहू के पानी निकल रहा है",
        "newborn",
        {"NB_CORD_PUS": "red", "ANC_WATER_LEAKING": "check"},
    ),
    (
        "माँ को खून आ रहा है और दौरा पड़ा",
        "child",
        {"CH_CONVULSION": "red", "ANC_BLEEDING": "check", "PNC_HEAVY_BLEEDING": "check"},
    ),
]


@pytest.mark.parametrize("text,vt,want", MIXED_ROWS)
def test_the_own_sign_stays_red_and_the_foreign_one_is_yellow(text, vt, want):
    assert levels(text, vt) == want


def test_a_foreign_sign_keeps_its_reason_out_of_the_own_sign():
    got = reasons("बहू को खून आ रहा है और बच्चे की आँख से पीप आ रही है", "antenatal")
    assert got == {"ANC_BLEEDING": "", "NB_EYE_PUS": OTHER}


# --- the same through a button, a card and a reply ----------------------------------------------


@pytest.mark.parametrize("vt", ["antenatal", "newborn", "child"])
def test_a_button_type_raises_the_foreign_sign_as_a_check(vt):
    foreign = {
        "antenatal": ("बच्चे की आँख से पीप आ रही है", "NB_EYE_PUS"),
        "newborn": ("बहू के पैर सूज गए हैं", "ANC_SWELLING"),
        "child": ("बहू के पैर सूज गए हैं", "ANC_SWELLING"),
    }[vt]
    record = extract(foreign[0], NOW, vt, ROSTER)
    assert record_levels(record) == {foreign[1]: "check"}


@pytest.mark.parametrize(
    "card,text,code",
    [
        ("antenatal", "बच्चे की नाभि से मवाद निकल रहा है", "NB_CORD_PUS"),
        ("child", "बहू के पैर सूज गए हैं", "ANC_SWELLING"),
        ("newborn", "बहू के पैर सूज गए हैं", "ANC_SWELLING"),
    ],
)
def test_a_household_card_raises_the_foreign_sign_as_a_check(card, text, code):
    record = extract(text, NOW, None, ROSTER, None, CARDS[card])
    assert record_levels(record) == {code: "check"}


@pytest.mark.parametrize(
    "card,say,code",
    [
        ("antenatal", "नहीं बच्चे की आँख से पीप आ रही है", "NB_EYE_PUS"),
        ("child", "नहीं बहू के पैर सूज गए हैं", "ANC_SWELLING"),
        ("newborn", "नहीं बहू के पानी निकल रहा है", "ANC_WATER_LEAKING"),
    ],
)
def test_a_reply_after_a_card_adds_the_foreign_sign_as_a_check(card, say, code):
    record = extract("आज की विजिट", NOW, None, ROSTER, None, CARDS[card])
    command, after = reply(record, say)
    assert added(command) == {code: "check"}
    assert record_levels(after) == {code: "check"}


def test_a_reply_after_a_button_type_adds_the_foreign_sign_as_a_check():
    record = extract("आज की विजिट", NOW, "child", ROSTER)
    command, after = reply(record, "नहीं बहू के पैर सूज गए हैं")
    assert added(command) == {"ANC_SWELLING": "check"}
    assert record_levels(after) == {"ANC_SWELLING": "check"}


@pytest.mark.parametrize("card", ["antenatal", "newborn", "child"])
@pytest.mark.parametrize(
    "text",
    [
        "टीकाकरण के बाद झटके आ रहे हैं",
        "नवजात बच्चा बहुत सुस्त पड़ा है",
        "पोषण आहार दिया माँ को खून आ रहा है",
        "टीकाकरण बच्चे की नाभि से मवाद निकल रहा है",
    ],
)
def test_the_first_turn_and_a_reply_scope_the_signs_the_same_way(card, text):
    first = extract(text, NOW, None, ROSTER, None, CARDS[card])
    record = extract("आज की विजिट", NOW, None, ROSTER, None, CARDS[card])
    command, _ = reply(record, f"नहीं {text}")
    assert added(command) == record_levels(first)


# --- spoken like any other check ------------------------------------------------------------------


def test_the_foreign_check_is_read_back_as_a_check_not_as_a_red_sign():
    record = extract("बच्चे की आँख से पीप आ रही है", NOW, "antenatal", ROSTER)
    text = build_readback(record, NOW.date()).text
    assert text.startswith("जाँचिए: आँख से मवाद।")
    assert "ख़तरे का संकेत" not in text


def test_the_foreign_check_of_a_reply_is_spoken_as_a_check():
    record = extract("आज की विजिट", NOW, None, ROSTER, None, CARDS["antenatal"])
    command, after = reply(record, "नहीं बच्चे की आँख से पीप आ रही है")
    assert reply_speech(command, after, NOW.date()) == "जाँचिए: आँख से मवाद।"


# --- controls: wording that two types share is no sign of the other type ------------------------

SHARED_ROWS = [
    ("खून आ रहा है", "antenatal", {"ANC_BLEEDING": "red"}),
    ("खून आ रहा है", "newborn", {"PNC_HEAVY_BLEEDING": "red"}),
    ("झटके आ रहे हैं", "antenatal", {"ANC_FITS": "red"}),
    ("झटके आ रहे हैं", "child", {"CH_CONVULSION": "red"}),
    ("बुखार है", "antenatal", {"ANC_FEVER": "red"}),
    ("बुखार है", "newborn", {"NB_COLD_OR_FEVER": "red"}),
    ("पेट में बच्चा हिल नहीं रहा", "antenatal", {"ANC_NO_FETAL_MOVEMENT": "red"}),
    ("बच्चा सुस्त पड़ा है", "child", {"CH_LETHARGIC": "red"}),
    ("बच्चा सुस्त पड़ा है", "newborn", {"NB_LETHARGIC_LIMP": "red"}),
    ("बच्चा दूध नहीं पी रहा", "newborn", {"NB_NOT_FEEDING": "red"}),
]


@pytest.mark.parametrize("text,vt,want", SHARED_ROWS)
def test_shared_wording_raises_only_the_sign_of_the_visit_type(text, vt, want):
    assert levels(text, vt) == want


def test_a_past_mention_of_shared_wording_stays_with_the_own_sign():
    assert levels("पिछले साल बहू को दौरा पड़ा था", "child") == {"CH_CONVULSION": "check"}


@pytest.mark.parametrize(
    "text,vt",
    [
        ("बच्चे की आँख से पीप नहीं आ रही", "antenatal"),
        ("बहू के पैरों में सूजन नहीं है", "newborn"),
        ("बहू को खून नहीं आ रहा", "child"),
        ("बच्चे को झटके नहीं आ रहे", "antenatal"),
        ("खून की जाँच कराई", "newborn"),
        ("खून की जाँच कराई", "child"),
        ("बच्चे को टीका लगवाया", "antenatal"),
        ("बच्चे का वज़न तीन किलो है", "newborn"),
    ],
)
def test_a_denied_sign_a_blood_test_and_a_routine_event_raise_nothing(text, vt):
    assert levels(text, vt) == {}


@pytest.mark.parametrize("vt", [None, "other"])
def test_with_no_visit_type_every_sign_stays_red(vt):
    assert levels("बच्चे की नाभि से मवाद निकल रहा है", vt) == {"NB_CORD_PUS": "red"}
    assert levels("बहू के पैर सूज गए हैं", vt) == {"ANC_SWELLING": "red"}


def test_the_number_rule_for_blood_pressure_is_still_scoped_by_the_visit_type():
    assert record_levels(extract("बीपी 160 बटा 110", NOW, "newborn", ROSTER)) == {}
    assert record_levels(extract("बीपी 160 बटा 110", NOW, "antenatal", ROSTER)) == {
        "ANC_HIGH_BP": "check"
    }


def test_the_own_signs_of_a_typed_visit_read_as_they_did_before():
    typed = levels("बहू को खून आ रहा है और बच्चे की आँख से पीप आ रही है", "antenatal")
    only_own = levels("बहू को खून आ रहा है", "antenatal")
    assert {c: v for c, v in typed.items() if c == "ANC_BLEEDING"} == only_own


# --- the guard rules, one by one ------------------------------------------------------------------

GUARD_ROWS = [  # (sentence, visit type, signs raised): what the over-flagging guard keeps quiet
    ("पैरों में सूजन है", "child", {}),  # one bare word that the baby's signs use too
    ("तेज़ बुखार है", "child", {}),  # the same with a degree word
    ("साँस फूल रही है", "child", {}),  # a phrase that the mother's and the baby's signs both list
    ("शरीर अकड़ गया है और झटके आ रहे हैं", "antenatal", {"ANC_FITS": "red"}),  # a bare twin word
    ("बच्चे के हाथ पैर काँपने लगे और झटके आ रहे हैं", "child", {"CH_CONVULSION": "red"}),
    ("बच्चे के हाथ पैर काँपने लगे और झटके आ रहे हैं", "newborn", {"NB_CONVULSION": "red"}),
    ("बच्चे को पीलिया नहीं है", "antenatal", {}),
    ("बच्चे की नाभि साफ़ है", "antenatal", {}),
    ("माँ का बीपी ठीक है बच्चा ठीक है", "child", {}),
]


@pytest.mark.parametrize("text,vt,want", GUARD_ROWS)
def test_the_guard_keeps_shared_and_bare_wording_quiet(text, vt, want):
    assert levels(text, vt) == want


PERSON_ROWS = [  # a sign others say alike, with no person named, or the baby of another age
    ("बच्चे की नाभि से मवाद निकल रहा है", "child", {}),
    ("बच्चे की आँख से पीप आ रही है", "child", {}),
    ("बच्चा लगातार उल्टी कर रहा है", "newborn", {}),
    ("बच्चा खाया पिया सब उल्टी कर देता है", "newborn", {}),
    ("पानी नहीं पी पा रही है", "antenatal", {}),
    ("खून आ रहा है", "child", {}),
    ("बदन अकड़ गया है", "antenatal", {}),
    ("सास से उठा नहीं जाता कमर पकड़ ली है", "antenatal", {}),
]


@pytest.mark.parametrize("text,vt,want", PERSON_ROWS)
def test_a_sign_others_say_alike_with_no_person_named_or_the_baby_of_another_age_stays_silent(
    text, vt, want
):
    assert levels(text, vt) == want


OWN_WORDING_ROWS = [  # wording that only one sign has: raised although no person is named
    ("नाभि से मवाद निकल रहा है", "antenatal", {"NB_CORD_PUS": "check"}),
    ("आँख से मवाद आ रहा है", "antenatal", {"NB_EYE_PUS": "check"}),
    ("शरीर पीला पड़ गया है", "antenatal", {"NB_JAUNDICE": "check"}),
    ("बदबूदार पानी आ रहा है", "antenatal", {"PNC_FOUL_DISCHARGE": "check"}),
    ("उसकी नाभि से मवाद निकल रहा है", "antenatal", {"NB_CORD_PUS": "check"}),
    ("छोरे की नाभि से मवाद आ रहा है", "antenatal", {"NB_CORD_PUS": "check"}),
    ("चेहरा सूज गया है", "child", {"ANC_SWELLING": "check"}),
    ("सीता के पैर फूल गए हैं", "child", {"ANC_SWELLING": "check"}),
    ("पानी की थैली फट गई", "newborn", {"ANC_WATER_LEAKING": "check"}),
    ("आँखों के आगे अंधेरा आ रहा है", "newborn", {"ANC_HEADACHE_VISION": "check"}),
    ("पेट में बहुत तेज दर्द है", "child", {"ANC_SEVERE_ABD_PAIN": "check"}),
]


@pytest.mark.parametrize("text,vt,want", OWN_WORDING_ROWS)
def test_a_sign_with_wording_of_its_own_is_a_check_with_no_person_named(text, vt, want):
    assert levels(text, vt) == want
    assert reasons(text, vt) == {code: OTHER for code in want}


@pytest.mark.parametrize("text", [text for text, _, _ in OWN_WORDING_ROWS])
def test_the_same_sentence_with_no_visit_type_stays_red(text):
    assert set(levels(text, None).values()) == {"red"}


@pytest.mark.parametrize(
    "text,vt,want",
    [
        ("बहू को तेज सिरदर्द है", "child", {"ANC_HEADACHE_VISION": "check"}),
        ("बहू को तेज सिरदर्द है", "newborn", {"ANC_HEADACHE_VISION": "check"}),
        ("इस गर्भवती को तेज सिरदर्द लगातार बना हुआ है", "newborn", {"ANC_HEADACHE_VISION": "check"}),
        ("इस गर्भवती को सिर में बहुत दर्द है", "newborn", {"ANC_HEADACHE_VISION": "check"}),
    ],
)
def test_a_named_mothers_headache_is_a_check_whatever_the_wording(text, vt, want):
    assert levels(text, vt) == want


@pytest.mark.parametrize(
    "word,vocabulary,want",
    [
        ("सूजन", {"सूज"}, True),  # an inflection of the stem
        ("अकड़ा", {"अकड़"}, True),
        ("सूज", {"सूजन"}, True),
        ("सिरदर्द", {"सिर"}, False),  # headache is no stem of head, nor head of headache
        ("सिर", {"सिरदर्द"}, False),
        ("दर्द", {"दर्दनाक"}, False),
        ("खून", {"खून"}, True),
        ("खून", {"बुखार"}, False),
    ],
)
def test_a_word_is_a_stem_of_another_only_across_an_inflection(word, vocabulary, want):
    from app.domain.danger import _is_word_of

    assert _is_word_of(word, vocabulary) is want


DOUBT_ROWS = [  # a foreign sign said in the past, as a "what if" or split is still a yellow check
    ("पिछले हफ्ते बच्चे की नाभि से मवाद निकला था", "antenatal", {"NB_CORD_PUS": "check"}),
    ("अगर बच्चे की आँख से पीप आए तो बताना", "antenatal", {"NB_EYE_PUS": "check"}),
    (
        "बच्चा तीन दिन से दूध नहीं पी रहा",
        "antenatal",
        {"CH_CANNOT_DRINK": "check", "NB_NOT_FEEDING": "check"},
    ),
    (
        "बहू को बुखार है और बच्चा बहुत ठंडा पड़ गया है",
        "antenatal",
        {"ANC_FEVER": "red", "NB_COLD_OR_FEVER": "check"},
    ),
    (
        "बहू के पैर सूज गए हैं और बच्चा दिन भर से दूध नहीं पी रहा",
        "antenatal",
        {"ANC_SWELLING": "red", "CH_CANNOT_DRINK": "check", "NB_NOT_FEEDING": "check"},
    ),
    (
        "बहू का पेट बहुत तेज़ दुख रहा है और बच्चा सुस्त है",
        "newborn",
        {"NB_LETHARGIC_LIMP": "red", "ANC_SEVERE_ABD_PAIN": "check"},
    ),
    ("बच्चा सुस्त पड़ा है", "antenatal", {"CH_LETHARGIC": "check", "NB_LETHARGIC_LIMP": "check"}),
]


@pytest.mark.parametrize("text,vt,want", DOUBT_ROWS)
def test_a_foreign_sign_in_doubt_or_beside_an_own_sign_is_still_a_check(text, vt, want):
    assert levels(text, vt) == want


def test_the_signs_are_named_for_the_person_they_are_about():
    assert all(sign.id.startswith(("ANC_", "PNC_", "NB_", "CH_")) for sign in SIGNS.signs)


def test_the_signs_that_say_the_same_thing_are_the_ones_the_table_lists_alike():
    from app.domain.danger import _phrase_owners, _rows, _same_thing

    rows = _rows(SIGNS)
    groups = _same_thing(rows, _phrase_owners(rows))
    said_alike = {frozenset(group) for group in groups.values() if len(group) > 1}
    assert said_alike == {
        frozenset({"ANC_BLEEDING", "PNC_HEAVY_BLEEDING"}),
        frozenset({"NB_NOT_FEEDING", "CH_CANNOT_DRINK"}),
        frozenset({"ANC_FITS", "NB_CONVULSION", "CH_CONVULSION"}),
        frozenset({"ANC_FEVER", "NB_COLD_OR_FEVER"}),
        frozenset({"NB_LETHARGIC_LIMP", "CH_LETHARGIC", "ANC_NO_FETAL_MOVEMENT"}),
        frozenset({"ANC_BREATHLESS", "NB_BREATHING"}),
    }


# --- the one scoping function --------------------------------------------------------------------


@pytest.mark.parametrize(
    "button,card,spoken,want",
    [
        ("child", "antenatal", "newborn", ("child", ())),  # a button decides alone
        ("antenatal", None, None, ("antenatal", ())),
        (None, "antenatal", None, ("antenatal", ())),
        (None, "antenatal", "child", ("antenatal", ("child",))),  # a card plus the spoken cue
        (None, None, "child", (None, ())),  # a spoken word alone narrows nothing
        (None, None, None, (None, ())),
    ],
)
def test_scope_types_is_the_one_rule_for_the_red_types(button, card, spoken, want):
    from app.domain.danger import scope_types

    assert scope_types(button, card, spoken) == want


# --- the DEV set: the new check does not raise false alarms there ------------------------------

DEV = json.loads((Path(__file__).parents[2] / "fixtures/eval/nlu-dev.json").read_text("utf-8"))[
    "cases"
]
TYPES = ("antenatal", "newborn", "child")
# Case D0139 says "पानी रिसना जैसा कुछ कोनी" (nothing like leaking of water): the dialect word कोनी is
# no negator to the engine, and the antenatal reading of the same sentence is red. The check of
# another visit type repeats that, one level softer.
KNOWN_DENIED_ROWS = {"D0139"}


def foreign_codes(text, vt):
    clean = normalize(text)
    result = detect_danger(clean, tokenize(clean), vt, SIGNS, LEX)
    return {f.code for f in result.flags if f.reason == OTHER}


def test_a_dev_case_read_with_its_own_visit_type_raises_no_check_of_another_type():
    raised = {c["id"] for c in DEV if foreign_codes(c["text"], c["visit_type"])}
    assert raised == set()


def test_a_dev_case_with_no_sign_raises_no_check_in_any_visit_type():
    normal = [c for c in DEV if not c["mentions"]]
    assert len(normal) == 60
    raised = {(c["id"], vt) for c in normal for vt in TYPES if foreign_codes(c["text"], vt)}
    assert raised == set()


def test_a_dev_case_that_only_denies_signs_raises_no_check_in_another_visit_type():
    denied = [
        c for c in DEV if c["mentions"] and {m["status"] for m in c["mentions"]} == {"absent"}
    ]
    assert len(denied) == 103
    raised = {c["id"] for c in denied for vt in TYPES if foreign_codes(c["text"], vt)}
    assert raised == KNOWN_DENIED_ROWS
