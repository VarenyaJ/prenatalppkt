"""Read an `ExamRecord` from an Observer JSON export or a ViewPoint HL7 export.

Only identifier, date and count fields are read. Names, birth dates,
addresses and every other patient field are never read: the Observer reader
never touches `exam.patient`, and the ViewPoint reader reads PID-3 (the
identifier list) and no other PID field.

Mother key, in order of preference:

1. the `mother_key` the caller passes (for example an MRN from a study's ID
   table);
2. Observer: the MRN at the start of `exam.accession_id`
   (`<10-digit MRN>_<8 digits>`); ViewPoint: the PID-3 identifier whose
   assigning authority or type code is `MRN`;
3. a local key: the Observer exam locator up to its first dash, or the first
   PID-3 identifier. A local key never matches an MRN key.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Optional

from prenatalppkt.etl.hl7_rows import Hl7Row, read_hl7_rows
from prenatalppkt.etl.hl7_segments import Hl7Segment, iter_hl7_segments
from prenatalppkt.gestational_age import GestationalAge
from prenatalppkt.pregnancy.exam_record import (
    ExamKind,
    ExamRecord,
    MotherKey,
    SourceFormat,
)

_ACCESSION_MRN = re.compile(r"^(\d{10})_\d{8}(?:_.+)?$")
# Observer writes 0001-01-01 when the LMP is not known.
_FIRST_REAL_YEAR = 1900


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _iso_date(value: object) -> Optional[date]:
    try:
        parsed = date.fromisoformat(_text(value)[:10])
    except ValueError:
        return None
    return parsed if parsed.year >= _FIRST_REAL_YEAR else None


def _ga_days_from_weeks(value: object) -> Optional[int]:
    """Observer decimal weeks (`20.0`, `35.7`) -> whole days; 0 means unknown."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        return None
    try:
        ga = GestationalAge.parse(value)
    except ValueError:
        return None
    return ga.weeks * 7 + ga.days


def _exam_kind(label: str, fetus_count: Optional[int]) -> ExamKind:
    lowered = label.lower()
    if fetus_count:
        return ExamKind.OBSTETRIC
    if "gyn" in lowered:
        return ExamKind.GYNECOLOGIC
    if re.search(r"\bob\b|obstet|trimester|fetal", lowered):
        return ExamKind.OBSTETRIC
    return ExamKind.UNKNOWN


def _observer_mother_key(
    accession: str, locator: str, institution: str
) -> Optional[MotherKey]:
    match = _ACCESSION_MRN.match(accession)
    if match:
        return MotherKey.mrn(match[1], institution)
    patient_part = locator.split("-")[0].strip()
    if patient_part:
        return MotherKey.local(patient_part, institution)
    return None


def observer_exam_record(
    data: dict,
    *,
    source: str = "",
    mother_key: Optional[MotherKey] = None,
    institution: str = "",
) -> ExamRecord:
    """Read the sequencing fields of one Observer export.

    Gestational age is `exam.ga_by_working_edd`, else `exam.ga_by_dates`
    (decimal weeks). Raises `ValueError` when there is no `exam` object or no
    exam id (locator, accession or `source`).
    """
    exam = data.get("exam") if isinstance(data, dict) else None
    if not isinstance(exam, dict):
        raise ValueError("no exam section")
    locator = _text(exam.get("exm_locator"))
    accession = _text(exam.get("accession_id"))
    fetuses = data.get("fetuses")
    count = exam.get("fetus_count")
    if not isinstance(count, int) or isinstance(count, bool):
        count = len(fetuses) if isinstance(fetuses, list) else None
    label = _text(exam.get("scope_name"))
    parts = locator.split("-")
    return ExamRecord(
        exam_id=locator or accession or source,
        source_format=SourceFormat.OBSERVER_JSON,
        mother_key=mother_key or _observer_mother_key(accession, locator, institution),
        exam_date=_iso_date(exam.get("exm_date")),
        gestational_age_days=(
            _ga_days_from_weeks(exam.get("ga_by_working_edd"))
            or _ga_days_from_weeks(exam.get("ga_by_dates"))
        ),
        fetus_count=count,
        exam_type=label,
        exam_kind=_exam_kind(label, count),
        lmp=_iso_date(exam.get("lmp")),
        pregnancy_hint=parts[2] if len(parts) >= 3 and parts[2] else None,
        source=source,
    )


def _hl7_date(value: str) -> Optional[date]:
    digits = value.split("^")[0][:8]
    if not re.fullmatch(r"\d{8}", digits):
        return None
    try:
        return date(int(digits[:4]), int(digits[4:6]), int(digits[6:8]))
    except ValueError:
        return None


def _first_int(value: str) -> Optional[int]:
    head = value.split("^")[0].strip()
    return int(head) if head.isdigit() else None


def _pid3_key(pid: Optional[Hl7Segment], institution: str) -> Optional[MotherKey]:
    """PID-3 only: the identifier list. No other PID field is read."""
    if pid is None:
        return None
    first: Optional[str] = None
    for repetition in pid.field(3).split(pid.encoding.repetition):
        parts = repetition.split(pid.encoding.component) + [""] * 5
        identifier = parts[0].strip()
        if not identifier:
            continue
        # CX.4 assigning authority or CX.5 identifier type code.
        if "MRN" in (parts[3].strip().upper(), parts[4].strip().upper()):
            return MotherKey.mrn(identifier, institution)
        first = first or identifier
    return MotherKey.local(first, institution) if first else None


def _exam_label(segments: list[Hl7Segment]) -> str:
    for segment in segments:
        if segment.segment_id == "OBR":
            parts = segment.field(4).split(segment.encoding.component)
            if len(parts) > 4 and parts[4].strip():
                return parts[4].strip()
        if segment.segment_id == "ZED":
            parts = segment.field(1).split(segment.encoding.component)
            if len(parts) > 3 and parts[3].strip():
                return parts[3].strip()
    return ""


def _message_record(
    rows: list[Hl7Row],
    segments: list[Hl7Segment],
    *,
    source: str,
    mother_key: Optional[MotherKey],
    institution: str,
) -> ExamRecord:
    values: dict[str, str] = {}
    for row in rows:
        if row.fetus_number is None:
            values.setdefault(row.observation_id, row.value)
    by_id = {s.segment_id: s for s in reversed(segments)}
    obr = by_id.get("OBR")
    msh = by_id.get("MSH")
    exam_id = (
        values.get("Exam.AccessNumber", "").strip()
        or values.get("Exam.@Id", "").split("^")[0].strip()
        or (obr.field(3).strip() if obr else "")
        or (msh.field(9).strip() if msh else "")
        or source
    )
    exam_date = (
        _hl7_date(values.get("Exam.ExamDate", ""))
        or _hl7_date(values.get("ExamOBDating.DateOfUltrasoundExamination", ""))
        or (_hl7_date(obr.field(7)) if obr else None)
    )
    fetus_numbers = {r.fetus_number for r in rows if r.fetus_number is not None}
    count = _first_int(values.get("EpisodeHistory.NumberOfFetuses", ""))
    if count is None and fetus_numbers:
        count = len(fetus_numbers)
    label = _exam_label(segments)
    return ExamRecord(
        exam_id=exam_id,
        source_format=SourceFormat.VIEWPOINT_HL7,
        mother_key=mother_key or _pid3_key(by_id.get("PID"), institution),
        exam_date=exam_date,
        gestational_age_days=_first_int(
            values.get("ExamOBDating.GestationalAgeDaysAgreed", "")
        ),
        fetus_count=count,
        exam_type=label,
        exam_kind=_exam_kind(label, count),
        edd=_hl7_date(values.get("EpisodeHistory.EDDAgreed", "")),
        lmp=_hl7_date(values.get("EpisodeHistory.LastMenstrualPeriod", "")),
        source=source,
    )


def viewpoint_exam_records(
    hl7: str,
    *,
    source: str = "",
    mother_key: Optional[MotherKey] = None,
    institution: str = "",
) -> list[ExamRecord]:
    """Read one exam record per message of a ViewPoint HL7 export.

    Raises `Hl7ParseError` for a malformed export, and `ValueError` when a
    message gives no exam id and `source` is empty.
    """
    rows = read_hl7_rows(hl7)
    segments = list(iter_hl7_segments(hl7))
    records = []
    for index in sorted({s.message_index for s in segments}):
        records.append(
            _message_record(
                [r for r in rows if r.message_index == index],
                [s for s in segments if s.message_index == index],
                source=source,
                mother_key=mother_key,
                institution=institution,
            )
        )
    return records
