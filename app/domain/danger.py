"""Danger-sign detection with Hindi negation and tense handling.

The app only flags; it never diagnoses, and an empty result is not a statement of safety. A danger
sign is never dropped silently: a sign that is clearly absent ("बुखार नहीं है") is not flagged, but
every doubtful case (past tense, a word the engine was unsure of, a dialect form, a negator that
could not be tied to the sign, a double negation, a sign phrase split by other words, a sign of
another visit type) becomes a yellow "check". Hindi is verb-final, so a negator follows what it
negates. A sign heard by voice is only ever added here; removing one is a button's job. (The one
check that is not a heard sign, the high blood pressure derived from a number, follows the number
when she corrects it: see `correct.py`.)

The sign table is data (`data/danger_signs.json`), marked `[assumption: needs clinician review]`.
Pure functions, standard library only.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cache, partial
from itertools import chain, combinations
from pathlib import Path
from typing import Literal, NamedTuple, cast

from app.domain.bp_confusables import CUE_ONE
from app.domain.lexicon import (
    DATA_DIR,
    MAX_SPLIT_WORDS,
    MAX_UNKNOWN_WEDGE,
    SPLIT_WEDGE,
    WEDGE_STOP_WORDS,
    Lexicon,
    PhraseHit,
    is_counted,
    match_phrases,
    match_split,
    read_data_file,
)
from app.domain.normalize import Token, fold
from app.domain.numerals import find_numbers
from app.domain.scope import (
    PRESENT_COPULAS,
    PRESENT_VERBS,
    closes_pair,
    correlative_seconds,
    crossed_degree,
    ends_in_verbal_noun,
    ends_with_verb,
    has_persistence_neighbour,
    is_dialect_negator,
    is_hypothetical,
    is_leading_particle,
    is_negator,
    is_tag_question,
    negates_verb_sign,
    pair_second_items,
    reach_back,
    starts_own_verb,
)
from app.domain.tense import is_past

Level = Literal["red", "check"]
Reason = Literal[
    "",
    "past",
    "low_conf",
    "dialect",
    "negation_unclear",
    "negated_past",
    "hypothetical",
    "split_phrase",
    "other_visit_type",
    "alternative_hearing",
]

LOW_CONFIDENCE = 0.6  # a recognised word below this makes its hit a "check"
NEGATOR_REACH = 4  # a negator looks back at most this many tokens for what it negates
PAST_REACH = 4  # a past marker this close to a hit, in the same clause, makes it a "check"
FAR_NEGATOR_MIN = 5  # a loose negator this far after a hit (5 to 8 tokens) makes it unclear
FAR_NEGATOR_MAX = 8
_KNOWN_VISIT_TYPES = frozenset({"antenatal", "newborn", "child"})


def _folds(words: Sequence[str]) -> frozenset[str]:
    return frozenset(fold(word) for word in words)


_BOUNDARIES = _folds(("लेकिन", "मगर", "पर", "परंतु", "जबकि", "फिर"))
_JOINERS = _folds(("और", "या"))
_HI = fold("ही")
# Spoken fillers that may sit inside a sign phrase: "दूध बिल्कुल नहीं पी रहा" is "दूध नहीं पी रहा",
# "खून अभी भी आ रहा है" is "खून आ रहा है". At most two stand between two words of a phrase, and
# "कल से", "अभी तक" and "का आना" are one filler each. [assumption: needs clinician review]
_FILLERS = (
    "बिल्कुल", "बिलकुल", "भी", "अब", "अभी", "ज़रा", "बहुत", "लगातार", "कल से", "ज़्यादा", "काफ़ी",
    "तेज़", "अभी तक", "अब तक", "का आना", "का बहना", "ही",
)  # fmt: skip

# A sign phrase split by words that no list foresees ("खून चार दिन से आ रहा है", "खून काला आ रहा है")
# is a yellow "check", never silence (vocabulary: `lexicon.SPLIT_WEDGE`). An unknown word may sit
# only in a phrase that ends in a verb, never in one that ends in a noun or an adjective ("आँखें
# लाल") or holds a negator of its own ("बच्चा पी नहीं रहा"). Clause words, a joiner, a negator, a
# copula, a finished verb and a blood-pressure cue stop the wedge for good.
_NEGATED_KINDS = ("|inh", "|dia")  # phrases with a negator of their own: no unknown word inside
_WEDGE_STOPS = (_BOUNDARIES - {fold("फिर")}) | _JOINERS | WEDGE_STOP_WORDS | CUE_ONE
_FILLER_WORDS = _folds([word for filler in _FILLERS for word in filler.split()])
_PHIR, _SE = fold("फिर"), fold("से")  # "फिर से" is "again", it sits inside a phrase; "फिर" starts one
# Two stops that sit in a wedge here: "बीती रात" (last night) is no blood pressure cue, and a के
# right after a verb stem ("रुक रुक के") is the कर of "रुक रुक कर", never a genitive.
_LAST, _KE = fold("बीती"), fold("के")
_PART_OF_DAY = _folds(("रात", "शाम", "सुबह", "दोपहर"))
_INTERMITTENT = _folds(("रुक", "थम"))


@dataclass(frozen=True)
class SignDef:
    id: str
    vt: tuple[str, ...]
    en: str
    label_hi: str
    hi: tuple[str, ...]
    inh: tuple[str, ...]
    dia: tuple[str, ...]
    block: tuple[str, ...]
    src: tuple[str, ...]
    lvl: Level
    rule: Mapping[str, int] | None


@dataclass(frozen=True)
class SignTable:
    status: str
    sources: Mapping[str, str]
    signs: tuple[SignDef, ...]


@dataclass(frozen=True)
class FlagHit:
    code: str
    level: Level
    source_quote: str
    sources: tuple[str, ...]
    reason: Reason


@dataclass(frozen=True)
class SymptomHit:
    id: str
    negated: bool
    uncertain: bool
    source_quote: str


@dataclass(frozen=True)
class DangerResult:
    flags: tuple[FlagHit, ...]
    symptoms: tuple[SymptomHit, ...]


def _strings(row: Mapping[str, object], name: str) -> tuple[str, ...]:
    value = row.get(name) or ()
    if not isinstance(value, list | tuple):
        raise ValueError(f"danger_signs.json: {name} must be a list")
    return tuple(str(item) for item in value)


def _sign_from_row(row: Mapping[str, object]) -> SignDef:
    level = row["lvl"]
    if level not in ("red", "check"):
        raise ValueError(f"danger_signs.json: bad level {level!r}")
    rule = row.get("rule")
    if rule is not None and not isinstance(rule, dict):
        raise ValueError("danger_signs.json: rule must be an object")
    return SignDef(
        id=str(row["id"]),
        vt=_strings(row, "vt"),
        en=str(row["en"]),
        label_hi=str(row["label_hi"]),
        hi=_strings(row, "hi"),
        inh=_strings(row, "inh"),
        dia=_strings(row, "dia"),
        block=_strings(row, "block"),
        src=_strings(row, "src"),
        lvl=cast(Level, level),
        rule={str(k): int(v) for k, v in rule.items()} if rule else None,
    )


def load_signs(path: Path | None = None) -> SignTable:
    data = read_data_file(path or DATA_DIR / "danger_signs.json")
    try:
        signs = tuple(_sign_from_row(row) for row in data["signs"])
        sources = {str(k): str(v) for k, v in data["sources"].items()}
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError(f"danger_signs.json: malformed ({error!r})") from error
    return SignTable(str(data.get("status", "")), sources, signs)


@cache
def _default_signs() -> SignTable:
    return load_signs()


DECIDING_ORIGINS = frozenset({"button", "default"})  # where a visit type that decides came from


def scope_types(
    button: str | None, card: str | None, spoken: str | None = None
) -> tuple[str | None, tuple[str, ...]]:
    """The visit types whose signs are RED, as (main type, further types): the one rule of the first
    turn and of a reply, so the two cannot disagree. A button decides alone. Otherwise the household
    card decides, and a spoken cue ("टीकाकरण", "नवजात"), or the type of an earlier turn, only adds
    its signs. With neither a button nor a card every sign is red: one spoken word cannot narrow
    it. A sign of any other type is not dropped: it is a yellow check (`other_visit_type`)."""
    if button is not None:
        return button, ()
    if card is None:
        return None, ()
    return card, (spoken,) if spoken is not None else ()


def _applies(sign: SignDef, visit_type: str | None, also_types: Sequence[str] = ()) -> bool:
    """A sign is red in its own visit types, and in those of `also_types` (a spoken visit word adds
    its signs, it never removes the card's). An unknown or "other" visit type gets every sign red.
    The signs of the other types are a yellow check: see `detect_danger`."""
    if visit_type not in _KNOWN_VISIT_TYPES:
        return True
    return visit_type in sign.vt or any(kind in sign.vt for kind in also_types)


def _bp_rule_flag(
    quote: str,
    visit_type: str | None,
    raised: Callable[[Mapping[str, int]], bool],
    also_types: Sequence[str] = (),
) -> FlagHit | None:
    """The "check" of the number rule in the sign table when `raised(rule)` holds for it."""
    for sign in _default_signs().signs:
        rule = sign.rule
        if rule is None or not _applies(sign, visit_type, also_types) or not raised(rule):
            continue
        return FlagHit(sign.id, "check", quote, sign.src, "")
    return None


def bp_flag(
    sys: int, dia: int, quote: str, visit_type: str | None, also_types: Sequence[str] = ()
) -> FlagHit | None:
    """Yellow "check" for a high pregnancy blood pressure; the rule comes from the sign table."""
    return _bp_rule_flag(
        quote,
        visit_type,
        lambda rule: sys >= rule.get("sys_gte", 10**6) or dia >= rule.get("dia_gte", 10**6),
        also_types,
    )


def bp_heard_high_flag(
    heard: int, quote: str, visit_type: str | None, also_types: Sequence[str] = ()
) -> FlagHit | None:
    """The same check for a number heard where its place in the reading is unclear (a lone
    systolic, a swapped pair): it counts when it reaches the systolic limit."""
    return _bp_rule_flag(
        quote, visit_type, lambda rule: heard >= rule.get("sys_gte", 10**6), also_types
    )


def bp_said_high_flag(
    quote: str, visit_type: str | None, also_types: Sequence[str] = ()
) -> FlagHit | None:
    """The same check for a blood pressure that was only said to be high, with no number."""
    return _bp_rule_flag(quote, visit_type, lambda rule: True, also_types)


@dataclass(frozen=True)
class _Hit:
    """A place where a sign phrase or a symptom term occurs. `kind` is hi, inh, dia or term;
    `via_prefix` is true when a word was matched by a prefix, which means it is a verb form."""

    owner: str
    kind: str
    start_tok: int
    end_tok: int
    start: int
    end: int
    via_prefix: bool = False
    split: bool = False  # other words stand between the words of the phrase
    phrase: str = ""  # the table phrase that matched

    @property
    def last_tok(self) -> int:
        return self.end_tok - 1

    @property
    def is_single_word(self) -> bool:
        return self.end_tok - self.start_tok == 1


def _own_key(hit: PhraseHit) -> tuple[str, str]:
    owner, _, kind = hit.key.rpartition("|")
    return owner, kind


def _collect(
    tokens: Sequence[Token], signs: Sequence[SignDef], lex: Lexicon
) -> tuple[list[_Hit], list[_Hit], list[tuple[tuple[str, str], PhraseHit]]]:
    """Negatable hits (hi, dia, terms) and the always-positive `inh` hits, after `block` masking,
    and every exact match there was (`block` look-alikes included)."""
    phrases: dict[str, Sequence[str]] = {}
    for sign in signs:
        for kind in ("hi", "inh", "dia", "block"):
            texts = getattr(sign, kind)
            if texts:
                phrases[f"{sign.id}|{kind}"] = texts
    for term in lex.terms:
        phrases[f"{term.id}|term"] = term.hi
    found = [(_own_key(h), h) for h in match_phrases(tokens, phrases, _FILLERS)]
    blocked: dict[str, list[tuple[int, int]]] = defaultdict(list)
    block_hits = [hit for (_, kind), hit in found if kind == "block"]
    for (owner, kind), hit in found:
        if kind == "block":
            blocked[owner].append((hit.start_tok, hit.end_tok))
    negatable: list[_Hit] = []
    positive: list[_Hit] = []
    for (owner, kind), hit in found:
        if kind == "block" or _is_blocked(owner, kind, hit, blocked, block_hits):
            continue
        item = _Hit(
            owner,
            kind,
            hit.start_tok,
            hit.end_tok,
            hit.start,
            hit.end,
            via_prefix=hit.via_prefix,
            phrase=hit.phrase,
        )
        (positive if kind == "inh" else negatable).append(item)
    return negatable, positive, found


def _split_hits(
    tokens: Sequence[Token],
    signs: Sequence[SignDef],
    lex: Lexicon,
    found: Sequence[tuple[tuple[str, str], PhraseHit]],
    *,
    terms: bool = True,
) -> tuple[list[_Hit], list[_Hit]]:
    """The sign phrases and symptom terms that occur with other words wedged between their words
    ("खून चार दिन से आ रहा है", "सिर में दो दिन से दर्द है"), as (negatable, always-positive) hits:
    the exact table cannot list every wedge, so silence is no answer. A split that shares a word
    with an exact hit of its own sign or term, a `block` look-alike included, is that hit's
    business and is dropped; a symptom term is also dropped over any sign's `block` look-alike."""
    taken: dict[str, set[int]] = defaultdict(set)
    for (owner, _), hit in found:
        taken[owner].update(range(hit.start_tok, hit.end_tok))
    block_spans = [(hit.start_tok, hit.end_tok) for (_, kind), hit in found if kind == "block"]
    phrases = {
        f"{sign.id}|{kind}": [text for text in texts if not is_counted(text)]
        for sign in signs
        for kind in ("hi", "inh", "dia")
        if (texts := getattr(sign, kind))
    }
    if terms:
        phrases.update({f"{term.id}|term": list(term.hi) for term in lex.terms})
    exact_signs = [
        (hit.start_tok, hit.end_tok) for (_, kind), hit in found if kind not in ("block", "term")
    ]
    numbers = {i for span in find_numbers(tokens) for i in range(span.start_tok, span.end_tok)}
    cost = partial(_wedge_cost, tokens, numbers)
    open_forms = {key: texts for key, texts in phrases.items() if not key.endswith(_NEGATED_KINDS)}
    known = match_split(tokens, phrases, MAX_SPLIT_WORDS, cost, 0)
    seen = {(hit.key, hit.start_tok, hit.end_tok) for hit in known}
    unknown = [
        hit
        for hit in match_split(tokens, open_forms, MAX_SPLIT_WORDS, cost, MAX_UNKNOWN_WEDGE)
        if (hit.key, hit.start_tok, hit.end_tok) not in seen and _ends_in_verb(tokens, hit)
    ]
    hits: tuple[list[_Hit], list[_Hit]] = ([], [])
    for hit in [*known, *unknown]:
        owner, kind = _own_key(hit)
        span = range(hit.start_tok, hit.end_tok)
        if not taken[owner].isdisjoint(span):
            continue
        blockers = block_spans if kind == "term" else exact_signs
        if any(s < hit.end_tok and hit.start_tok < e for s, e in blockers):
            continue
        item = _Hit(
            owner,
            kind,
            hit.start_tok,
            hit.end_tok,
            hit.start,
            hit.end,
            via_prefix=hit.via_prefix,
            split=True,
            phrase=hit.phrase,
        )
        hits[kind == "inh"].append(item)
    return hits


def _joins_wedge(tokens: Sequence[Token], i: int) -> bool:
    """A stop elsewhere that sits in a wedge here: "बीती रात", and the के of "रुक रुक के"."""
    word = tokens[i].fold
    if word == _LAST:
        return i + 1 < len(tokens) and tokens[i + 1].fold in _PART_OF_DAY
    return word == _KE and i > 0 and tokens[i - 1].fold in _INTERMITTENT


def _wedge_cost(tokens: Sequence[Token], numbers: Collection[int], i: int) -> int | None:
    """What the token at `i` costs inside the wedge of a split sign phrase: `None` when it may not
    sit there (it starts another clause or part of the sentence, see `_WEDGE_STOPS`), 0 for a word
    of `SPLIT_WEDGE` and for a number, 1 for any other word."""
    token = tokens[i]
    if token.fold == _PHIR:
        return 0 if i + 1 < len(tokens) and tokens[i + 1].fold == _SE else None
    if _joins_wedge(tokens, i):
        return 0
    if token.fold in _WEDGE_STOPS or is_negator(tokens, i) or ends_with_verb(token):
        return None
    return 0 if token.fold in SPLIT_WEDGE or i in numbers else 1


def _ends_in_verb(tokens: Sequence[Token], hit: PhraseHit) -> bool:
    """A split phrase ends in a verb when its last word is a verb form or a copula, or a verb stem
    ("आ*", "निकल*") with an auxiliary after it: "खून काला आ रहा है" says "खून आ रहा है", but an
    unknown word in front of a noun or an adjective ("आँखें खून से लाल") makes another phrase."""
    last = tokens[hit.end_tok - 1]
    if ends_with_verb(last) or last.fold in PRESENT_COPULAS:
        return True
    after = tokens[hit.end_tok].fold if hit.end_tok < len(tokens) else ""
    return hit.phrase.split()[-1].endswith("*") and after in PRESENT_VERBS


def _is_blocked(
    owner: str,
    kind: str,
    hit: PhraseHit,
    blocked: Mapping[str, Sequence[tuple[int, int]]],
    block_hits: Sequence[PhraseHit],
) -> bool:
    """A sign hit is blocked by its own sign's look-alike phrases. A symptom term is blocked by any
    sign's, unless the term is itself that phrase ("खून की कमी" is anaemia, not a blood test)."""
    if kind != "term":
        return any(s <= hit.start_tok < e for s, e in blocked.get(owner, ()))
    return any(
        block.start_tok <= hit.start_tok < block.end_tok and block.phrase != hit.phrase
        for block in block_hits
    )


def _clause_ids(tokens: Sequence[Token]) -> list[int]:
    """Clause number of each token; a boundary word (लेकिन, पर ...) belongs to no clause (-1)."""
    ids: list[int] = []
    count = 0
    for token in tokens:
        if token.fold in _BOUNDARIES:
            ids.append(-1)
            count += 1
        else:
            ids.append(count)
    return ids


@dataclass(frozen=True)
class _Spans:
    """Where the hits of one utterance sit, as token indexes."""

    starts: frozenset[int]
    own: frozenset[int]  # every token inside a hit
    noun_ends: frozenset[int]  # last word of a one-word hit: "बुखार ना" is still a "no"
    verb_ends: frozenset[int]  # last word of a hit that ends in a verb: "झटका आया ना" is a tag
    finished_ends: frozenset[int]  # verb_ends without the verbal nouns ("खून आना"): no adverb bridge


def _spans(tokens: Sequence[Token], hits: Sequence[_Hit]) -> _Spans:
    def verb_ended(hit: _Hit) -> bool:
        return hit.via_prefix or ends_with_verb(tokens[hit.last_tok])

    return _Spans(
        starts=frozenset(hit.start_tok for hit in hits),
        own=frozenset(i for hit in hits for i in range(hit.start_tok, hit.end_tok)),
        noun_ends=frozenset(
            hit.last_tok for hit in hits if hit.is_single_word and not verb_ended(hit)
        ),
        verb_ends=frozenset(hit.last_tok for hit in hits if verb_ended(hit)),
        finished_ends=frozenset(
            hit.last_tok
            for hit in hits
            if verb_ended(hit) and not ends_in_verbal_noun(tokens[hit.last_tok])
        ),
    )


def _active_negators(
    tokens: Sequence[Token], masked: set[int], spans: _Spans, pair_seconds: Mapping[int, int]
) -> list[int]:
    """Positions of the negators that can negate. A negator inside an `inh` phrase (it is part of
    the sign), a tag question ("है न") and a negator next to a persistence word ("नहीं उतर",
    "ठीक नहीं", "नहीं टूट रहा") negate nothing. The second न of "न तो X है न Y है" is no tag."""
    return [
        i
        for i in range(len(tokens))
        if is_negator(tokens, i)
        and i not in masked
        and (i in pair_seconds or not _is_tag(tokens, i, spans))
        and not has_persistence_neighbour(tokens, i, spans.own)
    ]


def _is_tag(tokens: Sequence[Token], i: int, spans: _Spans) -> bool:
    return is_tag_question(tokens, i, spans.noun_ends, spans.verb_ends, spans.starts)


def _phrase_end(hits: Sequence[_Hit], start: int) -> int | None:
    """The last token of the longest hit that starts at token `start`, or `None`."""
    ends = [hit.last_tok for hit in hits if hit.start_tok == start]
    return max(ends) if ends else None


def _closing_pairs(
    tokens: Sequence[Token],
    hits: Sequence[_Hit],
    pair_seconds: Mapping[int, int],
    own: Collection[int],
) -> dict[int, int]:
    """For each second न of a pair that closes its first phrase over the phrase's own verb, the
    last token of that phrase. A pair whose first phrase goes on to say that the sign persists, or
    whose second न belongs to another clause, closes nothing."""
    closing: dict[int, int] = {}
    for n, first in pair_seconds.items():
        end = _phrase_end(hits, first)
        if end is not None and closes_pair(tokens, end, n, own):
            closing[n] = end
    return closing


def _negated_hits(
    n: int,
    tokens: Sequence[Token],
    hits: Sequence[_Hit],
    by_last: Mapping[int, list[int]],
    spans: _Spans,
    pair_seconds: Mapping[int, int],
    pair_ends: Mapping[int, int],
) -> tuple[set[int], set[int]]:
    """The hits a negator at token `n` negates, as (clean, unclear). It negates the sign it
    follows over bridge words only, and every hit chained to that one by और or या, or by plain
    adjacency between two symptom words ("बुखार खांसी नहीं है"). A chain never runs through a
    verb or through a sign that is not a symptom word ("दौरा खांसी नहीं है"): such a link is
    cut, or, after और or या, kept but unclear. The second न of a pair ("न तो X बढ़ रही है न Y")
    closes the first phrase even when its own verb stands in the way (`pair_ends`: see
    `closes_pair`). A degree word between the sign and the negator ("बुखार बहुत नहीं") denies
    the degree: the negation is unclear. So is a negator that stands after a copula and starts a
    verb of its own ("बुखार है नहीं खाया"): the sign is there, and the नहीं belongs to the verb."""
    end = reach_back(tokens, n, by_last, NEGATOR_REACH, spans.finished_ends)
    doubtful = end is not None and (
        crossed_degree(tokens, end, n) or (n not in pair_seconds and starts_own_verb(tokens, n))
    )
    if end is None:
        end = pair_ends.get(n)
    if end is None or is_leading_particle(tokens, n, spans.starts, pair_seconds):
        return set(), set()
    clean: set[int] = set(by_last[end])
    unclear: set[int] = set()
    group = by_last[end]
    while True:
        q = min(hits[i].start_tok for i in group) - 1
        joined = q >= 0 and tokens[q].fold in _JOINERS
        q -= 1 if joined else 0
        if q < 0 or tokens[q].fold in _BOUNDARIES or q not in by_last:
            break
        earlier = by_last[q]
        runs_through_verb = q in spans.verb_ends
        if not joined and (
            runs_through_verb
            or any(hits[i].last_tok in spans.verb_ends for i in group)
            or all(hits[i].kind != "term" for i in earlier)
        ):
            break
        group = earlier
        (unclear if runs_through_verb or unclear else clean).update(group)
    if doubtful:
        clean, unclear = set(), clean | unclear
    return _with_overlaps(hits, clean, unclear)


def _with_overlaps(
    hits: Sequence[_Hit], clean: set[int], unclear: set[int]
) -> tuple[set[int], set[int]]:
    """A sign phrase and a symptom term over the same words are negated together."""

    def overlaps(hit: _Hit, found: set[int]) -> bool:
        return any(
            hit.start_tok < hits[i].end_tok and hits[i].start_tok < hit.end_tok for i in found
        )

    more_clean = {i for i, hit in enumerate(hits) if i not in unclear and overlaps(hit, clean)}
    more_unclear = {i for i, hit in enumerate(hits) if overlaps(hit, unclear)}
    return clean | more_clean, unclear | (more_unclear - clean - more_clean)


def _negations(
    tokens: Sequence[Token],
    hits: Sequence[_Hit],
    active: Sequence[int],
    spans: _Spans,
    pair_seconds: Mapping[int, int],
    pair_ends: Mapping[int, int],
) -> tuple[dict[int, list[int]], set[int], set[int]]:
    """For each hit index the negators that negate it, the hits whose negation is only
    probable, and the negators that negated something."""
    by_last: dict[int, list[int]] = defaultdict(list)
    for i, hit in enumerate(hits):
        by_last[hit.last_tok].append(i)
    negators_of: dict[int, list[int]] = defaultdict(list)
    unclear_hits: set[int] = set()
    consumed: set[int] = set()
    for n in active:
        clean, unclear = _negated_hits(n, tokens, hits, by_last, spans, pair_seconds, pair_ends)
        if clean or unclear:
            consumed.add(n)
        unclear_hits |= unclear
        for i in clean | unclear:
            negators_of[i].append(n)
    return negators_of, unclear_hits, consumed


def _verb_negations(
    tokens: Sequence[Token], hits: Sequence[_Hit], loose: Sequence[int]
) -> dict[int, list[int]]:
    """A negator that negated nothing and stands right before a sign that is itself a verb
    ("बदन नहीं अकड़ा", "बच्चा कभी नहीं हांफा") negates that verb: Hindi puts the negator in front of
    its verb. A negator in front of a sign noun ("नहीं बुखार है"), or after another verb ("हिला
    नहीं अकड़ा पड़ा है"), stays doubtful."""
    found: dict[int, list[int]] = defaultdict(list)
    for n in loose:
        for index, hit in enumerate(hits):
            if hit.start_tok == n + 1 and hit.is_single_word and negates_verb_sign(tokens, n):
                found[index].append(n)
    return found


def _has_loose_negator(
    tokens: Sequence[Token],
    clause: Sequence[int],
    hit: _Hit,
    active: Sequence[int],
    loose: Sequence[int],
    opened: Collection[int],
) -> bool:
    """A negator right before the hit ("नहीं बुखार है", "बिना बुखार के", "न ही बुखार"), the phrase
    that the second न of a pair introduces ("न तो X है न ही वो Y है"), or a negator that negated
    nothing and sits 5 to 8 tokens after the hit in its clause."""
    skips_hi = hit.start_tok > 1 and tokens[hit.start_tok - 1].fold == _HI
    if hit.start_tok in opened or any(n == hit.start_tok - (2 if skips_hi else 1) for n in active):
        return True
    for n in loose:
        near_enough = FAR_NEGATOR_MIN <= n - hit.last_tok <= FAR_NEGATOR_MAX
        if near_enough and clause[n] == clause[hit.start_tok]:
            return True
    return False


def _is_low_confidence(tokens: Sequence[Token], indexes: Sequence[int]) -> bool:
    confidences = (tokens[i].conf for i in indexes)
    return any(conf is not None and conf < LOW_CONFIDENCE for conf in confidences)


def _check_reason(
    tokens: Sequence[Token],
    clause: Sequence[int],
    hit: _Hit,
    active: Sequence[int],
    loose: Sequence[int],
    opened: Collection[int],
) -> Reason:
    """Why a positive hit is only a "check", or "" when it is a clear positive."""
    if is_past(tokens, clause, hit.start_tok, hit.end_tok, False, PAST_REACH):
        return "past"
    if is_hypothetical(tokens, clause, hit.start_tok, hit.end_tok, hit.via_prefix):
        return "hypothetical"
    if _is_low_confidence(tokens, range(hit.start_tok, hit.end_tok)):
        return "low_conf"
    if hit.kind == "dia":
        return "dialect"
    if _has_loose_negator(tokens, clause, hit, active, loose, opened):
        return "negation_unclear"
    return ""


def _negated_reason(
    tokens: Sequence[Token],
    clause: Sequence[int],
    hit: _Hit,
    negators: Sequence[int],
    probable_only: bool,
) -> Reason:
    """A negated hit is hidden only when it is a clean negation: one negator, heard clearly, a
    standard spelling, no past marker, and a negator that clearly belongs to it. Otherwise it
    stays visible as a "check"."""
    if is_past(tokens, clause, hit.start_tok, hit.end_tok, True, PAST_REACH):
        return "negated_past"
    if probable_only or len(negators) > 1 or _is_low_confidence(tokens, negators):
        return "negation_unclear"
    if any(is_dialect_negator(tokens[n]) for n in negators):
        return "dialect"
    return ""


def _flag_rank(flag: FlagHit, start: int) -> tuple[int, int]:
    return (0 if flag.level == "red" else 1, start)


@dataclass(frozen=True)
class _Reading:
    """How one hit reads: negated or not, and the reason it is only a "check" ("" for none)."""

    hit: _Hit
    negated: bool
    reason: Reason
    foreign: bool = False  # a sign of another visit type than the one in force


def _read(
    tokens: Sequence[Token], negatable: Sequence[_Hit], positive: Sequence[_Hit]
) -> list[_Reading]:
    """Read every hit of one utterance: which negators reach it, which doubt makes it a check."""
    masked = {i for hit in positive for i in range(hit.start_tok, hit.end_tok)}
    spans = _spans(tokens, [*negatable, *positive])
    pair_seconds = correlative_seconds(tokens, spans.starts, spans.noun_ends)
    pair_ends = _closing_pairs(tokens, negatable, pair_seconds, spans.own)
    active = _active_negators(tokens, masked, spans, pair_seconds)
    negators_of, unclear_hits, consumed = _negations(
        tokens, negatable, active, spans, pair_seconds, pair_ends
    )
    clause = _clause_ids(tokens)
    for index, verb_negators in _verb_negations(
        tokens, negatable, [n for n in active if n not in consumed]
    ).items():
        negators_of[index] = verb_negators  # its own negator beats a chained guess
        unclear_hits.discard(index)
        consumed.update(verb_negators)
    loose = [n for n in active if n not in consumed]
    opened = pair_second_items(tokens, pair_ends, spans.starts)
    readings: list[_Reading] = []
    for index, hit in enumerate(negatable):
        if index in negators_of:
            reason = _negated_reason(tokens, clause, hit, negators_of[index], index in unclear_hits)
            readings.append(_Reading(hit, True, reason))
        elif hit.split and hit.start_tok in opened:  # "न X है न Y है": the second न denies Y too
            readings.append(_Reading(hit, True, _negated_reason(tokens, clause, hit, (), False)))
        else:
            reason = _check_reason(tokens, clause, hit, active, loose, opened)
            readings.append(_Reading(hit, False, reason))
    for hit in positive:
        readings.append(
            _Reading(hit, False, _check_reason(tokens, clause, hit, active, loose, opened))
        )
    return readings


def _readings(
    tokens: Sequence[Token],
    negatable: Sequence[_Hit],
    positive: Sequence[_Hit],
    split: tuple[list[_Hit], list[_Hit]],
) -> list[_Reading]:
    """The readings of the exact hits, then those of the split hits. The split hits are read in a
    second pass that only they report from: they join the exact hits (a negator after one still
    reaches it) but change nothing about how the exact hits read."""
    readings = _read(tokens, negatable, positive)
    if not (split[0] or split[1]):
        return readings
    both = _read(
        tokens,
        sorted([*negatable, *split[0]], key=lambda hit: hit.start_tok),
        [*positive, *split[1]],
    )
    return readings + [reading for reading in both if reading.hit.split]


def _read_signs(
    tokens: Sequence[Token],
    signs: Sequence[SignDef],
    lex: Lexicon,
    split_of: Sequence[SignDef] | None = None,
) -> tuple[list[_Reading], set[int]]:
    """The readings of every hit of `signs` and of the symptom terms in one utterance, and the
    tokens that sit inside an exact match of a sign phrase (a `block` look-alike included). With
    `split_of`, only those signs are searched for split phrases, and no symptom term."""
    negatable, positive, found = _collect(tokens, signs, lex)
    split = _split_hits(tokens, split_of or signs, lex, found, terms=split_of is None)
    readings = _readings(tokens, negatable, positive, split)
    spans = [(hit.start_tok, hit.end_tok) for (_, kind), hit in found if kind != "term"]
    spans += [(r.hit.start_tok, r.hit.end_tok) for r in readings if r.hit.kind != "term"]
    return readings, {i for start, end in spans for i in range(start, end)}


_MOTHER_PREFIXES = ("ANC_", "PNC_")  # the mother's signs; every other sign is the baby's
# The words that say a sentence is about the mother or about the baby. [assumption: needs clinician
# review and a native-speaker read]
_MOTHER_WORDS = _folds(("माँ", "मां", "माता", "बहू", "गर्भवती", "प्रसूता", "औरत", "महिला"))
_BABY_WORDS = _folds(("बच्चा", "बच्चे", "बच्ची", "बच्चों", "नवजात", "शिशु", "बिटिया", "लल्ला"))
SAME_THING_PHRASES = 5  # two signs that list this many phrases alike say the same thing
STEM_MIN = 3  # letters a word needs to count as a stem of another
STEM_TAIL = 2  # letters an ending may add to a stem: सूज, सूजन; but not सिर, सिरदर्द

_Rows = tuple[tuple[str, tuple[str, ...], tuple[str, ...], tuple[str, ...]], ...]


def _is_mothers(sign_id: str) -> bool:
    return sign_id.startswith(_MOTHER_PREFIXES)


def _rows(signs: SignTable) -> _Rows:
    """The phrases of the sign table as one value that can key a cache."""
    return tuple((sign.id, sign.hi, sign.inh, sign.dia) for sign in signs.signs)


def _phrase_owners(rows: _Rows) -> dict[str, set[str]]:
    """For each phrase text of the table, the signs that list it."""
    owners: dict[str, set[str]] = defaultdict(set)
    for sign_id, *kinds in rows:
        for text in chain.from_iterable(kinds):
            owners[text].add(sign_id)
    return owners


def _same_thing(rows: _Rows, owners: Mapping[str, set[str]]) -> dict[str, set[str]]:
    """For each sign, the signs that say the same thing in another visit type: those that list at
    least `SAME_THING_PHRASES` phrases alike, and the signs they are joined to the same way
    (bleeding, fits, fever, breathing, lethargy and feeding of the mother and of the baby). A sign
    that nothing says alike (a cord with pus, a leaking of waters) has wording of its own."""
    shared: Counter[tuple[str, str]] = Counter()
    for listed in owners.values():
        shared.update(combinations(sorted(listed), 2))
    groups = {sign_id: {sign_id} for sign_id, *_ in rows}
    for (first, second), count in shared.items():
        if count >= SAME_THING_PHRASES:
            joined = groups[first] | groups[second]
            for member in joined:
                groups[member] = joined
    return groups


class _Wording(NamedTuple):
    """What the sign table says about whose wording a phrase is. Read only: it is cached."""

    owners: Mapping[str, set[str]]  # each phrase text: the signs that list it
    same: Mapping[str, set[str]]  # each sign: the signs that say the same thing, itself included
    words: Mapping[bool, frozenset[str]]  # the words of the mother's signs (True) or the baby's


@cache
def _wording_of(rows: _Rows) -> _Wording:
    owners = _phrase_owners(rows)
    words = {
        mothers: frozenset(
            word.rstrip("*")
            for text, listed in owners.items()
            if any(_is_mothers(sign_id) == mothers for sign_id in listed)
            for word in text.split()
        )
        for mothers in (True, False)
    }
    return _Wording(owners, _same_thing(rows, owners), words)


def _other_person_signs(
    tokens: Sequence[Token], signs: SignTable, own: Sequence[SignDef], wording: _Wording
) -> list[SignDef]:
    """The signs of another visit type that may be raised as a check: a sign with wording of its
    own ("बच्चे की नाभि से मवाद", "पानी की थैली फट गई": nothing else says it) whoever speaks of
    it, and a sign that other signs say alike (bleeding, fits, fever, breathing, lethargy,
    feeding) only when the sentence names its person: the baby in an antenatal visit ("बच्चा दूध
    नहीं पी रहा"), the mother in a child or a newborn visit ("माँ को खून आ रहा है"). The baby's
    signs of the other age are never raised in a visit that has baby signs of its own (a newborn's
    in a child visit, a child's in a newborn visit): the two lists overlap too much and the earlier
    rounds pinned them silent."""
    has_baby_signs = any(not _is_mothers(sign.id) for sign in own)
    words = {token.fold for token in tokens}
    own_ids = {sign.id for sign in own}
    return [
        sign
        for sign in signs.signs
        if sign.id not in own_ids
        and not (has_baby_signs and not _is_mothers(sign.id))
        and (
            len(wording.same[sign.id]) == 1
            or not words.isdisjoint(_MOTHER_WORDS if _is_mothers(sign.id) else _BABY_WORDS)
        )
    ]


def _read_foreign(
    tokens: Sequence[Token],
    signs: SignTable,
    own: Sequence[SignDef],
    own_pass: tuple[list[_Reading], set[int]],
    lex: Lexicon,
) -> list[_Reading]:
    """The readings of the signs of the other visit types that are raised as a check. The
    over-flagging guard, in one sentence: a sign of another type is raised only through wording
    that is its own and says whom it is about: not through words that an own sign holds (`block`
    look-alikes included) or shares with it, not through a phrase or bare word that the other
    person's signs use as well ("बुखार", "सूजन" name no one), and not as a bare word ("अकड़",
    "सुस्त") of an own sign that is hit (see `_same_thing`); a sign that other signs say alike
    also needs a person the sentence names (`_other_person_signs`). So "खून आ रहा है" in an
    antenatal visit is the antenatal sign alone, while "बच्चे की नाभि से मवाद", or "नाभि से मवाद"
    alone, is the baby's own wording there and a check. Symptom terms are not repeated: the own
    pass has them."""
    own_readings, own_words = own_pass
    wording = _wording_of(_rows(signs))
    foreign = _other_person_signs(tokens, signs, own, wording)
    if not foreign:
        return []
    own_ids = {sign.id for sign in own}
    foreign_ids = {sign.id for sign in foreign}
    candidates = [
        reading
        for reading in _read_signs(tokens, [*own, *foreign], lex, foreign)[0]
        if reading.hit.owner in foreign_ids
        and own_words.isdisjoint(range(reading.hit.start_tok, reading.hit.end_tok))
    ]
    own_hit = {reading.hit.owner for reading in own_readings if reading.hit.owner in own_ids}
    return [
        replace(reading, foreign=True)
        for reading in candidates
        if _names_its_person(reading.hit, wording)
        and not _shares_wording(reading.hit, wording, own_ids)
        and not _repeats_own_sign(reading.hit, wording, own_hit)
    ]


def _names_its_person(hit: _Hit, wording: _Wording) -> bool:
    """The phrase of `hit` says whom it is about: no sign of the other person (mother or baby)
    lists it as well, and it is not one bare word ("सूजन", "तेज़ बुखार") that their signs use."""
    mothers = _is_mothers(hit.owner)
    if any(_is_mothers(other) != mothers for other in wording.owners.get(hit.phrase, ())):
        return False
    words = _content_words(hit.phrase)
    return len(words) != 1 or not _is_word_of(words[0], wording.words[not mothers])


def _content_words(phrase: str) -> list[str]:
    """The words of a table phrase that tell it from another: no `*`, no filler or degree word."""
    words = (word.rstrip("*") for word in phrase.split())
    return [word for word in words if fold(word) not in _FILLER_WORDS]


def _is_word_of(word: str, vocabulary: Collection[str]) -> bool:
    """`word` is in `vocabulary`, or is a stem of one of its words or one a stem of it, when the
    ending is an inflection (at most `STEM_TAIL` letters; a stem needs `STEM_MIN` letters). A
    longer ending makes another word: सिर (head) is no stem of सिरदर्द (headache)."""
    return any(
        word == other
        or (
            STEM_MIN <= len(min(word, other, key=len))
            and len(word) - len(other) in range(-STEM_TAIL, STEM_TAIL + 1)
            and (word.startswith(other) or other.startswith(word))
        )
        for other in vocabulary
    )


def _shares_wording(hit: _Hit, wording: _Wording, own_ids: Collection[str]) -> bool:
    """An own sign says the same thing as the sign of `hit`, and every word of its phrase is a word
    of the phrases the two list alike."""
    if wording.same[hit.owner].isdisjoint(own_ids):
        return False
    vocabulary = {
        word.rstrip("*")
        for text, listed in wording.owners.items()
        if hit.owner in listed and not listed.isdisjoint(own_ids)
        for word in text.split()
    }
    return all(_is_word_of(word, vocabulary) for word in _content_words(hit.phrase))


def _repeats_own_sign(hit: _Hit, wording: _Wording, own_hit: set[str]) -> bool:
    """`hit` is only a bare word ("अकड़", "सुस्त") and an own sign that says the same thing is hit
    in the sentence."""
    return len(_content_words(hit.phrase)) == 1 and not own_hit.isdisjoint(wording.same[hit.owner])


def detect_danger(
    clean: str,
    tokens: Sequence[Token],
    visit_type: str | None,
    signs: SignTable,
    lex: Lexicon,
    *,
    also_types: Sequence[str] = (),
) -> DangerResult:
    """Danger flags and symptoms in one utterance. `tokens` are NOT canonicalised. The signs of
    the visit type and of `also_types` (a household card plus a spoken cue) are raised as they
    read, red when clear. A sign of any other visit type is raised as a yellow check with the
    reason `other_visit_type`, never red and never dropped: a household visit says mother and
    baby in one breath. With no known visit type every sign counts as the visit's own."""
    sign_by_id = {sign.id: sign for sign in signs.signs}
    own = [sign for sign in signs.signs if _applies(sign, visit_type, also_types)]
    own_pass = _read_signs(tokens, own, lex)
    readings = own_pass[0]
    if len(own) < len(signs.signs):
        readings = readings + _read_foreign(tokens, signs, own, own_pass, lex)
    best: dict[str, tuple[tuple[int, int], FlagHit]] = {}
    symptoms: dict[str, list[tuple[int, SymptomHit]]] = defaultdict(list)
    for reading in readings:
        hit = reading.hit
        reason = reading.reason
        if not reading.negated and hit.split and not reason:
            reason = "split_phrase"
        if reading.foreign:
            reason = "other_visit_type" if (reason or not reading.negated) else ""
        quote = clean[hit.start : hit.end]
        if hit.kind == "term":
            symptoms[hit.owner].append(
                (hit.start, SymptomHit(hit.owner, reading.negated, bool(reason), quote))
            )
        elif reason or not reading.negated:
            sign = sign_by_id[hit.owner]
            level: Level = "check" if (reason or sign.lvl == "check") else "red"
            flag = FlagHit(sign.id, level, quote, sign.src, reason)
            rank = _flag_rank(flag, hit.start)
            if sign.id not in best or rank < best[sign.id][0]:
                best[sign.id] = (rank, flag)
    flags = tuple(
        flag for _, flag in sorted(best.values(), key=lambda pair: (pair[0], pair[1].code))
    )
    return DangerResult(flags, _merge_symptoms(symptoms))


def _merge_symptoms(found: Mapping[str, list[tuple[int, SymptomHit]]]) -> tuple[SymptomHit, ...]:
    """One entry per symptom: a positive mention wins over a negated one (nothing is hidden)."""
    merged: list[tuple[int, SymptomHit]] = []
    for symptom_id, items in found.items():
        positives = [item for item in items if not item[1].negated]
        if positives:
            clear = [item for item in positives if not item[1].uncertain]
            start, hit = (clear or positives)[0]
        else:
            start, hit = items[0]
            hit = SymptomHit(symptom_id, True, any(i[1].uncertain for i in items), hit.source_quote)
        merged.append((start, hit))
    return tuple(hit for _, hit in sorted(merged, key=lambda pair: (pair[0], pair[1].id)))
