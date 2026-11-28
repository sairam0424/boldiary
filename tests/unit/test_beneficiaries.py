import json

import pytest
from app.domain.beneficiaries import (
    BeneficiaryMatch,
    MatchOutcome,
    load_roster,
    match_beneficiary,
)
from app.domain.normalize import fold, normalize, tokenize
from app.domain.schema import RosterEntry, VisitType

ROSTER = load_roster()
BY_ID = {entry.id: entry for entry in ROSTER}


def match(text, roster=ROSTER):
    return match_beneficiary(tokenize(normalize(text)), roster)


def test_roster_has_seventeen_entries():
    assert len(ROSTER) == 17
    assert all(isinstance(entry, RosterEntry) for entry in ROSTER)


def test_six_demo_households_are_due():
    due = {entry.id: entry.due_days for entry in ROSTER if entry.due_days is not None}
    assert due == {"B16": 0, "B15": 0, "B17": 1, "B08": 2, "B13": 3, "B07": -2}


def test_demo_household_ids_are_present():
    assert {"B01", "B15", "B16", "B17", "B07"} <= set(BY_ID)


def test_names_are_unique_under_fold():
    keys = [fold(normalize(entry.name_hi)) for entry in ROSTER]
    assert len(keys) == len(set(keys))


def test_ids_are_unique():
    assert len(BY_ID) == len(ROSTER)


def test_default_visit_types_of_the_demo_households():
    assert BY_ID["B15"].visit_type is VisitType.newborn
    assert BY_ID["B13"].visit_type is VisitType.child
    assert BY_ID["B16"].visit_type is VisitType.antenatal
    assert BY_ID["B17"].visit_type is VisitType.antenatal


def test_fields_of_one_entry_are_mapped():
    laxmi = BY_ID["B16"]
    assert laxmi.name_hi == "लक्ष्मी देवी"
    assert laxmi.name_en == "Laxmi Devi"
    assert laxmi.husband == "सोहन"
    assert laxmi.village == "खेड़ा"
    assert laxmi.due_days == 0


def test_the_data_file_says_the_names_are_synthetic():
    from app.domain.lexicon import DATA_DIR

    data = json.loads((DATA_DIR / "beneficiaries.json").read_text(encoding="utf-8"))
    assert data["status"] == "synthetic names only; no real people"
    assert len(data["households"]) == 17


MATCH = [  # text, id, quote
    ("सीता देवी", "B01", "सीता देवी"),
    ("सीता कुमारी", "B15", "सीता कुमारी"),
    ("रेखा बाई", "B17", "रेखा बाई"),
    ("रेखा देवी", "B04", "रेखा देवी"),
    ("लक्ष्मी देवी", "B16", "लक्ष्मी देवी"),
    ("सुनीता देवी", "B05", "सुनीता देवी"),
    ("कमला देवी", "B07", "कमला देवी"),
    ("सीता देवि", "B01", "सीता देवि"),  # fold equal: short i for long
    ("रेखा बाइ", "B17", "रेखा बाइ"),
    ("सीता देवी का बीपी एक सौ दस बटा सत्तर", "B01", "सीता देवी"),
    ("अनिता देवी", "B06", "अनिता देवी"),  # short i for long
    ("पुजा कुमारी", "B10", "पुजा कुमारी"),  # short u for long
    ("आज लक्ष्मी देवी के घर गए", "B16", "लक्ष्मी देवी"),
    ("सीता देवी ने कहा सीता देवी ठीक है", "B01", "सीता देवी"),  # the same person twice
    ("सीता देवी जी का वज़न", "B01", "सीता देवी"),
]


@pytest.mark.parametrize(("text", "person", "quote"), MATCH)
def test_a_full_name_is_accepted(text, person, quote):
    found = match(text)
    assert found.outcome is MatchOutcome.ACCEPT
    assert found.entry is not None and found.entry.id == person
    assert found.quote == quote


NONE = [
    "लिखा देवी",
    "सीता",
    "रेखा",
    "देवी",
    "प्रियंका देवी",
    "सीता देवी और गीता देवी का वज़न",
    "सीता देवी और सीता कुमारी",
    "सीता बाई",  # the honorific counts
    "सीता जी",
    "सीतादेवी",  # one word is not two
    "देवी सीता",  # order counts
    "",
    "बीपी एक सौ बीस बटा अस्सी",
]


@pytest.mark.parametrize("text", NONE)
def test_anything_else_is_none(text):
    found = match(text)
    assert found.outcome is MatchOutcome.NONE
    assert found.entry is None
    assert found.quote is None


def test_the_span_of_a_match_cuts_the_name_out_of_the_clean_text():
    clean = normalize("आज सीता देवी का बीपी")
    found = match_beneficiary(tokenize(clean), ROSTER)
    assert isinstance(found, BeneficiaryMatch)
    assert clean[found.start : found.end] == "सीता देवी" == found.quote


def test_the_leftmost_mention_gives_the_span():
    clean = normalize("सीता देवी ने कहा सीता देवी ठीक है")
    found = match_beneficiary(tokenize(clean), ROSTER)
    assert (found.start, found.end) == (0, len("सीता देवी"))


def test_an_empty_roster_matches_nobody():
    assert match("सीता देवी", ()).outcome is MatchOutcome.NONE


def test_no_tokens_match_nobody():
    assert match_beneficiary([], ROSTER).outcome is MatchOutcome.NONE


def test_outcome_values():
    assert MatchOutcome.ACCEPT == "accept"
    assert MatchOutcome.NONE == "none"


def _entry(person, name):
    return RosterEntry(
        id=person,
        name_hi=name,
        name_en="x",
        husband="y",
        village="z",
        visit_type="antenatal",
    )


def test_one_word_and_three_word_names_match_in_full():
    roster = (_entry("S1", "सीता"), _entry("S2", "गीता देवी कुमारी"))
    assert match("सीता का वज़न", roster).entry.id == "S1"
    assert match("गीता देवी कुमारी का वज़न", roster).entry.id == "S2"
    assert match("गीता देवी का वज़न", roster).outcome is MatchOutcome.NONE


def test_two_roster_names_that_fold_equal_are_never_guessed():
    roster = (_entry("D1", "सीता देवी"), _entry("D2", "सीता देवि"))
    assert match("सीता देवी", roster).outcome is MatchOutcome.NONE


def test_a_name_inside_a_longer_name_is_ambiguous():
    roster = (_entry("S1", "सीता"), _entry("S2", "सीता देवी"))
    assert match("सीता देवी", roster).outcome is MatchOutcome.NONE


def test_load_roster_reads_another_file(tmp_path):
    path = tmp_path / "roster.json"
    path.write_text(
        json.dumps(
            {
                "status": "test",
                "households": [
                    {"id": "T1", "n": "सीता देवी", "en": "Sita", "h": "x", "v": "y", "vt": "child"}
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    roster = load_roster(path)
    assert len(roster) == 1
    assert roster[0].visit_type is VisitType.child
    assert roster[0].due_days is None


@pytest.mark.parametrize(
    "body",
    [
        {"status": "x"},
        {"households": "not a list"},
        {"households": [{"id": "T1"}]},
        {"households": [{"id": "T1", "n": "a", "en": "a", "h": "a", "v": "a", "vt": "adult"}]},
    ],
)
def test_a_malformed_roster_file_is_refused(tmp_path, body):
    path = tmp_path / "roster.json"
    path.write_text(json.dumps(body), encoding="utf-8")
    with pytest.raises(ValueError, match="beneficiaries.json"):
        load_roster(path)
