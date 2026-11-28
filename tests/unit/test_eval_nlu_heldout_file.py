"""The held-out set is frozen: its shape, its hash, and its distance from the golden corpus."""

import hashlib
import json
import re
from pathlib import Path

from app.domain.normalize import normalize
from tests.support.golden import load_cases

ROOT = Path(__file__).resolve().parents[2]
HELDOUT = ROOT / "fixtures" / "eval" / "nlu-heldout.json"
SIGNS = ROOT / "app" / "domain" / "data" / "danger_signs.json"

# The pin that makes the set frozen. A later edit must fail this test and force a new version of
# the file (and a new pin in the same commit), never a quiet change of the numbers.
HELDOUT_SHA256 = "c9f8fc61f346a24d07590d70dfc0be55dfc490b3b5ce87ed3b467095e7f92920"
CASE_COUNT = 280
VISIT_TYPES = {"antenatal", "newborn", "child"}
STATUSES = {"present", "absent", "past", "hypothetical"}
CASE_KEYS = {"id", "text", "visit_type", "target", "mentions"}


def _data() -> dict:
    return json.loads(HELDOUT.read_text(encoding="utf-8"))


def _codes() -> set[str]:
    return {row["id"] for row in json.loads(SIGNS.read_text(encoding="utf-8"))["signs"]}


def test_the_file_is_pinned_by_its_sha256():
    assert hashlib.sha256(HELDOUT.read_bytes()).hexdigest() == HELDOUT_SHA256


def test_the_file_is_version_1_with_provenance_and_the_status_words():
    data = _data()
    assert data["version"] == 1
    assert set(data["status_semantics"]) == STATUSES
    assert data["provenance"]["limits"]


def test_there_are_280_cases_each_with_the_five_keys():
    cases = _data()["cases"]
    assert len(cases) == CASE_COUNT
    assert all(set(case) == CASE_KEYS for case in cases)


def test_every_case_has_a_known_visit_type_and_mentions_with_allowed_statuses():
    for case in _data()["cases"]:
        assert case["visit_type"] in VISIT_TYPES, case["id"]
        assert isinstance(case["mentions"], list), case["id"]
        for mention in case["mentions"]:
            assert set(mention) == {"sign", "status"}, case["id"]
            assert mention["status"] in STATUSES, case["id"]


def test_every_sign_code_and_every_target_exists_in_the_danger_sign_table():
    codes = _codes()
    for case in _data()["cases"]:
        assert {m["sign"] for m in case["mentions"]} <= codes, case["id"]
        assert case["target"] == "none" or case["target"] in codes, case["id"]


def test_a_named_target_is_one_of_the_signs_the_case_lists():
    for case in _data()["cases"]:
        if case["target"] != "none":
            assert case["target"] in {m["sign"] for m in case["mentions"]}, case["id"]


def test_ids_are_unique_and_texts_are_unique():
    cases = _data()["cases"]
    assert len({case["id"] for case in cases}) == CASE_COUNT
    assert len({case["text"] for case in cases}) == CASE_COUNT


def test_no_text_has_a_digit_or_a_latin_letter():
    for case in _data()["cases"]:
        assert not re.search(r"[A-Za-z]", case["text"]), case["id"]
        assert not any(char.isdigit() for char in case["text"]), case["id"]


def test_no_held_out_text_equals_a_golden_transcript_after_normalising():
    golden = set()
    for item in load_cases():
        golden |= {normalize(item[key]) for key in ("transcript", "prev_transcript") if key in item}
    assert golden
    overlap = [c["id"] for c in _data()["cases"] if normalize(c["text"]) in golden]
    assert overlap == []
