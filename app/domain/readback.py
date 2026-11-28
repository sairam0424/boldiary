"""The Hindi sentences the app speaks: the read-back of a visit record, what a correction changed,
and the fixed phrases (the only text that is cached as audio).

Sentences are short and end with a danda; the read-back always ends by asking "क्या यह सही है?".
Pure functions; today's date is passed in. Standard library and the modules of this package only.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date
from functools import cache
from types import MappingProxyType
from typing import Any

from pydantic import BaseModel

from app.domain.confirm import AskCode, Command, CommandKind
from app.domain.correct import missing_required
from app.domain.danger import SignTable, load_signs
from app.domain.numerals import number_to_words
from app.domain.schema import FIELD_NAMES, DangerFlag, Fld, VisitRecord

_DANDA = "।"
_TODAY, _TOMORROW, _DAY_AFTER = 0, 1, 2

FIXED_PHRASES: Mapping[str, str] = {
    "correct.multi": "एक बार में एक ही बात बदलिए",
    "correct.unclear": "समझ नहीं आया। बताइए कौन-सी बात बदलनी है",
    "prompt.repeat": "समझ नहीं आया, फिर से बोलिए",
    "prompt.reask_confirm": "आवाज़ साफ़ नहीं आई। सही हो तो फिर से हाँ बोलिए",
    "prompt.button_only": "कृपया बटन दबाकर बताइए",
    "field.required": "यह जानकारी ज़रूरी है, बताइए या छुइए",
    "save.done": "सेव हो गया",
    "readback.question": "क्या यह सही है?",
}

ASK_PHRASE: Mapping[AskCode, str] = {
    AskCode.WHICH_FIELD: "correct.unclear",
    AskCode.ONE_AT_A_TIME: "correct.multi",
    AskCode.REPEAT: "prompt.repeat",
    AskCode.REASK: "prompt.reask_confirm",
    AskCode.NEED_VALUE: "field.required",
}

FIELD_LABEL_HI: Mapping[str, str] = {
    "beneficiary": "लाभार्थी",
    "visit_type": "विज़िट का प्रकार",
    "visit_date": "विज़िट की तारीख़",
    "bp": "बीपी",
    "weight_kg": "वज़न",
    "temperature": "तापमान",
    "hb_g_dl": "हीमोग्लोबिन",
    "gestation_weeks": "गर्भ के हफ्ते",
    "baby_age_days": "बच्चे की उम्र",
    "child_age_months": "बच्चे की उम्र (महीने)",
    "ifa_given": "आयरन की गोलियाँ",
    "referral_to": "रेफ़र",
    "referral_date": "रेफ़र की तारीख़",
    "follow_up_date": "अगली विज़िट",
}

_VISIT_LABEL = {
    "antenatal": "गर्भवती जाँच",
    "newborn": "नवजात की देखभाल",
    "child": "बच्चे की जाँच",
    "other": "अन्य विज़िट",
}
_MONTHS = (
    "जनवरी",
    "फ़रवरी",
    "मार्च",
    "अप्रैल",
    "मई",
    "जून",
    "जुलाई",
    "अगस्त",
    "सितंबर",
    "अक्टूबर",
    "नवंबर",
    "दिसंबर",
)
_WEEKDAYS = ("सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार")
_PLACES = {
    "ANM": "एएनएम",
    "MO": "एमओ",
    "PHC": "पीएचसी",
    "CHC": "सीएचसी",
    "FRU": "एफआरयू",
    "hospital": "अस्पताल",
}
# A date cue next to "आज" leaves an empty uncertain date, which is no loss to say aloud.
_UNPLACED_SKIPPED = frozenset({"visit_date", "follow_up_date", "referral_date"})
_UNPLACED_LABEL = {"referral_to": "रेफ़र की जगह"}  # what the ASHA sees named when it is unread
_RED_LEAD = "ख़तरे का संकेत"
_CHECK_LEAD = "जाँचिए"


class ReadBack(BaseModel, frozen=True):
    text: str


def hindi_date(d: date, today: date) -> str:
    """आज, कल, परसों, else "बुधवार, 2 दिसंबर" (past dates too)."""
    delta = (d - today).days
    if delta == _TODAY:
        return "आज"
    if delta == _TOMORROW:
        return "कल"
    if delta == _DAY_AFTER:
        return "परसों"
    return f"{_WEEKDAYS[d.weekday()]}, {d.day} {_MONTHS[d.month - 1]}"


def _temperature(value: Any) -> str:
    unit = "डिग्री सेल्सियस" if value.unit == "C" else "फ़ारेनहाइट"
    return f"{number_to_words(value.value)} {unit}"


# How each field's value reads aloud, in the read-back and in "X बदलकर Y कर दिया".
_VALUE_SPEECH: dict[str, Callable[[Any, date], str]] = {
    "beneficiary": lambda v, t: v.name,
    "visit_type": lambda v, t: _VISIT_LABEL[v.value],
    "visit_date": lambda v, t: hindi_date(v, t),
    "bp": lambda v, t: f"{number_to_words(v.sys)} बटा {number_to_words(v.dia)}",
    "weight_kg": lambda v, t: f"{number_to_words(v)} किलो",
    "temperature": lambda v, t: _temperature(v),
    "hb_g_dl": lambda v, t: number_to_words(v),
    "gestation_weeks": lambda v, t: f"{number_to_words(v)} हफ्ते",
    "baby_age_days": lambda v, t: f"{number_to_words(v)} दिन",
    "child_age_months": lambda v, t: f"{number_to_words(v)} महीने",
    "ifa_given": lambda v, t: "दीं" if v else "नहीं दीं",
    "referral_to": lambda v, t: _PLACES[v],
    "referral_date": lambda v, t: hindi_date(v, t),
    "follow_up_date": lambda v, t: hindi_date(v, t),
}

# The read-back sentence of each field after the who-and-when line, in speaking order.
_READBACK_LINES: tuple[tuple[str, str], ...] = (
    ("bp", "बीपी {}"),
    ("weight_kg", "वज़न {}"),
    ("temperature", "तापमान {}"),
    ("hb_g_dl", "हीमोग्लोबिन {}"),
    ("gestation_weeks", "गर्भ {}"),
    ("baby_age_days", "बच्चा {} का"),
    ("child_age_months", "बच्चा {} का"),
    ("ifa_given", "आयरन की गोलियाँ {}"),
    ("referral_to", "{} रेफ़र"),
    ("follow_up_date", "अगली विज़िट {}"),
)


def applied_text(field: str, fld: Fld[Any], today: date) -> str:
    """ "{label} बदलकर {value} कर दिया" for one corrected field."""
    if fld.value is None:
        raise ValueError(f"{field} has no value to read out")
    return f"{FIELD_LABEL_HI[field]} बदलकर {_VALUE_SPEECH[field](fld.value, today)} कर दिया"


def _label_names(signs: SignTable) -> Mapping[str, str]:
    """The Hindi label of each sign, read-only."""
    return MappingProxyType({sign.id: sign.label_hi for sign in signs.signs})


@cache
def _default_labels() -> Mapping[str, str]:
    """The labels of the shipped sign table. The table is a 344 KB file, so it is read once, not
    on every read-back and every spoken reply; what is kept is the read-only label mapping."""
    return _label_names(load_signs())


def _labels(flags: list[DangerFlag], names: Mapping[str, str]) -> str:
    return ", ".join(names.get(flag.code, flag.code) for flag in flags)


def _danger_sentences(flags: tuple[DangerFlag, ...], names: Mapping[str, str]) -> list[str]:
    sentences: list[str] = []
    for level, lead in (("red", _RED_LEAD), ("check", _CHECK_LEAD)):
        chosen = [flag for flag in flags if flag.level == level]
        if chosen:
            sentences.append(f"{lead}: {_labels(chosen, names)}{_DANDA}")
    return sentences


def _who_and_when(record: VisitRecord, today: date) -> str | None:
    parts: list[str] = []
    if record.beneficiary.value is not None:
        parts.append(record.beneficiary.value.name)
    if record.visit_type.value is not None:
        parts.append(_VISIT_LABEL[record.visit_type.value.value])
    if record.visit_date.value is not None:
        parts.append(hindi_date(record.visit_date.value, today))
    return f"{', '.join(parts)}{_DANDA}" if parts else None


def _field_sentences(record: VisitRecord, today: date) -> list[str]:
    sentences: list[str] = []
    for name, template in _READBACK_LINES:
        value = getattr(record, name).value
        if value is None:
            continue
        sentence = template.format(_VALUE_SPEECH[name](value, today))
        if name == "referral_to" and record.referral_date.value is not None:
            sentence += f", {hindi_date(record.referral_date.value, today)}"
        sentences.append(f"{sentence}{_DANDA}")
    return sentences


def _unplaced_sentences(record: VisitRecord, today: date) -> list[str]:
    """What was heard but could not be placed: a value that stayed empty, a referral date that has
    no place. Said aloud so the ASHA does not confirm believing it was recorded."""
    referral_day = record.referral_date.value
    sentences: list[str] = []
    for name in FIELD_NAMES:
        fld = getattr(record, name)
        if fld.value is not None or not fld.uncertain or name in _UNPLACED_SKIPPED:
            continue
        if name == "referral_to" and referral_day is not None:
            continue  # the date sentence below says the place is missing
        label = _UNPLACED_LABEL.get(name, FIELD_LABEL_HI[name])
        sentences.append(f"{label} समझ नहीं आया{_DANDA}")
    if referral_day is not None and record.referral_to.value is None:
        when = hindi_date(referral_day, today)
        sentences.append(f"{FIELD_LABEL_HI['referral_date']} {when}, पर जगह समझ नहीं आई{_DANDA}")
    return sentences


def build_readback(record: VisitRecord, today: date, signs: SignTable | None = None) -> ReadBack:
    """What the app says back: danger first, then who and when, the numbers, the care given, and
    the question."""
    names = _label_names(signs) if signs is not None else _default_labels()
    who = _who_and_when(record, today)
    sentences = [
        *_danger_sentences(record.danger_signs, names),
        *([who] if who else []),
        *_field_sentences(record, today),
        *_unplaced_sentences(record, today),
        FIXED_PHRASES["readback.question"],
    ]
    return ReadBack(text=" ".join(sentences))


def reply_speech(command: Command, record: VisitRecord, today: date) -> str | None:
    """What to say after a reply, or `None` for silence; `record` is `apply_command`'s result."""
    if command.kind is CommandKind.PATCH:
        parts = [applied_text(name, getattr(record, name), today) for name in command.patch]
        parts.extend(_danger_sentences(command.added_flags, _default_labels()))
        return f"{_DANDA} ".join(parts) if parts else None
    if command.kind is CommandKind.ASK and command.ask is not None:
        danger = _danger_sentences(command.added_flags, _default_labels())
        return " ".join([*danger, FIXED_PHRASES[ASK_PHRASE[command.ask]]])
    if command.kind is CommandKind.CONFIRM and missing_required(record):
        return FIXED_PHRASES["field.required"]
    return None
