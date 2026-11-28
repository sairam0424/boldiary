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
# Degree words: "बुखार बहुत नहीं है" denies the degree, not the fever, so the negation is only
# doubtful (a yellow check). They are bridge words, so the negator still reaches its sign.
# ज़्यादा is a bridge word without that doubt: an earlier round pinned "बुखार ज़्यादा नहीं है" and
# "खून आना ज़्यादा नहीं है" as plain negations. [assumption: needs clinician review]
_DEGREE = _folds(("बहुत", "काफ़ी", "ख़ास", "इतना", "इतनी", "इतने", "उतना", "उतनी", "तेज़"))
_MUCH = fold("ज़्यादा")
# "सिर दर्द इतना नहीं है कि गोली लूँ": इतना ... कि names a consequence ("not so much that ..."), and
# the negator denies that consequence, not the sign: the sign is still there.
_SO_MUCH = _folds(("इतना", "इतनी", "इतने", "उतना", "उतनी", "उतने"))
_THAT, _THAT_REACH = fold("कि"), 3
_ADVERBS = _DEGREE | _folds(
    (
        "भी", "अब", "अभी", "तक", "तो", "ही", "बिल्कुल", "बिलकुल", "ज़्यादा", "फिर", "दोबारा",
        "कभी", "वगैरह", "वगैरा", "आदि", "जैसा", "जैसी",
    )
)  # fmt: skip
_EMPHATIC = _folds(("ही", "तो"))  # "बुखार आया ही नहीं": one of these may follow a finished verb
_BINA = fold("बिना")
_SE, _PHIR = fold("से"), fold("फिर")  # "फिर से": the से belongs to the adverb
_LIKE = _folds(("जैसा", "जैसी"))  # "बुखार जैसा कुछ नहीं": no fever at all
_NA_PARTICLE = fold("न")
_HI = fold("ही")

# "बुखार की कोई शिकायत नहीं", "पानी निकलने जैसी कोई बात नहीं": a complaint noun with its linking
# words is one bridge word, and it only denies the sign when it is the end of the statement. A bare
# "बात" or "चीज़" is a frame only after कोई or कुछ. [assumption: needs clinician review]
_COMPLAINT_NOUNS = _folds(
    ("शिकायत", "दिक्कत", "परेशानी", "तकलीफ़", "समस्या", "प्रॉब्लम", "लक्षण", "निशान", "निशानी")
)
_THING_NOUNS = _folds(("बात", "चीज़"))
_FRAME_LINKS = _folds(("की", "का", "के", "वाली", "वाला", "जैसी", "जैसा"))
_ANY_OF = _folds(("कोई", "कुछ"))
_ALSO = fold("भी")
_OBLIQUE_INFINITIVE = fold("ने")  # "आने", "होने": also "खून आने पर"
# What may follow a negator that denies a whole list or a frame: the end of the sentence, a copula,
# the sign's own occurrence verb ("कुछ नहीं हुआ", "कुछ नहीं आए") or a new clause. Any other verb
# means the negator belongs to it ("बुखार कुछ नहीं खा रही"): the sign stays raised.
_OCCURRED_FORMS = _folds(
    (
        "हुआ", "हुई", "हुए", "आया", "आई", "आए", "आये", "पड़ा", "पड़ी", "पड़े", "दिखा", "दिखी", "दिखे",
        "निकला", "निकली", "निकले", "बहा", "बही", "बहे", "चढ़ा", "चढ़ी", "लगा", "लगी", "लगे", "उठा",
        "उठी", "उठे", "बस", "और", "सब", "लेकिन", "मगर", "पर", "परंतु", "जबकि", "फिर",
    )
)  # fmt: skip
_ECHO_ONSETS = frozenset("वशस")  # "दौरा वौरा", "बुखार शुखार": the echo word swaps the first letter
# "बदन नहीं अकड़ा": a negator right before a sign that is itself a verb negates that verb, but only
# when a subject, a body part or a particle stands in front of the negator. After a verb ("हिला
# नहीं अकड़ा पड़ा है") the negator belongs to that verb and the sign stays doubtful.
_VERB_SIGN_STEMS = tuple(fold(stem) for stem in ("अकड़", "हाँफ"))
_SUBJECT_WORDS = _folds(
    (
        "बदन", "शरीर", "देह", "हाथ", "पैर", "पाँव", "बच्चा", "बच्ची", "बच्चे", "बहू", "माँ", "बेटा",
        "बेटी", "लड़का", "लड़की", "नवजात", "बालक", "लल्ला", "वो", "वह", "वे", "ये", "यह", "उसे",
        "उसको", "इसे", "इनको", "उन्हें", "बहन", "भाभी", "मरीज", "जच्चा", "गर्भवती",
    )
)  # fmt: skip
_BEFORE_VERB_NEGATOR = _SUBJECT_WORDS | _folds(
    ("आज", "रात", "सुबह", "को", "भी", "ही", "तो", "कभी", "अब", "अभी")
)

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
# "खून ज्यादा नहीं जा रहा": after a flow noun and a degree word that are part of the sign, जा is
# the blood going out, not the sign going away ("दर्द बहुत नहीं जा रहा" is the pain staying).
_FLOW_VERBS = _folds(("जा", "जाता", "जाती", "जाते"))
_FLOW_NOUNS = _folds(("खून", "रक्त", "ब्लड", "पानी", "स्राव"))
# "कुछ नहीं चल पा रही": an ability word after the verb makes "कुछ" its object ("can do nothing").
_ABILITY = _folds(("पा", "पाया", "पाई", "पाए", "पाता", "पाती", "पाते", "सकता", "सकती", "सकते"))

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
_CLAUSE_LINKS = _folds(("और", "या", "पर", "लेकिन", "मगर", "परंतु", "जबकि", "फिर", "कि"))
_NA = fold("ना")
_ADDRESS = _folds(("मैडम", "मैम", "मेम", "जी", "दीदी", "सर", "बहन", "बहनजी"))
# A subject word or a form of address after the negator opens a new clause or ends the sentence
# ("पीलापन कुछ नहीं बच्चे की रंगत ठीक", "बुखार कुछ नहीं दीदी").
_DENIAL_NEXT = _COPULAS | _OCCURRENCE_VERBS | _OCCURRED_FORMS | _SUBJECT_WORDS | _ADDRESS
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


def _is_flow_after_degree(tokens: Sequence[Token], i: int, own: Collection[int]) -> bool:
    """ "खून ज्यादा नहीं जा रहा": the negator follows a flow noun and a degree word that are part
    of the sign, so the जा after it is the sign's own flow ("not much goes"), not "does not go
    away"."""
    return (
        i > 1
        and (i - 1) in own
        and (tokens[i - 1].fold in _DEGREE or tokens[i - 1].fold == _MUCH)
        and tokens[i - 2].fold in _FLOW_NOUNS
        and i + 1 < len(tokens)
        and tokens[i + 1].fold in _FLOW_VERBS
    )


def negates_verb_sign(tokens: Sequence[Token], n: int) -> bool:
    """The negator at `n` stands right before a sign that is itself a verb ("बदन नहीं अकड़ा",
    "बच्चा कभी नहीं हांफा") and right after a subject, a body part or a particle."""
    return (
        0 < n
        and n + 1 < len(tokens)
        and tokens[n + 1].fold.startswith(_VERB_SIGN_STEMS)
        and tokens[n - 1].fold in _BEFORE_VERB_NEGATOR
    )


def has_persistence_neighbour(tokens: Sequence[Token], i: int, own: Collection[int]) -> bool:
    """`own` are the tokens inside sign phrases: a verb the phrase itself holds ("पानी टूटा नहीं")
    is the sign's own and never marks it as persisting."""
    if _is_flow_after_degree(tokens, i, own):
        return False
    near = (j for j in (i - 1, i + 1) if 0 <= j < len(tokens) and j not in own)
    return any(_is_persistence(tokens[j]) for j in near) or _is_ongoing_other_verb(tokens, i, own)


def _opens_phrase(tokens: Sequence[Token], i: int, hit_starts: Collection[int]) -> bool:
    """A sign phrase starts right after the particle at `i` (a ही may come first: "न ही खांसी")."""
    j = i + 1 + (1 if i + 1 < len(tokens) and tokens[i + 1].fold == _HI else 0)
    return j in hit_starts


def _first_phrase_after(tokens: Sequence[Token], opener: int, hit_starts: Collection[int]) -> int:
    """Start of the sign phrase an opener introduces: the next hit within `_OPENER_REACH` words
    ("ना तो बुखार", "न तो बच्चे को बुखार"), or -1 when a negator, a verb or a joiner comes first:
    "न पी रहा पैर सूज गए" is a clause of its own, the न does not open the swelling."""
    for j in range(opener + 1, min(len(tokens), opener + 1 + _OPENER_REACH)):
        if j in hit_starts:
            return j
        if tokens[j].fold in NEGATORS or tokens[j].fold in _PAIR_GAP_STOPS:
            break
    return -1


def _is_tag_opener(tokens: Sequence[Token], i: int, hit_starts: Collection[int]) -> bool:
    """A न or ना right after a present copula or a finished verb, with no sign phrase right behind
    it, asks for agreement ("खून आया ना और बुखार भी है"). It opens no pair: a later न would
    otherwise close the fever as denied."""
    return i > 0 and tokens[i - 1].fold in _TAG_AFTER and not _opens_phrase(tokens, i, hit_starts)


def _is_tag_second(tokens: Sequence[Token], j: int) -> bool:
    """A न or ना after a present copula or a finished verb that ends the utterance, or is followed
    by a joiner or a form of address ("आया ना और बुखार भी है", "है न दीदी"): a tag, no second."""
    if j == 0 or tokens[j - 1].fold not in _TAG_AFTER:
        return False
    after = tokens[j + 1].fold if j + 1 < len(tokens) else ""
    return not after or after in _CLAUSE_LINKS or after in _ADDRESS


def correlative_seconds(tokens: Sequence[Token], hit_starts: Collection[int]) -> dict[int, int]:
    """The second न or ना of "न बुखार है न खांसी" and "ना तो बुखार है ना खून आ रहा है": an opener
    (न or ना) just before a sign phrase, and the next न or ना after that phrase starts. Each
    second is mapped to the start of the first phrase it closes. A tag question ("खून आया ना")
    is neither an opener nor a second, so an affirmed sign never closes as denied because of one."""
    seconds: dict[int, int] = {}
    for opener, token in enumerate(tokens):
        if token.fold not in _TAG_PARTICLES:
            continue
        first = _first_phrase_after(tokens, opener, hit_starts)
        if first < 0 or _is_tag_opener(tokens, opener, hit_starts):
            continue
        for j in range(first + 1, min(len(tokens), first + 1 + _PAIR_REACH)):
            if tokens[j].fold in _TAG_PARTICLES:
                if not _is_tag_second(tokens, j):
                    seconds.setdefault(j, first)
                break
    return seconds


def pair_second_items(
    tokens: Sequence[Token], seconds: Collection[int], hit_starts: Collection[int]
) -> set[int]:
    """Where the phrase that the second न of a pair introduces starts ("न तो X है न ही वो Y है"):
    it is a doubtful yellow check (an earlier round pinned that), subject word or not."""
    return {first for n in seconds if (first := _first_phrase_after(tokens, n, hit_starts)) >= 0}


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


def _is_echo(word: str, base: str) -> bool:
    """ "दौरा वौरा", "बुखार शुखार": the echo word is the one before it with its first letter swapped
    for व, श or स. It adds nothing, so the negator reaches past it to the sign."""
    return (
        len(word) > 2
        and len(word) == len(base)
        and word[0] in _ECHO_ONSETS
        and word[0] != base[0]
        and word[1:] == base[1:]
    )


def _denial_ends_clause(tokens: Sequence[Token], n: int) -> bool:
    """The negator at `n` ends a denial: nothing follows it, or a copula, an occurrence verb of a
    sign ("कुछ नहीं हुआ", "कोई शिकायत नहीं आई") or a new clause does. An ability word after the
    verb ("कुछ नहीं चल पा रही") means the verb is the speaker's own, not the sign's."""
    if n + 1 >= len(tokens):
        return True
    return tokens[n + 1].fold in _DENIAL_NEXT and not (
        n + 2 < len(tokens) and tokens[n + 2].fold in _ABILITY
    )


def _is_occurrence_infinitive(word: str) -> bool:
    """ "आने", "होने", "पड़ने": the oblique infinitive of a verb that a sign uses to occur."""
    stem = word[: -len(_OBLIQUE_INFINITIVE)]
    return word.endswith(_OBLIQUE_INFINITIVE) and stem in _OCCURRENCE_VERBS


def _frame_start(tokens: Sequence[Token], p: int, hit_ends: Collection[int]) -> int | None:
    """First word of a complaint frame whose noun stands at `p` ("की कोई शिकायत", "वाली कोई बात",
    "का कोई भी लक्षण"), or `None`. The noun needs a linking word (की, जैसी, वाली ...) in front of
    it, so a stand-alone "कोई तकलीफ नहीं है" after a finished statement is no frame. An
    occurrence infinitive in front of the link ("झटके आने की कोई शिकायत") belongs to the frame
    unless it is the last word of the sign phrase itself ("खून आने की कोई बात")."""
    noun = tokens[p].fold
    if noun not in _COMPLAINT_NOUNS and noun not in _THING_NOUNS:
        return None
    q = p - 1
    if q >= 0 and tokens[q].fold == _ALSO:
        q -= 1
    counted = q >= 0 and tokens[q].fold in _ANY_OF
    q -= 1 if counted else 0
    linked = q >= 0 and tokens[q].fold in _FRAME_LINKS
    q -= 1 if linked else 0
    if not linked or (noun in _THING_NOUNS and not counted):
        return None
    if q >= 0 and q not in hit_ends and _is_occurrence_infinitive(tokens[q].fold):
        q -= 1
    return q + 1


def _opens_consequence(tokens: Sequence[Token], n: int) -> bool:
    """A कि follows the negator at `n` within `_THAT_REACH` words ("इतना नहीं है कि गोली लूँ")."""
    return any(t.fold == _THAT for t in tokens[n + 1 : n + 1 + _THAT_REACH])


def _bridge_kind(tokens: Sequence[Token], p: int, closes: bool, consequence: bool) -> str:
    """ "aux", "adverb", "echo", "negator" or "" for the word at `p` between a sign and its negator.
    `closes` says the negator ends a denial: only then are "कुछ" and "कोई" bridges ("बुखार कुछ
    नहीं है", "झटके कोई नहीं आए"). `consequence` says a कि follows the negator: "इतना" then names
    a consequence ("इतना नहीं है कि ..."), and bridges nothing."""
    word = tokens[p].fold
    follows = tokens[p - 1].fold if p > 0 else ""
    if consequence and word in _SO_MUCH:
        return ""
    if word in _AUX:
        return "aux"
    if _is_echo(word, follows):
        return "echo"
    if word in _ADVERBS or (word == _SE and follows == _PHIR):
        return "adverb"
    if word in _ANY_OF and (follows in _LIKE or closes):
        return "adverb"
    return "negator" if word in NEGATORS and word != _BINA else ""


def _is_emphatic_close(tokens: Sequence[Token], n: int) -> bool:
    """ "बुखार है ही नहीं", "बुखार आया ही नहीं": a ही or तो right before a negator that ends the
    sentence or goes on to a copula stresses the negation instead of starting a new clause."""
    after = tokens[n + 1].fold if n + 1 < len(tokens) else ""
    return tokens[n - 1].fold in _EMPHATIC and (not after or after in _COPULAS)


def crossed_degree(tokens: Sequence[Token], end: int, n: int) -> bool:
    """A degree word stands between the sign phrase that ends at `end` and its negator at `n`
    ("बुखार ज्यादा नहीं है"): the degree is denied, not the sign, so the negation is doubtful."""
    return any(tokens[k].fold in _DEGREE for k in range(end + 1, n))


def reach_back(
    tokens: Sequence[Token],
    n: int,
    hit_ends: Collection[int],
    limit: int,
    verb_ends: Collection[int] = (),
) -> int | None:
    """The last token of the sign phrase that the negator at `n` belongs to: walk back over bridge
    words only. Any other word, or more than `limit` steps, and the negator belongs elsewhere. A
    complaint frame ("की कोई शिकायत") is one step. An adverb is no bridge once the predicate is
    finished (a copula, an aspect word or a sign phrase that ends in a verb stands before it):
    the negator then starts a new clause."""
    if tokens[n].fold == _BINA:
        return None
    emphatic = n > 0 and _is_emphatic_close(tokens, n)
    closes = _denial_ends_clause(tokens, n)
    consequence = _opens_consequence(tokens, n)
    crossed_adverb = False
    p, budget = n - 1, limit
    while p >= 0 and budget > 0:
        if p in hit_ends:
            return None if crossed_adverb and p in verb_ends else p
        frame = _frame_start(tokens, p, hit_ends) if closes else None
        if frame is not None:
            p, budget = frame - 1, budget - 1
            continue
        kind = _bridge_kind(tokens, p, closes, consequence)
        if not kind or (crossed_adverb and kind == "aux"):
            return None
        if kind == "echo":  # "हांफी वांफी": the echo makes the sign before it a list noun
            crossed_adverb = False
        else:
            crossed_adverb = crossed_adverb or (kind == "adverb" and not (emphatic and p == n - 1))
        p, budget = p - 1, budget - 1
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
# Verbs in the subjunctive, the form that closes a condition ("बुखार आए तो", "सांस फूले तो"):
# the stems of the verbs the signs use plus their dialect and "कर दे" forms. A noun that ends in
# े ("बच्चे तो") is none of these. [assumption: needs clinician review]
_E_STEMS = (
    "लग", "पड़", "दिख", "निकल", "बढ़", "चढ़", "उठ", "फूल", "फट", "टूट", "रिस", "चल", "बह", "रुक",
    "कर", "छूट", "गिर", "बिगड़", "पक", "जम", "सूज", "उलट", "हिल", "जाग", "चूस", "पकड़", "छोड़",
    "ठहर", "चिपक", "ढल",
)  # fmt: skip
_SUBJUNCTIVE_FORMS = (
    "आए", "आये", "आएँ", "आएं", "हो", "हों", "फूले", "निकले", "टूटे", "रिसे", "पड़े", "लगे",
    "दिखे", "बढ़े", "जाए", "उठे", "चले",
    "जाये", "जाएँ", "जाएं", "छाए", "छाएं", "खाए", "खाएं", "पिए", "पीए", "पिएं", "पीएं", "रोए",
    "सोए", "दे", "दें", "ले", "लें", "आवै", "आवे", "आवें", "जावै", "जावे", "होवै", "होवे",
    "लागे",
)  # fmt: skip
_SUBJUNCTIVE = _folds(_SUBJUNCTIVE_FORMS) | _folds(
    tuple(stem + ending for stem in _E_STEMS for ending in ("े", "ें"))
)
_TO, _PAR = fold("तो"), fold("पर")
_THEN_REACH = 3
_CONDITION_REACH = 5
_FAR_CONDITION_REACH = 10  # "अगर ... बुखार": a long "if" clause, up to the first तो or copula
_FAR_THEN_REACH = 5  # ... that its तो closes this soon after the sign phrase
_LIST_REACH = 12  # "A लगे या B आए तो": the closing तो may be this far behind the first sign
_WARNING_REACH = 8
# A finished verb ends the statement: "बेहोश हो गया यह खतरनाक है" reports what happened, it is no
# counselling. आए and आये are left out, they are also the subjunctive.
_FINISHED = _folds(
    (
        "गया", "गई", "गयी", "गए", "गये", "हुआ", "हुई", "हुए", "आया", "आई", "पड़ा", "पड़ी", "चुका",
        "चुकी", "चुके", "लगा", "लगी", "था", "थी", "थे", "थीं", "चढ़ा", "चढ़ी", "निकला", "निकली",
        "बहा", "बही", "उठा", "उठी", "फूला", "फूली", "बढ़ा", "बढ़ी", "दिखा", "दिखी", "रिसा", "रिसी",
        "रुका", "रुकी", "उतरा", "उतरी", "टूटा", "टूटी", "गईं", "गयीं",
    )
)  # fmt: skip
# Words that end a clause before a न can open its phrase: a verb, a copula or a joiner in between
# ("न दवा ली न टीका लगा खून आया") means the न belongs to another clause.
_PAIR_GAP_STOPS = _VERB_ENDS | _COPULAS | _FINISHED | _CLAUSE_LINKS
# A ना or न right after one of these asks for agreement: a tag, not an opener or a second.
_TAG_AFTER = _PRESENT_COPULAS | _VERB_ENDS | _FINISHED
# Where a sign phrase ends in one of these, or आए, or one stands between it and the warning, the
# sentence reports what happened ("झटके आए यह खतरनाक है").
_NARRATED = _FINISHED | _folds(("आए", "आये"))
_AFTER_STATEMENT = _TAG_AFTER | _NARRATED  # a न or ना after one of these tags a statement
_SUCH = _folds(("ऐसा", "ऐसे", "ऐसी"))  # "ऐसा हो तो": "if so", about the sign just named
_SUBJUNCTIVE_COPULAS = _folds(("हो", "हों"))  # "आ रहा हो तो": a progressive that is a what-if
# "दौरे आने लगे यह खतरनाक है": a verb that says the sign started makes the warning a remark on
# a sign that is there. (लगे is also the subjunctive: with a तो the rules above read it as one.)
_STARTED = _folds(("लगे", "लगें", "लगीं", "लगने"))
_HABITUAL_ENDINGS = tuple(fold(ending) for ending in ("ता", "ती", "ते"))
# "ज्यादा ब्लीडिंग खतरे की निशानी है", "दौरा पड़ना बहुत खतरनाक है": counselling that names the sign
# only as a danger. [assumption: needs clinician review]
_WARNING_WORDS = _folds(("खतरे", "खतरा", "खतरनाक", "चेतावनी"))
_IS_WORDS = _folds(("है", "हैं", "होता", "होती", "होते"))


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


def _then_closes(tokens: Sequence[Token], clause: Sequence[int], end: int) -> bool:
    """A तो within `_FAR_THEN_REACH` words after the sign phrase, in its clause: the consequence."""
    return any(
        tokens[i].fold == _TO and clause[i] == clause[end - 1]
        for i in range(end, min(len(tokens), end + _FAR_THEN_REACH))
    )


def _far_condition(tokens: Sequence[Token], clause: Sequence[int], start: int, end: int) -> bool:
    """अगर or यदि up to `_FAR_CONDITION_REACH` words before the sign, in its clause, with no तो and
    no copula between (the तो starts the consequence, the copula ends a statement), and a तो after
    the sign that closes the condition. Without it the अगर is a figure of speech ("अगर बताऊं
    मैडम बहू को बुखार आ रहा है") and the sign is stated."""
    for k in range(start - 1, max(-1, start - 1 - _FAR_CONDITION_REACH), -1):
        if clause[k] != clause[start]:
            return False
        word = tokens[k].fold
        if word in _CONDITION_WORDS:
            return _then_closes(tokens, clause, end)
        if word == _TO or word in _PRESENT_COPULAS:
            return False
    return False


def _then_follows(tokens: Sequence[Token], end: int, verb_ended: bool) -> bool:
    """A तो right after a sign phrase that ends in a verb, or after a subjunctive within
    `_THEN_REACH` words ("बुखार आए तो", "खून जाए या ...")."""
    return any(
        tokens[i].fold == _TO
        and ((i == end and verb_ended) or (i > end and tokens[i - 1].fold in _SUBJUNCTIVE))
        for i in range(end, min(len(tokens), end + _THEN_REACH))
    )


def _holds_negated_statement(tokens: Sequence[Token], start: int, end: int) -> bool:
    """The sign phrase holds a negator that is not in a subjunctive clause: "बच्चा उठता ही नहीं",
    "खून नहीं रुका" state a sign that is there. "दूध न पिए", "चूसे नहीं" (if he does not suckle)
    and "जगाने पर न जागना" (not to wake) do not: a subjunctive or a verbal noun is the verb."""
    phrase = [t.fold for t in tokens[start:end]]
    negators = [k for k, word in enumerate(phrase) if word in NEGATORS]
    if not negators or phrase[-1] in _SUBJUNCTIVE or ends_in_verbal_noun(tokens[end - 1]):
        return False
    k = negators[-1] - 1
    while k > 0 and phrase[k] in _EMPHATIC | {_ALSO}:
        k -= 1
    return not (k >= 0 and phrase[k] in _SUBJUNCTIVE)


def _is_tag_after_verb(tokens: Sequence[Token], i: int) -> bool:
    """न or ना at `i` right after a finished verb or आए ("झटके आए ना"): a tag on a statement."""
    return i > 0 and tokens[i].fold in _TAG_PARTICLES and tokens[i - 1].fold in _AFTER_STATEMENT


def _is_progressive(tokens: Sequence[Token], i: int) -> bool:
    """रहा, रही, रहे at `i` state what goes on now, unless हो follows ("आ रहा हो तो")."""
    after = tokens[i + 1].fold if i + 1 < len(tokens) else ""
    return tokens[i].fold in _ONGOING and after not in _SUBJUNCTIVE_COPULAS


def _list_closes(tokens: Sequence[Token], clause: Sequence[int], start: int, end: int) -> bool:
    """A condition with several alternatives, closed by तो after a subjunctive: "सांस फूलने लगे या
    चक्कर आए तो". Every sign in it is only a what-if. A present copula or a progressive ends the
    statement, so "बुखार है और खून आए तो" and "खून आ रहा है और चक्कर आए तो" leave the first sign
    alone, and so does a sign phrase that is itself a finished or negated statement ("खून आया ना
    और सांस फूले तो", "खून नहीं रुका और सांस फूले तो")."""
    group = clause[end - 1]
    if tokens[end - 1].fold in _FINISHED or _holds_negated_statement(tokens, start, end):
        return False
    for i in range(end, min(len(tokens), end + _LIST_REACH)):
        word = tokens[i].fold
        if clause[i] != group or word in _PRESENT_COPULAS or word in _FINISHED:
            return False
        if _is_progressive(tokens, i) or _is_tag_after_verb(tokens, i):
            return False
        if i > end and word == _TO and tokens[i - 1].fold in _SUBJUNCTIVE:
            return True
    return False


def _is_habitual_copula(tokens: Sequence[Token], i: int) -> bool:
    """है or हैं at `i` right after a habitual or modal verb ("आता है", "हो सकता है", "आते हैं"):
    it says what can happen, not what is the case. After a noun ("बुखार है") it states a sign."""
    return (
        i > 0
        and tokens[i - 1].fold.endswith(_HABITUAL_ENDINGS)
        and tokens[i].fold in _PRESENT_COPULAS
    )


def _says_if_so(tokens: Sequence[Token], clause: Sequence[int], start: int, end: int) -> bool:
    """ "ज्यादा ब्लीडिंग हो सकता है ऐसा हो तो फौरन आना": "ऐसा हो तो" says "if so" about the sign just
    named, so a habitual or modal verb with its copula between them does not make it a statement.
    A bare copula ("बुखार है"), a progressive ("खून आ रहा है") or a finished or negated sign phrase
    does: the sign is stated, and "ऐसा हो तो" only asks what to do about it."""
    group = clause[end - 1]
    if tokens[end - 1].fold in _FINISHED or _holds_negated_statement(tokens, start, end):
        return False
    for i in range(end, min(len(tokens) - 2, end + _LIST_REACH)):
        if clause[i] != group or _is_progressive(tokens, i) or _is_tag_after_verb(tokens, i):
            return False
        if tokens[i].fold in _FINISHED:
            return False
        if tokens[i].fold in _PRESENT_COPULAS and not _is_habitual_copula(tokens, i):
            return False
        if (
            tokens[i].fold in _SUCH
            and tokens[i + 1].fold in _SUBJUNCTIVE
            and tokens[i + 2].fold == _TO
        ):
            return True
    return False


def _says_is(tokens: Sequence[Token], i: int) -> bool:
    """है, हैं or होता follows the word at `i` within three words, and no negator comes first."""
    for token in tokens[i + 1 : i + 4]:
        if token.fold in NEGATORS:
            return False
        if token.fold in _IS_WORDS:
            return True
    return False


def _is_warned_about(tokens: Sequence[Token], clause: Sequence[int], start: int, end: int) -> bool:
    """Counselling that only calls the sign a danger ("दौरा पड़ना बहुत खतरनाक है"). A progressive or
    a copula before the warning word makes it a present statement ("झटके आ रहे हैं, यह खतरनाक
    है"), and a negator after it denies the danger ("बुखार खतरनाक नहीं है"): both stay red. So
    does a sign that is finished, started or negated before the warning ("झटके आए यह खतरनाक है",
    "झटके आने लगे यह खतरनाक है", "बच्चा उठता ही नहीं यह खतरनाक है")."""
    group = clause[end - 1]
    if tokens[end - 1].fold in _NARRATED | _STARTED or _holds_negated_statement(tokens, start, end):
        return False
    for i in range(end, min(len(tokens), end + _WARNING_REACH)):
        word = tokens[i].fold
        if clause[i] != group or word in _PRESENT_VERBS or word in NEGATORS or word in _NARRATED:
            return False
        if word in _STARTED:
            return False
        if word in _WARNING_WORDS:
            return _says_is(tokens, i)
    return False


def _on_occasion(tokens: Sequence[Token], end: int) -> bool:
    """ "खून आने पर": an oblique infinitive and पर make the sign a what-if."""
    return any(
        tokens[j].fold.endswith(_OBLIQUE_INFINITIVE) and tokens[j + 1].fold == _PAR
        for j in range(max(0, end - 1), min(len(tokens) - 1, end + 2))
    )


def is_hypothetical(
    tokens: Sequence[Token], clause: Sequence[int], start: int, end: int, verb_ended: bool
) -> bool:
    """A condition, advice or a question: "अगर बुखार आए तो", "सांस फूलने लगे या चक्कर आए तो", "खून आने
    पर", "क्या खून आ रहा है", "ब्लीडिंग खतरे की निशानी है"."""
    near_start = max(0, start - _CONDITION_REACH)
    return (
        any(_opens_condition(tokens, k, start) for k in range(near_start, start))
        or _far_condition(tokens, clause, start, end)
        or _then_follows(tokens, end, verb_ended)
        or _list_closes(tokens, clause, start, end)
        or _says_if_so(tokens, clause, start, end)
        or _on_occasion(tokens, end)
        or _is_warned_about(tokens, clause, start, end)
    )
