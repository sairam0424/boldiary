from datetime import date

import pytest
from app.domain.beneficiaries import load_roster
from app.domain.confirm import AskCode, Command, CommandKind, interpret_reply
from app.domain.correct import apply_command
from app.domain.extract import extract
from app.domain.readback import (
    ASK_PHRASE,
    FIELD_LABEL_HI,
    FIXED_PHRASES,
    applied_text,
    build_readback,
    hindi_date,
    reply_speech,
)
from app.domain.schema import FIELD_NAMES, Fld
from tests.support.clock import NOW

T = date(2026, 11, 28)
ROSTER = load_roster()


def rb(text):
    return build_readback(extract(text, NOW, None, ROSTER), T).text


@pytest.mark.parametrize(
    "d,want",
    [
        (date(2026, 11, 28), "आज"),
        (date(2026, 11, 29), "कल"),
        (date(2026, 11, 30), "परसों"),
        (date(2026, 12, 2), "बुधवार, 2 दिसंबर"),
        (date(2026, 11, 27), "शुक्रवार, 27 नवंबर"),
    ],
)
def test_hindi_date(d, want):
    assert hindi_date(d, T) == want


RB = [
    (
        "लक्ष्मी देवी की आज एएनसी जाँच की बीपी एक सौ बीस बटा अस्सी वज़न चौंसठ किलो",
        "लक्ष्मी देवी, गर्भवती जाँच, आज। बीपी एक सौ बीस बटा अस्सी। वज़न चौंसठ किलो। क्या यह सही है?",
    ),
    (
        "लक्ष्मी देवी की आज एएनसी जाँच की खून आ रहा है",
        "ख़तरे का संकेत: खून बहना। लक्ष्मी देवी, गर्भवती जाँच, आज। क्या यह सही है?",
    ),
    (
        "लक्ष्मी देवी की आज एएनसी जाँच की बीपी एक सौ चालीस बटा नब्बे",
        "जाँचिए: ऊँचा बीपी। लक्ष्मी देवी, गर्भवती जाँच, आज। बीपी एक सौ चालीस बटा नब्बे। क्या यह सही है?",
    ),
    (
        "लक्ष्मी देवी की आज एएनसी जाँच की आयरन की गोलियाँ दीं पीएचसी भेजा फॉलो अप कल",
        "लक्ष्मी देवी, गर्भवती जाँच, आज। आयरन की गोलियाँ दीं। पीएचसी रेफ़र। अगली विज़िट कल। क्या यह सही है?",
    ),
]


@pytest.mark.parametrize("text,want", RB)
def test_readback(text, want):
    assert rb(text) == want


def test_applied_text():
    follow = Fld(value=date(2026, 11, 30), source_quote="परसों", origin="correction")
    assert applied_text("follow_up_date", follow, T) == "अगली विज़िट बदलकर परसों कर दिया"
    weight = Fld(value=3.0, source_quote="तीन किलो", origin="correction")
    assert applied_text("weight_kg", weight, T) == "वज़न बदलकर तीन किलो कर दिया"
    bp = extract("बीपी एक सौ तीस बटा अस्सी", NOW, "antenatal").bp
    assert applied_text("bp", bp, T) == "बीपी बदलकर एक सौ तीस बटा अस्सी कर दिया"


def test_applied_text_without_a_value_is_refused():
    with pytest.raises(ValueError, match="bp"):
        applied_text("bp", Fld(), T)


def _speech(prev, text, vt="antenatal", allow=True):
    old = extract(prev, NOW, vt, ROSTER)
    command = interpret_reply(text, old, allow_confirm=allow, roster=ROSTER)
    return reply_speech(command, apply_command(old, command), T)


def test_reply_speech_patch():
    assert _speech("फॉलो अप कल", "नहीं फॉलो अप परसों") == "अगली विज़िट बदलकर परसों कर दिया"
    assert _speech("वज़न ढाई किलो", "वज़न तीन किलो", "newborn") == "वज़न बदलकर तीन किलो कर दिया"


def test_reply_speech_patch_with_only_a_flag():
    got = _speech("वज़न ढाई किलो", "नहीं बच्चे को झटके आ रहे हैं", "newborn")
    assert got == "ख़तरे का संकेत: बच्चे को झटके।"


def test_reply_speech_patch_with_field_and_flag():
    got = _speech("बीपी एक सौ बीस बटा अस्सी", "नहीं बीपी एक सौ तीस बटा अस्सी और खून आ रहा है")
    assert got == "बीपी बदलकर एक सौ तीस बटा अस्सी कर दिया। ख़तरे का संकेत: खून बहना।"


def test_reply_speech_ask():
    assert _speech("फॉलो अप कल", "नहीं") == FIXED_PHRASES["correct.unclear"]
    assert _speech("फॉलो अप कल", "हूँ अं") == FIXED_PHRASES["prompt.repeat"]


def test_reply_speech_confirm_needs_the_required_fields():
    incomplete = extract("फॉलो अप कल", NOW, None)
    confirm = Command(kind=CommandKind.CONFIRM, text="हाँ")
    assert reply_speech(confirm, incomplete, T) == FIXED_PHRASES["field.required"]
    complete = extract("लक्ष्मी देवी की आज एएनसी जाँच की", NOW, None, ROSTER)
    assert reply_speech(confirm, complete, T) is None


def test_reply_speech_ignore_and_stop_are_silent():
    record = extract("लक्ष्मी देवी की आज एएनसी जाँच की", NOW, None, ROSTER)
    assert reply_speech(Command(kind=CommandKind.IGNORE, text="हाँ"), record, T) is None
    assert reply_speech(Command(kind=CommandKind.STOP_TTS, text="रुको"), record, T) is None


def test_fixed_phrases_are_exactly_the_eight_keys():
    assert set(FIXED_PHRASES) == {
        "correct.multi",
        "correct.unclear",
        "prompt.repeat",
        "prompt.reask_confirm",
        "prompt.button_only",
        "field.required",
        "save.done",
        "readback.question",
    }
    assert FIXED_PHRASES["correct.multi"] == "एक बार में एक ही बात बदलिए"
    assert FIXED_PHRASES["save.done"] == "सेव हो गया"
    assert FIXED_PHRASES["readback.question"] == "क्या यह सही है?"


def test_every_ask_code_has_a_phrase_that_exists():
    assert set(ASK_PHRASE) == set(AskCode)
    assert all(value in FIXED_PHRASES for value in ASK_PHRASE.values())
    assert ASK_PHRASE[AskCode.NEED_VALUE] == "field.required"
    assert ASK_PHRASE[AskCode.WHICH_FIELD] == "correct.unclear"


def test_every_record_field_has_a_hindi_label():
    assert set(FIELD_LABEL_HI) == set(FIELD_NAMES)


def test_readback_of_an_empty_record_has_only_the_default_date_and_the_question():
    assert build_readback(extract("", NOW), T).text == "आज। क्या यह सही है?"


def test_readback_vitals_and_ages():
    text = rb("लक्ष्मी देवी की आज एएनसी जाँच की तापमान छत्तीस पॉइंट आठ डिग्री हीमोग्लोबिन आठ पॉइंट पाँच")
    assert "तापमान छत्तीस पॉइंट आठ डिग्री सेल्सियस।" in text
    assert "हीमोग्लोबिन आठ पॉइंट पाँच।" in text


def test_readback_fahrenheit_and_gestation():
    text = rb("तापमान निन्यानवे पॉइंट छह डिग्री गर्भ तीस हफ्ते")
    assert "तापमान निन्यानवे पॉइंट छह फ़ारेनहाइट।" in text
    assert "गर्भ तीस हफ्ते।" in text


def test_readback_newborn_and_child_ages():
    assert "बच्चा सात दिन का।" in rb("नवजात सात दिन का वज़न ढाई किलो")
    assert "बच्चा आठ महीने का।" in build_readback(extract("टीकाकरण आठ महीने का", NOW, "child"), T).text


def test_readback_iron_not_given():
    assert "आयरन की गोलियाँ नहीं दीं।" in rb("एएनसी आयरन की गोलियाँ नहीं दीं")


def test_readback_referral_with_a_date():
    assert "सीएचसी रेफ़र, कल।" in rb("एएनसी सीएचसी भेजा कल")
