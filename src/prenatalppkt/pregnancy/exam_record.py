"""A format-neutral record of one ultrasound exam, for sequencing.

Observer JSON, ViewPoint HL7 and later formats all reduce to the same
`ExamRecord`: which exam, from which format, whose pregnancy (the mother
key), when (exam date and gestational age), how many fetuses, and what kind
of exam. The sequencer (`pregnancy.sequencer`) groups and orders these
records; it never sees names or birth dates, because no record holds them.

The mother key is the mother's medical record number (MRN) when one is
known. MRNs are unique per institution only, so a key also carries an
optional institution name. A key from a local identifier (an Observer exam
locator prefix, a ViewPoint patient number) has kind `LOCAL` and never
matches an MRN key.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum
from typing import Optional

from prenatalppkt.gestational_age import GestationalAge

#: Days from the first day of the last menstrual period to the due date.
PREGNANCY_LENGTH_DAYS = 280

_MAX_GA_DAYS = GestationalAge.MAX_WEEKS * 7 + 6


class SourceFormat(str, Enum):
    """The export format an exam record came from."""

    OBSERVER_JSON = "observer_json"
    VIEWPOINT_HL7 = "viewpoint_hl7"


class MotherKeyKind(str, Enum):
    """Where a mother key comes from."""

    MRN = "mrn"
    LOCAL = "local"


class ExamKind(str, Enum):
    """Obstetric, gynecologic, or not known."""

    OBSTETRIC = "obstetric"
    GYNECOLOGIC = "gynecologic"
    UNKNOWN = "unknown"


@dataclass(frozen=True, order=True)
class MotherKey:
    """Whose pregnancy an exam belongs to.

    >>> MotherKey.mrn(" 9000000001 ")
    MotherKey(kind=<MotherKeyKind.MRN: 'mrn'>, value='9000000001', institution='')
    """

    kind: MotherKeyKind
    value: str
    institution: str = ""

    def __post_init__(self) -> None:
        if not self.value or self.value != self.value.strip():
            raise ValueError("a mother key must be non-empty and trimmed")

    @staticmethod
    def mrn(value: str, institution: str = "") -> "MotherKey":
        """A key from a medical record number."""
        return MotherKey(MotherKeyKind.MRN, str(value).strip(), institution.strip())

    @staticmethod
    def local(value: str, institution: str = "") -> "MotherKey":
        """A key from a local identifier that is not an MRN."""
        return MotherKey(MotherKeyKind.LOCAL, str(value).strip(), institution.strip())


@dataclass(frozen=True)
class ExamRecord:
    """One exam, reduced to what sequencing needs.

    Attributes:
        exam_id: The exam's own identifier (locator, accession number).
        source_format: The export format.
        mother_key: Whose pregnancy, or None when the export names no one.
        exam_date: Day of the scan.
        gestational_age_days: Assigned gestational age at the scan, in days.
        fetus_count: Number of fetuses the exam records.
        exam_type: The export's own exam type label.
        exam_kind: Obstetric, gynecologic or unknown.
        edd: Assigned estimated due date.
        lmp: First day of the last menstrual period.
        pregnancy_hint: A pregnancy number the export itself gives (the
            third part of an Observer exam locator), used only as a check.
        source: The file name or another caller label.
    """

    exam_id: str
    source_format: SourceFormat
    mother_key: Optional[MotherKey]
    exam_date: Optional[date]
    gestational_age_days: Optional[int]
    fetus_count: Optional[int]
    exam_type: str = ""
    exam_kind: ExamKind = ExamKind.UNKNOWN
    edd: Optional[date] = None
    lmp: Optional[date] = None
    pregnancy_hint: Optional[str] = None
    source: str = ""

    def __post_init__(self) -> None:
        if not self.exam_id:
            raise ValueError("an exam record needs an exam id")
        ga = self.gestational_age_days
        if ga is not None and not 0 <= ga <= _MAX_GA_DAYS:
            raise ValueError(f"gestational age {ga} days is out of range")
        if self.fetus_count is not None and self.fetus_count < 0:
            raise ValueError("fetus count must not be negative")

    @property
    def pregnancy_start(self) -> Optional[date]:
        """Day 0 of gestational age (the LMP-equivalent date), if known.

        From the exam date and its gestational age first, then the due date,
        then the LMP.
        """
        if self.exam_date is not None and self.gestational_age_days is not None:
            return self.exam_date - timedelta(days=self.gestational_age_days)
        if self.edd is not None:
            return self.edd - timedelta(days=PREGNANCY_LENGTH_DAYS)
        return self.lmp


def format_gestational_age(days: Optional[int]) -> str:
    """`141` -> `"20w1d"`; None -> `""`.

    >>> format_gestational_age(141)
    '20w1d'
    """
    if days is None:
        return ""
    return f"{days // 7}w{days % 7}d"
