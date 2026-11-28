"""The household roster and exact name matching.

The roster is the ASHA's list of women and children (`data/beneficiaries.json`, fictional names
only). A spoken name is accepted only when one to three consecutive words equal a roster name in
full, honorific included, after `fold` has removed spelling differences. There is no similarity
score, no sound-alike key and no list of candidates: a wrong person on a health record is the worst
data error, so a name that is mis-heard, cut short or shared by two people is not guessed (the
household card selects the person instead). Pure functions, standard library and the modules of
this package only.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from app.domain.lexicon import DATA_DIR, read_data_file
from app.domain.normalize import Token, fold, normalize
from app.domain.schema import RosterEntry, VisitType

_MAX_NAME_WORDS = 3
_NO_POSITION = -1


class MatchOutcome(StrEnum):
    ACCEPT = "accept"
    NONE = "none"


@dataclass(frozen=True)
class BeneficiaryMatch:
    """The result of looking for a spoken name. `start` and `end` are offsets in the clean text
    (`_NO_POSITION` when nothing was accepted); `quote` is the words that were heard."""

    outcome: MatchOutcome
    entry: RosterEntry | None
    start: int
    end: int
    quote: str | None


_NO_MATCH = BeneficiaryMatch(MatchOutcome.NONE, None, _NO_POSITION, _NO_POSITION, None)


def load_roster(path: Path | None = None) -> tuple[RosterEntry, ...]:
    """The household list. Keys of the file: n, en, h, v, vt and due are name_hi, name_en,
    husband, village, visit_type and due_days."""
    data = read_data_file(path or DATA_DIR / "beneficiaries.json")
    try:
        return tuple(
            RosterEntry(
                id=str(row["id"]),
                name_hi=str(row["n"]),
                name_en=str(row["en"]),
                husband=str(row["h"]),
                village=str(row["v"]),
                visit_type=VisitType(row["vt"]),
                due_days=row.get("due"),
            )
            for row in data["households"]
        )
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"beneficiaries.json: malformed roster ({error!r})") from error


def _name_key(name: str) -> str:
    return " ".join(fold(word) for word in normalize(name).split())


def match_beneficiary(tokens: Sequence[Token], roster: Sequence[RosterEntry]) -> BeneficiaryMatch:
    """The one roster person named in `tokens`, or no match.

    Accepted: exactly one person has a name that equals a window of one to three tokens in full.
    The same person named twice is still one person (the leftmost, longest window gives the span).
    Two or more different people, or none, give `NONE`.
    """
    by_key: dict[str, list[RosterEntry]] = {}
    for entry in roster:
        key = _name_key(entry.name_hi)
        if key:
            by_key.setdefault(key, []).append(entry)
    hits: list[tuple[int, int, RosterEntry]] = []  # first token, token count, person
    for size in range(1, _MAX_NAME_WORDS + 1):
        for first in range(len(tokens) - size + 1):
            window = " ".join(token.fold for token in tokens[first : first + size])
            hits.extend((first, size, entry) for entry in by_key.get(window, ()))
    people = {entry.id for _, _, entry in hits}
    if len(people) != 1:
        return _NO_MATCH
    first, size, entry = min(hits, key=lambda hit: (hit[0], -hit[1]))
    words = tokens[first : first + size]
    return BeneficiaryMatch(
        MatchOutcome.ACCEPT,
        entry,
        words[0].start,
        words[-1].end,
        " ".join(token.text for token in words),
    )
