"""The negative controls of the number and date grid, and the family registry and sampler."""

from datetime import date

import pytest
from scripts.evalkit.numbers_controls import control_cases
from scripts.evalkit.numbers_grid import FAMILIES, NOT_COVERED, Case, positive_cases, sample

# --- negative controls -------------------------------------------------------------------------


@pytest.mark.parametrize("family", FAMILIES)
def test_every_family_has_digit_free_correct_null_controls_of_each_class(family):
    cases = control_cases(family)
    classes = {c.variant for c in cases}
    assert {"children", "phone", "day-of-month"} <= classes
    assert all(c.control and c.expected is None and c.family == family for c in cases)
    assert all(c.text and not any("0" <= ch <= "9" for ch in c.text) for c in cases)
    assert control_cases(family) == cases  # deterministic
    assert len({c.text for c in cases}) == len(cases)


def test_the_generic_control_classes_have_the_stated_sizes():
    cases = control_cases("weight")
    count = {name: sum(c.variant == name for c in cases) for name in {c.variant for c in cases}}
    assert count == {"children": 9, "phone": 100, "day-of-month": 31}
    phone = [c for c in cases if c.variant == "phone"]
    assert all(len(c.text.split()) == 2 + 10 for c in phone)  # "फोन नंबर" and ten digit words
    assert _find_text(cases, "children", "घर में तीन बच्चे हैं")


def _find_text(cases: list[Case], variant: str, text: str) -> Case:
    matches = [c for c in cases if c.variant == variant and c.text == text]
    assert len(matches) == 1
    return matches[0]


def test_family_specific_controls_follow_the_golden_near_misses():
    assert _find_text(control_cases("hb"), "day-of-month", "हीमोग्लोबिन की जाँच पाँच तारीख को")
    assert _find_text(control_cases("hb"), "days", "हीमोग्लोबिन कम है सात दिन बाद फिर जाँच")
    assert _find_text(control_cases("hb"), "tablets", "हीमोग्लोबिन कम है आठ गोली देनी हैं")
    assert _find_text(control_cases("hb"), "clock", "हीमोग्लोबिन कम है छह बजे जाँच")
    assert {c.variant for c in control_cases("bp")} >= {"and-not-connector"}
    assert {c.variant for c in control_cases("age")} >= {"duration"}
    assert {c.variant for c in control_cases("dates")} >= {"range"}
    assert all(c.visit_type == "newborn" for c in control_cases("age"))


def test_the_bp_and_control_uses_a_sample_of_the_pairs_not_all_of_them():
    cases = [c for c in control_cases("bp") if c.variant == "and-not-connector"]
    assert 200 <= len(cases) <= 300
    assert _find_text(cases, "and-not-connector", "बीपी सत्तर और चालीस है")


# --- registry, sampling and what is left out ---------------------------------------------------


def test_the_families_are_the_six_the_brief_names_in_a_fixed_order():
    assert FAMILIES == ("bp", "weight", "hb", "temperature", "dates", "age")
    today = date(2026, 11, 28)
    for family in FAMILIES:
        cases = positive_cases(family, today)
        assert cases and all(c.family == family and not c.control for c in cases)


def test_positive_cases_refuse_an_unknown_family():
    with pytest.raises(KeyError):
        positive_cases("iron", date(2026, 11, 28))


def test_sample_is_evenly_spread_deterministic_and_never_larger_than_asked():
    cases = [Case("bp", "v", f"t{i}", "bp", i) for i in range(100)]
    picked = sample(cases, 4)
    assert [c.text for c in picked] == ["t0", "t25", "t50", "t75"]
    assert sample(cases, 4) == picked
    assert sample(cases, None) == cases
    assert sample(cases, 100) == cases
    assert sample(cases, 500) == cases
    assert len(sample(cases, 1)) == 1


def test_sample_refuses_a_limit_below_one():
    with pytest.raises(ValueError):
        sample([], 0)


def test_not_covered_by_design_lists_each_left_out_variant_with_a_reason():
    names = [name for name, _ in NOT_COVERED]
    assert len(names) == len(set(names))
    assert all(reason.strip() for _, reason in NOT_COVERED)
    text = " ".join(names)
    for left_out in ("ढाई सौ", "thousands", "iron", "digit", "महीने"):
        assert left_out in text, left_out
