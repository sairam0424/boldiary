"""Hindi scope rules for the danger-sign detector: what a negator can reach, which particles are tag
questions, and what makes a sign past, resolved or only hypothetical.

Hindi is verb-final, so a negator follows what it negates. It belongs to a sign only when nothing
but copula and aspect words stand between them; any other word means the negator belongs to a
different part of the sentence and the sign stays raised. Every word list here is an assumption
for the Hindi of ASHA visits: [assumption: needs clinician review]. Pure functions, standard
library only.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence

from app.domain.normalize import Token, fold


def _folds(words: Sequence[str]) -> frozenset[str]:
    return frozenset(fold(word) for word in words)


# --- negators ---------------------------------------------------------------------------------

NEGATORS = _folds(("नहीं", "ना", "न", "बिना", "नाहीं", "नाही", "नइखे", "नई"))
_DIALECT_NEGATORS = _folds(("नाहीं", "नाही", "नइखे", "नई"))
# These two also mean "new" and the ergative "ने"; they negate only before a copula or the end.
_AMBIGUOUS_NEGATOR_TEXTS = frozenset({"नई", "नै"})
_AI_NEGATOR_TEXT = "नै"  # fold() turns it into "ने", so only its spelling can tell it apart
_COPULAS = _folds(("है", "हैं", "था", "थी", "थे", "थीं"))
_PRESENT_COPULAS = _folds(("है", "हैं"))

# Words that may stand between a sign and the negator that still belongs to it.
_BRIDGE = _folds(
    (
        "है", "हैं", "था", "थी", "थे", "थीं", "रहा", "रही", "रहे", "हो", "हुआ", "हुई", "हुए",
        "गया", "गई", "गयी", "गए", "गये", "आया", "आई", "आए", "भी", "अब", "अभी", "तक", "तो",
        "ही", "बिल्कुल", "बिलकुल", "ज़्यादा", "फिर", "दोबारा", "कभी", "वगैरह", "वगैरा", "आदि",
        "जैसा", "जैसी",
    )
)  # fmt: skip
_SE, _PHIR = fold("से"), fold("फिर")  # "फिर से": the से belongs to the adverb
_KUCH, _LIKE = fold("कुछ"), _folds(("जैसा", "जैसी"))  # "बुखार जैसा कुछ नहीं": no fever at all
_NA_PARTICLE = fold("न")

# "नहीं उतर", "उतर नहीं": the sign is still there, so this negator negates nothing.
_PERSISTENCE_STEMS = tuple(
    fold(stem)
    for stem in (
        "रुक", "थम", "उतर", "ठीक", "बंद", "घट", "छूट", "राहत", "खत्म", "खतम", "हट", "मिट", "सूख",
    )
)  # fmt: skip
_PERSISTENCE_WORDS = _folds(
    ("कम", "गया", "गई", "गयी", "गए", "गये", "जा", "जाता", "जाती", "जाते", "चला", "चली", "चले")
)

# "बुखार है ना": the particle asks for agreement. It is not a negation.
_TAG_PARTICLES = _folds(("ना", "न"))
_NA = fold("ना")
_ADDRESS = _folds(("मैडम", "मैम", "मेम", "जी", "दीदी", "सर", "बहन", "बहनजी"))


def is_negator(tokens: Sequence[Token], i: int) -> bool:
    token = tokens[i]
    if token.fold not in NEGATORS and token.text != _AI_NEGATOR_TEXT:
        return False
    if token.text not in _AMBIGUOUS_NEGATOR_TEXTS:
        return True
    return i + 1 == len(tokens) or tokens[i + 1].fold in _COPULAS


def is_dialect_negator(token: Token) -> bool:
    return token.fold in _DIALECT_NEGATORS or token.text == _AI_NEGATOR_TEXT


def _is_persistence(token: Token) -> bool:
    return token.fold in _PERSISTENCE_WORDS or token.fold.startswith(_PERSISTENCE_STEMS)


def has_persistence_neighbour(tokens: Sequence[Token], i: int) -> bool:
    return any(_is_persistence(tokens[j]) for j in (i - 1, i + 1) if 0 <= j < len(tokens))


def is_tag_question(tokens: Sequence[Token], i: int, noun_ends: Collection[int]) -> bool:
    """A न or ना that ends the sentence after a verb or a copula, or a ना right after है or हैं.
    Straight after a sign noun ("बुखार ना") it is still the word "no"."""
    token = tokens[i]
    if token.fold not in _TAG_PARTICLES or i == 0:
        return False
    if token.fold == _NA and tokens[i - 1].fold in _PRESENT_COPULAS:
        return True
    if not all(t.fold in _ADDRESS for t in tokens[i + 1 :]):
        return False
    return (i - 1) not in noun_ends


def _is_bridge(tokens: Sequence[Token], p: int) -> bool:
    word = tokens[p].fold
    if word in _BRIDGE or word in NEGATORS:
        return True
    follows = tokens[p - 1].fold if p > 0 else ""
    return (word == _SE and follows == _PHIR) or (word == _KUCH and follows in _LIKE)


def is_leading_particle(
    tokens: Sequence[Token], n: int, group_start: int, hit_starts: Collection[int]
) -> bool:
    """A न that opens the next phrase ("बुखार है न खांसी") is not a negator of the sign before it.
    Only the pair "न बुखार है न खांसी" makes the second न negate the first phrase."""
    if tokens[n].fold != _NA_PARTICLE or n + 1 not in hit_starts:
        return False
    return not (group_start > 0 and tokens[group_start - 1].fold == _NA_PARTICLE)


def reach_back(
    tokens: Sequence[Token], n: int, hit_ends: Collection[int], limit: int
) -> int | None:
    """The last token of the sign phrase that the negator at `n` belongs to: walk back over bridge
    words only. Any other word, or more than `limit` tokens, and the negator belongs elsewhere."""
    p = n - 1
    while p >= 0 and n - p <= limit:
        if p in hit_ends:
            return p
        if not _is_bridge(tokens, p):
            return None
        p -= 1
    return None


# --- tense ------------------------------------------------------------------------------------

_STRONG_PAST = _folds(("था", "थी", "थे", "थीं"))  # follows its sign: "बुखार था"
_WEAK_PAST = _folds(("पहले", "पिछले", "पिछली", "पिछला", "बीते", "बीता", "बीती", "कल", "परसों"))
_PRESENT_VERBS = _folds(("रहा", "रही", "रहे", "है", "हैं"))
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
        if tokens[i].fold in _PRESENT_COPULAS:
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
    return any(t.fold in _PRESENT_VERBS for t in tokens[end : end + _PRESENT_REACH])


def _says_after(tokens: Sequence[Token], end: int) -> bool:
    """ "बुखार के बाद ...": the sign is mentioned as something that came before."""
    return [t.fold for t in tokens[end : end + 2]] == [_KE, _BAAD]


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
    return bool(weak) and (negated or not _is_present_statement(tokens, end))


# --- hypothetical and advice ------------------------------------------------------------------

_CONDITION_WORDS = _folds(("अगर", "यदि", "क्या"))
_SUBJUNCTIVE = _folds(
    (
        "आए", "आये", "आएँ", "आएं", "हो", "हों", "फूले", "निकले", "टूटे", "रिसे", "पड़े", "लगे",
        "दिखे", "बढ़े", "जाए", "उठे", "चले",
    )
)  # fmt: skip
_TO, _PAR = fold("तो"), fold("पर")
_OBLIQUE_INFINITIVE = fold("ने")
_THEN_REACH = 3
_CONDITION_REACH = 5


def is_hypothetical(tokens: Sequence[Token], start: int, end: int, verb_ended: bool) -> bool:
    """A condition, advice or a question: "अगर बुखार आए तो", "खून आने पर", "क्या खून आ रहा है"."""
    if any(t.fold in _CONDITION_WORDS for t in tokens[max(0, start - _CONDITION_REACH) : start]):
        return True
    for i in range(end, min(len(tokens), end + _THEN_REACH)):
        if tokens[i].fold == _TO and (
            (i == end and verb_ended) or (i > end and tokens[i - 1].fold in _SUBJUNCTIVE)
        ):
            return True
    return any(
        tokens[j].fold.endswith(_OBLIQUE_INFINITIVE) and tokens[j + 1].fold == _PAR
        for j in range(max(0, end - 1), min(len(tokens) - 1, end + 2))
    )
