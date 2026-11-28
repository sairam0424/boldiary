"""What a speech engine writes for a blood pressure cue, a number word and the connector बटा.

The closed lists of look-alikes. Every list here comes from ONE synthetic voice and needs a native
check on real recordings (assumption). `app.domain.bp` decides when one of them counts; this
module only holds the lists and the one small helper that walks the cue list. It imports nothing
from `bp`, so `bp` can import it without a cycle.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.domain.normalize import Token, fold, normalize


def keys(*words: str) -> frozenset[str]:
    """The `fold` keys of `words`: the form in which a token is looked up in a closed list."""
    return frozenset(fold(normalize(word)) for word in words)


# What a speech engine writes for the cue when it mishears it (one synthetic voice; assumption:
# needs a native check on real recordings): two letter names (बीती is बी and ती; `fold` joins short
# and long vowels), a sound after them (बीपीओ), transliterations of "ब्लड प्रेशर" and look-alikes.
# Each counts as a cue only beside a plausible pair of numbers (`bp._is_evidence`), else it is a
# word.
_SPOKEN_HEADS = ("बी", "वी", "डी", "पी", "नी")  # a letter name, said first; भी is no word apart
_CUE_ENDS = ("पी", "बी", "टी", "ती", "डी")  # ... and the letter name said second
_CUE_TAILS = ("ओ", "ए", "ई", "आ", "एस")  # a sound after them
_PHRASES = (  # ब्लड प्रेशर and रक्त चाप as the engine may write them, in two words or one
    *((blood, pressure) for blood in ("ब्लड", "ब्लेड", "बल्ड", "ब्लर", "ब्लंड")
      for pressure in ("प्रेशर", "प्रेसर", "परेशर", "पेशर", "प्रेशार", "प्रेशन", "प्रेस")),
    ("रक्त", "चाप"), ("रक्त", "चाब"),
)  # fmt: skip
_RUNS = tuple(head + end for head in ("भी", *_SPOKEN_HEADS) for end in _CUE_ENDS)
# "बीबी" (wife), written alone or as "बी बी", is an ordinary word and so no cue even beside a normal
# pair. It stays with the cue-less rule (`bp._cueless`): a high pair joined by a connector is read.
_WIFE_ONE = keys("बीबी")
_WIFE_TWO = frozenset({(fold(normalize("बी")), fold(normalize("बी")))})
CUE_ONE = keys(
    *_RUNS, *(run + tail for run in _RUNS for tail in _CUE_TAILS),
    *(first + second for first, second in _PHRASES), "बीप", "बीपे",
) - _WIFE_ONE  # fmt: skip
CUE_TWO = (
    frozenset(
        (fold(normalize(first)), fold(normalize(second)))
        for first, second in (*((h, e) for h in _SPOKEN_HEADS for e in _CUE_ENDS), *_PHRASES)
    )
    - _WIFE_TWO
)

# A word the engine writes for a number word, and the word it stands for (a closed list, one
# synthetic voice). It is read so ONLY where a blood pressure says that number
# (`bp._number_word_for`): साथ is an ordinary word and सा a particle everywhere else.
HUNDRED_WORD = "सौ"
HEARD_AS_NUMBER = {fold(normalize("साथ")): "साठ", fold(normalize("सा")): HUNDRED_WORD}
# After a first number with no connector the word must end the sentence: "बीपी नब्बे साथ है", but
# "साथ में" and "के साथ" are the ordinary word.
SENTENCE_CLOSERS = keys("है", "हैं", "था", "थी", "और")

# What the speech engine writes when it mishears "बटा" ("एक सौ पचास बटा सौ" came out as "एक सौ
# पचास बता सौ", or बट, बट्टा, बाटे): the pair is still read, as an uncertain reading like two numbers
# said in a row. Any one token between the numbers is taken for the connector when it starts like
# one (ब or प, at most six characters) or is not a real function word (assumption: needs clinician
# review of the stop list).
CONNECTOR_STARTS = ("ब", "प")
CONNECTOR_MAX_LEN = 6
FUNCTION_WORDS = keys(
    "और", "फिर", "में", "से", "तक", "का", "की", "के", "को", "पर", "या", "तो", "भी", "ही", "नहीं", "है"
)
# The spellings of a misheard "बटा" a pair with NO cue may still be joined by (a closed list: with a
# cue any word that starts like one is taken, with none only these are).
MISHEARD_CONNECTORS = keys("बता", "बटे", "बट", "बट्टा", "बाटा", "बाटे", "बाय", "बटी", "बाटी")


def doubtful_cue_spans(canon: Sequence[Token]) -> list[tuple[int, int]]:
    """Where a word, or two words, of the closed cue lists stand in `canon`, as (first token, token
    after the last). A token that already is a real cue (`canon` set) is never one of them."""
    found: list[tuple[int, int]] = []
    at = 0
    while at < len(canon):
        token, pair = canon[at], canon[at + 1 : at + 2]
        two = bool(pair) and (token.fold, pair[0].fold) in CUE_TWO and pair[0].canon is None
        width = 2 if two else int(token.fold in CUE_ONE)
        if width and token.canon is None:
            found.append((at, at + width))
        at += width or 1
    return found
