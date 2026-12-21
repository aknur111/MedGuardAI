"""Plain data types of the Drug Safety Engine.

The engine knows nothing about the database or the web layer. It receives facts
about a patient and a proposed medicine, applies the rules it was given and returns
findings. Everything is immutable, so the same input always gives the same output
(NFR-03: no language model takes part in deciding which alerts exist).
"""

import enum
from dataclasses import dataclass, field
from datetime import date


class Kind(enum.StrEnum):
    INTERACTION = "interaction"
    ALLERGY = "allergy"
    CONTRAINDICATION = "contraindication"
    DUPLICATION = "duplication"
    DOSE = "dose"


class Level(enum.StrEnum):
    """FR-27. The order of the members is the order of display."""

    CRITICAL = "critical"
    REVIEW = "review"
    INFORMATIONAL = "informational"


class Summary(enum.StrEnum):
    """What the doctor is told about a whole check (NFR-04)."""

    ALERTS = "alerts"
    # Nothing was found and nothing was missing. Never reported when data were missing.
    NO_FINDINGS = "no_findings"
    # Nothing was found, but some data could not be checked. This is not "no risk".
    INSUFFICIENT_DATA = "insufficient_data"


class DoseStatus(enum.StrEnum):
    WITHIN_RANGE = "within_range"
    EXCEEDED = "exceeded"
    RANGE_NOT_AVAILABLE = "range_not_available"


@dataclass(frozen=True)
class Source:
    """Where a rule comes from (FR-28). Version and date are always shown."""

    name: str
    version: str
    date: date


@dataclass(frozen=True)
class Medicine:
    """A medicine as the engine sees it.

    A combined product has several ingredients and may belong to several classes.
    An empty ingredient list means the medicine could not be mapped to a substance.
    """

    name: str
    ingredients: tuple[str, ...]
    classes: frozenset[str] = frozenset()

    @property
    def is_mapped(self) -> bool:
        return bool(self.ingredients)


@dataclass(frozen=True)
class Allergy:
    """An allergy of the patient. It names a substance, a class, or both."""

    label: str
    ingredient: str | None = None
    drug_class: str | None = None


@dataclass(frozen=True)
class Condition:
    """An active diagnosis. The ICD-10 code may be missing."""

    label: str
    code: str | None = None


@dataclass(frozen=True)
class Patient:
    """Everything the checks need to know about the patient."""

    age_years: int | None
    medicines: tuple[Medicine, ...] = ()
    allergies: tuple[Allergy, ...] = ()
    conditions: tuple[Condition, ...] = ()


@dataclass(frozen=True)
class Proposal:
    """The medicine the doctor wants to prescribe (FR-21)."""

    medicine: Medicine
    dose_mg: float
    times_per_day: int


@dataclass(frozen=True)
class Rule:
    """One curated statement of the knowledge base."""

    code: str
    kind: Kind
    level: Level
    mechanism: str
    recommendation: str
    source: Source
    ingredient: str | None = None
    other_ingredient: str | None = None
    drug_class: str | None = None
    other_drug_class: str | None = None
    condition_code: str | None = None


@dataclass(frozen=True)
class DoseLimit:
    """Label range of one substance for an age window, in milligrams."""

    ingredient: str
    min_age_years: int
    max_age_years: int | None
    max_single_mg: float
    max_daily_mg: float
    source: Source


@dataclass(frozen=True)
class Knowledge:
    """The rules and ranges the engine works with."""

    rules: tuple[Rule, ...] = ()
    dose_limits: tuple[DoseLimit, ...] = ()


@dataclass(frozen=True)
class Finding:
    """An alert (FR-28): level, two items, mechanism, patient factor, action, source."""

    kind: Kind
    level: Level
    rule_code: str
    proposed: str
    conflicting: str
    patient_factor: str
    mechanism: str
    recommendation: str
    source: Source

    @property
    def collapsed_by_default(self) -> bool:
        """FR-27: only informational findings start collapsed; critical ones never hide."""
        return self.level == Level.INFORMATIONAL


@dataclass(frozen=True)
class Gap:
    """Something that could not be checked because data were missing (NFR-04)."""

    kind: Kind
    reason: str


@dataclass(frozen=True)
class Result:
    findings: tuple[Finding, ...] = ()
    gaps: tuple[Gap, ...] = ()
    dose_status: DoseStatus = DoseStatus.RANGE_NOT_AVAILABLE
    summary: Summary = field(default=Summary.INSUFFICIENT_DATA)
