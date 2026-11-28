"""Phrase matching over tokens, English canon forms and the symptom lexicon.

A phrase is a string of words. Each word must equal one token (compared by `fold`, so spelling
variants agree); a word that ends with `*` only has to be the start of the token. So `दौरा` does not
match `दौरान`, while `खून आ*` matches `खून आ`, `खून आया` and `खून आ रहा`. Pure functions, standard
library only. The clinical word lists live in `data/lexicon.json` and are marked as assumptions.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.domain.normalize import Token, fold, normalize

DATA_DIR = Path(__file__).parent / "data"
_PREFIX_MARK = "*"


@dataclass(frozen=True)
class PhraseHit:
    """One match. Token indexes are `[start_tok, end_tok)`; `clean[start:end]` is the matched text.
    `via_prefix` is true when the phrase has a `*` word."""

    key: str
    phrase: str
    start_tok: int
    end_tok: int
    start: int
    end: int
    via_prefix: bool


@dataclass(frozen=True)
class _Pattern:
    key: str
    phrase: str
    words: tuple[str, ...]
    prefix: tuple[bool, ...]


def _compile(key: str, phrase: str) -> _Pattern | None:
    words: list[str] = []
    prefix: list[bool] = []
    for raw in phrase.split():
        is_prefix = raw.endswith(_PREFIX_MARK)
        pieces = normalize(raw.rstrip(_PREFIX_MARK)).split()
        for index, piece in enumerate(pieces):
            words.append(fold(piece).lower())
            prefix.append(is_prefix and index == len(pieces) - 1)
    if not words:
        return None
    return _Pattern(key, phrase, tuple(words), tuple(prefix))


def _word_matches(token: Token, word: str, is_prefix: bool) -> bool:
    forms = (
        (token.fold.lower(),) if token.canon is None else (token.fold.lower(), token.canon.lower())
    )
    return any(form == word or (is_prefix and form.startswith(word)) for form in forms)


def _longest_non_overlapping(hits: list[PhraseHit]) -> list[PhraseHit]:
    ranked = sorted(hits, key=lambda h: (h.start_tok - h.end_tok, h.start_tok, h.via_prefix))
    kept: list[PhraseHit] = []
    for hit in ranked:
        if all(hit.end_tok <= k.start_tok or k.end_tok <= hit.start_tok for k in kept):
            kept.append(hit)
    return kept


def match_phrases(tokens: Sequence[Token], phrases: Mapping[str, Sequence[str]]) -> list[PhraseHit]:
    """Every place a phrase of a key occurs in `tokens`, sorted by (start_tok, key).

    Where two matches of one key overlap, only the longest is kept (an exact match beats a prefix
    match of the same span); separate occurrences of a key are all returned.
    """
    patterns = [
        pattern
        for key, texts in phrases.items()
        for text in texts
        if (pattern := _compile(key, text)) is not None
    ]
    found: dict[str, list[PhraseHit]] = {}
    for pattern in patterns:
        size = len(pattern.words)
        for i in range(len(tokens) - size + 1):
            if all(
                _word_matches(tokens[i + j], pattern.words[j], pattern.prefix[j])
                for j in range(size)
            ):
                hit = PhraseHit(
                    pattern.key,
                    pattern.phrase,
                    i,
                    i + size,
                    tokens[i].start,
                    tokens[i + size - 1].end,
                    any(pattern.prefix),
                )
                found.setdefault(pattern.key, []).append(hit)
    hits = [hit for key_hits in found.values() for hit in _longest_non_overlapping(key_hits)]
    return sorted(hits, key=lambda h: (h.start_tok, h.key))


# Spoken English words in Hindi letters (and their Latin spellings) and the form the rest of the
# pipeline works with. Matching is longest first, so "एच बी एन सी" is HBNC and not Hb plus letters.
ENGLISH_CANON: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("BP", ("बीपी", "बी पी", "bp")),
    ("PHC", ("पीएचसी", "पी एच सी", "phc")),
    ("CHC", ("सीएचसी", "सी एच सी", "chc")),
    ("ANM", ("एएनएम", "ए एन एम", "anm")),
    ("MO", ("एमओ", "एम ओ", "mo")),
    ("FRU", ("एफआरयू", "एफ आर यू", "fru")),
    ("IFA", ("आईएफए", "आई एफ ए", "ifa", "आयरन की गोली*")),
    ("Hb", ("हीमोग्लोबिन", "एचबी", "एच बी", "hb")),
    ("kg", ("किलो", "केजी", "kg")),
    ("g", ("ग्राम", "g")),
    ("deg", ("डिग्री", "deg", "degree")),
    ("follow-up", ("फॉलो अप", "फॉलोअप", "फ़ॉलो अप", "follow up", "followup")),
    ("ORS", ("ओआरएस", "ओ आर एस", "ors")),
    ("diarrhoea", ("लूज मोशन", "loose motion")),
    ("ANC", ("एएनसी", "ए एन सी", "anc")),
    ("HBNC", ("एचबीएनसी", "एच बी एन सी", "hbnc")),
)


def _merge(parts: Sequence[Token], canon: str) -> Token:
    confidences = [t.conf for t in parts if t.conf is not None]
    return Token(
        text=" ".join(t.text for t in parts),
        fold=" ".join(t.fold for t in parts),
        start=parts[0].start,
        end=parts[-1].end,
        conf=min(confidences) if confidences else None,
        canon=canon,
    )


def canonicalize_english(tokens: Sequence[Token]) -> list[Token]:
    """Merge the words of each English term into one token that carries its `canon`."""
    hits = match_phrases(tokens, dict(ENGLISH_CANON))
    by_start: dict[int, PhraseHit] = {}
    taken = [False] * len(tokens)
    for hit in sorted(hits, key=lambda h: (h.start_tok - h.end_tok, h.start_tok)):
        if not any(taken[hit.start_tok : hit.end_tok]):
            by_start[hit.start_tok] = hit
            taken[hit.start_tok : hit.end_tok] = [True] * (hit.end_tok - hit.start_tok)
    merged: list[Token] = []
    i = 0
    while i < len(tokens):
        chosen = by_start.get(i)
        if chosen is None:
            merged.append(tokens[i])
            i += 1
        else:
            merged.append(_merge(tokens[chosen.start_tok : chosen.end_tok], chosen.key))
            i = chosen.end_tok
    return merged


def read_data_file(path: Path) -> dict[str, Any]:
    """Read one of the JSON data files; it must hold an object."""
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"{path.name}: expected a JSON object")
    return data


@dataclass(frozen=True)
class Term:
    id: str
    en: str
    hi: tuple[str, ...]


@dataclass(frozen=True)
class Lexicon:
    """Symptom words. `status` carries the clinician-review marker of the data file."""

    terms: tuple[Term, ...]
    status: str = ""

    def phrases(self) -> dict[str, tuple[str, ...]]:
        return {term.id: term.hi for term in self.terms}


def load_lexicon(path: Path | None = None) -> Lexicon:
    data = read_data_file(path or DATA_DIR / "lexicon.json")
    try:
        terms = tuple(
            Term(str(row["id"]), str(row["en"]), tuple(str(p) for p in row["hi"]))
            for row in data["terms"]
        )
    except (KeyError, TypeError) as error:
        raise ValueError(f"lexicon.json: malformed term list ({error!r})") from error
    return Lexicon(terms, str(data.get("status", "")))
