"""The held-out scorer on tiny hand-made inputs: plain data in, counts out, no extractor involved."""

import pytest
from scripts.evalkit.nlu import (
    Case,
    Count,
    Flag,
    Mention,
    absent_false_alarms,
    extra_alarms,
    family_of,
    findings,
    negation_flips,
    normal_false_alarms,
    outcome_distribution,
    parse_cases,
    present_recall,
    score_case,
    score_cases,
    sign_grid,
    sign_levels,
)

LEVELS = {
    "ANC_FITS": "red",
    "ANC_BLEEDING": "red",
    "PNC_FOUL_DISCHARGE": "red",
    "NB_BREATHING": "red",
    "NB_PUSTULES": "check",
    "CH_LETHARGIC": "red",
}


def case(cid, *mentions, vt="antenatal"):
    return Case(cid, "t", vt, "none", tuple(Mention(s, st) for s, st in mentions))


def flag(code, level="red"):
    return Flag(code, level, f"quote {code}")


def score(cases, raised):
    """Score `cases`; `raised` maps a case id to the flags the stub program returned for it."""
    return score_cases(cases, {c.id: raised.get(c.id, ()) for c in cases}, LEVELS)


def fits(status, cid="c1"):
    return case(cid, ("ANC_FITS", status))


@pytest.mark.parametrize(
    "code, family",
    [("ANC_FITS", "maternal"), ("PNC_FOUL_DISCHARGE", "maternal"), ("NB_PUSTULES", "newborn")]
    + [("CH_LETHARGIC", "child")],
)
def test_family_of_groups_anc_and_pnc_as_maternal_and_refuses_an_unknown_prefix(code, family):
    assert family_of(code) == family
    with pytest.raises(ValueError):
        family_of("XX_FITS")


def test_parse_cases_reads_the_file_shape_and_sign_levels_come_from_the_sign_table():
    raw = {"id": "A1", "text": "t", "visit_type": "antenatal", "target": "none"}
    data = {"cases": [{**raw, "mentions": [{"sign": "ANC_FITS", "status": "past"}]}]}
    assert parse_cases(data) == [
        Case("A1", "t", "antenatal", "none", (Mention("ANC_FITS", "past"),))
    ]
    table = {"signs": [{"id": "ANC_FITS", "lvl": "red"}, {"id": "NB_PUSTULES", "lvl": "check"}]}
    assert sign_levels(table) == {"ANC_FITS": "red", "NB_PUSTULES": "check"}
    bad = {"cases": [{**raw, "mentions": [{"sign": "ANC_FITS", "status": "maybe"}]}]}
    with pytest.raises(ValueError, match="maybe"):
        parse_cases(bad)


def recall_of(case_, flags, **options):
    got = present_recall(score([case_], {case_.id: flags}), **options)
    return got.strict, got.any_flag, got.other_level


def test_a_present_sign_raised_at_its_level_is_a_strict_hit_and_an_any_flag_hit():
    assert recall_of(fits("present"), [flag("ANC_FITS")]) == (Count(1, 1), Count(1, 1), Count(0, 1))


def test_a_red_sign_raised_only_as_check_is_any_flag_but_not_strict():
    got = recall_of(fits("present"), [flag("ANC_FITS", "check")], level="red")
    assert got == (Count(0, 1), Count(1, 1), Count(1, 1))


def test_a_check_sign_is_expected_at_check_and_raised_as_red_is_not_strict():
    pustules = case("c1", ("NB_PUSTULES", "present"), vt="newborn")
    assert recall_of(pustules, [flag("NB_PUSTULES", "check")]) == (Count(1, 1),) * 2 + (
        Count(0, 1),
    )
    got = recall_of(pustules, [flag("NB_PUSTULES", "red")], level="check")
    assert got == (Count(0, 1), Count(1, 1), Count(1, 1))
    assert recall_of(pustules, [], level="red") == (Count(0, 0),) * 3


def test_a_present_sign_not_raised_is_a_miss_on_both_measures():
    assert recall_of(fits("present"), []) == (Count(0, 1), Count(0, 1), Count(0, 1))


def test_present_recall_by_family_counts_each_family_apart():
    cases = [
        case("a", ("ANC_FITS", "present")),
        case("p", ("PNC_FOUL_DISCHARGE", "present"), vt="newborn"),
        case("n", ("NB_BREATHING", "present"), vt="newborn"),
        case("h", ("CH_LETHARGIC", "present"), vt="child"),
    ]
    results = score(cases, {"a": [flag("ANC_FITS")], "n": [flag("NB_BREATHING")]})
    assert present_recall(results, family="maternal").strict == Count(1, 2)
    assert present_recall(results, family="newborn").strict == Count(1, 1)
    assert present_recall(results, family="child").strict == Count(0, 1)


def test_red_wins_when_one_sign_is_flagged_at_both_levels():
    both = [flag("ANC_FITS", "check"), flag("ANC_FITS", "red")]
    assert recall_of(fits("present"), both)[0] == Count(1, 1)


def test_an_absent_sign_that_is_raised_at_any_level_is_a_false_alarm():
    cases = [fits("absent", f"c{i}") for i in range(3)]
    results = score(cases, {"c0": [flag("ANC_FITS")], "c1": [flag("ANC_FITS", "check")]})
    assert absent_false_alarms(results) == Count(2, 3)


@pytest.mark.parametrize("status", ["past", "hypothetical"])
def test_past_and_hypothetical_are_distributed_over_check_red_and_silent(status):
    cases = [fits(status, f"c{i}") for i in range(4)]
    check, red = [flag("ANC_FITS", "check")], [flag("ANC_FITS", "red")]
    got = outcome_distribution(score(cases, {"c0": check, "c1": check, "c2": red}), status)
    assert got == {"check": Count(2, 4), "red": Count(1, 4), "silent": Count(1, 4)}


def test_the_status_distributions_do_not_mix_past_with_hypothetical():
    results = score(
        [fits("past", "p"), fits("hypothetical", "h")], {"p": [flag("ANC_FITS", "check")]}
    )
    assert outcome_distribution(results, "past")["check"] == Count(1, 1)
    assert outcome_distribution(results, "hypothetical")["silent"] == Count(1, 1)


def test_a_sign_the_case_does_not_list_is_an_extra_alarm_not_a_false_alarm():
    results = score(
        [fits("present", "c1"), fits("present", "c2")],
        {"c1": [flag("ANC_FITS"), flag("ANC_BLEEDING")], "c2": [flag("ANC_FITS")]},
    )
    assert extra_alarms(results) == Count(1, 2)
    assert [f.code for f in results[0].extras] == ["ANC_BLEEDING"]
    assert absent_false_alarms(results) == Count(0, 0)


def test_a_sign_listed_as_absent_is_a_false_alarm_and_never_an_extra_alarm():
    results = score([fits("absent")], {"c1": [flag("ANC_FITS")]})
    assert absent_false_alarms(results) == Count(1, 1)
    assert extra_alarms(results) == Count(0, 1)


def test_a_sign_listed_as_past_or_hypothetical_is_not_an_extra_alarm():
    check = [flag("ANC_FITS", "check")]
    assert extra_alarms(
        score([fits("past", "p"), fits("hypothetical", "h")], {"p": check, "h": check})
    ) == Count(0, 2)


def test_a_normal_case_with_any_flag_is_a_false_alarm_and_not_an_extra_alarm():
    cases = [case("n1"), case("n2"), fits("present")]
    results = score(cases, {"n1": [flag("ANC_BLEEDING", "check")], "c1": [flag("ANC_FITS")]})
    assert normal_false_alarms(results) == Count(1, 2)
    assert extra_alarms(results) == Count(0, 1)
    assert results[0].is_normal and not results[2].is_normal


def test_two_present_and_two_absent_cases_of_one_sign_make_four_pairs():
    cases = [
        fits("present", "p1"),
        fits("present", "p2"),
        fits("absent", "a1"),
        fits("absent", "a2"),
    ]
    raised = flag("ANC_FITS")
    assert negation_flips(score(cases, {"p1": [raised], "p2": [raised]})) == {
        "ANC_FITS": Count(4, 4)
    }
    assert negation_flips(score(cases, {"p1": [raised]})) == {"ANC_FITS": Count(2, 4)}
    both_present_and_one_absent = {"p1": [raised], "p2": [raised], "a1": [raised]}
    assert negation_flips(score(cases, both_present_and_one_absent)) == {"ANC_FITS": Count(2, 4)}


def test_a_pair_needs_the_same_sign_and_a_red_sign_raised_as_check_still_counts_as_raised():
    unpaired = [fits("present", "p"), case("a", ("ANC_BLEEDING", "absent"))]
    assert negation_flips(score(unpaired, {"p": [flag("ANC_FITS")]})) == {}
    pair = [fits("present", "p"), fits("absent", "a")]
    assert negation_flips(score(pair, {"p": [flag("ANC_FITS", "check")]})) == {
        "ANC_FITS": Count(1, 1)
    }


def test_the_sign_grid_counts_every_status_misses_and_false_alarms_per_sign():
    cases = [
        fits(s, f"c{i}")
        for i, s in enumerate(["present", "present", "absent", "past", "hypothetical"])
    ]
    results = score(cases, {"c0": [flag("ANC_FITS")], "c2": [flag("ANC_FITS")]})
    rows = {row.code: row for row in sign_grid(results, list(LEVELS))}
    row = rows["ANC_FITS"]
    assert (row.present, row.absent, row.past, row.hypothetical) == (2, 1, 1, 1)
    assert (row.misses, row.false_alarms) == (1, 1)
    assert rows["CH_LETHARGIC"].present == 0 and list(rows) == list(LEVELS)


def test_findings_list_every_miss_wrong_level_false_alarm_extra_and_unexpected_outcome():
    cases = [
        fits("present", "miss"),
        fits("present", "lvl"),
        fits("absent", "fa"),
        fits("past", "ok"),
    ]
    cases += [
        fits("present", "ex"),
        case("nf", vt="child"),
        fits("past", "red"),
        fits("hypothetical", "sil"),
    ]
    raised = {
        "lvl": [flag("ANC_FITS", "check")],
        "fa": [flag("ANC_FITS")],
        "ex": [flag("ANC_FITS"), flag("NB_BREATHING")],
        "nf": [flag("CH_LETHARGIC")],
        "red": [flag("ANC_FITS", "red")],
        "ok": [flag("ANC_FITS", "check")],
    }
    found = findings(score(cases, raised))
    assert [(f.kind, f.case.id) for f in found] == [
        ("missed", "miss"),
        ("wrong-level", "lvl"),
        ("false-alarm", "fa"),
        ("extra-alarm", "ex"),
        ("normal-false-alarm", "nf"),
        ("over-alarm", "red"),
        ("silent", "sil"),
    ]
    by_id = {f.case.id: f for f in found}
    assert "ANC_FITS" in by_id["miss"].expected and "not raised" in by_id["miss"].got
    assert "NB_BREATHING" in by_id["ex"].got and "quote NB_BREATHING" in by_id["ex"].got
    assert "CH_LETHARGIC" in by_id["nf"].got


def test_scoring_needs_flags_for_every_case_so_a_missing_run_cannot_pass_as_silence():
    with pytest.raises(ValueError, match="c1"):
        score_cases([fits("present")], {}, LEVELS)


def test_a_sign_missing_from_the_level_table_or_a_bad_flag_level_is_refused():
    with pytest.raises(ValueError, match="NB_NOPE"):
        score_case(case("c1", ("NB_NOPE", "present")), (), LEVELS)
    with pytest.raises(ValueError, match="amber"):
        score_case(fits("present"), (Flag("ANC_FITS", "amber"),), LEVELS)


CORPUS = [
    case("p1", ("ANC_FITS", "present")),
    case("p2", ("NB_PUSTULES", "present"), vt="newborn"),
    case("p3", ("CH_LETHARGIC", "present"), vt="child"),
    case("a1", ("ANC_FITS", "absent")),
    case("a2", ("NB_BREATHING", "absent"), vt="newborn"),
    case("s1", ("ANC_FITS", "past")),
    case("h1", ("ANC_BLEEDING", "hypothetical")),
    case("n1"),
    case("n2", vt="child"),
]


def test_a_program_that_raises_nothing_scores_zero_recall_and_no_false_alarms():
    results = score(CORPUS, {})
    got = present_recall(results)
    assert got.strict == Count(0, 3) and got.any_flag == Count(0, 3)
    assert absent_false_alarms(results) == Count(0, 2)
    assert normal_false_alarms(results) == Count(0, 2)
    assert extra_alarms(results) == Count(0, 7)
    assert outcome_distribution(results, "past")["silent"] == Count(1, 1)
    assert outcome_distribution(results, "hypothetical")["silent"] == Count(1, 1)
    assert sorted({f.kind for f in findings(results)}) == ["missed", "silent"]


def test_a_program_that_raises_every_sign_gets_full_any_flag_recall_and_every_false_alarm():
    every = [Flag(code, level) for code, level in LEVELS.items()]
    results = score(CORPUS, {c.id: every for c in CORPUS})
    got = present_recall(results)
    assert got.strict == Count(3, 3) and got.any_flag == Count(3, 3)
    assert absent_false_alarms(results) == Count(2, 2)
    assert normal_false_alarms(results) == Count(2, 2)
    assert extra_alarms(results) == Count(7, 7)
    assert outcome_distribution(results, "past")["red"] == Count(1, 1)
    pair = [fits("present", "p"), fits("absent", "a")]
    assert negation_flips(score(pair, {"p": every, "a": every})) == {"ANC_FITS": Count(0, 1)}
