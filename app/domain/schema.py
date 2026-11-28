"""The visit record: what the app extracts from one spoken home visit.

Every extracted field is a `Fld` that remembers where its value came from. A value that came from
speech (or a spoken correction) must carry the exact words it was taken from, so the screen can
show them and nothing is invented. Records and fields are frozen; a correction builds a new record
with `model_copy`. Standard library and pydantic only.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Origin = Literal["speech", "default", "button", "correction"]
DangerLevel = Literal["red", "check"]
ReferralPlace = Literal["ANM", "MO", "PHC", "CHC", "FRU", "hospital"]

_QUOTED_ORIGINS = ("speech", "correction")


class VisitType(StrEnum):
    antenatal = "antenatal"
    newborn = "newborn"
    child = "child"
    other = "other"


class Fld[T](BaseModel):
    """One extracted field. Every field of a record defaults to an empty `Fld()`."""

    model_config = ConfigDict(frozen=True)

    value: T | None = None
    source_quote: str | None = None  # exact substring of the normalised transcript
    uncertain: bool = False
    origin: Origin = "speech"

    @model_validator(mode="after")
    def _no_invention(self) -> Self:
        if self.value is not None and self.origin in _QUOTED_ORIGINS and not self.source_quote:
            raise ValueError("a spoken value needs the words it came from (source_quote)")
        return self


class BP(BaseModel):
    model_config = ConfigDict(frozen=True)

    sys: int = Field(ge=60, le=260)
    dia: int = Field(ge=30, le=160)

    @model_validator(mode="after")
    def _systolic_above_diastolic(self) -> Self:
        if self.sys <= self.dia:
            raise ValueError("systolic must be greater than diastolic")
        return self


class Temp(BaseModel):
    model_config = ConfigDict(frozen=True)

    value: float
    unit: Literal["C", "F"]


class Beneficiary(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    score: float


class Symptom(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    negated: bool
    uncertain: bool
    source_quote: str


class DangerFlag(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str
    level: DangerLevel
    source_quote: str
    sources: tuple[str, ...]


class RosterEntry(BaseModel, frozen=True):
    """One fictional woman or child on the ASHA's household list."""

    id: str
    name_hi: str
    name_en: str
    husband: str
    village: str
    visit_type: VisitType
    due_days: int | None = None


class VisitRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    schema_version: Literal[1] = 1
    transcript: str
    reference_time: datetime  # Asia/Kolkata, the moment of recording
    visit_type: Fld[VisitType] = Fld()
    beneficiary: Fld[Beneficiary] = Fld()
    visit_date: Fld[date] = Fld()
    bp: Fld[BP] = Fld()
    weight_kg: Fld[float] = Fld()
    temperature: Fld[Temp] = Fld()
    hb_g_dl: Fld[float] = Fld()
    gestation_weeks: Fld[int] = Fld()
    baby_age_days: Fld[int] = Fld()
    child_age_months: Fld[int] = Fld()
    ifa_given: Fld[bool] = Fld()
    referral_to: Fld[ReferralPlace] = Fld()
    referral_date: Fld[date] = Fld()
    follow_up_date: Fld[date] = Fld()
    symptoms: tuple[Symptom, ...] = ()
    danger_signs: tuple[DangerFlag, ...] = ()

    @property
    def has_danger(self) -> bool:
        return any(flag.level == "red" for flag in self.danger_signs)

    @property
    def has_check(self) -> bool:
        return any(flag.level == "check" for flag in self.danger_signs)

    @property
    def red_codes(self) -> tuple[str, ...]:
        return tuple(flag.code for flag in self.danger_signs if flag.level == "red")

    @property
    def is_empty(self) -> bool:
        """True when nothing was said: no value that is not a default, no symptom, no flag."""
        has_value = any(
            field.value is not None and field.origin != "default"
            for field in (getattr(self, name) for name in FIELD_NAMES)
        )
        return not (has_value or self.symptoms or self.danger_signs)


# The Fld-valued fields of a record, in declaration order.
FIELD_NAMES: tuple[str, ...] = tuple(
    name
    for name, info in VisitRecord.model_fields.items()
    if getattr(info.annotation, "__pydantic_generic_metadata__", {}).get("origin") is Fld
)
