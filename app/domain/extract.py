"""Rule-based extraction of a visit record from what an ASHA said.

`extract` turns one utterance into a frozen `VisitRecord`: vitals, dates, ages, the iron tablet,
a referral and the danger signs. It reads the words, never guesses: a value that cannot be placed
(a blood pressure cut off in the middle, a weight no baby has, a follow-up "today") becomes an empty
uncertain field, never a wrong value. Every `source_quote` is a piece of the normalised transcript,
so the screen can show the words a value came from. Pure functions; the moment of recording is
passed in. Standard library and the modules of this package only.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from functools import cache
from typing import Any

from app.domain.beneficiaries import match_beneficiary
from app.domain.danger import (
    FlagHit,
    SignTable,
    bp_flag,
    detect_danger,
    load_signs,
)
from app.domain.dates import DateHit, Role, find_dates, to_ist, today_ist
from app.domain.lexicon import Lexicon, canonicalize_english, load_lexicon
from app.domain.normalize import Token, WordConf, fold, normalize, tokenize
from app.domain.numerals import NumberSpan, find_numbers
from app.domain.schema import (
    BP,
    FIELD_NAMES,
    Beneficiary,
    DangerFlag,
    Fld,
    RosterEntry,
    Symptom,
    Temp,
    VisitRecord,
    VisitType,
)


def _key(word: str) -> str:
    return fold(normalize(word))


def _keys(*words: str) -> frozenset[str]:
    return frozenset(_key(word) for word in words)


# --- what the rules look for -------------------------------------------------------------------

_BP_CUE = "BP"
_BP_CONNECTORS = _keys("बटा", "बाई", "by", "ऊपर", "/")
_BP_REACH = 8  # tokens after the cue in which a reading is looked for
_SYS_RANGE, _DIA_RANGE = (60, 260), (30, 160)
_HB_RANGE = (3.0, 18.0)
_HB_REACH = 3
_FAHRENHEIT, _CELSIUS = (90, 110), (34, 42)
_WEIGHT_RANGES: dict[VisitType | None, tuple[float, float]] = {
    VisitType.antenatal: (30.0, 150.0),
    VisitType.newborn: (0.5, 6.0),
    VisitType.child: (2.0, 30.0),
}
_ANY_WEIGHT_RANGE = (0.5, 150.0)
_GESTATION_RANGE, _BABY_DAYS_RANGE, _CHILD_MONTHS_RANGE = (1, 42), (0, 42), (0, 60)
_WEEKS_PER_MONTH = 4.35
_GESTATION_REACH = 4
_IFA_NEGATOR_REACH = 4
_REFERRAL_PLACE_REACH = 4
_DATE_CUE_REACH = 5
_GRAMS_PER_KG = 1000

_GESTATION_CUES = _keys("गर्भ", "गर्भावस्था")
_WEEK_UNITS = _keys("हफ्ते", "हफ्ता", "सप्ताह")
_MONTH_UNITS = _keys("महीने", "महीना")
_DAY_UNIT = _key("दिन")
_AGE_SUFFIXES = _keys("का", "की")
_SINCE = _key("से")  # "दो दिन से" says how long an illness lasts, not how old the baby is
_AFTER = _key("बाद")
_NEGATORS = _keys("नहीं", "न", "बिना")

_PLACES = frozenset({"ANM", "MO", "PHC", "CHC", "FRU"})
_HOSPITAL = _key("अस्पताल")
_REFERRAL_VERBS = _keys("रेफर", "refer", "भेजा", "भेजी")
_VISIT_WORDS = _keys("विजिट")
_FOLLOW_UP = "follow-up"
_FOLLOW_PAIRS = ((_key("अगली"), _key("बार")), (_key("फिर"), _key("आना")))

_NEWBORN_WORDS = _keys("नवजात")
_CHILD_WORDS = _keys("टीकाकरण", "पोषण")

_CUE_ROLE: dict[str, Role] = {"follow_up": "future", "referral": "future", "visit": "visit"}
_CUE_FIELD = {"follow_up": "follow_up_date", "referral": "referral_date", "visit": "visit_date"}


@cache
def _default_signs() -> SignTable:
    return load_signs()


@cache
def _default_lexicon() -> Lexicon:
    return load_lexicon()


# --- one parsed utterance ----------------------------------------------------------------------


@dataclass(frozen=True)
class _Utterance:
    clean: str
    tokens: tuple[Token, ...]  # as heard
    canon: tuple[Token, ...]  # English words merged into one token each
    numbers: tuple[NumberSpan, ...]
    by_start: dict[int, int]  # token index -> index in numbers
    by_end: dict[int, int]  # end token index (exclusive) -> index in numbers
    now: datetime

    def quote(self, start: int, end: int) -> str:
        return self.clean[start:end]

    def is_key(self, i: int, keys: frozenset[str] | str) -> bool:
        if not 0 <= i < len(self.canon):
            return False
        key = self.canon[i].key
        return key == keys if isinstance(keys, str) else key in keys


def _parse(clean: str, word_conf: Sequence[WordConf] | None, now: datetime) -> _Utterance:
    tokens = tokenize(clean, word_conf)
    canon = canonicalize_english(tokens)
    numbers = find_numbers(canon)
    return _Utterance(
        clean,
        tuple(tokens),
        tuple(canon),
        tuple(numbers),
        {n.start_tok: i for i, n in enumerate(numbers)},
        {n.end_tok: i for i, n in enumerate(numbers)},
        now,
    )


def _spoken[T](value: T, quote: str, uncertain: bool = False) -> Fld[T]:
    return Fld(value=value, source_quote=quote, uncertain=uncertain)


def _unreadable[T](quote: str | None) -> Fld[T]:
    """A cue was heard but no usable value: empty and uncertain, the words kept."""
    return Fld(value=None, source_quote=quote, uncertain=True)


def _within(value: float, bounds: tuple[float, float]) -> bool:
    return bounds[0] <= value <= bounds[1]


# --- vitals ------------------------------------------------------------------------------------


def _systolic(u: _Utterance, index: int) -> tuple[float, int, bool]:
    """(value, start offset, uncertain) of the number at `index`; a lone `1` directly before a
    number from 20 to 99 makes it 1NN ("एक तीस" is 130), which is a guess."""
    number = u.numbers[index]
    before = u.by_end.get(number.start_tok)
    if before is not None and u.numbers[before].value == 1 and 20 <= number.value <= 99:
        return 100 + number.value, u.numbers[before].start, True
    return number.value, number.start, number.uncertain


def _bp_from_pair(u: _Utterance, left: int, right: int, joined: bool, used: set[int]) -> Fld[BP]:
    sys_value, start, uncertain = _systolic(u, left)
    number = u.numbers[right]
    quote = u.quote(start, number.end)
    used.update((left, right))
    dia_value = number.value
    readable = (
        sys_value.is_integer()
        and dia_value.is_integer()
        and _within(sys_value, _SYS_RANGE)
        and _within(dia_value, _DIA_RANGE)
        and sys_value > dia_value
    )
    if not readable:
        return _unreadable(quote)
    reading = BP(sys=int(sys_value), dia=int(dia_value))
    return _spoken(reading, quote, uncertain or number.uncertain or not joined)


def _find_bp(u: _Utterance, used: set[int]) -> Fld[BP]:
    cue = next((i for i, t in enumerate(u.canon) if t.canon == _BP_CUE), None)
    if cue is None:
        return Fld()
    reach = range(cue + 1, min(len(u.canon), cue + 1 + _BP_REACH))
    connector = next((i for i in reach if u.canon[i].key in _BP_CONNECTORS), None)
    if connector is not None:
        left, right = u.by_end.get(connector), u.by_start.get(connector + 1)
        if left is not None and right is not None:
            return _bp_from_pair(u, left, right, True, used)
        present = [u.numbers[i] for i in (left, right) if i is not None]
        start = present[0].start if present else u.canon[connector].start
        end = present[-1].end if present else u.canon[connector].end
        used.update(i for i in (left, right) if i is not None)
        return _unreadable(u.quote(start, end))
    following = [i for i, n in enumerate(u.numbers) if cue < n.start_tok < cue + 1 + _BP_REACH]
    if len(following) >= 2:
        return _bp_from_pair(u, following[0], following[1], False, used)
    if following:
        used.add(following[0])
        return _unreadable(u.quote(u.numbers[following[0]].start, u.numbers[following[0]].end))
    return Fld()


def _find_temperature(u: _Utterance, used: set[int]) -> Fld[Temp]:
    for i, token in enumerate(u.canon):
        number_index = u.by_end.get(i)
        if token.canon != "deg" or number_index is None or number_index in used:
            continue
        used.add(number_index)
        number = u.numbers[number_index]
        quote = u.quote(number.start, token.end)
        if _within(number.value, _FAHRENHEIT):
            return _spoken(Temp(value=number.value, unit="F"), quote, number.uncertain)
        if _within(number.value, _CELSIUS):
            return _spoken(Temp(value=number.value, unit="C"), quote, number.uncertain)
        return _unreadable(quote)
    return Fld()


def _find_hb(u: _Utterance, used: set[int]) -> Fld[float]:
    cue = next((i for i, t in enumerate(u.canon) if t.canon == "Hb"), None)
    if cue is None:
        return Fld()
    for index, number in enumerate(u.numbers):
        if index in used or not cue < number.start_tok <= cue + _HB_REACH:
            continue
        used.add(index)
        quote = u.quote(number.start, number.end)
        if not _within(number.value, _HB_RANGE):
            return _unreadable(quote)
        return _spoken(number.value, quote, number.uncertain)
    return Fld()


def _weight_value(u: _Utterance, kg_at: int, whole: int, used: set[int]) -> tuple[float, int]:
    """Kilograms and the end offset of `NUM kg [NUM g]` whose kg word is token `kg_at`."""
    kilos = u.numbers[whole].value
    end = u.canon[kg_at].end
    extra = u.by_start.get(kg_at + 1)
    if extra is not None and extra not in used and u.is_key(u.numbers[extra].end_tok, "g"):
        used.add(extra)
        kilos += u.numbers[extra].value / _GRAMS_PER_KG
        end = u.canon[u.numbers[extra].end_tok].end
    return kilos, end


def _find_weight(u: _Utterance, visit_type: VisitType | None, used: set[int]) -> Fld[float]:
    for i, token in enumerate(u.canon):
        index = u.by_end.get(i)
        if token.canon not in ("kg", "g") or index is None or index in used:
            continue
        used.add(index)
        number = u.numbers[index]
        if token.canon == "kg":
            kilos, end = _weight_value(u, i, index, used)
        else:
            kilos, end = number.value / _GRAMS_PER_KG, token.end
        quote = u.quote(number.start, end)
        if not _within(kilos, _WEIGHT_RANGES.get(visit_type, _ANY_WEIGHT_RANGE)):
            return _unreadable(quote)
        return _spoken(round(kilos, 3), quote, number.uncertain)
    return Fld()


# --- ages --------------------------------------------------------------------------------------


def _age_quote(u: _Utterance, number: NumberSpan, unit: int) -> str:
    """The words from the number to the unit and an optional trailing का or की."""
    end = unit + 2 if u.is_key(unit + 1, _AGE_SUFFIXES) else unit + 1
    return u.quote(number.start, u.canon[end - 1].end)


def _near(u: _Utterance, start: int, end: int, cues: frozenset[str], reach: int) -> bool:
    """A cue word within `reach` tokens of the span `[start, end)`, on either side."""
    low, high = max(0, start - reach - 1), min(len(u.canon), end + reach + 1)
    return any(u.canon[i].key in cues for i in range(low, high) if not start <= i < end)


def _find_gestation(u: _Utterance, used: set[int]) -> Fld[int]:
    for unit, token in enumerate(u.canon):
        index = u.by_end.get(unit)
        is_weeks, is_months = token.key in _WEEK_UNITS, token.key in _MONTH_UNITS
        if not (is_weeks or is_months) or index is None or index in used:
            continue
        number = u.numbers[index]
        if u.is_key(unit + 1, _AFTER) or not _near(
            u, number.start_tok, unit + 1, _GESTATION_CUES, _GESTATION_REACH
        ):
            continue
        used.add(index)
        quote = u.quote(number.start, token.end)
        weeks = number.value if is_weeks else number.value * _WEEKS_PER_MONTH
        if not _within(round(weeks), _GESTATION_RANGE):
            return _unreadable(quote)
        return _spoken(round(weeks), quote, number.uncertain or is_months)
    return Fld()


def _find_age(
    u: _Utterance,
    units: frozenset[str],
    bounds: tuple[int, int],
    skip: Sequence[tuple[int, int]],
    used: set[int],
) -> Fld[int]:
    for unit, token in enumerate(u.canon):
        index = u.by_end.get(unit)
        if token.key not in units or index is None or index in used:
            continue
        number = u.numbers[index]
        if u.is_key(unit + 1, _SINCE):
            continue
        if any(start < unit + 1 and number.start_tok < end for start, end in skip):
            continue
        used.add(index)
        quote = _age_quote(u, number, unit)
        if not number.value.is_integer() or not _within(number.value, bounds):
            return _unreadable(quote)
        return _spoken(int(number.value), quote, number.uncertain)
    return Fld()


# --- cues, dates, referral, iron tablet ---------------------------------------------------------


@dataclass(frozen=True)
class _Cue:
    kind: str  # follow_up, referral or visit
    start_tok: int
    end_tok: int


def _cues(u: _Utterance) -> list[_Cue]:
    found: list[_Cue] = []
    for i, token in enumerate(u.canon):
        key = token.key
        if key == _FOLLOW_UP:
            found.append(_Cue("follow_up", i, i + 1))
        elif key in _REFERRAL_VERBS or key in _PLACES or key == _HOSPITAL:
            found.append(_Cue("referral", i, i + 1))
        elif key in _VISIT_WORDS:
            found.append(_Cue("visit", i, i + 1))
        elif any(key == a and u.is_key(i + 1, b) for a, b in _FOLLOW_PAIRS):
            found.append(_Cue("follow_up", i, i + 2))
    return found


def _gap(first: tuple[int, int], second: tuple[int, int]) -> int:
    """Tokens strictly between two token spans (0 when they touch)."""
    if second[0] >= first[1]:
        return second[0] - first[1]
    return max(0, first[0] - second[1])


def _date_hits(u: _Utterance) -> list[DateHit]:
    return [*find_dates(u.canon, u.now, "future"), *find_dates(u.canon, u.now, "visit")]


def _assign_dates(u: _Utterance, hits: Sequence[DateHit]) -> dict[str, Fld[date]]:
    """Each date goes to the nearest cue within reach (the earlier cue on a tie), once; it counts
    only if its role is the one that cue asks for. Per field, the nearest date wins."""
    cues = _cues(u)
    best: dict[str, tuple[tuple[int, int], DateHit]] = {}
    for hit in hits:
        span = (hit.start_tok, hit.end_tok)
        ranked = [(_gap(span, (c.start_tok, c.end_tok)), c.start_tok, c) for c in cues]
        ranked = [r for r in ranked if r[0] <= _DATE_CUE_REACH]
        if not ranked:
            continue
        distance, _, cue = min(ranked, key=lambda r: (r[0], r[1]))
        if _CUE_ROLE[cue.kind] != hit.role:
            continue
        rank = (distance, hit.start_tok)
        if cue.kind not in best or rank < best[cue.kind][0]:
            best[cue.kind] = (rank, hit)
    return {
        _CUE_FIELD[kind]: _spoken(hit.value, u.quote(hit.start, hit.end), hit.uncertain)
        if hit.value is not None
        else _unreadable(u.quote(hit.start, hit.end))
        for kind, (_, hit) in best.items()
    }


def _find_referral_to(u: _Utterance) -> Fld[Any]:
    verbs = [i for i, t in enumerate(u.canon) if t.key in _REFERRAL_VERBS]
    for i, token in enumerate(u.canon):
        place = (
            token.key if token.key in _PLACES else "hospital" if token.key == _HOSPITAL else None
        )
        if place is None or not any(abs(i - v) - 1 <= _REFERRAL_PLACE_REACH for v in verbs):
            continue
        return _spoken(place, u.quote(token.start, token.end))
    if verbs:  # "रेफर किया" with no place: heard, not placed
        verb = u.canon[verbs[0]]
        return _unreadable(u.quote(verb.start, verb.end))
    return Fld()


def _find_ifa(u: _Utterance) -> Fld[bool]:
    for i, token in enumerate(u.canon):
        if token.canon != "IFA":
            continue
        later = range(i + 1, min(len(u.canon), i + 1 + _IFA_NEGATOR_REACH))
        given = not any(u.canon[j].key in _NEGATORS for j in later)
        return _spoken(given, u.quote(token.start, token.end))
    return Fld()


# --- visit type, beneficiary ---------------------------------------------------------------------


def _spoken_visit_type(u: _Utterance) -> Fld[VisitType]:
    for token in u.canon:
        if token.canon == "ANC":
            kind = VisitType.antenatal
        elif token.canon == "HBNC" or token.key in _NEWBORN_WORDS:
            kind = VisitType.newborn
        elif token.key in _CHILD_WORDS:
            kind = VisitType.child
        else:
            continue
        return _spoken(kind, u.quote(token.start, token.end))
    return Fld()


def _visit_type(
    u: _Utterance, argument: VisitType | str | None, entry: RosterEntry | None
) -> Fld[VisitType]:
    if argument is not None:
        return Fld(value=VisitType(argument), origin="button")
    spoken = _spoken_visit_type(u)
    if spoken.value is None and entry is not None:
        return Fld(value=entry.visit_type, origin="default")
    return spoken


# --- danger signs ------------------------------------------------------------------------------


def _danger_types(
    u: _Utterance, button: VisitType | str | None, entry: RosterEntry | None
) -> tuple[str | None, tuple[str, ...]]:
    """The visit types whose signs are checked: (main type, further types). A button decides alone.
    Otherwise the household card decides and a spoken cue ("टीकाकरण", "नवजात") only adds its signs;
    with neither a button nor a card every sign is checked, one spoken word cannot narrow it."""
    if button is not None:
        return VisitType(button).value, ()
    if entry is None:
        return None, ()
    spoken = _spoken_visit_type(u).value
    return entry.visit_type.value, (spoken.value,) if spoken is not None else ()


def to_danger_flag(hit: FlagHit) -> DangerFlag:
    return DangerFlag(
        code=hit.code, level=hit.level, source_quote=hit.source_quote, sources=tuple(hit.sources)
    )


def _flags_and_symptoms(
    u: _Utterance,
    types: tuple[str | None, tuple[str, ...]],
    bp: Fld[BP],
    lexicon: Lexicon,
    signs: SignTable,
) -> tuple[tuple[Symptom, ...], tuple[DangerFlag, ...]]:
    type_name, also_types = types
    found = detect_danger(u.clean, u.tokens, type_name, signs, lexicon, also_types=also_types)
    flags = [to_danger_flag(hit) for hit in found.flags]
    if bp.value is not None and bp.source_quote is not None:
        extra = bp_flag(bp.value.sys, bp.value.dia, bp.source_quote, type_name, also_types)
        if extra is not None and all(f.code != extra.code for f in flags):
            flags.append(to_danger_flag(extra))
    symptoms = tuple(
        Symptom(id=s.id, negated=s.negated, uncertain=s.uncertain, source_quote=s.source_quote)
        for s in found.symptoms
    )
    return symptoms, tuple(flags)


# --- assembly ------------------------------------------------------------------------------------


def verify_quotes(record: VisitRecord) -> list[str]:
    """Names of the fields whose `source_quote` is not a piece of the transcript."""
    offenders: list[str] = []
    for name in FIELD_NAMES:
        quote = getattr(record, name).source_quote
        if quote is not None and quote not in record.transcript:
            offenders.append(name)
    return offenders


def _without_offenders(record: VisitRecord) -> VisitRecord:
    """Every field whose quote is not in the transcript becomes empty and uncertain."""
    offenders = verify_quotes(record)
    if not offenders:
        return record
    emptied: dict[str, Any] = {name: _unreadable(None) for name in offenders}
    return record.model_copy(update=emptied)


def _selected_entry(roster: Sequence[RosterEntry], selected_id: str | None) -> RosterEntry | None:
    if selected_id is None:
        return None
    return next((entry for entry in roster if entry.id == selected_id), None)


def _person(entry: RosterEntry) -> Beneficiary:
    return Beneficiary(id=entry.id, name=entry.name_hi, score=1.0)


def _resolve_beneficiary(
    u: _Utterance, roster: Sequence[RosterEntry], selected_id: str | None
) -> tuple[RosterEntry | None, Fld[Beneficiary]]:
    """The person of the visit and the field that records how we know. A household card wins;
    without one, a spoken full name that matches exactly one roster person is accepted."""
    selected = _selected_entry(roster, selected_id)
    if selected is not None:
        return selected, Fld(value=_person(selected), origin="button")
    if selected_id is None:
        heard = match_beneficiary(u.tokens, roster)
        if heard.entry is not None:
            return heard.entry, Fld(
                value=_person(heard.entry), source_quote=heard.quote, origin="speech"
            )
    return None, Fld()


def _vitals_and_ages(
    u: _Utterance, visit_type: VisitType | None, hits: Sequence[DateHit]
) -> dict[str, Fld[Any]]:
    used: set[int] = set()
    bp = _find_bp(u, used)
    temperature = _find_temperature(u, used)
    hb = _find_hb(u, used)
    weight = _find_weight(u, visit_type, used)
    gestation = _find_gestation(u, used)
    spans = [(h.start_tok, h.end_tok) for h in hits]
    baby: Fld[int] = Fld()
    child: Fld[int] = Fld()
    if visit_type is VisitType.newborn:
        baby = _find_age(u, frozenset({_DAY_UNIT}), _BABY_DAYS_RANGE, spans, used)
    if visit_type is VisitType.child:
        child = _find_age(u, _MONTH_UNITS, _CHILD_MONTHS_RANGE, spans, used)
    return {
        "bp": bp,
        "temperature": temperature,
        "hb_g_dl": hb,
        "weight_kg": weight,
        "gestation_weeks": gestation,
        "baby_age_days": baby,
        "child_age_months": child,
    }


def extract(
    text: str,
    now: datetime,
    visit_type: VisitType | str | None = None,
    roster: Sequence[RosterEntry] = (),
    word_conf: Sequence[WordConf] | None = None,
    selected_id: str | None = None,
    *,
    lexicon: Lexicon | None = None,
    signs: SignTable | None = None,
) -> VisitRecord:
    """The visit record of one utterance. `now` must be timezone-aware; `visit_type` and
    `selected_id` come from buttons and win over what was said. Without `selected_id`, a spoken
    full name that exactly matches one person of `roster` fills `beneficiary`."""
    reference = to_ist(now)
    u = _parse(normalize(text), word_conf, reference)
    entry, person = _resolve_beneficiary(u, roster, selected_id)
    type_field = _visit_type(u, visit_type, entry)
    hits = _date_hits(u)
    fields: dict[str, Fld[Any]] = {
        "visit_type": type_field,
        "visit_date": Fld(value=today_ist(reference), origin="default"),
        "ifa_given": _find_ifa(u),
        "referral_to": _find_referral_to(u),
        **_vitals_and_ages(u, type_field.value, hits),
        **_assign_dates(u, hits),
    }
    if person.value is not None:
        fields["beneficiary"] = person
    symptoms, flags = _flags_and_symptoms(
        u,
        _danger_types(u, visit_type, entry),
        fields["bp"],
        lexicon or _default_lexicon(),
        signs or _default_signs(),
    )
    record = VisitRecord.model_validate(
        {
            "transcript": u.clean,
            "reference_time": reference,
            "symptoms": symptoms,
            "danger_signs": flags,
            **fields,
        }
    )
    return _without_offenders(record)
