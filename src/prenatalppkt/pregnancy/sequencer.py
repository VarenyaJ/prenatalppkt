"""Group exam records into pregnancies and order them as visits.

Input: `ExamRecord`s from any format (`pregnancy.readers`). Output: one
`Pregnancy` per mother and pregnancy, with numbered visits and a timeline
per fetus, plus the records that could not be placed and why.

Rules, per mother key (records with no mother key are not placed):

1. Only obstetric exams take part. A gynecologic exam, or an exam that
   records zero fetuses, is not placed.
2. Records without an exam date are not placed: nothing orders them.
3. Records are taken in date order (then gestational age, then exam id).
   Records on the same day form one visit, so the same scan exported in two
   formats is one visit with two records.
4. A record starts a new pregnancy when:
   - its exam date is more than `max_gap_days` after the previous visit, or
   - its pregnancy start (exam date minus gestational age, else due date
     minus 280 days, else the LMP) differs from the current pregnancy's start
     by more than `start_tolerance_days`, or
   - it has no dating and its exam date is more than `max_pregnancy_days`
     after the current pregnancy's start.
   The three thresholds (`SequencingRules`) are placeholders pending
   clinical review.
   A record without dating that passes the gap rule joins the current
   pregnancy, and a note says so.
5. A visit's gestational age is its own, else the days since the pregnancy
   start.
6. Fetus timelines: fetus N appears at every visit that records N or more
   fetuses, or that does not record a count. A change in the fetus count is
   noted, never resolved: it may be a demise, a vanishing twin or an export
   error.

Calendar dates stay inside the records. `Pregnancy.timeline_rows()` gives
visit numbers, gestational ages and day intervals only.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import Iterable, Optional

from prenatalppkt.pregnancy.exam_record import (
    ExamKind,
    ExamRecord,
    MotherKey,
    format_gestational_age,
)


@dataclass(frozen=True)
class SequencingRules:
    """Thresholds for splitting a mother's exams into pregnancies.

    The default values are placeholders pending clinical review. A clinician
    has not yet checked them. A caller can pass other values.

    Attributes:
        start_tolerance_days: Most two exams' pregnancy starts may differ
            and still be one pregnancy. Dating by ultrasound can move the
            start by up to two weeks against the LMP.
        max_gap_days: Most days between two visits of one pregnancy.
        max_pregnancy_days: Most days from the pregnancy start to an
            undated exam of the same pregnancy (45 weeks).
    """

    start_tolerance_days: int = 21
    max_gap_days: int = 280
    max_pregnancy_days: int = 315


DEFAULT_RULES = SequencingRules()


@dataclass(frozen=True)
class Visit:
    """One day of scanning in a pregnancy: one or more exam records."""

    number: int
    exams: tuple[ExamRecord, ...]
    gestational_age_days: Optional[int]
    days_since_previous: Optional[int]

    @property
    def exam_date(self) -> date:
        """The day of the visit."""
        date_ = self.exams[0].exam_date
        assert date_ is not None  # the sequencer places dated records only
        return date_

    @property
    def fetus_count(self) -> Optional[int]:
        """The largest fetus count any record of the visit gives."""
        counts = [e.fetus_count for e in self.exams if e.fetus_count is not None]
        return max(counts) if counts else None


@dataclass(frozen=True)
class FetusTimeline:
    """The visits at which one fetus was scanned."""

    fetus_number: int
    visits: tuple[Visit, ...]


@dataclass(frozen=True)
class Pregnancy:
    """One pregnancy of one mother, as ordered visits."""

    mother_key: MotherKey
    index: int
    start: Optional[date]
    visits: tuple[Visit, ...]
    notes: tuple[str, ...]

    @property
    def fetus_count(self) -> int:
        """The largest fetus count of any visit (1 when none is recorded)."""
        counts = [v.fetus_count for v in self.visits if v.fetus_count is not None]
        return max(counts) if counts else 1

    def fetus_timelines(self) -> tuple[FetusTimeline, ...]:
        """One timeline per fetus number, 1 to `fetus_count`."""
        return tuple(
            FetusTimeline(
                number,
                tuple(
                    v
                    for v in self.visits
                    if v.fetus_count is None or v.fetus_count >= number
                ),
            )
            for number in range(1, self.fetus_count + 1)
        )

    def timeline_rows(self) -> list[dict]:
        """One row per fetus and visit: no calendar dates, no names."""
        return [
            {
                "pregnancy": self.index,
                "fetus": timeline.fetus_number,
                "visit": visit.number,
                "gestational_age": format_gestational_age(visit.gestational_age_days),
                "days_since_previous": visit.days_since_previous,
                "exam_ids": ";".join(e.exam_id for e in visit.exams),
                "formats": ";".join(e.source_format.value for e in visit.exams),
            }
            for timeline in self.fetus_timelines()
            for visit in timeline.visits
        ]


@dataclass(frozen=True)
class Unplaced:
    """A record the sequencer did not place, and why."""

    exam: ExamRecord
    reason: str


@dataclass(frozen=True)
class SequenceResult:
    """Every pregnancy found, and every record not placed."""

    pregnancies: tuple[Pregnancy, ...]
    unplaced: tuple[Unplaced, ...]

    def for_mother(self, key: MotherKey) -> tuple[Pregnancy, ...]:
        """The pregnancies of one mother, in order."""
        return tuple(p for p in self.pregnancies if p.mother_key == key)


def _order_key(record: ExamRecord) -> tuple:
    return (record.exam_date, record.gestational_age_days or 0, record.exam_id)


@dataclass
class _Group:
    """A pregnancy being built (mutable on purpose)."""

    records: list[ExamRecord]
    start: Optional[date]
    notes: list[str]


def _joins(
    group: _Group, record: ExamRecord, rules: SequencingRules
) -> tuple[bool, str]:
    """Whether a record joins the current group, with a note when it matters."""
    last = group.records[-1]
    assert record.exam_date is not None and last.exam_date is not None
    gap = (record.exam_date - last.exam_date).days
    if gap > rules.max_gap_days:
        return False, ""
    start = record.pregnancy_start
    if start is not None and group.start is not None:
        shift = abs((start - group.start).days)
        if shift > rules.start_tolerance_days:
            return False, ""
        if shift > 7:
            return True, f"{record.exam_id}: dating differs by {shift} days"
        return True, ""
    if start is None and group.start is not None:
        if (record.exam_date - group.start).days > rules.max_pregnancy_days:
            return False, ""
    if start is None:
        return True, f"{record.exam_id}: no dating; placed by the gap rule"
    return True, ""


def _group_records(records: list[ExamRecord], rules: SequencingRules) -> list[_Group]:
    groups: list[_Group] = []
    for record in sorted(records, key=_order_key):
        # Most recent pregnancy first, so one exam with odd dating between
        # two visits does not cut the pregnancy in two.
        for group in reversed(groups):
            joins, note = _joins(group, record, rules)
            if joins:
                group.records.append(record)
                group.start = group.start or record.pregnancy_start
                if note:
                    group.notes.append(note)
                break
        else:
            notes = []
            if record.pregnancy_start is None:
                notes.append(f"{record.exam_id}: no dating; placed by the gap rule")
            groups.append(_Group([record], record.pregnancy_start, notes))
    _note_overlaps(groups)
    return groups


def _note_overlaps(groups: list[_Group]) -> None:
    """One mother carries one pregnancy at a time: overlap means odd dating."""
    spans = [(g.records[0].exam_date, g.records[-1].exam_date) for g in groups]
    for i, group in enumerate(groups):
        for j, (first, last) in enumerate(spans):
            mine_first, mine_last = spans[i]
            if i != j and first <= mine_last and mine_first <= last:
                group.notes.append(
                    f"overlaps in time with pregnancy {j + 1}; check the dating"
                )


def _visits(group: _Group) -> tuple[Visit, ...]:
    by_day: dict[date, list[ExamRecord]] = defaultdict(list)
    for record in group.records:
        assert record.exam_date is not None
        by_day[record.exam_date].append(record)
    visits: list[Visit] = []
    previous: Optional[date] = None
    for number, day in enumerate(sorted(by_day), start=1):
        exams = tuple(by_day[day])
        own = [e.gestational_age_days for e in exams if e.gestational_age_days]
        if own:
            ga = own[0]
        elif group.start is not None:
            ga = (day - group.start).days
        else:
            ga = None
        visits.append(
            Visit(
                number=number,
                exams=exams,
                gestational_age_days=ga,
                days_since_previous=None if previous is None else (day - previous).days,
            )
        )
        previous = day
    return tuple(visits)


def _visit_notes(visits: tuple[Visit, ...]) -> list[str]:
    notes = []
    previous: Optional[int] = None
    for visit in visits:
        count = visit.fetus_count
        if count is not None and previous is not None and count != previous:
            notes.append(
                f"fetus count changes from {previous} to {count} at visit {visit.number}"
            )
        previous = count if count is not None else previous
        hints = {e.pregnancy_hint for e in visit.exams if e.pregnancy_hint}
        formats = {e.source_format for e in visit.exams}
        if len(visit.exams) > 1:
            notes.append(
                f"visit {visit.number} holds {len(visit.exams)} records "
                f"from {len(formats)} format(s)"
            )
        if len(hints) > 1:
            notes.append(
                f"visit {visit.number}: exam locators name different pregnancies"
            )
    all_hints = {e.pregnancy_hint for v in visits for e in v.exams if e.pregnancy_hint}
    if len(all_hints) > 1:
        notes.append("exam locators name more than one pregnancy number")
    return notes


def sequence_exams(
    records: Iterable[ExamRecord], rules: SequencingRules = DEFAULT_RULES
) -> SequenceResult:
    """Group exam records into pregnancies and number their visits.

    Pregnancies come ordered by mother key, then by start. Each mother's
    pregnancies are numbered from 1.
    """
    by_mother: dict[MotherKey, list[ExamRecord]] = defaultdict(list)
    unplaced: list[Unplaced] = []
    for record in records:
        if record.mother_key is None:
            unplaced.append(Unplaced(record, "no mother key"))
        elif record.exam_kind is ExamKind.GYNECOLOGIC or record.fetus_count == 0:
            unplaced.append(Unplaced(record, "not an obstetric exam"))
        elif record.exam_date is None:
            unplaced.append(Unplaced(record, "no exam date"))
        else:
            by_mother[record.mother_key].append(record)

    pregnancies: list[Pregnancy] = []
    for key in sorted(by_mother):
        for index, group in enumerate(_group_records(by_mother[key], rules), start=1):
            visits = _visits(group)
            pregnancies.append(
                Pregnancy(
                    mother_key=key,
                    index=index,
                    start=group.start,
                    visits=visits,
                    notes=tuple(group.notes + _visit_notes(visits)),
                )
            )
    return SequenceResult(tuple(pregnancies), tuple(unplaced))
