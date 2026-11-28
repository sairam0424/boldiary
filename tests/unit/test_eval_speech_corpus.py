"""The speech benchmark's corpus (text only), checked without a server."""

import json
from collections import Counter

import pytest
from app.domain.beneficiaries import load_roster
from app.domain.extract import extract
from scripts.evalkit.corpus import (
    CORPUS_PATH,
    GOLDEN_DIR,
    CorpusError,
    load_corpus,
    selection_problems,
)
from tests.support.clock import NOW
from tests.support.hindi_numbers import WORDS_0_99

FAMILIES = ("antenatal", "newborn", "child")
VALUE = {word: number for number, word in enumerate(WORDS_0_99)}
HUNDRED = "सौ"


def _raw() -> dict:
    return json.loads(CORPUS_PATH.read_text(encoding="utf-8"))


def _golden(case_id: str) -> dict:
    return json.loads((GOLDEN_DIR / f"{case_id}.json").read_text(encoding="utf-8"))


def _numbers(text: str) -> list[int]:
    """The numbers spoken in `text`, read with the independent table (never the app's parser)."""
    words, found, i = text.split(), [], 0
    while i < len(words):
        if words[i] == "एक" and words[i + 1 : i + 2] == [HUNDRED]:
            total, i = 100, i + 2
            if i < len(words) and words[i] in VALUE:
                total, i = total + VALUE[words[i]], i + 1
            found.append(total)
        elif words[i] in VALUE:
            found.append(VALUE[words[i]])
            i += 1
        else:
            i += 1
    return found


# --- the file ------------------------------------------------------------------------------------


def test_corpus_has_about_a_hundred_utterances_with_unique_ids_and_texts():
    corpus = load_corpus()
    assert 90 <= len(corpus) <= 110
    assert len({u.id for u in corpus}) == len(corpus)
    assert len({u.text for u in corpus}) == len(corpus)
    assert all(u.visit_type in FAMILIES and u.text.strip() for u in corpus)


def test_corpus_file_states_its_selection_rule_and_its_two_parts():
    raw = _raw()
    assert set(raw) >= {"about", "golden_rule", "golden", "authored"}
    assert 1 <= len(raw["golden"]) <= 70
    assert 25 <= len(raw["authored"]) <= 35
    for word in ("report", "digit", "3 to 25 words", "prev_transcript", "misheard"):
        assert word in raw["golden_rule"]


def test_a_corpus_with_a_repeated_id_or_a_missing_golden_case_is_invalid(tmp_path):
    raw = _raw()
    broken = {**raw, "golden": [*raw["golden"], raw["golden"][0]]}
    path = tmp_path / "dup.json"
    path.write_text(json.dumps(broken), encoding="utf-8")
    with pytest.raises(CorpusError, match="repeated"):
        load_corpus(path)
    missing = {**raw, "golden": [{"id": "999-no-such-case", "role": "red"}]}
    path.write_text(json.dumps(missing), encoding="utf-8")
    with pytest.raises(CorpusError, match="999-no-such-case"):
        load_corpus(path)
    path.write_text("not json", encoding="utf-8")
    with pytest.raises(CorpusError):
        load_corpus(path)


# --- the golden part -----------------------------------------------------------------------------


def test_every_golden_entry_exists_and_follows_the_selection_rule():
    entries = _raw()["golden"]
    assert entries
    for entry in entries:
        case = _golden(entry["id"])
        assert selection_problems(case) == [], entry["id"]


@pytest.mark.parametrize(
    "change, fragment",
    [
        ({"mode": "reply"}, "mode"),
        ({"transcript": "बीपी 120 बटा 80"}, "digit"),
        ({"transcript": "बीपी १२० बटा ८०"}, "digit"),
        ({"transcript": "बुखार है"}, "words"),
        ({"transcript": " ".join(["बुखार"] * 26)}, "words"),
        ({"prev_transcript": "बुखार है"}, "prev_transcript"),
        ({"gloss": "the engine misheard it"}, "gloss"),
        ({"visit_type": None}, "visit type"),
    ],
)
def test_the_selection_rule_rejects_what_it_says_it_rejects(change, fragment):
    case = {**_golden("001-bp-words"), **change}
    assert any(fragment in problem for problem in selection_problems(case))


def test_each_golden_entry_has_the_role_it_was_chosen_for():
    for entry in _raw()["golden"]:
        case = _golden(entry["id"])
        bp, red, negated = case.get("expect", {}).get("bp"), case.get("red"), case.get("negated")
        if entry["role"] == "bp":
            assert bp, entry["id"]
        elif entry["role"] == "red":
            assert red, entry["id"]
        elif entry["role"] == "negated":
            assert negated and not red, entry["id"]
        else:
            assert entry["role"] == "clean", entry["id"]
            assert not (bp or red or negated or case.get("check")), entry["id"]


def test_every_eligible_golden_bp_case_is_in_the_corpus():
    listed = {entry["id"] for entry in _raw()["golden"]}
    dropped = {entry["id"] for entry in _raw().get("dropped", [])}
    for path in sorted(GOLDEN_DIR.glob("[0-9][0-9][0-9]-*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        if case.get("expect", {}).get("bp") and not selection_problems(case):
            assert case["id"] in listed | dropped, case["id"]


def test_red_positives_are_balanced_across_the_three_families():
    counts = Counter(
        _golden(entry["id"])["visit_type"] for entry in _raw()["golden"] if entry["role"] == "red"
    )
    assert set(counts) == set(FAMILIES)
    assert len(set(counts.values())) == 1


# --- the authored part ---------------------------------------------------------------------------


def test_authored_blood_pressure_sentences_match_the_independent_number_table():
    authored = [a for a in _raw()["authored"] if a["bp"] is not None]
    assert len(authored) >= 20
    for entry in authored:
        assert _numbers(entry["text"])[:2] == entry["bp"], entry["id"]
        assert len(_numbers(entry["text"])) == 2, entry["id"]


def test_authored_weight_sentences_match_the_independent_number_table():
    authored = [a for a in _raw()["authored"] if a.get("weight_kg") is not None]
    assert 2 <= len(authored) <= 6
    for entry in authored:
        assert _numbers(entry["text"]) == [entry["weight_kg"]], entry["id"]


def test_authored_values_cover_high_borderline_and_low_pairs():
    pairs = {tuple(a["bp"]) for a in _raw()["authored"] if a["bp"] is not None}
    assert {(140, 90), (150, 100), (160, 110), (90, 60)} <= pairs


# --- the ceiling ---------------------------------------------------------------------------------


def test_the_extractor_given_the_script_text_finds_exactly_what_the_corpus_expects():
    roster = load_roster()
    wrong = []
    for utterance in load_corpus():
        record = extract(utterance.text, NOW, utterance.visit_type, roster)
        got_bp = (record.bp.value.sys, record.bp.value.dia) if record.bp.value else None
        if got_bp != utterance.bp or set(record.red_codes) != set(utterance.red):
            wrong.append((utterance.id, got_bp, utterance.bp, record.red_codes, utterance.red))
        if utterance.weight_kg is not None:
            assert record.weight_kg.value == utterance.weight_kg, utterance.id
    assert wrong == []
