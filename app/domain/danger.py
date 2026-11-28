"""Danger-sign detection with Hindi negation and tense handling.

The app only flags; it never diagnoses, and an empty result is not a statement of safety. A danger
sign is never dropped silently: a sign that is clearly absent ("बुखार नहीं है") is not flagged, but
every doubtful case (past tense, a word the engine was unsure of, a dialect form, a negator that
could not be tied to the sign, a double negation) becomes a yellow "check". Hindi is verb-final, so
a negator follows what it negates. Voice can only add a sign here; removing one is a button's job.

The sign table is data (`data/danger_signs.json`), marked `[assumption: needs clinician review]`.
Pure functions, standard library only.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Literal, cast

from app.domain.lexicon import (
    DATA_DIR,
    Lexicon,
    PhraseHit,
    match_phrases,
    read_data_file,
)
from app.domain.normalize import Token, fold

Level = Literal["red", "check"]
Reason = Literal["", "past", "low_conf", "dialect", "negation_unclear", "negated_past"]

LOW_CONFIDENCE = 0.6  # a recognised word below this makes its hit a "check"
NEGATOR_REACH = 4  # a negator looks back at most this many tokens for what it negates
PAST_REACH = 4  # a past marker this close to a hit, in the same clause, makes it a "check"
FAR_NEGATOR_MIN = 5  # a loose negator this far after a hit (5 to 8 tokens) makes it unclear
FAR_NEGATOR_MAX = 8
_KNOWN_VISIT_TYPES = frozenset({"antenatal", "newborn", "child"})


def _folds(words: Sequence[str]) -> frozenset[str]:
    return frozenset(fold(word) for word in words)


_NEGATORS = _folds(("नहीं", "ना", "न", "बिना"))
_BOUNDARIES = _folds(("लेकिन", "मगर", "पर", "परंतु", "जबकि", "फिर"))
_JOINERS = _folds(("और", "या"))
_PAST_MARKERS = _folds(("था", "थी", "थे", "पहले", "पिछले"))
# "बुखार है ना" ("there is fever, isn't it") is a tag question, not a negation.
_TAG_WORD = fold("ना")
_TAG_LEAD_WORDS = _folds(("है", "हैं"))
# "नहीं उतर", "उतर नहीं": the thing persists, so the negator does not negate a sign before it.
_PERSISTENCE_STEMS = tuple(fold(stem) for stem in ("रुक", "थम", "उतर"))
_PERSISTENCE_WORD = fold("कम")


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


def _applies(sign: SignDef, visit_type: str | None) -> bool:
    """A sign applies to its own visit types. An unknown or "other" visit type gets every sign."""
    return visit_type not in _KNOWN_VISIT_TYPES or visit_type in sign.vt


def bp_flag(sys: int, dia: int, quote: str, visit_type: str | None) -> FlagHit | None:
    """Yellow "check" for a high pregnancy blood pressure; the rule comes from the sign table."""
    for sign in _default_signs().signs:
        rule = sign.rule
        if rule is None or not _applies(sign, visit_type):
            continue
        if sys >= rule.get("sys_gte", 10**6) or dia >= rule.get("dia_gte", 10**6):
            return FlagHit(sign.id, "check", quote, sign.src, "")
    return None


@dataclass(frozen=True)
class _Hit:
    """A place where a sign phrase or a symptom term occurs. `kind` is hi, inh, dia or term."""

    owner: str
    kind: str
    start_tok: int
    end_tok: int
    start: int
    end: int

    @property
    def last_tok(self) -> int:
        return self.end_tok - 1


def _own_key(hit: PhraseHit) -> tuple[str, str]:
    owner, _, kind = hit.key.rpartition("|")
    return owner, kind


def _collect(
    tokens: Sequence[Token], signs: Sequence[SignDef], lex: Lexicon
) -> tuple[list[_Hit], list[_Hit]]:
    """Negatable hits (hi, dia, terms) and the always-positive `inh` hits, after `block` masking."""
    phrases: dict[str, Sequence[str]] = {}
    for sign in signs:
        for kind in ("hi", "inh", "dia", "block"):
            texts = getattr(sign, kind)
            if texts:
                phrases[f"{sign.id}|{kind}"] = texts
    for term in lex.terms:
        phrases[f"{term.id}|term"] = term.hi
    found = [(_own_key(h), h) for h in match_phrases(tokens, phrases)]
    blocked: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for (owner, kind), hit in found:
        if kind == "block":
            blocked[owner].append((hit.start_tok, hit.end_tok))
    negatable: list[_Hit] = []
    positive: list[_Hit] = []
    for (owner, kind), hit in found:
        if kind == "block" or any(s <= hit.start_tok < e for s, e in blocked.get(owner, ())):
            continue
        item = _Hit(owner, kind, hit.start_tok, hit.end_tok, hit.start, hit.end)
        (positive if kind == "inh" else negatable).append(item)
    return negatable, positive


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


def _is_persistence(token: Token) -> bool:
    return token.fold == _PERSISTENCE_WORD or token.fold.startswith(_PERSISTENCE_STEMS)


def _is_tag_question(tokens: Sequence[Token], i: int) -> bool:
    return tokens[i].fold == _TAG_WORD and i > 0 and tokens[i - 1].fold in _TAG_LEAD_WORDS


def _active_negators(tokens: Sequence[Token], masked: set[int]) -> list[int]:
    """Positions of the negators that can negate. A negator inside an `inh` phrase (it is part of
    the sign) or next to a persistence word ("नहीं उतर", "कम नहीं") negates nothing."""
    active: list[int] = []
    for i, token in enumerate(tokens):
        if token.fold not in _NEGATORS or i in masked or _is_tag_question(tokens, i):
            continue
        neighbours = [tokens[j] for j in (i - 1, i + 1) if 0 <= j < len(tokens)]
        if not any(_is_persistence(t) for t in neighbours):
            active.append(i)
    return active


def _negated_hits(
    n: int, tokens: Sequence[Token], hits: Sequence[_Hit], by_last: Mapping[int, list[int]]
) -> set[int]:
    """Indexes of the hits a negator at token `n` negates: the nearest hit before it (within
    NEGATOR_REACH tokens, not across a boundary word) and every hit chained to it by और, या or
    direct adjacency."""
    lowest = max(0, n - NEGATOR_REACH)
    p = n - 1
    while p >= lowest and p not in by_last:
        if tokens[p].fold in _BOUNDARIES:
            return set()
        p -= 1
    if p < lowest:
        return set()
    found: set[int] = set()
    while True:
        group = by_last[p]
        found.update(group)
        q = min(hits[i].start_tok for i in group) - 1
        if q >= 0 and tokens[q].fold in _JOINERS:
            q -= 1
        if q < 0 or tokens[q].fold in _BOUNDARIES or q not in by_last:
            break
        p = q
    spans = [(hits[i].start_tok, hits[i].end_tok) for i in found]
    found.update(
        i
        for i, hit in enumerate(hits)
        if any(hit.start_tok < e and s < hit.end_tok for s, e in spans)
    )
    return found


def _negations(
    tokens: Sequence[Token], hits: Sequence[_Hit], active: Sequence[int]
) -> tuple[dict[int, list[int]], set[int]]:
    """For each hit index the negators that negate it, and the negators that negated something."""
    by_last: dict[int, list[int]] = defaultdict(list)
    for i, hit in enumerate(hits):
        by_last[hit.last_tok].append(i)
    negators_of: dict[int, list[int]] = defaultdict(list)
    consumed: set[int] = set()
    for n in active:
        targets = _negated_hits(n, tokens, hits, by_last)
        if targets:
            consumed.add(n)
        for i in targets:
            negators_of[i].append(n)
    return negators_of, consumed


def _near_past_marker(tokens: Sequence[Token], clause: Sequence[int], hit: _Hit) -> bool:
    lo, hi = max(0, hit.start_tok - PAST_REACH), min(len(tokens), hit.end_tok + PAST_REACH)
    return any(
        tokens[i].fold in _PAST_MARKERS and clause[i] == clause[hit.start_tok]
        for i in range(lo, hi)
    )


def _has_loose_negator(clause: Sequence[int], hit: _Hit, loose: Sequence[int]) -> bool:
    """A negator that negated nothing, in the hit's clause, before it or 5 to 8 tokens after."""
    for n in loose:
        if clause[n] != clause[hit.start_tok] or hit.start_tok <= n < hit.end_tok:
            continue
        if n < hit.start_tok or FAR_NEGATOR_MIN <= n - hit.last_tok <= FAR_NEGATOR_MAX:
            return True
    return False


def _is_low_confidence(tokens: Sequence[Token], indexes: Sequence[int]) -> bool:
    confidences = (tokens[i].conf for i in indexes)
    return any(conf is not None and conf < LOW_CONFIDENCE for conf in confidences)


def _check_reason(
    tokens: Sequence[Token], clause: Sequence[int], hit: _Hit, loose: Sequence[int]
) -> Reason:
    """Why a positive hit is only a "check", or "" when it is a clear positive."""
    if _near_past_marker(tokens, clause, hit):
        return "past"
    if _is_low_confidence(tokens, range(hit.start_tok, hit.end_tok)):
        return "low_conf"
    if hit.kind == "dia":
        return "dialect"
    if _has_loose_negator(clause, hit, loose):
        return "negation_unclear"
    return ""


def _negated_reason(
    tokens: Sequence[Token], clause: Sequence[int], hit: _Hit, negators: Sequence[int]
) -> Reason:
    """A negated hit is hidden only when it is a clean negation: one negator, heard clearly,
    and no past marker. Otherwise it stays visible as a "check"."""
    if _near_past_marker(tokens, clause, hit):
        return "negated_past"
    if len(negators) > 1 or _is_low_confidence(tokens, negators):
        return "negation_unclear"
    return ""


def _flag_rank(flag: FlagHit, start: int) -> tuple[int, int]:
    return (0 if flag.level == "red" else 1, start)


def detect_danger(
    clean: str,
    tokens: Sequence[Token],
    visit_type: str | None,
    signs: SignTable,
    lex: Lexicon,
) -> DangerResult:
    """Danger flags and symptoms in one utterance. `tokens` are NOT canonicalised."""
    sign_by_id = {sign.id: sign for sign in signs.signs}
    applicable = [sign for sign in signs.signs if _applies(sign, visit_type)]
    negatable, positive = _collect(tokens, applicable, lex)
    masked = {i for hit in positive for i in range(hit.start_tok, hit.end_tok)}
    active = _active_negators(tokens, masked)
    negators_of, consumed = _negations(tokens, negatable, active)
    clause = _clause_ids(tokens)
    loose = [n for n in active if n not in consumed]
    best: dict[str, tuple[tuple[int, int], FlagHit]] = {}
    symptoms: dict[str, list[tuple[int, SymptomHit]]] = defaultdict(list)

    def offer(hit: _Hit, negated: bool, reason: Reason) -> None:
        quote = clean[hit.start : hit.end]
        if hit.kind == "term":
            symptoms[hit.owner].append(
                (hit.start, SymptomHit(hit.owner, negated, bool(reason), quote))
            )
            return
        if negated and not reason:
            return
        sign = sign_by_id[hit.owner]
        level: Level = "check" if (reason or sign.lvl == "check") else "red"
        flag = FlagHit(sign.id, level, quote, sign.src, reason)
        rank = _flag_rank(flag, hit.start)
        if sign.id not in best or rank < best[sign.id][0]:
            best[sign.id] = (rank, flag)

    for index, hit in enumerate(negatable):
        if index in negators_of:
            offer(hit, True, _negated_reason(tokens, clause, hit, negators_of[index]))
        else:
            offer(hit, False, _check_reason(tokens, clause, hit, loose))
    for hit in positive:
        offer(hit, False, _check_reason(tokens, clause, hit, loose))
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
