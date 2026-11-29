"""N-best alternatives of a turn: a sign heard only in an alternative is a yellow check.

The rules under test (`app/domain/alternatives.py`): the record, the transcript and every flag of
the top text never change; a sign found only in an alternative is added as a yellow check with the
reason `alternative_hearing`, never red, even when the alternative reads it as red; a sign the top
text flagged keeps its level; a denial stays a denial in the alternative that has it; nothing is
removed or lowered; and the alternatives are read with the visit-type scoping of the top text."""

from __future__ import annotations

from datetime import date
from typing import get_args

import pytest
from app.domain.alternatives import (
    ALTERNATIVE_HEARING,
    MAX_ALTERNATIVES,
    add_alternative_checks,
    add_alternative_checks_to_reply,
)
from app.domain.beneficiaries import load_roster
from app.domain.confirm import CommandKind, interpret_reply
from app.domain.correct import apply_command
from app.domain.danger import Reason
from app.domain.extract import extract
from app.domain.readback import build_readback, reply_speech
from app.domain.schema import FIELD_NAMES, VisitRecord
from tests.support.clock import NOW

ROSTER = load_roster()
TODAY = date(2026, 11, 28)
RED_LEAD = "ख़तरे का संकेत"
CHECK_LEAD = "जाँचिए"
BP_NORMAL = "सीता कुमारी का बीपी एक सौ बीस बटा अस्सी है"
BLEEDING = "खून आ रहा है"
BLEEDING_ALT = "खून आ रहा"
FEVER = "बुखार है"
NO_FEVER = "बुखार नहीं है"


def top_record(
    text: str = BP_NORMAL, visit_type: str | None = "antenatal", **kwargs
) -> VisitRecord:
    return extract(text, NOW, visit_type, ROSTER, **kwargs)


def with_alts(record: VisitRecord, alternatives, visit_type: str | None = "antenatal", **kwargs):
    return add_alternative_checks(
        record, alternatives, NOW, visit_type=visit_type, roster=ROSTER, **kwargs
    )


def levels(record: VisitRecord) -> dict[str, str]:
    return {flag.code: flag.level for flag in record.danger_signs}


def codes(record: VisitRecord) -> list[str]:
    return [flag.code for flag in record.danger_signs]


# --- the new reason ----------------------------------------------------------------------------


def test_alternative_hearing_is_one_of_the_check_reasons() -> None:
    assert ALTERNATIVE_HEARING == "alternative_hearing"
    assert ALTERNATIVE_HEARING in get_args(Reason)
    assert MAX_ALTERNATIVES == 4


# --- a sign heard only in an alternative -------------------------------------------------------


def test_a_sign_only_an_alternative_heard_is_added_as_a_yellow_check() -> None:
    record = top_record()
    result = with_alts(record, [BP_NORMAL, BLEEDING])
    assert levels(result) == {"ANC_BLEEDING": "check"}
    added = result.danger_signs[0]
    assert added.source_quote == "खून आ"
    assert added.sources == extract(BLEEDING, NOW, "antenatal").danger_signs[0].sources


def test_an_alternative_sign_is_never_red_even_when_the_alternative_reads_it_red() -> None:
    assert levels(extract(BLEEDING, NOW, "antenatal")) == {"ANC_BLEEDING": "red"}
    result = with_alts(top_record(), [BLEEDING])
    assert levels(result) == {"ANC_BLEEDING": "check"}
    assert result.red_codes == () and result.has_check and not result.has_danger


def test_everything_but_the_flags_comes_from_the_top_text_only() -> None:
    record = top_record(BP_NORMAL + ", फॉलो अप कल")
    result = with_alts(record, ["सीता कुमारी का बीपी एक सौ साठ बटा सौ है, " + BLEEDING])
    assert result.transcript == record.transcript
    assert result.symptoms == record.symptoms
    for name in FIELD_NAMES:
        assert getattr(result, name) == getattr(record, name), name
    assert result.bp.value is not None and (result.bp.value.sys, result.bp.value.dia) == (120, 80)
    assert levels(result) == {"ANC_BLEEDING": "check"}


def test_the_blood_pressure_check_is_never_taken_from_an_alternative() -> None:
    high = "सीता कुमारी का बीपी एक सौ साठ बटा एक सौ दस है"
    assert "ANC_HIGH_BP" in levels(extract(high, NOW, "antenatal"))
    result = with_alts(top_record(), [high])
    assert result.danger_signs == ()


def test_empty_alternatives_change_nothing() -> None:
    record = top_record(BP_NORMAL + ", " + BLEEDING)
    assert with_alts(record, []) is record
    assert with_alts(record, ()) is record
    assert with_alts(record, ["", "   "]) is record


def test_an_alternative_equal_to_the_top_text_changes_nothing() -> None:
    record = top_record(BP_NORMAL)
    assert with_alts(record, [BP_NORMAL, BP_NORMAL]) is record


# --- what the top text flagged stays as it is --------------------------------------------------


def test_a_sign_the_top_text_flagged_red_keeps_its_level_and_is_not_added_again() -> None:
    record = top_record(BLEEDING)
    assert levels(record) == {"ANC_BLEEDING": "red"}
    result = with_alts(record, [BLEEDING_ALT, "खून आ रहा था"])
    assert result.danger_signs == record.danger_signs


def test_a_check_of_the_top_text_is_not_raised_by_an_alternative_that_reads_it_red() -> None:
    record = top_record("कल बुखार था")
    assert levels(record) == {"ANC_FEVER": "check"}
    result = with_alts(record, [FEVER])
    assert result.danger_signs == record.danger_signs


def test_new_checks_come_after_the_flags_of_the_top_text_which_are_untouched() -> None:
    record = top_record(BLEEDING)
    result = with_alts(record, ["खून आ रहा है और कल बुखार था"])
    assert result.danger_signs[0] == record.danger_signs[0]
    assert levels(result) == {"ANC_BLEEDING": "red", "ANC_FEVER": "check"}
    assert codes(result) == ["ANC_BLEEDING", "ANC_FEVER"]


# --- a denial stays a denial -------------------------------------------------------------------


def test_a_denial_of_the_top_text_stays_a_denial_in_an_alternative_that_keeps_it() -> None:
    record = top_record(BP_NORMAL + ", " + NO_FEVER)
    assert record.danger_signs == ()
    result = with_alts(record, [NO_FEVER + " जी", BP_NORMAL + ", " + NO_FEVER])
    assert result.danger_signs == ()


def test_an_alternative_that_drops_the_negation_is_a_yellow_check_never_red() -> None:
    record = top_record(NO_FEVER)
    result = with_alts(record, [FEVER])
    assert levels(result) == {"ANC_FEVER": "check"}


def test_an_alternative_that_denies_a_sign_adds_nothing_when_the_top_text_never_said_it() -> None:
    assert with_alts(top_record(), ["बीपी ठीक है, " + NO_FEVER]).danger_signs == ()


# --- several alternatives ----------------------------------------------------------------------


def test_one_check_per_code_in_the_order_the_alternatives_heard_them() -> None:
    record = top_record()
    alts = [BLEEDING, FEVER, BLEEDING_ALT, "बुखार है और खून आ रहा है"]
    result = with_alts(record, alts)
    assert codes(result) == ["ANC_BLEEDING", "ANC_FEVER"]
    assert with_alts(record, alts) == result  # the same inputs give the same flags
    assert codes(with_alts(record, [FEVER, BLEEDING])) == ["ANC_FEVER", "ANC_BLEEDING"]


def test_repeated_alternatives_count_once() -> None:
    result = with_alts(top_record(), [BLEEDING, BLEEDING, BLEEDING])
    assert codes(result) == ["ANC_BLEEDING"]


def test_only_the_first_four_alternatives_are_read() -> None:
    quiet = ["बीपी ठीक है"] * 4
    assert with_alts(top_record(), [*quiet, BLEEDING]).danger_signs == ()
    assert codes(with_alts(top_record(), [*quiet[:3], BLEEDING])) == ["ANC_BLEEDING"]


# --- the visit-type scoping of the top text ----------------------------------------------------


def test_the_alternatives_are_read_with_the_visit_type_of_the_top_text() -> None:
    child = top_record("बीपी ठीक है", "child")
    assert with_alts(child, [BLEEDING], "child").danger_signs == ()
    newborn = top_record("बीपी ठीक है", "newborn")
    assert levels(with_alts(newborn, [BLEEDING], "newborn")) == {"PNC_HEAVY_BLEEDING": "check"}
    antenatal = top_record("बीपी ठीक है", "antenatal")
    assert levels(with_alts(antenatal, [BLEEDING], "antenatal")) == {"ANC_BLEEDING": "check"}


def test_without_a_visit_type_every_sign_of_the_alternative_is_a_check() -> None:
    result = with_alts(top_record("बीपी ठीक है", None), [BLEEDING], None)
    assert levels(result) == {"ANC_BLEEDING": "check", "PNC_HEAVY_BLEEDING": "check"}


def test_a_household_card_scopes_the_alternatives_like_the_top_text() -> None:
    newborn_card = top_record("बीपी ठीक है", None, selected_id="B04")
    result = with_alts(newborn_card, [FEVER], None, selected_id="B04")
    assert levels(result) == {"NB_COLD_OR_FEVER": "check"}
    antenatal_card = top_record("बीपी ठीक है", None, selected_id="B01")
    result = with_alts(antenatal_card, [FEVER], None, selected_id="B01")
    assert levels(result) == {"ANC_FEVER": "check"}


def test_a_sign_of_another_visit_type_stays_a_check_with_the_same_wording_rules() -> None:
    text = "बच्चे की नाभि से मवाद निकल रहा है"
    heard_in_antenatal = extract(text, NOW, "antenatal").danger_signs
    result = with_alts(top_record(), [text])
    assert [(f.code, f.level) for f in heard_in_antenatal] == [("NB_CORD_PUS", "check")]
    assert levels(result) == {"NB_CORD_PUS": "check"}


def test_the_alternative_is_read_exactly_as_the_extractor_reads_a_text() -> None:
    for alt in (BLEEDING, FEVER, "कल खून आया", "बच्चे को झटके आ रहे हैं"):
        direct = {f.code for f in extract(alt, NOW, "antenatal", ROSTER).danger_signs}
        added = {f.code for f in with_alts(top_record(), [alt]).danger_signs}
        assert added == direct - {"ANC_HIGH_BP"}, alt


# --- the read-back says it like any other check ------------------------------------------------


def test_the_read_back_speaks_an_alternative_check_like_every_other_check() -> None:
    result = with_alts(top_record(), [BLEEDING])
    spoken = build_readback(result, TODAY).text
    assert spoken.startswith(f"{CHECK_LEAD}:")
    assert RED_LEAD not in spoken
    assert build_readback(top_record(), TODAY).text != spoken


# --- the reply route's reading -----------------------------------------------------------------


def reply_with(record: VisitRecord, text: str, alternatives, allow_confirm: bool = True):
    command = interpret_reply(text, record, allow_confirm=allow_confirm, roster=ROSTER)
    return command, add_alternative_checks_to_reply(command, record, alternatives, roster=ROSTER)


def test_a_reply_alternative_adds_a_yellow_check_to_the_command_the_record_and_the_speech() -> None:
    record = top_record()
    command, widened = reply_with(record, "नहीं फॉलो अप परसों", [f"नहीं फॉलो अप परसों {BLEEDING}"])
    assert command.kind is CommandKind.PATCH and set(command.patch) == {"follow_up_date"}
    assert widened.patch == command.patch and widened.text == command.text
    assert [(f.code, f.level) for f in widened.added_flags] == [("ANC_BLEEDING", "check")]
    new = apply_command(record, widened)
    assert levels(new) == {"ANC_BLEEDING": "check"}
    assert new.transcript == f"{record.transcript}\n{command.text}"
    spoken = reply_speech(widened, new, TODAY)
    assert spoken is not None and f"{CHECK_LEAD}:" in spoken and RED_LEAD not in spoken


def test_a_reply_without_alternatives_is_the_same_command() -> None:
    record = top_record()
    command, widened = reply_with(record, "नहीं फॉलो अप परसों", [])
    assert widened is command


def test_a_reply_alternative_never_adds_a_sign_the_record_has_already() -> None:
    record = top_record(BLEEDING)
    command, widened = reply_with(record, "नहीं फॉलो अप परसों", [BLEEDING, FEVER])
    assert [f.code for f in widened.added_flags] == ["ANC_FEVER"]
    assert levels(apply_command(record, widened)) == {"ANC_BLEEDING": "red", "ANC_FEVER": "check"}


def test_a_reply_alternative_never_adds_a_sign_the_top_reply_heard() -> None:
    record = top_record()
    command, widened = reply_with(record, BLEEDING, [BLEEDING_ALT])
    assert [(f.code, f.level) for f in command.added_flags] == [("ANC_BLEEDING", "red")]
    assert widened is command


def test_a_denial_in_a_reply_alternative_adds_nothing() -> None:
    command, widened = reply_with(top_record(), "नहीं फॉलो अप परसों", [NO_FEVER])
    assert widened.added_flags == ()


def test_a_confirm_a_stop_and_an_ignored_reply_are_left_as_they_are() -> None:
    record = top_record()
    yes, widened_yes = reply_with(record, "हाँ", [BLEEDING])
    assert yes.kind is CommandKind.CONFIRM and widened_yes is yes
    stop, widened_stop = reply_with(record, "रुको", [BLEEDING])
    assert stop.kind is CommandKind.STOP_TTS and widened_stop is stop
    ignored, widened_ignored = reply_with(record, "हाँ", [BLEEDING], allow_confirm=False)
    assert ignored.kind is CommandKind.IGNORE and widened_ignored is ignored


def test_a_reply_alternative_is_read_with_the_visit_type_of_the_record() -> None:
    child = top_record("बीपी ठीक है", "child")
    command, widened = reply_with(child, "नहीं फॉलो अप परसों", [BLEEDING])
    assert widened.added_flags == ()
    antenatal = top_record("बीपी ठीक है", "antenatal")
    command, widened = reply_with(antenatal, "नहीं फॉलो अप परसों", [BLEEDING])
    assert [f.code for f in widened.added_flags] == ["ANC_BLEEDING"]


@pytest.mark.parametrize("alternative", [BLEEDING, "नहीं " + BLEEDING, "हाँ " + BLEEDING])
def test_a_reply_alternative_is_never_red(alternative: str) -> None:
    command, widened = reply_with(top_record(), "नहीं फॉलो अप परसों", [alternative])
    assert {f.level for f in widened.added_flags} <= {"check"}
