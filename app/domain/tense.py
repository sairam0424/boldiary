"""Tense rules for the danger-sign detector: when a sign is spoken about as past or resolved.

"बुखार था", "कल रात बुखार" and "बुखार उतर गया" make a sign past; a sign that is stated in the
present ("पिछले दो दिन से बुखार है") is not, and "कल" or "परसों" that only name the day of a
follow-up or a referral date nothing. [assumption: needs clinician review] Pure functions,
standard library only.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence

from app.domain.normalize import Token, fold
from app.domain.scope import NEGATORS, PRESENT_COPULAS, PRESENT_VERBS


def _folds(words: Sequence[str]) -> frozenset[str]:
    return frozenset(fold(word) for word in words)


_STRONG_PAST = _folds(("था", "थी", "थे", "थीं"))  # follows its sign: "बुखार था"
_WEAK_PAST = _folds(("पहले", "पिछले", "पिछली", "पिछला", "बीते", "बीता", "बीती", "कल", "परसों"))
# "फॉलो अप कल", "कल पीएचसी जाना": कल and परसों name the day of a follow-up or a referral, they do
# not date the sign. A cue word beside the day word says so; the words of the sign itself never do.
_DAY_WORDS = _folds(("कल", "परसों"))
_FOLLOW_UP_CUES = _folds(("अप", "फॉलोअप", "फॉलो", "फ़ॉलो", "follow", "followup", "up"))
_REFERRAL_CUES = _folds(
    (
        "पीएचसी", "सीएचसी", "एएनएम", "एफआरयू", "एमओ", "अस्पताल", "phc", "chc", "anm", "fru", "mo",
        "जाना", "आना", "भेजा", "भेजी", "रेफर", "refer",
    )
)  # fmt: skip
_DATE_BEFORE, _DATE_AFTER = 2, 2  # how far a cue word may stand from the day word
_RESOLVE_STEMS = tuple(
    fold(stem) for stem in ("रुक", "थम", "उतर", "ठीक", "बंद", "घट", "खत्म", "खतम", "हट", "मिट", "सूख")
)
_RESOLVE_WORDS = _folds(("कम", "चला", "चली", "चले"))
_RESOLVED_ENDERS = _folds(("गया", "गई", "गयी", "गए", "गये", "हुआ", "हुई", "हुए", "चुका", "चुकी", "चुके"))
_HO = fold("हो")
_KE, _BAAD = fold("के"), fold("बाद")
_PRESENT_REACH = 3  # the verb of a present statement follows its sign this closely
_RESOLUTION_REACH = 2


def _hit_clause_window(
    tokens: Sequence[Token], clause: Sequence[int], end: int, reach: int
) -> list[int]:
    """Token indexes after a hit, in its clause, up to a present copula (है ends the statement)."""
    window: list[int] = []
    for i in range(end, min(len(tokens), end + reach)):
        if clause[i] != clause[end - 1]:
            break
        window.append(i)
        if tokens[i].fold in PRESENT_COPULAS:
            break
    return window


def _is_resolution_word(word: str) -> bool:
    return word in _RESOLVE_WORDS or word.startswith(_RESOLVE_STEMS)


def is_resolved(tokens: Sequence[Token], end: int) -> bool:
    """ "बुखार उतर गया", "खून आना बंद हो गया": the sign stopped. "ठीक नहीं हुआ" did not."""
    words = [t.fold for t in tokens[end : end + _RESOLUTION_REACH + 3]]
    for k, word in enumerate(words[:_RESOLUTION_REACH]):
        if word in NEGATORS:
            return False
        if _is_resolution_word(word):
            rest = words[k + 1 :]
            rest = rest[1:] if rest[:1] == [_HO] else rest
            if not rest or rest[0] not in _RESOLVED_ENDERS:
                return False
            return not any(word in NEGATORS for word in rest[1:2])  # "कम हुआ नहीं": it did not
    return False


def _is_present_statement(tokens: Sequence[Token], end: int) -> bool:
    return any(t.fold in PRESENT_VERBS for t in tokens[end : end + _PRESENT_REACH])


def _says_after(tokens: Sequence[Token], end: int) -> bool:
    """ "बुखार के बाद ...": the sign is mentioned as something that came before."""
    return [t.fold for t in tokens[end : end + 2]] == [_KE, _BAAD]


def _is_cue(tokens: Sequence[Token], j: int, sign: range, cues: Collection[str]) -> bool:
    return 0 <= j < len(tokens) and j not in sign and tokens[j].fold in cues


def _is_date_word(tokens: Sequence[Token], i: int, start: int, end: int) -> bool:
    """कल or परसों as the day of a follow-up or a referral ("फॉलो अप कल", "कल पीएचसी जाना"): a
    cue word within two words before it or right after it. A cue that is part of the sign phrase
    (`start` to `end`) does not count, and the second word after it may only be a referral cue, so
    "कल बुखार फॉलो अप" still dates the fever."""
    if tokens[i].fold not in _DAY_WORDS:
        return False
    sign = range(start, end)
    cues = _FOLLOW_UP_CUES | _REFERRAL_CUES
    return (
        any(_is_cue(tokens, j, sign, cues) for j in range(i - _DATE_BEFORE, i))
        or _is_cue(tokens, i + 1, sign, cues)
        or _is_cue(tokens, i + _DATE_AFTER, sign, _REFERRAL_CUES)
    )


def is_past(
    tokens: Sequence[Token],
    clause: Sequence[int],
    start: int,
    end: int,
    negated: bool,
    reach: int,
) -> bool:
    """A sign spoken about as past or resolved. था, थी, थे after the sign, and "पहले", "पिछले",
    "कल" before it, are markers; a sign that is stated in the present ("पिछले दो दिन से बुखार है",
    "पहले से ज़्यादा खून आ रहा है") is not past. A negated sign stays yellow on any marker."""
    after = _hit_clause_window(tokens, clause, end, reach)
    if is_resolved(tokens, end) or _says_after(tokens, end):
        return True
    if any(tokens[i].fold in _STRONG_PAST for i in after):
        return True
    before = range(max(0, start - reach), start)
    weak = [i for i in before if clause[i] == clause[start] and tokens[i].fold in _WEAK_PAST]
    weak += [i for i in after if tokens[i].fold in _WEAK_PAST]
    weak = [i for i in weak if not _is_date_word(tokens, i, start, end)]
    return bool(weak) and (negated or not _is_present_statement(tokens, end))
