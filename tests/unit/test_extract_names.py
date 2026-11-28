from app.domain.beneficiaries import load_roster
from app.domain.extract import extract, verify_quotes
from app.domain.schema import BP, VisitType
from tests.support.clock import NOW

ROSTER = load_roster()

SITA_BP = "सीता देवी का बीपी एक सौ दस बटा सत्तर"


def ex(text, vt=None, **kw):
    return extract(text, NOW, vt, roster=ROSTER, **kw)


def test_a_spoken_full_name_fills_the_beneficiary():
    record = ex(SITA_BP, "antenatal")
    person = record.beneficiary
    assert person.value is not None and person.value.id == "B01"
    assert person.value.name == "सीता देवी"
    assert person.value.score == 1.0
    assert person.source_quote == "सीता देवी"
    assert person.origin == "speech"
    assert not person.uncertain
    assert record.bp.value == BP(sys=110, dia=70)


def test_the_quote_is_a_piece_of_the_transcript():
    record = ex(SITA_BP, "antenatal")
    assert record.beneficiary.source_quote in record.transcript
    assert verify_quotes(record) == []


def test_an_unknown_name_leaves_the_beneficiary_empty():
    record = ex("लिखा देवी का बीपी एक सौ बीस बटा अस्सी", "antenatal")
    assert record.beneficiary.value is None
    assert record.beneficiary.source_quote is None
    assert record.bp.value == BP(sys=120, dia=80)


def test_a_surname_alone_is_not_enough():
    assert ex("सीता का बीपी एक सौ बीस बटा अस्सी", "antenatal").beneficiary.value is None


def test_two_names_in_one_report_leave_the_beneficiary_empty():
    record = ex("सीता देवी और गीता देवी का वज़न", "antenatal")
    assert record.beneficiary.value is None


def test_no_roster_leaves_the_beneficiary_empty():
    record = extract(SITA_BP, NOW, "antenatal")
    assert record.beneficiary.value is None


def test_the_household_card_wins_over_the_spoken_name():
    record = ex(SITA_BP, "antenatal", selected_id="B03")
    person = record.beneficiary
    assert person.value is not None and person.value.id == "B03"
    assert person.origin == "button"
    assert person.source_quote is None


def test_an_unknown_card_id_is_not_replaced_by_the_spoken_name():
    assert ex(SITA_BP, "antenatal", selected_id="B99").beneficiary.value is None


def test_an_accepted_name_sets_the_default_visit_type():
    record = ex("लक्ष्मी देवी का बीपी एक सौ बीस बटा अस्सी")
    assert record.beneficiary.value.id == "B16"
    assert record.visit_type.value is VisitType.antenatal
    assert record.visit_type.origin == "default"
    assert record.visit_type.source_quote is None


def test_a_newborn_household_sets_newborn_and_reads_a_baby_weight():
    record = ex("सीता कुमारी का वज़न ढाई किलो")
    assert record.beneficiary.value.id == "B15"
    assert record.visit_type.value is VisitType.newborn
    assert record.weight_kg.value == 2.5


def test_an_explicit_visit_type_wins_over_the_roster_default():
    record = ex("लक्ष्मी देवी का बीपी एक सौ बीस बटा अस्सी", "child")
    assert record.beneficiary.value.id == "B16"
    assert record.visit_type.value is VisitType.child
    assert record.visit_type.origin == "button"


def test_a_spoken_visit_type_wins_over_the_roster_default():
    record = ex("रेखा देवी एएनसी विजिट")
    assert record.beneficiary.value.id == "B04"
    assert record.visit_type.value is VisitType.antenatal
    assert record.visit_type.origin == "speech"


def test_no_name_and_no_type_leaves_the_visit_type_empty():
    assert ex("बीपी एक सौ बीस बटा अस्सी").visit_type.value is None


def test_the_household_card_sets_the_default_visit_type_as_before():
    record = ex("बीपी एक सौ बीस बटा अस्सी", selected_id="B04")
    assert record.visit_type.value is VisitType.newborn
    assert record.visit_type.origin == "default"


def test_a_high_blood_pressure_is_still_flagged_next_to_a_spoken_name():
    record = ex("सीता देवी का बीपी एक सौ साठ बटा एक सौ दस", "antenatal")
    assert record.beneficiary.value.id == "B01"
    assert record.bp.value == BP(sys=160, dia=110)
    assert [flag.code for flag in record.danger_signs] == ["ANC_HIGH_BP"]
    assert record.has_check
