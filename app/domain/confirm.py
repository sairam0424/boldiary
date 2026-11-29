"""Reading what an ASHA says after the read-back: confirm, correct one thing, or ask again.

`interpret_reply` turns one spoken reply into one `Command`. A stray "हाँ" never saves (it is
ignored unless the screen is waiting for a confirm, and asked again when the engine was unsure of
it). A correction names exactly one field; two fields, no field, or a field with no usable value
become a question instead of a guess. Danger signs heard in a reply are carried along in
`added_flags` on every path: a sign heard by voice is only ever added to the record, and the
signs of another visit type than the record's come along as yellow checks. Pure functions.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from enum import StrEnum
from typing import Any

from pydantic import BaseModel

from app.domain.danger import DECIDING_ORIGINS
from app.domain.extract import extract, follow_up_pair_len
from app.domain.lexicon import canonicalize_english
from app.domain.normalize import Token, WordConf, fold, normalize, tokenize
from app.domain.schema import FIELD_NAMES, DangerFlag, Fld, RosterEntry, VisitRecord

AWAIT_STATE = "awaiting-confirm"  # the C3 data-state name

CONFIRM_MIN_CONFIDENCE = 0.5  # a confirm word the engine is less sure of is asked again
MAX_CONFIRM_TOKENS = 4

_REFERRAL = "referral"  # one field to the ASHA: place and date together
_REFERRAL_FIELDS = ("referral_to", "referral_date")


class AskCode(StrEnum):
    WHICH_FIELD = "which_field"
    ONE_AT_A_TIME = "one_at_a_time"
    NEED_VALUE = "need_value"
    REPEAT = "repeat"
    REASK = "reask"


class CommandKind(StrEnum):
    CONFIRM = "confirm"
    PATCH = "patch"
    ASK = "ask"
    IGNORE = "ignore"
    STOP_TTS = "stop_tts"


class Command(BaseModel, frozen=True):
    """What one reply means. `text` is the normalised reply; `patch` holds the corrected fields as
    heard (origin "speech"; `apply_command` marks them "correction")."""

    kind: CommandKind
    ask: AskCode | None = None
    field: str | None = None
    patch: dict[str, Fld[Any]] = {}
    added_flags: tuple[DangerFlag, ...] = ()
    text: str = ""

    @property
    def changed(self) -> dict[str, Any]:
        return {name: fld.value for name, fld in self.patch.items()}


def allows_confirm(state: str) -> bool:
    return state == AWAIT_STATE


# --- the words ---------------------------------------------------------------------------------


def _key(word: str) -> str:
    return fold(normalize(word))


def _keys(*words: str) -> frozenset[str]:
    return frozenset(_key(word) for word in words)


_FILLERS = _keys("हूँ", "अं", "अँ", "हम्म", "उम")
_CONFIRM_WORDS = _keys("हाँ", "हां", "हा", "जी", "सही", "ठीक", "बिल्कुल", "haan", "yes", "ok")
_IS = _key("है")
_STOP_WORDS = _keys("रुको", "रुकिए", "बस", "ठहरो")
_STOP_PAIR = (_key("रुक"), _key("जाओ"))
MAX_STOP_TOKENS = 4
_MARKERS = _keys("नहीं", "गलत")  # a leading "no" or "wrong" before the corrected thing

_GESTATION_CUES = _keys("गर्भ", "गर्भावस्था")
_GESTATION_UNITS = _keys("हफ्ते", "हफ्ता", "सप्ताह", "महीने", "महीना")

# Words that name a field. Keys are what `Token.key` holds: English terms by their canon.
_CUES: dict[str, str] = {
    "follow-up": "follow_up_date",
    "BP": "bp",
    _key("वजन"): "weight_kg",
    "kg": "weight_kg",
    "g": "weight_kg",
    _key("तापमान"): "temperature",
    "deg": "temperature",
    "Hb": "hb_g_dl",
    _key("नाम"): "beneficiary",
    **{
        key: _REFERRAL
        for key in (
            *_keys("रेफर", "refer", "भेजा", "भेजी", "अस्पताल"),
            "PHC",
            "CHC",
            "ANM",
            "MO",
            "FRU",
        )
    },
}


def _is_confirm(tokens: Sequence[Token]) -> bool:
    if not tokens or len(tokens) > MAX_CONFIRM_TOKENS:
        return False
    if not all(t.fold in _CONFIRM_WORDS or t.fold == _IS for t in tokens):
        return False
    return any(t.fold != _IS for t in tokens)


def _is_stop(tokens: Sequence[Token]) -> bool:
    """Only stop words, said once or repeated ("रुको रुको", "रुक जाओ"): nothing else."""
    if not tokens or len(tokens) > MAX_STOP_TOKENS:
        return False
    folds = [t.fold for t in tokens]
    at = 0
    while at < len(folds):
        if folds[at] in _STOP_WORDS:
            at += 1
        elif tuple(folds[at : at + 2]) == _STOP_PAIR:
            at += 2
        else:
            return False
    return True


def _cue_fields(clean: str) -> set[str]:
    """The fields the words of `clean` point at, whatever values they came with."""
    tokens = canonicalize_english(tokenize(clean))
    keys = [t.key for t in tokens]
    found = {_CUES[key] for key in keys if key in _CUES}
    found.update("follow_up_date" for i in range(len(keys)) if follow_up_pair_len(keys, i))
    if any(k in _GESTATION_CUES for k in keys) and any(k in _GESTATION_UNITS for k in keys):
        found.add("gestation_weeks")
    return found


def _group(name: str) -> str:
    return _REFERRAL if name in _REFERRAL_FIELDS else name


def _members(group: str) -> tuple[str, ...]:
    return _REFERRAL_FIELDS if group == _REFERRAL else (group,)


def _spoken_fields(heard: VisitRecord) -> set[str]:
    return {
        _group(name)
        for name in FIELD_NAMES
        if getattr(heard, name).origin == "speech" and getattr(heard, name).value is not None
    }


def _is_news(flag: DangerFlag, known: Mapping[str, str]) -> bool:
    """A sign the record lacks, or a red one where the record only has a check of its code."""
    return flag.code not in known or (known[flag.code] == "check" and flag.level == "red")


def _household_card(record: VisitRecord, roster: Sequence[RosterEntry]) -> str | None:
    """The id of the household card the visit was opened with, when the roster still lists it."""
    person = record.beneficiary
    if person.origin != "button" or person.value is None:
        return None
    return next((e.id for e in roster if e.id == person.value.id), None)


def _hear_reply(
    rest: str,
    record: VisitRecord,
    word_conf: Sequence[WordConf] | None,
    roster: Sequence[RosterEntry],
) -> VisitRecord:
    """The reply read as the record's visit would read it, by the same rule as the first utterance
    (`danger.scope_types`): a button or card type decides which signs are red and a type that was
    only spoken never narrows them (with a card, its type plus the spoken one are red); a sign of
    another type is a yellow check. The spoken word of a reply never changes the visit type of a
    record that has one."""
    kind = record.visit_type
    card = None if kind.origin in DECIDING_ORIGINS else _household_card(record, roster)
    return extract(
        rest,
        record.reference_time,
        kind.value,
        roster,
        word_conf,
        card,
        visit_origin=kind.origin,
    )


def _heard_field(
    name: str,
    heard: VisitRecord,
    rest: str,
    record: VisitRecord,
    word_conf: Sequence[WordConf] | None,
    roster: Sequence[RosterEntry],
) -> Fld[Any]:
    """One field of the reply as the ASHA said it. The household card handed to the reading is no
    spoken name (origin "button", no quote): the reply is read again without the card, so a name
    she did say is found with its words and a card alone gives nothing."""
    fld: Fld[Any] = getattr(heard, name)
    if fld.origin != "button":
        return fld
    again = extract(
        rest,
        record.reference_time,
        record.visit_type.value,
        roster,
        word_conf,
        visit_origin=record.visit_type.origin,
    )
    reread: Fld[Any] = getattr(again, name)
    return reread


def _passing_name(record: VisitRecord, rest: str) -> bool:
    """A name said in a reply never moves a card-selected visit; only the word "नाम" does."""
    return record.beneficiary.origin == "button" and "beneficiary" not in _cue_fields(rest)


def _not_corrections(record: VisitRecord, rest: str) -> set[str]:
    """Spoken things that are no correction: a passing name, and a visit word ("टीकाकरण") when the
    record has its visit type already."""
    names = {"beneficiary"} if _passing_name(record, rest) else set()
    return names | ({"visit_type"} if record.visit_type.value is not None else set())


# --- commands ----------------------------------------------------------------------------------


def _confirm_command(tokens: Sequence[Token], clean: str, allow_confirm: bool) -> Command:
    if not allow_confirm:
        return Command(kind=CommandKind.IGNORE, text=clean)
    unsure = any(t.conf is not None and t.conf < CONFIRM_MIN_CONFIDENCE for t in tokens)
    if unsure:
        return Command(kind=CommandKind.ASK, ask=AskCode.REASK, text=clean)
    return Command(kind=CommandKind.CONFIRM, text=clean)


def _correction(
    clean: str,
    tokens: Sequence[Token],
    record: VisitRecord,
    word_conf: Sequence[WordConf] | None,
    roster: Sequence[RosterEntry],
) -> Command:
    body = tokens[1:] if tokens[0].fold in _MARKERS else tokens
    rest = clean[body[0].start :] if body else ""
    if not rest:
        return Command(kind=CommandKind.ASK, ask=AskCode.WHICH_FIELD, text=clean)
    heard = _hear_reply(rest, record, word_conf, roster)
    known = {flag.code: flag.level for flag in record.danger_signs}
    added = tuple(flag for flag in heard.danger_signs if _is_news(flag, known))
    spoken = _spoken_fields(heard) - _not_corrections(record, rest)
    mentioned = sorted(_cue_fields(rest) | spoken)
    if not mentioned:
        if added:
            return Command(kind=CommandKind.PATCH, added_flags=added, text=clean)
        return Command(kind=CommandKind.ASK, ask=AskCode.WHICH_FIELD, text=clean)
    if len(mentioned) > 1:
        return Command(
            kind=CommandKind.ASK, ask=AskCode.ONE_AT_A_TIME, added_flags=added, text=clean
        )
    name = mentioned[0]
    said = {
        member: _heard_field(member, heard, rest, record, word_conf, roster)
        for member in _members(name)
    }
    patch = {member: fld for member, fld in said.items() if fld.value is not None}
    if not patch:
        return Command(
            kind=CommandKind.ASK,
            ask=AskCode.NEED_VALUE,
            field=_members(name)[0],
            added_flags=added,
            text=clean,
        )
    return Command(kind=CommandKind.PATCH, patch=patch, added_flags=added, text=clean)


def interpret_reply(
    text: str,
    record: VisitRecord,
    *,
    allow_confirm: bool,
    word_conf: Sequence[WordConf] | None = None,
    roster: Sequence[RosterEntry] = (),
) -> Command:
    """The command one spoken reply means for `record`."""
    clean = normalize(text)
    tokens = [t for t in tokenize(clean, word_conf) if t.fold not in _FILLERS]
    if not tokens:
        return Command(kind=CommandKind.ASK, ask=AskCode.REPEAT, text=clean)
    if _is_stop(tokens):
        return Command(kind=CommandKind.STOP_TTS, text=clean)
    if _is_confirm(tokens):
        return _confirm_command(tokens, clean, allow_confirm)
    return _correction(clean, tokens, record, word_conf, roster)
