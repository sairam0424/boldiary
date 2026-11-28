"""The number and date exactness grid: its generators and the values it expects, no extractor involved."""

import ast
import inspect
import json
from datetime import date
from pathlib import Path

import pytest
from scripts.evalkit import numbers_controls, numbers_grid
from scripts.evalkit.numbers_grid import (
    Case,
    age_cases,
    bp_cases,
    bp_pairs,
    date_cases,
    follow_up_after,
    hb_cases,
    next_week_day,
    next_weekday,
    number_words,
    temperature_cases,
    weight_cases,
)

GOLDEN = Path(__file__).resolve().parents[2] / "fixtures" / "golden"
FIXTURE_DAY = date(2026, 12, 28)  # a Monday, only for the pure date arithmetic


def _find(cases: list[Case], variant: str, expected: object) -> Case:
    matches = [c for c in cases if c.variant == variant and c.expected == expected]
    assert len(matches) == 1, f"{variant} {expected!r}: {len(matches)} matches"
    return matches[0]


# --- number words, hand-checked against the independent table ----------------------------------

SPOT_WORDS = [
    (0, "शून्य"), (1, "एक"), (2, "दो"), (3, "तीन"), (4, "चार"), (5, "पाँच"), (6, "छह"),
    (7, "सात"), (8, "आठ"), (9, "नौ"), (10, "दस"), (11, "ग्यारह"), (12, "बारह"), (13, "तेरह"),
    (14, "चौदह"), (15, "पंद्रह"), (19, "उन्नीस"), (20, "बीस"), (21, "इक्कीस"), (29, "उनतीस"),
    (30, "तीस"), (39, "उनतालीस"), (40, "चालीस"), (49, "उनचास"), (50, "पचास"), (59, "उनसठ"),
    (60, "साठ"), (69, "उनहत्तर"), (70, "सत्तर"), (79, "उन्यासी"), (80, "अस्सी"),
    (89, "नवासी"), (90, "नब्बे"), (99, "निन्यानवे"),
    (100, "एक सौ"), (101, "एक सौ एक"), (105, "एक सौ पाँच"), (110, "एक सौ दस"),
    (120, "एक सौ बीस"), (150, "एक सौ पचास"), (199, "एक सौ निन्यानवे"), (200, "दो सौ"),
    (250, "दो सौ पचास"), (305, "तीन सौ पाँच"), (411, "चार सौ ग्यारह"),
    (999, "नौ सौ निन्यानवे"),
]  # fmt: skip


@pytest.mark.parametrize("number, words", SPOT_WORDS)
def test_number_words_match_the_hand_checked_spot_values(number, words):
    assert number_words(number) == words


def test_there_are_at_least_thirty_hand_checked_spot_values():
    assert len(SPOT_WORDS) >= 30


def test_every_number_to_999_has_distinct_digit_free_words_and_is_deterministic():
    seen: set[str] = set()
    for number in range(1000):
        words = number_words(number)
        assert words, number
        assert not any("0" <= ch <= "9" for ch in words), number
        assert words == number_words(number), number
        seen.add(words)
    assert len(seen) == 1000


@pytest.mark.parametrize("number", [-1, 1000, 5000])
def test_number_words_refuse_numbers_outside_zero_to_999(number):
    with pytest.raises(ValueError):
        number_words(number)


def _imported_modules(module) -> list[str]:
    names: list[str] = []
    for node in ast.walk(ast.parse(inspect.getsource(module))):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return names


@pytest.mark.parametrize("module", [numbers_grid, numbers_controls])
def test_generators_never_import_the_app_code_they_check(module):
    imported = _imported_modules(module)
    assert not [name for name in imported if name.split(".")[0] == "app"], imported


def test_the_number_words_come_from_the_independent_table():
    assert "tests.support.hindi_numbers" in _imported_modules(numbers_grid)


# --- the phrasings are the golden ones ---------------------------------------------------------


def _golden_text(stem: str) -> str:
    return str(json.loads((GOLDEN / f"{stem}.json").read_text(encoding="utf-8"))["transcript"])


def test_blood_pressure_frames_reproduce_the_golden_transcripts_character_for_character():
    cases = bp_cases()
    assert _find(cases, "plain", [120, 80]).text == _golden_text("001-bp-words")
    assert _find(cases, "labelled", [160, 110]).text == _golden_text("142-bp-upar-neeche")


def test_weight_and_haemoglobin_frames_reproduce_the_golden_transcripts():
    assert _find(weight_cases(), "half", 65.5).text == _golden_text("006-weight-sadhe-painsath")
    assert _find(hb_cases(), "point", 8.5).text == _golden_text("007-hb-point")


def test_date_frames_reproduce_the_golden_transcripts():
    cases = date_cases(date(2026, 11, 28))
    assert _find(cases, "days-after", "2026-12-01").text == _golden_text("014-followup-three-days")
    assert _find(cases, "days-in", "2026-12-01").text == _golden_text("149-followup-in-three-days")
    assert _find(cases, "day-name", "2026-11-29").text == _golden_text("012-followup-kal")
    assert _find(cases, "day-name", "2026-11-30").text == _golden_text("013-followup-parson")
    assert _find(cases, "weekday", "2026-12-05").text == _golden_text("016-followup-saturday")


# --- blood pressure ----------------------------------------------------------------------------


def test_bp_pairs_are_exactly_the_stated_ranges_with_no_duplicates():
    pairs = bp_pairs()
    # diastolic 40..60 pairs with every systolic 70..230 (161 each, 21 diastolics);
    # diastolic 61..140 pairs with systolic dia+10..230, a run from 160 down to 81 (80 diastolics).
    assert len(pairs) == 21 * 161 + 80 * (160 + 81) // 2 == 13021
    assert len(set(pairs)) == len(pairs)
    assert all(70 <= s <= 230 and 40 <= d <= 140 and s - d >= 10 for s, d in pairs)
    assert pairs[0] == (70, 40) and pairs[-1] == (230, 140)
    assert (70, 60) in pairs and (70, 61) not in pairs
    assert (69, 40) not in pairs and (231, 140) not in pairs and (230, 141) not in pairs
    assert (150, 140) in pairs and (140, 130) in pairs and (140, 131) not in pairs


def test_bp_cases_have_three_phrasings_per_pair_and_the_dedh_variants_only_at_150():
    cases = bp_cases()
    plain = [c for c in cases if c.variant in {"plain", "labelled", "before-cue"}]
    dedh = [c for c in cases if c.variant.endswith("-dedh")]
    assert len(plain) == 3 * 13021
    assert len(dedh) == 3 * 101  # systolic 150 with diastolic 40..140
    assert len(cases) == len(plain) + len(dedh)
    assert all(c.expected[0] == 150 for c in dedh)
    assert all("डेढ़ सौ" in c.text for c in dedh)
    assert not any("डेढ़" in c.text for c in plain)
    assert all(c.family == "bp" and c.field == "bp" and not c.uncertain for c in cases)
    assert not any(c.control for c in cases)


def test_bp_phrasings_put_the_words_in_the_stated_places():
    cases = bp_cases()
    assert _find(cases, "plain", [150, 100]).text == "बीपी एक सौ पचास बटा एक सौ है"
    assert _find(cases, "before-cue", [120, 80]).text == "एक सौ बीस बटा अस्सी बीपी है"
    assert _find(cases, "labelled", [70, 40]).text == "बीपी ऊपर का सत्तर नीचे का चालीस"
    assert _find(cases, "plain-dedh", [150, 100]).text == "बीपी डेढ़ सौ बटा एक सौ है"


# --- weight, haemoglobin, temperature, age -----------------------------------------------------


def test_weight_cases_cover_30_to_120_kilos_and_the_sadhe_halves_up_to_99():
    cases = weight_cases()
    whole = [c for c in cases if c.variant in {"kilo", "kilo-hai"}]
    half = [c for c in cases if c.variant in {"half", "half-hai"}]
    assert sorted({c.expected for c in whole}) == [float(n) for n in range(30, 121)]
    assert sorted({c.expected for c in half}) == [n + 0.5 for n in range(30, 100)]
    assert len(whole) == 91 * 2 and len(half) == 70 * 2 and len(cases) == 322
    assert _find(cases, "kilo", 65.0).text == "वजन पैंसठ किलो"
    assert _find(cases, "kilo-hai", 120.0).text == "वज़न एक सौ बीस किलो है"
    assert _find(cases, "half-hai", 99.5).text == "वज़न साढ़े निन्यानवे किलो है"
    assert all(c.field == "weight_kg" and not c.uncertain for c in cases)


def test_hb_cases_cover_4_to_16_in_half_steps_with_two_phrasings():
    cases = hb_cases()
    assert sorted({c.expected for c in cases}) == [4 + 0.5 * i for i in range(25)]
    assert len(cases) == 50
    assert _find(cases, "dashamlav", 4.5).text == "हीमोग्लोबिन चार दशमलव पाँच"
    assert _find(cases, "point", 15.5).text == "हीमोग्लोबिन पंद्रह पॉइंट पाँच"
    assert _find(cases, "whole", 7.0).text == "हीमोग्लोबिन सात"
    assert _find(cases, "whole-gram", 16.0).text == "हीमोग्लोबिन सोलह ग्राम"
    assert all(c.field == "hb_g_dl" for c in cases)


def test_temperature_cases_cover_95_to_106_fahrenheit_and_35_to_41_celsius():
    cases = temperature_cases()
    fahrenheit = [c for c in cases if c.expected[1] == "F"]
    celsius = [c for c in cases if c.expected[1] == "C"]
    assert sorted({c.expected[0] for c in fahrenheit}) == [float(n) for n in range(95, 107)]
    assert sorted({c.expected[0] for c in celsius}) == [35 + 0.5 * i for i in range(13)]
    assert len(fahrenheit) == 12 * 2 and len(celsius) == 13 * 2
    assert _find(cases, "degree", [101.0, "F"]).text == "तापमान एक सौ एक डिग्री"
    assert _find(cases, "bare", [95.0, "F"]).text == "तापमान पचानवे है"
    assert _find(cases, "degree", [36.5, "C"]).text == "तापमान छत्तीस पॉइंट पाँच डिग्री"
    assert _find(cases, "bare", [37.0, "C"]).text == "तापमान सैंतीस है"


def test_age_cases_cover_1_to_42_days_in_two_phrasings_for_a_newborn_visit():
    cases = age_cases()
    assert sorted({c.expected for c in cases}) == list(range(1, 43))
    assert len(cases) == 84
    assert _find(cases, "baby-is", 5).text == "बच्चा पाँच दिन का है"
    assert _find(cases, "days-old-baby", 42).text == "बयालीस दिन का बच्चा"
    assert all(c.visit_type == "newborn" and c.field == "baby_age_days" for c in cases)


# --- dates: expected values by plain calendar arithmetic ----------------------------------------


@pytest.mark.parametrize(
    "today, days, iso",
    [
        (FIXTURE_DAY, 3, "2026-12-31"),  # the day before a year end
        (FIXTURE_DAY, 4, "2027-01-01"),  # across the year end
        (FIXTURE_DAY, 30, "2027-01-27"),
        (date(2026, 11, 28), 2, "2026-11-30"),  # the last day of a month
        (date(2026, 11, 28), 3, "2026-12-01"),  # across a month end (golden 014)
        (date(2026, 2, 27), 1, "2026-02-28"),
        (date(2026, 2, 27), 2, "2026-03-01"),  # 2026 has no 29 February
        (date(2028, 2, 28), 1, "2028-02-29"),  # 2028 is a leap year
        (date(2028, 2, 28), 2, "2028-03-01"),
    ],
)
def test_follow_up_after_counts_calendar_days_across_month_and_year_ends(today, days, iso):
    assert follow_up_after(today, days) == iso


@pytest.mark.parametrize(
    "today, weekday, iso, same_day",
    [
        (date(2026, 11, 28), 2, "2026-12-02", False),  # Saturday to Wednesday (golden 015)
        (date(2026, 11, 28), 5, "2026-12-05", True),  # Saturday to Saturday is a week (golden 016)
        (date(2026, 11, 28), 6, "2026-11-29", False),  # the next day
        (FIXTURE_DAY, 0, "2027-01-04", True),  # Monday to Monday
        (FIXTURE_DAY, 4, "2027-01-01", False),  # Friday across the year end
    ],
)
def test_next_weekday_is_the_nearest_one_after_today_and_flags_today_s_own_weekday(
    today, weekday, iso, same_day
):
    assert next_weekday(today, weekday) == (iso, same_day)


@pytest.mark.parametrize(
    "today, weekday, iso",
    [
        (date(2026, 11, 28), 2, "2026-12-02"),  # this week's Monday is 23 Nov; next Wednesday
        (date(2026, 11, 28), 0, "2026-11-30"),
        (date(2026, 11, 28), 6, "2026-12-06"),
        (FIXTURE_DAY, 0, "2027-01-04"),  # today is that Monday: next week's is 7 days on
        (FIXTURE_DAY, 6, "2027-01-10"),
        (date(2026, 12, 31), 3, "2027-01-07"),  # a Thursday in the last week of the year
    ],
)
def test_next_week_day_counts_from_this_weeks_monday(today, weekday, iso):
    assert next_week_day(today, weekday) == iso


def test_date_cases_resolve_every_phrasing_against_the_given_day():
    cases = date_cases(FIXTURE_DAY)
    by_variant: dict[str, int] = {}
    for case in cases:
        by_variant[case.variant] = by_variant.get(case.variant, 0) + 1
    assert by_variant == {
        "days-after": 29,
        "days-in": 29,
        "weeks-after": 29,
        "day-name": 3,
        "weekday": 7,
        "next-week-weekday": 7,
    }
    assert _find(cases, "days-after", "2027-01-01").text == "चार दिन बाद फिर आना है"
    assert _find(cases, "days-in", "2027-01-27").text == "तीस दिन में फिर आना"
    assert _find(cases, "weeks-after", "2027-01-11").text == "दो हफ्ते बाद फिर आना है"
    assert _find(cases, "weeks-after", "2027-07-26").expected == "2027-07-26"
    assert all(c.field == "follow_up_date" and c.family == "dates" for c in cases)


def test_a_weekday_equal_to_todays_is_expected_uncertain_and_no_other_date_is():
    cases = date_cases(FIXTURE_DAY)
    flagged = [c for c in cases if c.uncertain]
    assert [(c.variant, c.expected) for c in flagged] == [("weekday", "2027-01-04")]
