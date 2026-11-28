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

# Words that may stand between a sign and the negator that still belongs to it. Copula and aspect
# words end a predicate; adverbs and particles only colour the next word, so they bridge a sign
# noun to its negator ("बुखार बिल्कुल नहीं है") but never a finished predicate ("बुखार है अब भी
# नहीं खा रही": the negator starts a new clause). बिना is a preposition, it bridges nothing.
_AUX = _folds(
    (
        "है", "हैं", "था", "थी", "थे", "थीं", "रहा", "रही", "रहे", "हो", "हुआ", "हुई", "हुए",
        "गया", "गई", "गयी", "गए", "गये", "आया", "आई", "आए",
    )
)  # fmt: skip
_ADVERBS = _folds(
    (
        "भी", "अब", "अभी", "तक", "तो", "ही", "बिल्कुल", "बिलकुल", "ज़्यादा", "फिर", "दोबारा",
        "कभी", "वगैरह", "वगैरा", "आदि", "जैसा", "जैसी",
    )
)  # fmt: skip
_EMPHATIC = _folds(("ही", "तो"))  # "बुखार आया ही नहीं": one of these may follow a finished verb
_BINA = fold("बिना")
_SE, _PHIR = fold("से"), fold("फिर")  # "फिर से": the से belongs to the adverb
_KUCH, _LIKE = fold("कुछ"), _folds(("जैसा", "जैसी"))  # "बुखार जैसा कुछ नहीं": no fever at all
_NA_PARTICLE = fold("न")
_HI = fold("ही")

# "नहीं उतर", "उतर नहीं": the sign is still there, so this negator negates nothing.
_PERSISTENCE_STEMS = tuple(
    fold(stem)
    for stem in (
        "रुक", "थम", "उतर", "ठीक", "बंद", "घट", "छूट", "राहत", "खत्म", "खतम", "हट", "मिट", "सूख",
        "टूट", "छोड़", "गिर", "सुधर", "बैठ",
    )
)  # fmt: skip
_PERSISTENCE_WORDS = _folds(
    ("कम", "गया", "गई", "गयी", "गए", "गये", "जा", "जाता", "जाती", "जाते", "चला", "चली", "चले")
)
# "बुखार नहीं टूट रहा": a negated ongoing verb that is not one a sign itself uses to occur
# ("नहीं आ रहा", "नहीं बह रहा") says the sign is still there. [assumption: needs clinician review]
_ONGOING = _folds(("रहा", "रही", "रहे", "रहीं"))
_OCCURRENCE_VERBS = _folds(
    ("आ", "हो", "लग", "पड़", "दिख", "निकल", "बह", "चल", "जा", "चढ़", "फूल", "फट", "रिस", "तप")
)

# Verb forms that end a sign phrase ("झटका आया", "खून बहा") or a finished clause: a ना after
# them is a tag, and a negation never chains back through them to an earlier sign.
_VERB_ENDS = _folds(
    (
        "आ", "आया", "आई", "आए", "आये", "आते", "बहा", "बहता", "बहती", "बहते", "बहने", "बहना",
        "गया", "गई", "गयी", "गए", "गये", "रहा", "रही", "रहे", "हुआ", "हुई", "हुए", "दिखता",
        "दिखती",
    )
)  # fmt: skip

# "बुखार है ना": the particle asks for agreement. It is not a negation.
_TAG_PARTICLES = _folds(("ना", "न"))
_NA = fold("ना")
_ADDRESS = _folds(("मैडम", "मैम", "मेम", "जी", "दीदी", "सर", "बहन", "बहनजी"))
_OPENER_REACH = 4  # "न तो बच्चे को बुखार है": the opener is this close to its phrase
_PAIR_REACH = 5  # "न तो X है न Y है": the second न comes this soon after the first phrase starts


def is_negator(tokens: Sequence[Token], i: int) -> bool:
    token = tokens[i]
    if token.fold not in NEGATORS and token.text != _AI_NEGATOR_TEXT:
        return False
    if token.text not in _AMBIGUOUS_NEGATOR_TEXTS:
        return True
    return i + 1 == len(tokens) or tokens[i + 1].fold in _COPULAS


def is_dialect_negator(token: Token) -> bool:
    return token.fold in _DIALECT_NEGATORS or token.text == _AI_NEGATOR_TEXT


def ends_with_verb(token: Token) -> bool:
    """A sign phrase that ends in this word is a finished verb phrase, not a noun."""
    return token.fold in _VERB_ENDS


def ends_in_verbal_noun(token: Token) -> bool:
    """A sign phrase that ends in a verbal noun ("खून आना", "साँस फूलना") is no finished predicate:
    like a sign noun, it still takes an adverb before its negator ("खून आना अब नहीं है")."""
    return len(token.fold) > len(_NA) and token.fold.endswith(_NA)


def _is_persistence(token: Token) -> bool:
    return token.fold in _PERSISTENCE_WORDS or token.fold.startswith(_PERSISTENCE_STEMS)


def _is_ongoing_other_verb(tokens: Sequence[Token], i: int, own: Collection[int]) -> bool:
    """ "नहीं टूट रहा": the negator is followed by an ongoing verb that is not the sign's own."""
    if i + 2 >= len(tokens) or tokens[i + 2].fold not in _ONGOING:
        return False
    verb = tokens[i + 1].fold
    return (i + 1) not in own and verb not in _OCCURRENCE_VERBS and verb not in _AUX


def has_persistence_neighbour(tokens: Sequence[Token], i: int, own: Collection[int]) -> bool:
    """`own` are the tokens inside sign phrases: a verb the phrase itself holds ("पानी टूटा नहीं")
    is the sign's own and never marks it as persisting."""
    near = (j for j in (i - 1, i + 1) if 0 <= j < len(tokens) and j not in own)
    return any(_is_persistence(tokens[j]) for j in near) or _is_ongoing_other_verb(tokens, i, own)


def _opens_phrase(tokens: Sequence[Token], i: int, hit_starts: Collection[int]) -> bool:
    """A sign phrase starts right after the particle at `i` (a ही may come first: "न ही खांसी")."""
    j = i + 1 + (1 if i + 1 < len(tokens) and tokens[i + 1].fold == _HI else 0)
    return j in hit_starts


def _first_phrase_after(tokens: Sequence[Token], opener: int, hit_starts: Collection[int]) -> int:
    """Start of the sign phrase an opener introduces: the next hit within `_OPENER_REACH` words
    ("ना तो बुखार", "न तो बच्चे को बुखार"), or -1 when a negator comes first."""
    for j in range(opener + 1, min(len(tokens), opener + 1 + _OPENER_REACH)):
        if j in hit_starts:
            return j
        if tokens[j].fold in NEGATORS:
            break
    return -1


def correlative_seconds(tokens: Sequence[Token], hit_starts: Collection[int]) -> set[int]:
    """The second न or ना of "न बुखार है न खांसी" and "ना तो बुखार है ना खून आ रहा है": an opener
    (न or ना) just before a sign phrase, and the next न or ना after that phrase starts."""
    seconds: set[int] = set()
    for opener, token in enumerate(tokens):
        if token.fold not in _TAG_PARTICLES:
            continue
        first = _first_phrase_after(tokens, opener, hit_starts)
        if first < 0:
            continue
        for j in range(first + 1, min(len(tokens), first + 1 + _PAIR_REACH)):
            if tokens[j].fold in _TAG_PARTICLES:
                seconds.add(j)
                break
    return seconds


def is_tag_question(
    tokens: Sequence[Token],
    i: int,
    noun_ends: Collection[int],
    verb_ends: Collection[int],
    hit_starts: Collection[int],
) -> bool:
    """A न or ना that asks for agreement. Right after है or हैं it is a tag, except a न that opens
    the next phrase ("बुखार है न खांसी"). After a finished verb ("झटका आया ना") it is a tag too.
    Elsewhere it is one only at the end of the sentence. Straight after a sign noun ("बुखार ना")
    it is still the word "no"."""
    token = tokens[i]
    if token.fold not in _TAG_PARTICLES or i == 0:
        return False
    before = tokens[i - 1].fold
    if before in _PRESENT_COPULAS:
        return token.fold == _NA or not _opens_phrase(tokens, i, hit_starts)
    if (i - 1) in noun_ends:
        return False
    if all(t.fold in _ADDRESS for t in tokens[i + 1 :]):
        return True
    after_verb = (i - 1) in verb_ends or before in _VERB_ENDS
    return after_verb and not _opens_phrase(tokens, i, hit_starts)


def is_leading_particle(
    tokens: Sequence[Token], n: int, hit_starts: Collection[int], pair_seconds: Collection[int]
) -> bool:
    """A न that opens the next phrase ("बुखार है न खांसी") is not a negator of the sign before it.
    Only the pair "न बुखार है न खांसी" makes the second न negate the first phrase."""
    if n in pair_seconds or tokens[n].fold != _NA_PARTICLE:
        return False
    return _opens_phrase(tokens, n, hit_starts)


def _bridge_kind(tokens: Sequence[Token], p: int) -> str:
    """ "aux", "adverb", "negator" or "" for the word at `p` between a sign and its negator."""
    word = tokens[p].fold
    follows = tokens[p - 1].fold if p > 0 else ""
    if word in _AUX:
        return "aux"
    if word in _ADVERBS or (word == _SE and follows == _PHIR):
        return "adverb"
    if word == _KUCH and follows in _LIKE:
        return "adverb"
    return "negator" if word in NEGATORS and word != _BINA else ""


def _is_emphatic_close(tokens: Sequence[Token], n: int) -> bool:
    """ "बुखार है ही नहीं", "बुखार आया ही नहीं": a ही or तो right before a negator that ends the
    sentence or goes on to a copula stresses the negation instead of starting a new clause."""
    after = tokens[n + 1].fold if n + 1 < len(tokens) else ""
    return tokens[n - 1].fold in _EMPHATIC and (not after or after in _COPULAS)


def reach_back(
    tokens: Sequence[Token],
    n: int,
    hit_ends: Collection[int],
    limit: int,
    verb_ends: Collection[int] = (),
) -> int | None:
    """The last token of the sign phrase that the negator at `n` belongs to: walk back over bridge
    words only. Any other word, or more than `limit` tokens, and the negator belongs elsewhere.
    An adverb is no bridge once the predicate is finished (a copula, an aspect word or a sign
    phrase that ends in a verb stands before it): the negator then starts a new clause."""
    if tokens[n].fold == _BINA:
        return None
    emphatic = n > 0 and _is_emphatic_close(tokens, n)
    crossed_adverb = False
    p = n - 1
    while p >= 0 and n - p <= limit:
        if p in hit_ends:
            return None if crossed_adverb and p in verb_ends else p
        kind = _bridge_kind(tokens, p)
        if not kind or (crossed_adverb and kind == "aux"):
            return None
        crossed_adverb = crossed_adverb or (kind == "adverb" and not (emphatic and p == n - 1))
        p -= 1
    return None


# --- tense ------------------------------------------------------------------------------------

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


# --- hypothetical and advice ------------------------------------------------------------------

_CONDITION_WORDS = _folds(("अगर", "यदि"))
_QUESTION_WORD = fold("क्या")
_DATIVE = fold("को")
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


def _asks_about(tokens: Sequence[Token], k: int, start: int) -> bool:
    """The क्या at `k` asks a yes/no question about the sign phrase that starts at `start`: it
    stands directly in front of it, or in front of the phrase's subject, a noun with को or a
    pronoun like आपको ("क्या बच्चे को झटके आ रहे हैं"). Any other word group between them is an
    exclamation or a request for advice ("क्या बताएं", "क्या हो गया", "क्या दवा दूँ")."""
    gap = start - (k + 1)
    if gap == 0:
        return True
    before = tokens[start - 1].fold
    if gap == 1:
        return len(before) > len(_DATIVE) and before.endswith(_DATIVE)
    return gap == 2 and before == _DATIVE


def _opens_condition(tokens: Sequence[Token], k: int, start: int) -> bool:
    """अगर and यदि open a condition; क्या only when it asks about this sign phrase."""
    word = tokens[k].fold
    return word in _CONDITION_WORDS or (word == _QUESTION_WORD and _asks_about(tokens, k, start))


def is_hypothetical(tokens: Sequence[Token], start: int, end: int, verb_ended: bool) -> bool:
    """A condition, advice or a question: "अगर बुखार आए तो", "खून आने पर", "क्या खून आ रहा है"."""
    if any(
        _opens_condition(tokens, k, start) for k in range(max(0, start - _CONDITION_REACH), start)
    ):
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
