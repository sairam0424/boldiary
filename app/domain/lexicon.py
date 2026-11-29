"""Phrase matching over tokens, English canon forms and the symptom lexicon.

A phrase is a string of words. Each word must equal one token (compared by `fold`, so spelling
variants agree); a word that ends with `*` only has to be the start of the token. So `दौरा` does not
match `दौरान`, while `खून आ*` matches `खून आ`, `खून आया` and `खून आ रहा`. Pure functions, standard
library only. The clinical word lists live in `data/lexicon.json` and are marked as assumptions.

A caller may pass `fillers`: spoken words ("बहुत", "भी", "कल से") that can sit between the words
of a phrase without changing it. At most `MAX_FILLERS` of them are tolerated in one gap, never
before the first or after the last word of a phrase. `match_split` is the wider net for the words
that no list can foresee: it finds a phrase whose words all occur in order with other words wedged
between them.
"""

from __future__ import annotations

import json
from bisect import bisect_left
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import cache, lru_cache
from pathlib import Path
from types import MappingProxyType
from typing import Any

from app.domain.normalize import Token, fold, normalize

DATA_DIR = Path(__file__).parent / "data"
_PREFIX_MARK = "*"
MAX_FILLERS = 2  # a phrase tolerates at most this many filler words between two of its words
SHORT_STEM = 2  # a split phrase's prefix word this short may add only `SHORT_STEM` letters
INDEX_CACHE_SIZE = 32  # phrase sets kept indexed: each mix of visit types, and the English terms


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


@cache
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


def _forms(token: Token) -> tuple[str, ...]:
    """The lower-case spellings a phrase word is compared with: the token's fold, then its canon."""
    if token.canon is None:
        return (token.fold.lower(),)
    return (token.fold.lower(), token.canon.lower())


def _word_matches(
    forms: tuple[str, ...], word: str, is_prefix: bool, max_extra: int | None = None
) -> bool:
    """`max_extra` limits how many letters a prefix match may add to the stem."""
    return any(
        form == word
        or (
            is_prefix
            and form.startswith(word)
            and (max_extra is None or len(form) - len(word) <= max_extra)
        )
        for form in forms
    )


def _longest_non_overlapping(hits: list[PhraseHit]) -> list[PhraseHit]:
    """Longest first, then leftmost, then exact before prefix; a hit is kept unless it overlaps one
    that was kept before it. Kept hits never overlap, so their spans are held in token order, and
    a new hit can only overlap the last of them that starts before it ends: the cost of a text
    grows with its length, not with the square of the number of hits."""
    ranked = sorted(hits, key=lambda h: (h.start_tok - h.end_tok, h.start_tok, h.via_prefix))
    kept: list[PhraseHit] = []
    starts: list[int] = []
    ends: list[int] = []
    for hit in ranked:
        after = bisect_left(starts, hit.end_tok)  # `after` kept hits start before this one ends
        if after and ends[after - 1] > hit.start_tok:
            continue
        starts.insert(after, hit.start_tok)
        ends.insert(after, hit.end_tok)
        kept.append(hit)
    return kept


def _compile_fillers(fillers: Sequence[str]) -> tuple[tuple[str, ...], ...]:
    """Each filler (one or more words, like "कल से") as the folded words it is made of."""
    units = (tuple(fold(word).lower() for word in normalize(text).split()) for text in fillers)
    return tuple(unit for unit in units if unit)


@dataclass(frozen=True)
class _PhraseIndex:
    """The patterns of one phrase set, in phrase order, filed by their first word, so that a token
    is only tried against the patterns that can start with it. `exact` holds the patterns whose
    first word must equal the token, `prefix` those whose first word ends in `*`; the dictionaries
    hold positions in `patterns`, and `prefix_lengths` the lengths the prefix words have."""

    patterns: tuple[_Pattern, ...]
    exact: Mapping[str, tuple[int, ...]]
    prefix: Mapping[str, tuple[int, ...]]
    prefix_lengths: tuple[int, ...]

    def starting_with(self, forms: tuple[str, ...]) -> set[int]:
        """Positions of exactly the patterns whose first word `_word_matches` accepts for a token
        with these `forms`."""
        found: set[int] = set()
        for form in forms:
            found.update(self.exact.get(form, ()))
            for length in self.prefix_lengths:
                if length > len(form):
                    break
                found.update(self.prefix.get(form[:length], ()))
        return found


type _PhraseSet = tuple[tuple[str, tuple[str, ...]], ...]


@lru_cache(maxsize=INDEX_CACHE_SIZE)
def _index_for(phrase_set: _PhraseSet) -> _PhraseIndex:
    patterns = tuple(
        pattern
        for key, texts in phrase_set
        for text in texts
        if (pattern := _compile(key, text)) is not None
    )
    exact: dict[str, list[int]] = {}
    prefix: dict[str, list[int]] = {}
    for number, pattern in enumerate(patterns):
        filed = prefix if pattern.prefix[0] else exact
        filed.setdefault(pattern.words[0], []).append(number)
    return _PhraseIndex(
        patterns,
        MappingProxyType({word: tuple(numbers) for word, numbers in exact.items()}),
        MappingProxyType({word: tuple(numbers) for word, numbers in prefix.items()}),
        tuple(sorted({len(word) for word in prefix})),
    )


class _Scan:
    """One call of `match_phrases`: the spellings of its tokens and its fillers. How many filler
    words fill the gap between two token positions is asked for again and again while the patterns
    are tried, so each answer is kept for the length of the call (and no longer)."""

    def __init__(self, tokens: Sequence[Token], units: tuple[tuple[str, ...], ...]) -> None:
        self._forms = tuple(_forms(token) for token in tokens)
        self._units = units
        self._reach = MAX_FILLERS * max((len(unit) for unit in units), default=0)
        self._gaps: dict[tuple[int, int], int | None] = {}

    def starts(self, index: _PhraseIndex) -> list[tuple[int, int]]:
        """(pattern position, token position) of every pattern whose first word fits the token,
        in the order the full scan would reach them: by pattern, then by token."""
        return sorted(
            (number, at)
            for at, forms in enumerate(self._forms)
            for number in index.starting_with(forms)
        )

    def _filler_units(self, start: int, stop: int) -> int | None:
        """The fewest filler words that make up the tokens `start` to `stop`, or `None` if
        something else is in them. "कल से" is one filler word of two tokens."""
        if start == stop:
            return 0
        if (start, stop) not in self._gaps:
            counts = [
                rest + 1
                for unit in self._units
                if start + len(unit) <= stop
                and all(self._forms[start + k][0] == word for k, word in enumerate(unit))
                and (rest := self._filler_units(start + len(unit), stop)) is not None
            ]
            self._gaps[(start, stop)] = min(counts) if counts else None
        return self._gaps[(start, stop)]

    def match_from(self, pattern: _Pattern, word: int, at: int) -> int | None:
        """The token after the last word, when `pattern.words[word:]` matches from token `at` on,
        allowing up to `MAX_FILLERS` filler words between two phrase words; otherwise `None`."""
        if at >= len(self._forms):
            return None
        if not _word_matches(self._forms[at], pattern.words[word], pattern.prefix[word]):
            return None
        if word == len(pattern.words) - 1:
            return at + 1
        longest = at + 1 + self._reach
        for following in range(at + 1, min(longest, len(self._forms)) + 1):
            gap = self._filler_units(at + 1, following)
            if gap is None or gap > MAX_FILLERS:
                continue
            end = self.match_from(pattern, word + 1, following)
            if end is not None:
                return end
        return None


def match_phrases(
    tokens: Sequence[Token],
    phrases: Mapping[str, Sequence[str]],
    fillers: Sequence[str] = (),
) -> list[PhraseHit]:
    """Every place a phrase of a key occurs in `tokens`, sorted by (start_tok, key).

    Where two matches of one key overlap, only the longest is kept (an exact match beats a prefix
    match of the same span); separate occurrences of a key are all returned. With `fillers`, up to
    `MAX_FILLERS` of them may stand between two words of a phrase; the hit then spans them.

    A phrase set is indexed by the first word of its phrases the first time it is seen (see
    `_PhraseIndex`), so a token is only tried against the phrases that can start with it. The
    index only leaves out phrases whose first word the token cannot match: the hits, and their
    order, are those of trying every phrase at every token.
    """
    index = _index_for(tuple((key, tuple(texts)) for key, texts in phrases.items()))
    scan = _Scan(tokens, _compile_fillers(fillers))
    found: dict[str, list[PhraseHit]] = {}
    for number, i in scan.starts(index):
        pattern = index.patterns[number]
        end = scan.match_from(pattern, 0, i)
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
    hits = [hit for key_hits in found.values() for hit in _longest_non_overlapping(key_hits)]
    return sorted(hits, key=lambda h: (h.start_tok, h.key))


def _stem_matches(token: Token, word: str, is_prefix: bool) -> bool:
    """`_word_matches`, but a prefix word of one or two letters ("आ*", "जा*") stands for a verb
    form: it adds no more than `SHORT_STEM` letters ("आया" yes, "ऑपरेशन" no). Words that stand next
    to each other need no such guard; a wedge makes the match loose."""
    max_extra = SHORT_STEM if len(word) <= SHORT_STEM else None
    return _word_matches(_forms(token), word, is_prefix, max_extra)


def _split_from(
    tokens: Sequence[Token],
    pattern: _Pattern,
    word: int,
    prev: int,
    budget: int,
    slack: int,
    cost: Callable[[int], int | None],
) -> tuple[int, int] | None:
    """`(end, wedged)` of the best way to place `pattern.words[word:]` after the token at `prev`,
    with at most `budget` other words wedged in, of a total `cost` of at most `slack`, and only
    tokens that have a cost (`None` is a token that may not sit); `None` when there is none."""
    if word == len(pattern.words):
        return prev + 1, 0
    best: tuple[int, int] | None = None
    spent = 0
    for at in range(prev + 1, min(len(tokens), prev + 2 + budget)):
        gap = at - prev - 1
        if gap:
            price = cost(at - 1)
            if price is None or spent + price > slack:
                break
            spent += price
        if not _stem_matches(tokens[at], pattern.words[word], pattern.prefix[word]):
            continue
        rest = _split_from(tokens, pattern, word + 1, at, budget - gap, slack - spent, cost)
        if rest is not None and (best is None or rest[1] + gap < best[1]):
            best = (rest[0], rest[1] + gap)
    return best


_Index = tuple[dict[str, tuple[_Pattern, ...]], dict[str, tuple[_Pattern, ...]]]


@cache
def _first_word_index(frozen: tuple[tuple[str, tuple[str, ...]], ...]) -> _Index:
    """The splittable patterns (two words or more) by their first word: `(exact, by prefix)`."""
    exact: dict[str, list[_Pattern]] = {}
    prefixed: dict[str, list[_Pattern]] = {}
    for key, texts in frozen:
        for text in texts:
            pattern = _compile(key, text)
            if pattern is not None and len(pattern.words) > 1:
                table = prefixed if pattern.prefix[0] else exact
                table.setdefault(pattern.words[0], []).append(pattern)
    return (
        {word: tuple(found) for word, found in exact.items()},
        {word: tuple(found) for word, found in prefixed.items()},
    )


def _starting_with(token: Token, index: _Index) -> list[_Pattern]:
    """The patterns whose first word the token can be: one dictionary look-up per prefix length
    instead of a scan of the whole table."""
    exact, prefixed = index
    found: list[_Pattern] = []
    forms = {token.fold.lower()} | ({token.canon.lower()} if token.canon is not None else set())
    for form in forms:
        found.extend(exact.get(form, ()))
        for size in range(1, len(form) + 1):
            found.extend(prefixed.get(form[:size], ()))
    return found


def match_split(
    tokens: Sequence[Token],
    phrases: Mapping[str, Sequence[str]],
    max_wedged: int,
    cost: Callable[[int], int | None],
    max_cost: int,
) -> list[PhraseHit]:
    """Every place where all the words of a phrase occur in order with other words wedged between
    them: at least one and at most `max_wedged` in all, never before the first or after the last
    word. `cost` says what a token may do inside a wedge (called with its index): `None` when it
    may not sit there, else what it costs; the costs of one match add up to at most `max_cost`
    (a word the caller knows costs 0, any other word 1). A phrase with fewer than two words cannot
    be split. A match with nothing wedged is `match_phrases`' to find, so it is not returned here.
    The hit spans the wedged words; where two matches of one key overlap, only the longest is
    kept."""
    index = _first_word_index(tuple((key, tuple(texts)) for key, texts in phrases.items()))
    found: dict[str, list[PhraseHit]] = {}
    for i, token in enumerate(tokens):
        for pattern in _starting_with(token, index):
            if not _stem_matches(token, pattern.words[0], pattern.prefix[0]):
                continue
            best = _split_from(tokens, pattern, 1, i, max_wedged, max_cost, cost)
            if best is None or best[1] == 0:
                continue
            end = best[0]
            hit = PhraseHit(
                pattern.key,
                pattern.phrase,
                i,
                end,
                token.start,
                tokens[end - 1].end,
                any(pattern.prefix),
            )
            found.setdefault(pattern.key, []).append(hit)
    hits = [
        hit for key_hits in found.values() for hit in _longest_in_coverage(key_hits, len(tokens))
    ]
    return sorted(hits, key=lambda h: (h.start_tok, h.key))


def _longest_in_coverage(hits: list[PhraseHit], size: int) -> list[PhraseHit]:
    """`_longest_non_overlapping` with a table of the covered tokens instead of a scan of the kept
    hits: a long text can hold thousands of split matches of one key."""
    covered = [False] * size
    kept: list[PhraseHit] = []
    for hit in sorted(hits, key=lambda h: (h.start_tok - h.end_tok, h.start_tok, h.via_prefix)):
        if not any(covered[hit.start_tok : hit.end_tok]):
            kept.append(hit)
            covered[hit.start_tok : hit.end_tok] = [True] * (hit.end_tok - hit.start_tok)
    return kept


# The vocabulary of a split sign phrase (`danger._split_hits`): at most MAX_SPLIT_WORDS words may be
# wedged into a phrase. A word that says when, how long, how often, how much, how it looks or where
# from (SPLIT_WEDGE) and a number cost nothing; a word that no list knows costs one, and a wedge may
# hold MAX_UNKNOWN_WEDGE of them. [assumption: needs clinician review]
MAX_SPLIT_WORDS = 6
MAX_UNKNOWN_WEDGE = 1
SPLIT_WEDGE = frozenset(
    fold(word)
    for word in (
        # when, how long, how often
        "दिन", "दिनों", "रात", "रातों", "सुबह", "शाम", "दोपहर", "सवेरे", "हफ्ते", "हफ्ता", "महीने",
        "घंटे", "घंटा", "मिनट", "कल", "आज", "परसों", "पिछले", "पिछली", "पहले", "बाद", "तक", "से",
        "में", "अब", "अभी", "तब", "सारा", "सारी", "सारे", "पूरा", "पूरी", "पूरे", "भर",
        "लगातार", "कभी", "हमेशा", "हर", "रोज़", "रोज", "बार", "बीच", "एक", "दो", "तीन", "चार",
        "पाँच", "छह", "सात", "आठ", "नौ", "दस", "कई", "आधा", "आधी", "ठीक", "तरह", "ढंग", "सही",
        "अचानक", "दोबारा", "दुबारा", "दूसरे", "दूसरी", "तीसरे", "तीसरी", "अगले", "अगली", "अक्सर",
        "लगभग", "करीब", "तकरीबन", "वापस", "बारी", "रह",
        # how much, how
        "भी", "ही", "तो", "थोड़ा", "थोड़ी", "सा", "सी", "कम", "ज़्यादा", "बहुत", "बिल्कुल", "बिलकुल",
        "काफ़ी", "ज़रा", "जल्दी", "धीरे", "तेज़", "खूब", "बेहद", "घणा", "घणी", "घणे", "ज़ोर", "जोर",
        "रुक", "थम", "कर", "भारी", "अधिक", "ढेर", "बस", "सिर्फ",
        # how it looks
        "काला", "काली", "काले", "लाल", "गुलाबी", "भूरा", "भूरी", "पीला", "पीली", "हरा", "हरी",
        "गहरा", "गहरी", "हल्का", "हल्की", "हल्के", "गाढ़ा", "गाढ़ी", "पतला", "पतली", "ताज़ा",
        "ताज़ी", "साफ़", "थक्के", "थक्कों", "थक्का", "बूँद", "बूँदें",
        # where from, and to whom
        "नीचे", "ऊपर", "अंदर", "बाहर", "पीछे", "आगे", "पेट", "कमर", "योनि", "को", "इनको", "उनको",
        "उसको", "इसको", "इन्हें", "उन्हें", "उसे", "इसे",
    )
)  # fmt: skip
# Words that start another clause or link the sign noun to another noun or verb stop a wedge for
# good: a genitive or ergative marker, a copula, a measurement, a test, "normal" ("खून की रिपोर्ट आ
# गई", "बच्चे की दादी को मिर्गी आती है", "ब्लड प्रेशर 120/80 आया"). `danger` adds the clause words.
WEDGE_STOP_WORDS = frozenset(
    fold(word)
    for word in (
        "की", "का", "के", "कि", "ने", "है", "हैं", "था", "थी", "थे", "थीं",
        "रिपोर्ट", "जाँच", "जांच", "टेस्ट", "सैंपल", "रिज़ल्ट", "नतीजा", "हीमोग्लोबिन", "एचबी", "वज़न",
        "वजन", "वेट", "तापमान", "टेम्परेचर", "थर्मामीटर", "डिग्री", "प्रेशर", "प्रेसर", "चाप", "कोनी",
        "कोणी", "सामान्य", "नॉर्मल", "नार्मल",
    )
)  # fmt: skip
# A phrase that counts or times by itself ("पैड हर घंटे", "पैड बार बार भीगा") says something else once
# a number stands in it ("हर चार घंटे"): it is never split.
_COUNTED = frozenset(fold(word) for word in ("हर", "घंटे", "घंटा", "मिनट", "बार"))


@cache  # the same phrases are asked for on every utterance
def is_counted(phrase: str) -> bool:
    return any(fold(word.rstrip(_PREFIX_MARK)) in _COUNTED for word in phrase.split())


# Spoken English words in Hindi letters (and their Latin spellings) and the form the rest of the
# pipeline works with. Matching is longest first, so "एच बी एन सी" is HBNC and not Hb plus letters.
ENGLISH_CANON: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "BP",
        (
            "बीपी",
            "बी पी",
            "bp",
            "ब्लड प्रेशर",
            "ब्लड प्रैशर",
            "ब्लडप्रेशर",
            "blood pressure",
            "ब्लड प्रेसर",
            "ब्लडप्रेसर",
            "रक्तचाप",
        ),
    ),  # fmt: skip
    ("PHC", ("पीएचसी", "पी एच सी", "phc")),
    ("CHC", ("सीएचसी", "सी एच सी", "chc")),
    ("ANM", ("एएनएम", "ए एन एम", "anm")),
    ("MO", ("एमओ", "एम ओ", "mo")),
    ("FRU", ("एफआरयू", "एफ आर यू", "fru")),
    ("IFA", ("आईएफए", "आई एफ ए", "ifa", "आयरन की गोली*")),
    ("Hb", ("हीमोग्लोबिन", "एचबी", "एच बी", "hb")),
    ("kg", ("किलो", "केजी", "kg", "किलोग्राम", "kgs", "kilo", "kilogram", "kilograms")),
    ("g", ("ग्राम", "g", "gm", "gms", "gram", "grams")),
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
