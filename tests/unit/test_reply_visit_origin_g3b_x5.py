"""A spoken visit word never narrows what a reply checks (lane X5, finding 1).

The record keeps where its visit type came from. A button or the household card decides the
signs; a type that was only said ("टीकाकरण", "पोषण आहार") is no more than a hint, so a correction
spoken after it still checks every sign (no card) or the card's signs plus the spoken ones (card).
"""

import pytest
from app.domain.beneficiaries import load_roster
from app.domain.confirm import CommandKind, interpret_reply
from app.domain.correct import apply_command
from app.domain.extract import extract
from tests.support.clock import NOW

ROSTER = load_roster()
CARD_ANTENATAL = "B01"  # सीता देवी
CARD_NEWBORN = "B04"  # रेखा देवी
CARD_CHILD = "B08"  # मीना कुमारी


def first_turn(text, vt=None, selected_id=None):
    return extract(text, NOW, vt, ROSTER, None, selected_id)


def reply(record, text):
    command = interpret_reply(text, record, allow_confirm=True, roster=ROSTER)
    return command, apply_command(record, command)


def codes(record):
    return {f.code: f.level for f in record.danger_signs}


def added(command):
    return {f.code: f.level for f in command.added_flags}


# --- no card: the high blood pressure check survives a spoken correction ------------------------

NO_CARD_BP_ROWS = [
    ("पोषण आहार दिया बीपी 150/100", "नहीं बीपी 160/110"),
    ("टीकाकरण हो गया बीपी 150/100", "नहीं बीपी 160/110"),
    ("पोषण जाँच बीपी 150/100", "नहीं बीपी 170/100"),
    ("नवजात के लिए कपड़े बीपी 150/100", "नहीं बीपी 160/110"),
    ("एएनसी विजिट बीपी 150/100", "नहीं बीपी 160/110"),
    ("पोषण आहार दिया बीपी 150/100", "बीपी 145/95"),
    ("टीकाकरण हो गया बीपी 150/100", "गलत बीपी 142/92"),
    ("पोषण आहार दिया बीपी 150/100", "नहीं बीपी 180/120"),
]


@pytest.mark.parametrize("text,say", NO_CARD_BP_ROWS)
def test_a_corrected_high_bp_keeps_its_check_after_a_spoken_visit_word(text, say):
    record = first_turn(text)
    assert "ANC_HIGH_BP" in codes(record)
    command, after = reply(record, say)
    assert command.kind is CommandKind.PATCH and set(command.patch) == {"bp"}
    assert codes(after)["ANC_HIGH_BP"] == "check"


def test_a_corrected_bp_below_the_limit_still_drops_the_check():
    record = first_turn("पोषण आहार दिया बीपी 150/100")
    _, after = reply(record, "नहीं बीपी 120/80")
    assert "ANC_HIGH_BP" not in codes(after)


def test_a_button_visit_type_still_narrows_the_bp_check():
    record = first_turn("बीपी 150/100", "child")
    assert "ANC_HIGH_BP" not in codes(record)
    _, after = reply(record, "नहीं बीपी 160/110")
    assert "ANC_HIGH_BP" not in codes(after)


def test_the_bp_check_follows_a_card_with_a_spoken_word():
    record = first_turn("टीकाकरण हो गया बीपी 150/100", None, CARD_ANTENATAL)
    assert codes(record)["ANC_HIGH_BP"] == "check"
    _, after = reply(record, "नहीं बीपी 160/110")
    assert codes(after)["ANC_HIGH_BP"] == "check"


# --- a card: its signs stay checked in the reply -------------------------------------------------

CARD_REPLY_ROWS = [
    ("नहीं खून आ रहा है", "ANC_BLEEDING"),
    ("नहीं पानी निकल रहा है", "ANC_WATER_LEAKING"),
    ("नहीं झटके आ रहे हैं", "ANC_FITS"),
    ("नहीं बुखार है", "ANC_FEVER"),
    ("नहीं पैर सूजे हैं सूजन है", "ANC_SWELLING"),
    ("नहीं साँस फूल रही है", "ANC_BREATHLESS"),
    ("खून आ रहा है", "ANC_BLEEDING"),
    ("नहीं तेज़ सिरदर्द है", "ANC_HEADACHE_VISION"),
]


@pytest.mark.parametrize("say,code", CARD_REPLY_ROWS)
@pytest.mark.parametrize("word", ["टीकाकरण हो गया", "पोषण आहार दिया"])
def test_a_reply_after_a_card_and_a_spoken_word_still_checks_the_card_signs(word, say, code):
    record = first_turn(word, None, CARD_ANTENATAL)
    command, after = reply(record, say)
    assert added(command)[code] == "red"  # the spoken child signs may join them, never replace
    assert codes(after)[code] == "red"


def test_a_reply_after_a_card_still_hears_the_spoken_visit_signs_too():
    record = first_turn("नवजात की जाँच", None, CARD_ANTENATAL)
    command, _ = reply(record, "नहीं बच्चा दूध नहीं पी रहा")
    assert added(command) == {"NB_NOT_FEEDING": "red"}


def test_a_spoken_visit_word_in_a_reply_is_no_correction_of_the_visit_type():
    record = first_turn("खून आ रहा है", "antenatal")
    command, after = reply(record, "नहीं टीकाकरण हो गया")
    assert "visit_type" not in command.patch
    assert after.visit_type == record.visit_type


# --- controls: a button or a card still decides alone --------------------------------------------


def test_a_button_type_still_decides_the_reply_signs():
    record = first_turn("टीकाकरण हो गया", "child", CARD_ANTENATAL)
    command, _ = reply(record, "नहीं खून आ रहा है")
    assert added(command) == {"ANC_BLEEDING": "check", "PNC_HEAVY_BLEEDING": "check"}
    command, _ = reply(record, "नहीं झटके आ रहे हैं")
    assert added(command) == {"CH_CONVULSION": "red"}


@pytest.mark.parametrize(
    "card,say,code",
    [
        (CARD_NEWBORN, "नहीं बच्चे को झटके आ रहे हैं", "NB_CONVULSION"),
        (CARD_CHILD, "नहीं बच्चा पी नहीं रहा", "CH_CANNOT_DRINK"),
        (CARD_ANTENATAL, "नहीं खून आ रहा है", "ANC_BLEEDING"),
    ],
)
def test_a_card_alone_decides_the_reply_signs(card, say, code):
    record = first_turn("आज की विजिट", None, card)
    command, _ = reply(record, say)
    assert added(command) == {code: "red"}


def test_a_card_does_not_check_signs_of_another_visit_type():
    record = first_turn("आज की विजिट", None, CARD_ANTENATAL)
    command, _ = reply(record, "नहीं बच्चा दूध नहीं पी रहा")
    assert added(command) == {"CH_CANNOT_DRINK": "check", "NB_NOT_FEEDING": "check"}


def test_a_spoken_newborn_type_still_reads_the_age_of_the_baby_in_a_reply():
    record = first_turn("नवजात की जाँच")
    command, _ = reply(record, "नहीं बच्चा पाँच दिन का है")
    assert command.kind is CommandKind.PATCH
    assert command.changed == {"baby_age_days": 5}
