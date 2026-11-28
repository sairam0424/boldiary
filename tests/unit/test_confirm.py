from datetime import date

import pytest
from pydantic import ValidationError
from app.domain.beneficiaries import load_roster
from app.domain.confirm import (
    AWAIT_STATE,
    AskCode,
    Command,
    CommandKind,
    allows_confirm,
    interpret_reply,
)
from app.domain.extract import extract
from app.domain.normalize import WordConf
from app.domain.schema import BP
from tests.support.clock import NOW

K = CommandKind


def reply(text, prev="फॉलो अप कल", vt="antenatal", allow=True, conf=None, roster=()):
    record = extract(prev, NOW, vt, roster)
    return interpret_reply(text, record, allow_confirm=allow, word_conf=conf, roster=roster)


ROWS = [  # reply, prev, vt, kind, ask, changed
    (
        "नहीं फॉलो अप परसों",
        "फॉलो अप कल",
        "antenatal",
        K.PATCH,
        None,
        {"follow_up_date": date(2026, 11, 30)},
    ),
    (
        "नहीं बीपी एक सौ तीस बटा अस्सी",
        "बीपी एक सौ बीस बटा अस्सी",
        "antenatal",
        K.PATCH,
        None,
        {"bp": BP(sys=130, dia=80)},
    ),
    (
        "वज़न तीन किलो",
        "वज़न ढाई किलो",
        "newborn",
        K.PATCH,
        None,
        {"weight_kg": 3.0},
    ),  # no leading नहीं needed
    (
        "हाँ बीपी एक सौ तीस बटा अस्सी",
        "बीपी एक सौ बीस बटा अस्सी",
        "antenatal",
        K.PATCH,
        None,
        {"bp": BP(sys=130, dia=80)},
    ),
    ("नहीं", "फॉलो अप कल", "antenatal", K.ASK, AskCode.WHICH_FIELD, {}),
    ("एक सौ चालीस", "फॉलो अप कल", "antenatal", K.ASK, AskCode.WHICH_FIELD, {}),
    ("नहीं नहीं सब ठीक है", "फॉलो अप कल", "antenatal", K.ASK, AskCode.WHICH_FIELD, {}),
    (
        "हाँ हाँ हाँ हाँ हाँ",
        "फॉलो अप कल",
        "antenatal",
        K.ASK,
        AskCode.WHICH_FIELD,
        {},
    ),  # 5 tokens is not a confirm
    (
        "नहीं बीपी एक सौ तीस और फॉलो अप कल",
        "फॉलो अप कल",
        "antenatal",
        K.ASK,
        AskCode.ONE_AT_A_TIME,
        {},
    ),
    (
        "बीपी गलत है",
        "बीपी एक सौ बीस बटा अस्सी",
        "antenatal",
        K.ASK,
        AskCode.NEED_VALUE,
        {},
    ),
    ("हूँ अं", "फॉलो अप कल", "antenatal", K.ASK, AskCode.REPEAT, {}),
    ("रुको", "फॉलो अप कल", "antenatal", K.STOP_TTS, None, {}),
] + [
    (t, "फॉलो अप कल", "antenatal", K.CONFIRM, None, {})
    for t in ("हाँ सही है", "जी", "ठीक है", "haan", "जी हाँ", "बिल्कुल", "yes", "ok")
]


@pytest.mark.parametrize("text,prev,vt,kind,ask,changed", ROWS)
def test_reply(text, prev, vt, kind, ask, changed):
    c = reply(text, prev, vt)
    assert (c.kind, c.ask, c.changed) == (kind, ask, changed)


def test_need_value_names_the_field():
    assert reply("बीपी गलत है", "बीपी एक सौ बीस बटा अस्सी").field == "bp"


def test_low_confidence_reasks():
    assert reply("हाँ", conf=[WordConf("हाँ", 0.31)]).ask is AskCode.REASK


def test_low_confidence_is_ignored_unless_awaiting():
    assert reply("हाँ", allow=False, conf=[WordConf("हाँ", 0.31)]).kind is K.IGNORE


def test_confident_confirm_passes():
    assert reply("हाँ", conf=[WordConf("हाँ", 0.9)]).kind is K.CONFIRM


def test_confirm_ignored_unless_awaiting():
    assert reply("हाँ", allow=False).kind is K.IGNORE


def test_allows_confirm():
    assert AWAIT_STATE == "awaiting-confirm"
    assert allows_confirm("awaiting-confirm") and not allows_confirm("readback")


def test_reply_adds_a_flag_without_a_field():
    c = reply("नहीं बच्चे को झटके आ रहे हैं", "वज़न ढाई किलो", "newborn")
    assert c.kind is K.PATCH and c.changed == {}
    assert [f.code for f in c.added_flags] == ["NB_CONVULSION"]


def test_reply_with_field_and_flag():
    c = reply(
        "नहीं बीपी एक सौ तीस बटा अस्सी और खून आ रहा है",
        "बीपी एक सौ बीस बटा अस्सी",
    )
    assert set(c.changed) == {"bp"}
    assert [f.code for f in c.added_flags] == ["ANC_BLEEDING"]


def test_half_a_blood_pressure_with_a_flag_asks_for_the_value_and_keeps_the_flag():
    c = reply("नहीं बीपी एक सौ तीस और खून आ रहा है", "बीपी एक सौ बीस बटा अस्सी")
    assert (c.kind, c.ask, c.field) == (K.ASK, AskCode.NEED_VALUE, "bp")
    assert [f.code for f in c.added_flags] == ["ANC_BLEEDING"]


def test_a_flag_already_in_the_record_is_not_added_again():
    c = reply("नहीं खून आ रहा है", "खून आ रहा है")
    assert (c.kind, c.ask, c.added_flags) == (K.ASK, AskCode.WHICH_FIELD, ())


def test_a_negated_sign_adds_nothing():
    c = reply("नहीं बुखार नहीं है", "बीपी एक सौ बीस बटा अस्सी")
    assert c.added_flags == ()


def test_command_text_is_the_normalised_reply():
    assert reply("  हाँ   सही है ").text == "हाँ सही है"
    assert reply("नहीं फॉलो अप परसों").text == "नहीं फॉलो अप परसों"


def test_command_is_frozen():
    c = reply("हाँ")
    with pytest.raises(ValidationError):
        c.kind = K.PATCH
    assert isinstance(c, Command)


def test_ask_codes_and_kinds_are_the_contract_strings():
    assert {a.value for a in AskCode} == {
        "which_field",
        "one_at_a_time",
        "need_value",
        "repeat",
        "reask",
    }
    assert {k.value for k in CommandKind} == {"confirm", "patch", "ask", "ignore", "stop_tts"}


def test_name_is_corrected_with_the_roster():
    roster = load_roster()
    c = reply("नहीं लक्ष्मी देवी", "सुनीता देवी", roster=roster)
    assert c.kind is K.PATCH and set(c.changed) == {"beneficiary"}


def test_referral_place_and_date_count_as_one_field():
    c = reply("नहीं सीएचसी भेजा कल", "पीएचसी भेजा", "antenatal")
    assert c.kind is K.PATCH
    assert c.changed["referral_to"] == "CHC"
    assert c.changed["referral_date"] == date(2026, 11, 29)


def test_two_different_fields_ask_one_at_a_time():
    c = reply("वज़न तीन किलो बीपी एक सौ तीस बटा अस्सी", "वज़न ढाई किलो", "antenatal")
    assert (c.kind, c.ask) == (K.ASK, AskCode.ONE_AT_A_TIME)


def test_fillers_inside_a_confirm_are_dropped():
    assert reply("हम्म हाँ").kind is K.CONFIRM


def test_empty_reply_asks_to_repeat():
    c = reply("")
    assert (c.kind, c.ask) == (K.ASK, AskCode.REPEAT)


def test_a_leading_wrong_marker_is_dropped():
    c = reply("गलत वज़न तीन किलो", "वज़न ढाई किलो", "newborn")
    assert c.kind is K.PATCH and c.changed == {"weight_kg": 3.0}


def test_patch_values_are_spoken_with_their_words():
    c = reply("नहीं बीपी एक सौ तीस बटा अस्सी", "बीपी एक सौ बीस बटा अस्सी")
    assert c.patch["bp"].source_quote == "एक सौ तीस बटा अस्सी"
