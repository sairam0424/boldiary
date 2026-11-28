import json
from pathlib import Path

import pytest
from app.domain.lexicon import (
    ENGLISH_CANON,
    canonicalize_english,
    load_lexicon,
    match_phrases,
)
from app.domain.normalize import normalize, tokenize

STATUS = "[assumption: needs clinician review]"


def hits(text, phrases):
    clean = normalize(text)
    return clean, match_phrases(tokenize(clean), phrases)


def test_prefix_phrase_matches_and_keeps_original_span():
    clean, found = hits("खून आ रहा है", {"bleed": ["खून आ*"]})
    assert len(found) == 1 and found[0].key == "bleed" and found[0].via_prefix
    assert clean[found[0].start : found[0].end] == "खून आ"
    assert (found[0].start_tok, found[0].end_tok) == (0, 2)


def test_prefix_phrase_matches_longer_word_and_not_blood_test():
    assert hits("खून आया", {"bleed": ["खून आ*"]})[1]
    assert hits("खून की जाँच", {"bleed": ["खून आ*"]})[1] == []


def test_whole_token_match_rejects_longer_word():
    assert hits("दौरा पड़ा", {"fit": ["दौरा"]})[1] != []
    assert hits("इस दौरान", {"fit": ["दौरा"]})[1] == []
    assert not hits("दौरा पड़ा", {"fit": ["दौरा"]})[1][0].via_prefix


def test_spelling_variants_match():
    assert hits("खाँसी है", {"cough": ["खांसी"]})[1] != []
    assert hits("सांस फूल रही है", {"b": ["साँस फूल*"]})[1] != []


def test_longest_per_key_and_all_occurrences():
    _, found = hits("बदन गरम है बुखार", {"fever": ["बदन", "बदन गरम", "बुखार"]})
    assert [(h.start_tok, h.end_tok) for h in found] == [(0, 2), (3, 4)]


def test_exact_beats_prefix_for_the_same_span():
    _, found = hits("दौरा", {"fit": ["दौर*", "दौरा"]})
    assert len(found) == 1 and not found[0].via_prefix


def test_sorted_by_start_then_key():
    _, found = hits("खांसी बुखार", {"b": ["बुखार"], "a": ["खांसी"], "c": ["खांसी"]})
    assert [(h.start_tok, h.key) for h in found] == [(0, "a"), (0, "c"), (1, "b")]


def test_empty_inputs():
    assert match_phrases([], {"a": ["बुखार"]}) == []
    assert hits("बुखार", {"a": [], "b": [""]})[1] == []


@pytest.mark.parametrize(
    "text,canon",
    [
        ("बीपी", "BP"),
        ("बी पी", "BP"),
        ("bp", "BP"),
        ("पी एच सी", "PHC"),
        ("पीएचसी", "PHC"),
        ("PHC", "PHC"),
        ("फ़ॉलो-अप", "follow-up"),
        ("फॉलो अप", "follow-up"),
        ("आयरन की गोलियाँ", "IFA"),
        ("एएनएम", "ANM"),
        ("ए एन सी", "ANC"),
        ("एच बी एन सी", "HBNC"),
        ("एच बी", "Hb"),
    ],
)
def test_canonicalize_one_term(text, canon):
    clean = normalize(text)
    merged = canonicalize_english(tokenize(clean))
    assert [t.canon for t in merged] == [canon] and merged[0].key == canon
    assert clean[merged[0].start : merged[0].end] == clean


def test_canonicalize_merges_inside_a_sentence_and_keeps_the_rest():
    clean = normalize("बी पी एक सौ बीस")
    tokens = canonicalize_english(tokenize(clean))
    assert [t.canon for t in tokens] == ["BP", None, None, None]
    assert clean[tokens[0].start : tokens[0].end] == "बी पी"
    assert [t.text for t in tokens[1:]] == ["एक", "सौ", "बीस"]


def test_canonicalize_prefers_the_longer_term_and_is_idempotent():
    clean = normalize("एच बी एन सी विजिट")
    once = canonicalize_english(tokenize(clean))
    assert [t.canon for t in once] == ["HBNC", None]
    assert canonicalize_english(once) == once


def test_canonicalize_merged_confidence_is_the_weakest_part():
    from app.domain.normalize import WordConf

    tokens = tokenize("बी पी", [WordConf("बी", 0.9), WordConf("पी", 0.4)])
    assert canonicalize_english(tokens)[0].conf == 0.4


def test_english_canon_covers_the_plan_list():
    assert {canon for canon, _ in ENGLISH_CANON} >= {
        "BP", "PHC", "CHC", "ANM", "MO", "FRU", "IFA", "Hb", "kg", "g", "deg",
        "follow-up", "ORS", "diarrhoea", "ANC", "HBNC",
    }  # fmt: skip


def test_load_lexicon():
    lex = load_lexicon()
    assert len(lex.terms) == 15 and lex.status == STATUS
    assert len({t.id for t in lex.terms}) == 15
    assert lex.phrases()["fever"] == ("बुखार", "ज्वर", "बदन गरम", "फीवर")


def test_load_lexicon_from_a_path(tmp_path: Path):
    path = tmp_path / "lex.json"
    path.write_text(
        json.dumps({"status": "s", "terms": [{"id": "x", "en": "x", "hi": ["अ"]}]}),
        encoding="utf-8",
    )
    lex = load_lexicon(path)
    assert [t.id for t in lex.terms] == ["x"] and lex.status == "s"


def test_load_lexicon_rejects_malformed_data(tmp_path: Path):
    path = tmp_path / "lex.json"
    path.write_text('{"terms": [{"id": "x"}]}', encoding="utf-8")
    with pytest.raises(ValueError):
        load_lexicon(path)
