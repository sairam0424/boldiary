import pytest
from app.domain.beneficiaries import load_roster
from app.domain.confirm import AskCode, Command, CommandKind, interpret_reply
from app.domain.correct import apply_command, missing_required
from app.domain.extract import extract, verify_quotes
from app.domain.schema import FIELD_NAMES, BP, Beneficiary, Fld, VisitType
from tests.support.clock import NOW

ROSTER = load_roster()


def run(prev, text, vt="antenatal", allow=True):
    old = extract(prev, NOW, vt, ROSTER)
    command = interpret_reply(text, old, allow_confirm=allow, roster=ROSTER)
    return old, command, apply_command(old, command)


CASES = [
    ("फॉलो अप कल", "नहीं फॉलो अप परसों", "antenatal"),
    ("बीपी एक सौ बीस बटा अस्सी वज़न चौंसठ किलो", "वज़न पैंसठ किलो", "antenatal"),
    ("बीपी एक सौ बीस बटा अस्सी वज़न चौंसठ किलो", "नहीं बीपी एक सौ तीस बटा अस्सी", "antenatal"),
    ("आयरन की गोलियाँ दीं पीएचसी भेजा", "नहीं सीएचसी भेजा कल", "antenatal"),
    ("वज़न ढाई किलो", "नहीं बच्चे को झटके आ रहे हैं", "newborn"),
    ("बीपी एक सौ बीस बटा अस्सी खून आ रहा है", "नहीं बीपी एक सौ तीस बटा अस्सी", "antenatal"),
    ("वज़न ढाई किलो", "वज़न तीन किलो बीपी एक सौ तीस बटा अस्सी", "antenatal"),
]


@pytest.mark.parametrize("prev,text,vt", CASES)
def test_only_the_named_fields_change(prev, text, vt):
    old, command, new = run(prev, text, vt)
    for name in FIELD_NAMES:
        if name in command.patch:
            assert getattr(new, name).origin == "correction"
        else:
            assert getattr(new, name) == getattr(old, name)
    assert {f.code for f in old.danger_signs} - {"ANC_HIGH_BP"} <= {
        f.code for f in new.danger_signs
    }
    assert verify_quotes(new) == []
    if command.kind is CommandKind.PATCH or command.added_flags:
        assert new.transcript == old.transcript + "\n" + command.text
        assert new.transcript.endswith(command.text)


def test_patched_value_is_the_spoken_one():
    _, command, new = run("बीपी एक सौ बीस बटा अस्सी", "नहीं बीपी एक सौ तीस बटा अस्सी")
    assert new.bp.value == BP(sys=130, dia=80)
    assert new.bp.source_quote == "एक सौ तीस बटा अस्सी"
    assert command.kind is CommandKind.PATCH


def test_old_record_is_not_mutated():
    old, _, new = run("वज़न ढाई किलो", "वज़न तीन किलो", "newborn")
    assert old.weight_kg.value == 2.5 and new.weight_kg.value == 3.0
    assert old is not new


def test_ask_with_an_added_flag_still_unions_it():
    old, command, new = run("वज़न ढाई किलो", "नहीं खून आ रहा है और बीपी गलत है", "antenatal")
    assert command.kind is CommandKind.ASK
    assert [f.code for f in command.added_flags] == ["ANC_BLEEDING"]
    assert "ANC_BLEEDING" in {f.code for f in new.danger_signs}
    assert {f.code for f in old.danger_signs} <= {f.code for f in new.danger_signs}
    assert verify_quotes(new) == []


def test_ask_without_flags_changes_nothing():
    old, command, new = run("वज़न ढाई किलो", "नहीं", "newborn")
    assert command.kind is CommandKind.ASK and new is old


@pytest.mark.parametrize("text", ["हाँ", "रुको"])
def test_confirm_and_stop_change_nothing(text):
    old, _, new = run("वज़न ढाई किलो", text, "newborn")
    assert new is old


def test_ignored_confirm_changes_nothing():
    old, command, new = run("वज़न ढाई किलो", "हाँ", "newborn", allow=False)
    assert command.kind is CommandKind.IGNORE and new is old


def test_bp_correction_drops_only_the_rule_derived_flag():
    old, _, new = run(
        "बीपी एक सौ पचास बटा सौ खून आ रहा है",
        "नहीं बीपी एक सौ बीस बटा अस्सी",
    )
    assert {f.code for f in old.danger_signs} == {"ANC_HIGH_BP", "ANC_BLEEDING"}
    assert {f.code for f in new.danger_signs} == {"ANC_BLEEDING"}


def test_bp_correction_to_a_high_value_adds_the_check_flag():
    old, _, new = run("बीपी एक सौ बीस बटा अस्सी", "नहीं बीपी एक सौ पचास बटा सौ")
    assert old.danger_signs == ()
    assert [(f.code, f.level) for f in new.danger_signs] == [("ANC_HIGH_BP", "check")]
    assert new.danger_signs[0].source_quote == "एक सौ पचास बटा सौ"


def test_a_spoken_red_flag_upgrades_a_check_flag_of_the_same_code():
    old = extract("बीपी एक सौ पचास बटा सौ", NOW, "antenatal")
    red = old.danger_signs[0].model_copy(update={"level": "red"})
    command = Command(kind=CommandKind.ASK, ask=AskCode.WHICH_FIELD, added_flags=(red,), text="x")
    new = apply_command(old, command)
    assert [f.level for f in new.danger_signs] == ["red"]


def test_patch_for_a_non_field_is_refused():
    old = extract("वज़न ढाई किलो", NOW, "newborn")
    bad = Command(
        kind=CommandKind.PATCH,
        patch={"transcript": Fld(value=1.0, source_quote="x", origin="correction")},
        text="x",
    )
    with pytest.raises(ValueError, match="transcript"):
        apply_command(old, bad)


def test_missing_required():
    record = extract("", NOW)
    assert missing_required(record) == ("beneficiary", "visit_type")
    with_type = record.model_copy(
        update={"visit_type": Fld(value=VisitType.newborn, origin="button")}
    )
    assert missing_required(with_type) == ("beneficiary",)
    person = Fld(value=Beneficiary(id="B01", name="x", score=1.0), origin="button")
    both = with_type.model_copy(update={"beneficiary": person})
    assert missing_required(both) == ()


def test_missing_required_is_empty_for_a_full_extract():
    record = extract("लक्ष्मी देवी की आज एएनसी जाँच की", NOW, None, ROSTER)
    assert missing_required(record) == ()
