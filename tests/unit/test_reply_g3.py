"""G3 fixes for reading a spoken reply and for the read-back (findings 11, 37, 41, 42, 43, 45, 46, 56)."""

from datetime import date

import pytest
from app.domain.beneficiaries import load_roster
from app.domain.confirm import AskCode, CommandKind, interpret_reply
from app.domain.correct import apply_command
from app.domain.extract import extract
from app.domain.normalize import WordConf
from app.domain.readback import FIXED_PHRASES, build_readback, reply_speech
from tests.support.clock import NOW

K = CommandKind
ROSTER = load_roster()
TODAY = date(2026, 11, 28)
RED_LEAD = "ख़तरे का संकेत"


def run(prev, text, vt="antenatal", *, selected_id=None, prev_conf=None, conf=None):
    old = extract(prev, NOW, vt, ROSTER, prev_conf, selected_id)
    command = interpret_reply(text, old, allow_confirm=True, word_conf=conf, roster=ROSTER)
    new = apply_command(old, command)
    return old, command, new


def levels(record):
    return {flag.code: flag.level for flag in record.danger_signs}


# --- 11, 37, 56: a spoken restatement raises a yellow check to red -----------------------------


@pytest.mark.parametrize(
    "prev,text,code",
    [
        ("कल बुखार था", "नहीं बुखार अभी भी है", "ANC_FEVER"),
        ("कल बुखार था", "बुखार अभी भी है", "ANC_FEVER"),
        ("कल बुखार था", "हाँ बुखार आज भी है", "ANC_FEVER"),
        ("पिछले हफ्ते बुखार था", "नहीं अभी भी बुखार है", "ANC_FEVER"),
        ("कल बुखार था", "नहीं बुखार है", "ANC_FEVER"),
        ("पिछले हफ्ते खून आया", "नहीं खून अभी भी आ रहा है", "ANC_BLEEDING"),
        ("पहले खून आया था", "खून आ रहा है", "ANC_BLEEDING"),
        ("लोही आवै", "नहीं खून आ रहा है", "ANC_BLEEDING"),
    ],
)
def test_a_current_restatement_raises_a_check_to_red(prev, text, code):
    old, command, new = run(prev, text)
    assert levels(old) == {code: "check"}
    assert command.kind is K.PATCH and command.patch == {}
    assert [(f.code, f.level) for f in command.added_flags] == [(code, "red")]
    assert levels(new) == {code: "red"}
    assert len(new.danger_signs) == 1


def test_a_clear_restatement_raises_a_check_made_by_a_doubtful_first_hearing():
    doubtful = [WordConf("खून", 0.35), WordConf("आ", 0.95), WordConf("रहा", 0.95)]
    clear = [WordConf(w, 0.95) for w in "हाँ खून आ रहा है".split()]
    old, command, new = run("खून आ रहा", "हाँ खून आ रहा है", prev_conf=doubtful, conf=clear)
    assert levels(old) == {"ANC_BLEEDING": "check"}
    assert command.kind is K.PATCH
    assert levels(new) == {"ANC_BLEEDING": "red"}


def test_raising_a_check_is_spoken_as_a_red_sign():
    old, command, new = run("कल बुखार था", "नहीं बुखार अभी भी है")
    speech = reply_speech(command, new, TODAY)
    assert speech is not None and speech.startswith(f"{RED_LEAD}:")
    assert build_readback(new, TODAY).text.startswith(f"{RED_LEAD}:")


def test_a_check_stays_a_check_when_the_reply_is_not_a_clear_present_sign():
    for text in ("नहीं बुखार नहीं है", "नहीं कल बुखार था", "नहीं बुखार पिछले हफ्ते था"):
        old, command, new = run("कल बुखार था", text)
        assert command.added_flags == (), text
        assert levels(new) == {"ANC_FEVER": "check"}, text


def test_a_red_sign_is_not_added_again_and_a_check_does_not_replace_a_red():
    old, command, new = run("खून आ रहा है", "नहीं खून आ रहा है")
    assert (command.kind, command.ask, command.added_flags) == (K.ASK, AskCode.WHICH_FIELD, ())
    assert levels(new) == {"ANC_BLEEDING": "red"}
    old, command, new = run("खून आ रहा है", "नहीं कल खून आया था")
    assert command.added_flags == () and levels(new) == {"ANC_BLEEDING": "red"}


# --- 41: an ask still names a new red sign, first -----------------------------------------------


@pytest.mark.parametrize(
    "text,ask,phrase",
    [
        (
            "नहीं बीपी एक सौ तीस और फॉलो अप कल और खून आ रहा है",
            AskCode.ONE_AT_A_TIME,
            "correct.multi",
        ),
        ("नहीं बीपी खून आ रहा है", AskCode.NEED_VALUE, "field.required"),
    ],
)
def test_an_ask_with_a_new_red_sign_says_the_sign_first(text, ask, phrase):
    old, command, new = run("बीपी एक सौ बीस बटा अस्सी", text)
    assert (command.kind, command.ask) == (K.ASK, ask)
    assert levels(new) == {"ANC_BLEEDING": "red"}
    speech = reply_speech(command, new, TODAY)
    assert speech == f"{RED_LEAD}: खून बहना। {FIXED_PHRASES[phrase]}"


def test_an_ask_without_a_new_sign_says_only_the_question():
    old, command, new = run("बीपी एक सौ बीस बटा अस्सी", "नहीं बीपी एक सौ तीस और फॉलो अप कल")
    assert command.kind is K.ASK and command.added_flags == ()
    assert reply_speech(command, new, TODAY) == FIXED_PHRASES["correct.multi"]


# --- 42: a name said in passing does not move a card-selected visit ------------------------------


def test_a_name_in_a_reply_does_not_retarget_a_card_selected_woman():
    old, command, new = run("लक्ष्मी देवी की जाँच", "सीता देवी को खून आ रहा है", selected_id="B16")
    assert old.beneficiary.origin == "button" and old.beneficiary.value.id == "B16"
    assert command.kind is K.PATCH and "beneficiary" not in command.patch
    assert new.beneficiary == old.beneficiary
    assert levels(new) == {"ANC_BLEEDING": "red"}


def test_the_same_name_restated_with_a_field_is_just_that_field():
    old, command, new = run("x", "नहीं लक्ष्मी देवी का वज़न साठ किलो", selected_id="B16")
    assert command.kind is K.PATCH and set(command.patch) == {"weight_kg"}
    assert new.weight_kg.value == 60.0 and new.beneficiary == old.beneficiary


def test_a_reply_that_names_the_person_field_corrects_the_card():
    old, command, new = run("x", "नहीं नाम सीता देवी", selected_id="B16")
    assert command.kind is K.PATCH and set(command.patch) == {"beneficiary"}
    assert new.beneficiary.value.id == "B01" and new.beneficiary.origin == "correction"


def test_without_a_card_a_spoken_name_still_corrects_the_person():
    old, command, new = run("सीता देवी की जाँच", "नहीं लक्ष्मी देवी")
    assert command.kind is K.PATCH and set(command.patch) == {"beneficiary"}
    assert new.beneficiary.value.id == "B16"


# --- 43 (documented limit): voice never removes a sign -----------------------------------------


@pytest.mark.parametrize("text", ["नहीं बुखार नहीं है", "बुखार हटाओ"])
def test_a_wrongly_raised_red_sign_cannot_be_removed_by_voice(text):
    old, command, new = run("लक्ष्मी देवी को बुखार है", text)
    assert levels(old) == {"ANC_FEVER": "red"}
    assert command.kind is K.ASK and command.added_flags == ()
    assert levels(new) == {"ANC_FEVER": "red"}


# --- 45: the read-back says what was heard but not placed ---------------------------------------


def rb(text, vt=None):
    return build_readback(extract(text, NOW, vt, ROSTER), TODAY).text


def test_a_referral_without_a_place_is_not_silent():
    text = rb("लक्ष्मी देवी को खून आ रहा है रेफर किया")
    assert "रेफ़र की जगह समझ नहीं आया।" in text
    assert text.endswith("क्या यह सही है?")


def test_a_referral_date_without_a_place_is_read():
    text = rb("लक्ष्मी देवी को रेफर किया कल")
    assert "रेफ़र की तारीख़ कल, पर जगह समझ नहीं आई।" in text
    assert "रेफ़र की जगह समझ नहीं आया।" not in text


def test_an_absurd_newborn_weight_is_said_to_be_unread():
    assert "वज़न समझ नहीं आया।" in rb("नवजात वज़न साठ किलो")


def test_an_absurd_temperature_is_said_to_be_unread():
    assert "तापमान समझ नहीं आया।" in rb("लक्ष्मी देवी तापमान तीन सौ डिग्री")


def test_readback_stays_the_same_when_everything_was_placed():
    text = rb("लक्ष्मी देवी की आज एएनसी जाँच की पीएचसी भेजा कल वज़न चौंसठ किलो")
    assert "समझ नहीं आ" not in text
    assert "पीएचसी रेफ़र, कल।" in text
    assert "वज़न चौंसठ किलो।" in text


# --- 46: more ways to say stop -------------------------------------------------------------------


@pytest.mark.parametrize(
    "text", ["रुको", "रुको रुको", "रुकिए", "बस", "ठहरो", "रुक जाओ", "बस बस रुको", "हम्म रुको"]
)
def test_stop_words_stop_the_reading(text):
    _, command, _ = run("फॉलो अप कल", text)
    assert command.kind is K.STOP_TTS


@pytest.mark.parametrize(
    "text",
    ["रुको हाँ", "बस हाँ सही है", "रुक", "जाओ", "रुको रुको रुको रुको रुको", "बस बीपी एक सौ तीस"],
)
def test_other_words_are_not_a_stop(text):
    _, command, _ = run("फॉलो अप कल", text)
    assert command.kind is not K.STOP_TTS
