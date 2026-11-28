"""The first-word index of `match_phrases` finds exactly what trying every pattern at every token
finds. This is the danger-sign matcher: a faster matcher that finds another set of signs would be
a safety regression, so equal output is the acceptance criterion, not speed.

`reference_match_phrases` below is the matcher as it was before the index (every pattern is tried
at every token, one filler gap is worked out again and again). It is kept here, not in the app, as
the yardstick. It uses the app's own phrase compiler and its overlap rule, which the index did not
change; everything that decides whether and where a phrase matches is written out again.
"""

from __future__ import annotations

import json
import random
import threading
import time
from collections.abc import Mapping, Sequence
from functools import cache
from pathlib import Path

import pytest
from app.domain import lexicon
from app.domain.danger import SignDef, load_signs
from app.domain.lexicon import (
    ENGLISH_CANON,
    MAX_FILLERS,
    PhraseHit,
    canonicalize_english,
    load_lexicon,
    match_phrases,
)
from app.domain.normalize import Token, normalize, tokenize

GOLDEN_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "golden"
SEED = 20261129

# The filler words of the danger-sign matcher, as they stood when the index was written. The
# comparison holds for any fillers; these are the real ones.
FILLERS = (
    "बिल्कुल", "बिलकुल", "भी", "अब", "अभी", "ज़रा", "बहुत", "लगातार", "कल से", "ज़्यादा", "काफ़ी",
    "तेज़", "अभी तक", "अब तक", "का आना", "का बहना", "ही",
)  # fmt: skip


# --- the matcher as it was -----------------------------------------------------------------------


def _ref_word_matches(token: Token, word: str, is_prefix: bool) -> bool:
    forms = (
        (token.fold.lower(),) if token.canon is None else (token.fold.lower(), token.canon.lower())
    )
    return any(form == word or (is_prefix and form.startswith(word)) for form in forms)


def _ref_filler_units(
    tokens: Sequence[Token], start: int, stop: int, units: tuple[tuple[str, ...], ...]
) -> int | None:
    if start == stop:
        return 0
    counts = [
        rest + 1
        for unit in units
        if start + len(unit) <= stop
        and all(tokens[start + k].fold.lower() == word for k, word in enumerate(unit))
        and (rest := _ref_filler_units(tokens, start + len(unit), stop, units)) is not None
    ]
    return min(counts) if counts else None


def _ref_match_from(
    tokens: Sequence[Token],
    pattern: lexicon._Pattern,
    word: int,
    at: int,
    units: tuple[tuple[str, ...], ...],
) -> int | None:
    if at >= len(tokens):
        return None
    if not _ref_word_matches(tokens[at], pattern.words[word], pattern.prefix[word]):
        return None
    if word == len(pattern.words) - 1:
        return at + 1
    longest = at + 1 + (MAX_FILLERS * max((len(unit) for unit in units), default=0))
    for following in range(at + 1, min(longest, len(tokens)) + 1):
        gap = _ref_filler_units(tokens, at + 1, following, units)
        if gap is None or gap > MAX_FILLERS:
            continue
        end = _ref_match_from(tokens, pattern, word + 1, following, units)
        if end is not None:
            return end
    return None


def _ref_longest_non_overlapping(hits: list[PhraseHit]) -> list[PhraseHit]:
    ranked = sorted(hits, key=lambda h: (h.start_tok - h.end_tok, h.start_tok, h.via_prefix))
    kept: list[PhraseHit] = []
    for hit in ranked:
        if all(hit.end_tok <= k.start_tok or k.end_tok <= hit.start_tok for k in kept):
            kept.append(hit)
    return kept


def reference_match_phrases(
    tokens: Sequence[Token],
    phrases: Mapping[str, Sequence[str]],
    fillers: Sequence[str] = (),
) -> list[PhraseHit]:
    patterns = [
        pattern
        for key, texts in phrases.items()
        for text in texts
        if (pattern := lexicon._compile(key, text)) is not None
    ]
    units = lexicon._compile_fillers(fillers)
    found: dict[str, list[PhraseHit]] = {}
    for pattern in patterns:
        for i in range(len(tokens)):
            end = _ref_match_from(tokens, pattern, 0, i, units)
            if end is not None:
                hit = PhraseHit(
                    pattern.key,
                    pattern.phrase,
                    i,
                    end,
                    tokens[i].start,
                    tokens[end - 1].end,
                    any(pattern.prefix),
                )
                found.setdefault(pattern.key, []).append(hit)
    hits = [hit for key_hits in found.values() for hit in _ref_longest_non_overlapping(key_hits)]
    return sorted(hits, key=lambda h: (h.start_tok, h.key))


# --- the real phrase sets and sentences ----------------------------------------------------------


def danger_phrases(signs: Sequence[SignDef]) -> dict[str, tuple[str, ...]]:
    """The phrase set the danger-sign matcher builds for `signs`: four kinds per sign, and the
    symptom words."""
    phrases: dict[str, tuple[str, ...]] = {}
    for sign in signs:
        for kind in ("hi", "inh", "dia", "block"):
            texts = getattr(sign, kind)
            if texts:
                phrases[f"{sign.id}|{kind}"] = texts
    for term in load_lexicon().terms:
        phrases[f"{term.id}|term"] = term.hi
    return phrases


@cache
def all_signs() -> tuple[SignDef, ...]:
    return load_signs().signs


@cache
def full_set() -> dict[str, tuple[str, ...]]:
    return danger_phrases(all_signs())


@cache
def set_for(visit_type: str | None) -> dict[str, tuple[str, ...]]:
    if visit_type not in {"antenatal", "newborn", "child"}:
        return full_set()
    return danger_phrases(tuple(sign for sign in all_signs() if visit_type in sign.vt))


@cache
def golden_sentences() -> tuple[tuple[str, str | None], ...]:
    """Every sentence of the golden files (a reply case has a second one), with its visit type."""
    rows: list[tuple[str, str | None]] = []
    for path in sorted(GOLDEN_DIR.glob("[0-9][0-9][0-9]-*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        for field in ("transcript", "prev_transcript"):
            if case.get(field):
                rows.append((case[field], case.get("visit_type")))
    return tuple(rows)


def describe(hits: Sequence[PhraseHit]) -> list[tuple[object, ...]]:
    return [(h.key, h.phrase, h.start_tok, h.end_tok, h.start, h.end, h.via_prefix) for h in hits]


def token_variants(text: str) -> list[list[Token]]:
    """The words of a sentence as the matcher sees them: plain, and with English terms merged."""
    plain = tokenize(normalize(text))
    return [plain, canonicalize_english(plain)]


# --- the golden sentences ------------------------------------------------------------------------

CHUNKS = 12


def test_the_golden_corpus_is_there_to_compare():
    assert len(golden_sentences()) >= 481
    assert len(full_set()) > 50 and sum(len(texts) for texts in full_set().values()) > 7000


@pytest.mark.parametrize("chunk", range(CHUNKS))
def test_index_and_full_scan_agree_on_every_golden_sentence(chunk: int):
    sentences = golden_sentences()[chunk::CHUNKS]
    differences: list[str] = []
    found_any = 0
    for text, visit_type in sentences:
        for tokens in token_variants(text):
            for label, phrases in (("all signs", full_set()), (visit_type, set_for(visit_type))):
                want = reference_match_phrases(tokens, phrases, FILLERS)
                got = match_phrases(tokens, phrases, FILLERS)
                found_any += bool(want)
                if describe(got) != describe(want):
                    differences.append(f"{label}: {text}")
            # the fillers off, and the English terms on their own
            if describe(match_phrases(tokens, set_for(None))) != describe(
                reference_match_phrases(tokens, set_for(None))
            ):
                differences.append(f"no fillers: {text}")
    for text, _ in sentences:
        plain = tokenize(normalize(text))
        english = dict(ENGLISH_CANON)
        if describe(match_phrases(plain, english)) != describe(
            reference_match_phrases(plain, english)
        ):
            differences.append(f"english terms: {text}")
    assert differences == []
    assert found_any > 0, "the chunk found no phrase at all: nothing was compared"


# --- random phrase sets and token sequences ------------------------------------------------------

ODD_PHRASES = ("", "   ", "*", "* *", "खून आ* *", "BP", "Hb", "bp*", "बी पी", "ख*", "खू*", "आ*")
SUFFIXES = ("", "", "", "या", "ता", "ए", "ती")
FILLER_WORDS = sorted({word for filler in FILLERS for word in filler.split()})


@cache
def vocabulary() -> tuple[str, ...]:
    """Words of the real phrase sets (stars removed), of the English terms, and the fillers."""
    words = {
        word.rstrip("*") for texts in full_set().values() for text in texts for word in text.split()
    }
    words |= {word for _, spellings in ENGLISH_CANON for text in spellings for word in text.split()}
    words |= set(FILLER_WORDS) | {"है", "नहीं", "और", "को", "तीन", "दिन", "से"}
    return tuple(sorted(word for word in words if word))


@cache
def real_texts() -> tuple[tuple[str, str], ...]:
    return tuple(
        (key, text) for key, texts in sorted(full_set().items()) for text in texts if text.strip()
    )


def random_phrase_set(rng: random.Random) -> dict[str, list[str]]:
    words = vocabulary()
    phrases: dict[str, list[str]] = {}
    for n in range(rng.randint(1, 6)):
        texts: list[str] = []
        for _ in range(rng.randint(1, 5)):
            roll = rng.random()
            if roll < 0.45:
                texts.append(rng.choice(real_texts())[1])
            elif roll < 0.93:
                picked = [rng.choice(words) for _ in range(rng.randint(1, 4))]
                texts.append(" ".join(w + ("*" if rng.random() < 0.3 else "") for w in picked))
            else:
                texts.append(rng.choice(ODD_PHRASES))
        if rng.random() < 0.2 and texts:
            texts.append(texts[0])  # the same phrase twice under one key
        if rng.random() < 0.2 and texts:
            # another spelling of a phrase, which folds to the same words: two phrases of one key
            # with the same span, of which the one listed first must be kept
            texts.insert(rng.randint(0, len(texts)), texts[0].replace("ा", "ाँ").replace("ाँँ", "ाँ"))
        phrases[f"k{n}|{rng.choice(('hi', 'inh', 'term'))}"] = texts
    if rng.random() < 0.15 and len(phrases) > 1:
        first, *rest = phrases.values()
        phrases[f"dup{len(phrases)}|hi"] = list(first)  # the same phrases under another key
    return phrases


def random_sentence(rng: random.Random, phrases: Mapping[str, Sequence[str]]) -> str:
    """Words that run along the phrases of the set, with fillers and other words between, so that
    many trials do match."""
    words = vocabulary()
    parts: list[str] = []
    for _ in range(rng.randint(0, 4)):
        if rng.random() < 0.7 and phrases:
            texts = rng.choice(list(phrases.values()))
            text = rng.choice(texts) if texts else ""
            for raw in text.split():
                word = raw.rstrip("*")
                parts.append(word + (rng.choice(SUFFIXES) if raw.endswith("*") else ""))
                parts.extend(
                    rng.choice(FILLER_WORDS) for _ in range(rng.choice((0, 0, 0, 1, 2, 3)))
                )
                if rng.random() < 0.08:
                    parts.append(rng.choice(words))
        else:
            parts.extend(rng.choice(words) for _ in range(rng.randint(1, 5)))
    return " ".join(parts)


def random_fillers(rng: random.Random) -> list[str]:
    roll = rng.random()
    if roll < 0.15:
        return []
    if roll < 0.25:
        return list(FILLERS)
    chosen = rng.sample(FILLERS, rng.randint(1, 6))
    if rng.random() < 0.2:
        chosen += ["", "  ", chosen[0]]
    return chosen


TRIAL_CHUNKS = 4
TRIALS_PER_CHUNK = 750  # 3,000 in all


@pytest.mark.parametrize("chunk", range(TRIAL_CHUNKS))
def test_index_and_full_scan_agree_on_random_phrase_sets(chunk: int):
    rng = random.Random(SEED + chunk)
    differences: list[str] = []
    with_hits = with_filler_hits = with_prefix_hits = with_overlap = 0
    for _ in range(TRIALS_PER_CHUNK):
        phrases = random_phrase_set(rng)
        fillers = random_fillers(rng)
        text = random_sentence(rng, phrases)
        tokens = token_variants(text)[rng.randint(0, 1)]
        want = reference_match_phrases(tokens, phrases, fillers)
        got = match_phrases(tokens, phrases, fillers)
        if describe(got) != describe(want):
            differences.append(f"{phrases!r} | {fillers!r} | {text!r}")
        with_hits += bool(want)
        with_prefix_hits += any(h.via_prefix for h in want)
        with_filler_hits += any(h.end_tok - h.start_tok > len(h.phrase.split()) for h in want)
        with_overlap += len(want) > len({h.start_tok for h in want})
    assert differences == []
    # the trials must actually exercise matches, prefix words and long phrases
    assert with_hits > TRIALS_PER_CHUNK // 4
    assert with_prefix_hits > TRIALS_PER_CHUNK // 10
    assert with_filler_hits + with_overlap > 0


def test_trials_cover_a_token_that_carries_an_english_canon():
    rng = random.Random(SEED)
    seen = 0
    for _ in range(300):
        phrases = random_phrase_set(rng)
        tokens = token_variants("बी पी " + random_sentence(rng, phrases))[1]
        assert any(t.canon for t in tokens)
        seen += 1
        assert describe(match_phrases(tokens, phrases, FILLERS)) == describe(
            reference_match_phrases(tokens, phrases, FILLERS)
        )
    assert seen == 300


# --- how the index behaves -----------------------------------------------------------------------


def test_one_index_is_built_per_distinct_phrase_set():
    lexicon._index_for.cache_clear()
    tokens = tokenize(normalize("खून आ रहा है"))
    first = match_phrases(tokens, {"a": ["खून आ*"]})
    second = match_phrases(tokens, {"a": ["खून आ*"]})  # a new dict with the same content
    info = lexicon._index_for.cache_info()
    assert (info.misses, info.hits) == (1, 1)
    assert describe(first) == describe(second) != []
    match_phrases(tokens, {"a": ["खून"]})
    match_phrases(tokens, {"b": ["खून आ*"]})
    assert lexicon._index_for.cache_info().misses == 3


def test_a_phrase_list_changed_after_a_call_is_not_served_from_the_cache():
    texts = ["बुखार"]
    phrases = {"fever": texts}
    tokens = tokenize(normalize("खांसी है"))
    assert match_phrases(tokens, phrases) == []
    texts.append("खांसी")
    assert [h.key for h in match_phrases(tokens, phrases)] == ["fever"]
    texts.clear()
    assert match_phrases(tokens, phrases) == []


def test_the_fillers_of_one_call_do_not_reach_the_next():
    tokens = tokenize(normalize("खून बहुत आ रहा है"))
    phrases = {"bleed": ["खून आ*"]}
    assert match_phrases(tokens, phrases) == []
    spanning = match_phrases(tokens, phrases, ["बहुत"])
    assert [(h.start_tok, h.end_tok) for h in spanning] == [(0, 3)]
    assert match_phrases(tokens, phrases) == []
    assert match_phrases(tokens, phrases, ["भी"]) == []


def test_the_overlap_rule_keeps_what_the_quadratic_rule_kept():
    """`_longest_non_overlapping` no longer compares a hit with every hit kept before it; the hits
    it keeps, and their order, are the same."""
    rng = random.Random(SEED)
    for trial in range(3000):
        size = rng.choice((0, 1, 2, 5, 12, 40))
        spread = rng.choice((3, 8, 30))
        hits = []
        for n in range(size):
            start = rng.randrange(spread)
            end = start + rng.randint(1, 4)
            hits.append(
                PhraseHit("k", f"p{n % 7}", start, end, start * 3, end * 3, rng.random() < 0.4)
            )
        assert lexicon._longest_non_overlapping(hits) == _ref_longest_non_overlapping(hits), trial


def test_the_cost_of_a_text_grows_in_step_with_its_length():
    """Many hits of one phrase are many overlap checks: they must not cost the square of their
    number (the earlier overlap rule took a second for 12,000 words)."""
    phrases = {"place": ["पीएचसी"]}

    def seconds(repeats: int) -> float:
        tokens = tokenize(normalize("पीएचसी " * repeats))
        started = time.process_time()
        assert len(match_phrases(tokens, phrases)) == repeats
        return time.process_time() - started

    assert seconds(8000) < 24 * max(seconds(1000), 0.02)


def test_of_two_phrases_with_the_same_span_the_one_listed_first_is_kept():
    tokens = tokenize(normalize("खांसी"))
    for texts in (["खांसी", "खाँसी"], ["खाँसी", "खांसी"], ["खांसी*", "खाँसी*"]):
        (hit,) = match_phrases(tokens, {"cough": texts})
        assert hit.phrase == texts[0]
        (want,) = reference_match_phrases(tokens, {"cough": texts})
        assert describe([hit]) == describe([want])


def test_a_first_word_that_is_only_a_prefix_is_found_at_every_length():
    tokens = tokenize(normalize("खू खून खूनी"))
    hits = match_phrases(tokens, {"p": ["खू*"], "q": ["खून*"], "r": ["खूनी"]})
    assert [(h.key, h.start_tok) for h in hits] == [
        ("p", 0),
        ("p", 1),
        ("q", 1),
        ("p", 2),
        ("q", 2),
        ("r", 2),
    ]


def test_matching_from_several_threads_gives_the_sequential_answer():
    phrases = set_for(None)
    sentence = "बच्चा दूध नहीं पी रहा और बहुत तेज़ बुखार है खून आ रहा है"
    tokens = token_variants(sentence)[1]
    want = describe(match_phrases(tokens, phrases, FILLERS))
    assert want
    results: list[list[tuple[object, ...]]] = []

    def work() -> None:
        for _ in range(20):
            results.append(describe(match_phrases(tokens, phrases, FILLERS)))

    threads = [threading.Thread(target=work) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(results) == 120 and all(result == want for result in results)


def test_a_repetitive_2000_character_text_does_not_take_seconds():
    """The full scan took 4 to 6 seconds on `खून ` repeated; with the index it takes a fraction."""
    text = ("खून " * 500).strip()
    assert len(text) == 1999
    tokens = tokenize(normalize(text))
    phrases = set_for(None)
    match_phrases(tokens[:5], phrases, FILLERS)  # build the index outside the timing
    started = time.process_time()
    match_phrases(tokens, phrases, FILLERS)
    assert time.process_time() - started < 3.0
