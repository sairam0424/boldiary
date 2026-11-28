from datetime import date

import pytest
from app.domain.extract import extract
from app.domain.schema import (
    BP,
    FIELD_NAMES,
    Beneficiary,
    DangerFlag,
    Fld,
    RosterEntry,
    Symptom,
    Temp,
    VisitRecord,
    VisitType,
)
from pydantic import ValidationError
from tests.support.clock import NOW


def test_speech_value_needs_a_quote():
    with pytest.raises(ValidationError):
        Fld(value=1, origin="speech")
    with pytest.raises(ValidationError):
        Fld(value=1, origin="correction")


def test_button_and_default_values_need_no_quote():
    assert Fld(value=1, origin="button").value == 1
    assert Fld(value=1, origin="default").value == 1


def test_speech_value_with_quote_and_empty_field_are_valid():
    assert Fld(value=False, source_quote="नहीं दी").value is False
    assert Fld().value is None and Fld().origin == "speech"
    assert Fld(uncertain=True, source_quote="बीपी").value is None


def test_fld_is_frozen():
    field = Fld(value=1, origin="button")
    with pytest.raises(ValidationError):
        field.value = 2


@pytest.mark.parametrize(
    "sys,dia", [(80, 120), (80, 80), (300, 80), (120, 20), (50, 40), (260, 170)]
)
def test_bp_rejects_impossible_values(sys, dia):
    with pytest.raises(ValidationError):
        BP(sys=sys, dia=dia)


def test_bp_accepts_a_normal_reading():
    assert BP(sys=120, dia=80).dia == 80


def test_temp_unit_is_c_or_f():
    assert Temp(value=36.8, unit="C").unit == "C"
    with pytest.raises(ValidationError):
        Temp(value=36.8, unit="K")


def test_record_is_frozen_and_copies_leave_the_original_alone():
    record = extract("बीपी एक सौ बीस बटा अस्सी", NOW, "antenatal")
    with pytest.raises(ValidationError):
        record.bp = Fld(value=BP(sys=110, dia=70), origin="button")
    changed = record.model_copy(update={"bp": Fld(value=BP(sys=110, dia=70), origin="button")})
    assert record.bp.value == BP(sys=120, dia=80)
    assert changed.bp.value == BP(sys=110, dia=70)


def test_symptoms_and_flags_are_tuples():
    record = extract("खून आ रहा है", NOW, "antenatal")
    assert isinstance(record.symptoms, tuple) and isinstance(record.danger_signs, tuple)
    assert all(isinstance(flag.sources, tuple) for flag in record.danger_signs)


def test_json_round_trip_is_equal():
    record = extract("बीपी एक सौ चालीस बटा नब्बे खून आ रहा है फॉलो अप कल", NOW, "antenatal")
    assert VisitRecord.model_validate_json(record.model_dump_json()) == record


def test_empty_record_is_empty_and_has_no_flags():
    record = extract("", NOW)
    assert record.is_empty and not record.has_danger and not record.has_check
    assert record.red_codes == ()


def test_a_default_visit_date_alone_does_not_make_a_record_non_empty():
    assert extract("", NOW).visit_date.origin == "default"
    assert extract("", NOW).is_empty


def test_any_value_symptom_or_flag_makes_a_record_non_empty():
    assert not extract("बीपी एक सौ बीस बटा अस्सी", NOW).is_empty
    assert not extract("खून आ रहा है", NOW, "antenatal").is_empty


def test_red_and_check_flags_are_told_apart():
    red = extract("खून आ रहा है", NOW, "antenatal")
    assert red.has_danger and red.red_codes == ("ANC_BLEEDING",)
    check = extract("बीपी एक सौ चालीस बटा नब्बे", NOW, "antenatal")
    assert check.has_check and not check.has_danger and check.red_codes == ()


def test_field_names_are_the_fld_fields_in_declaration_order():
    assert FIELD_NAMES == (
        "visit_type",
        "beneficiary",
        "visit_date",
        "bp",
        "weight_kg",
        "temperature",
        "hb_g_dl",
        "gestation_weeks",
        "baby_age_days",
        "child_age_months",
        "ifa_given",
        "referral_to",
        "referral_date",
        "follow_up_date",
    )
    assert all(name in VisitRecord.model_fields for name in FIELD_NAMES)


def test_roster_entry_is_frozen_and_due_days_default_to_none():
    entry = RosterEntry(
        id="B03",
        name_hi="लेखा देवी",
        name_en="Lekha Devi",
        husband="सुरेश",
        village="ढाणी",
        visit_type="antenatal",
    )
    assert entry.due_days is None and entry.visit_type is VisitType.antenatal
    with pytest.raises(ValidationError):
        entry.id = "B04"


def test_small_models_round_trip():
    flag = DangerFlag(code="ANC_BLEEDING", level="red", source_quote="खून आ", sources=("S1",))
    assert DangerFlag.model_validate_json(flag.model_dump_json()) == flag
    symptom = Symptom(id="fever", negated=False, uncertain=False, source_quote="बुखार")
    assert Symptom.model_validate_json(symptom.model_dump_json()) == symptom
    assert Beneficiary(id="B03", name="लेखा देवी", score=1.0).score == 1.0
    assert Fld(value=date(2026, 12, 1), origin="default").value == date(2026, 12, 1)
