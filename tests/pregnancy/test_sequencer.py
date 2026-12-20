"""Tests for prenatalppkt.pregnancy.sequencer.

Imogen1, Imogen2 and Imogen3 Sally are one pregnancy scanned three times.
The ViewPoint exams are invented messages (`helpers.viewpoint_message`).
"""

from __future__ import annotations

import copy
import re
from datetime import date

from prenatalppkt.pregnancy.exam_record import ExamRecord, MotherKey, SourceFormat
from prenatalppkt.pregnancy.readers import observer_exam_record, viewpoint_exam_records
from prenatalppkt.pregnancy.sequencer import SequencingRules, sequence_exams
from .helpers import load_observer, viewpoint_message

MRN = MotherKey.mrn("9000000001")


def _imogen(key=None) -> list[ExamRecord]:
    return [
        observer_exam_record(load_observer(f"Imogen{n}"), mother_key=key)
        for n in (1, 2, 3)
    ]


def _viewpoint(**kwargs) -> ExamRecord:
    (record,) = viewpoint_exam_records(viewpoint_message(**kwargs))
    return record


def _summary(pregnancy) -> list[tuple]:
    return [
        (
            visit.number,
            visit.gestational_age_days,
            visit.days_since_previous,
            tuple(e.exam_id for e in visit.exams),
        )
        for visit in pregnancy.visits
    ]


def test_imogen_sally_is_one_pregnancy_with_three_visits():
    result = sequence_exams(_imogen())

    (pregnancy,) = result.pregnancies
    assert pregnancy.mother_key == MotherKey.local("SYNIMO01")
    assert pregnancy.start == date(2026, 1, 20)
    assert _summary(pregnancy) == [
        (1, 140, None, ("SYNIMO01-U-1-1",)),
        (2, 168, 28, ("SYNIMO01-U-1-2",)),
        (3, 182, 14, ("SYNIMO01-U-1-3",)),
    ]
    assert pregnancy.notes == ()
    assert result.unplaced == ()


def test_input_order_does_not_matter():
    records = _imogen()

    assert sequence_exams(records) == sequence_exams(list(reversed(records)))


def test_timeline_rows_have_ages_and_no_dates():
    (pregnancy,) = sequence_exams(_imogen()).pregnancies

    rows = pregnancy.timeline_rows()

    assert [(r["fetus"], r["visit"], r["gestational_age"]) for r in rows] == [
        (1, 1, "20w0d"),
        (1, 2, "24w0d"),
        (1, 3, "26w0d"),
    ]
    assert not any(re.search(r"\d{4}-\d{2}-\d{2}", str(row)) for row in rows)


def test_observer_and_viewpoint_exams_interleave_into_one_pregnancy():
    records = _imogen(MRN) + [
        _viewpoint(exam_id="SYNVP01", exam_date="20260623", ga_days=154),
        # The same scan as Imogen3 Sally, exported from ViewPoint too.
        _viewpoint(exam_id="SYNVP02", exam_date="20260721", ga_days=182),
    ]

    (pregnancy,) = sequence_exams(records).pregnancies

    assert _summary(pregnancy) == [
        (1, 140, None, ("SYNIMO01-U-1-1",)),
        (2, 154, 14, ("SYNVP01",)),
        (3, 168, 14, ("SYNIMO01-U-1-2",)),
        (4, 182, 14, ("SYNIMO01-U-1-3", "SYNVP02")),
    ]
    formats = [{e.source_format for e in v.exams} for v in pregnancy.visits]
    assert formats[3] == {SourceFormat.OBSERVER_JSON, SourceFormat.VIEWPOINT_HL7}
    assert "visit 4 holds 2 records from 2 format(s)" in pregnancy.notes


def test_a_later_pregnancy_of_the_same_mother_is_split_off():
    earlier = _viewpoint(exam_id="SYNVP00", exam_date="20250301", ga_days=100)

    first, second = sequence_exams(_imogen(MRN) + [earlier]).pregnancies

    assert (first.index, second.index) == (1, 2)
    assert [e.exam_id for v in first.visits for e in v.exams] == ["SYNVP00"]
    assert len(second.visits) == 3


def test_a_close_pregnancy_is_split_by_its_dating():
    # A scan at 9 weeks, then Imogen1 Sally 155 days later at 20 weeks: the
    # gap allows one pregnancy, but the two starts are 78 days apart.
    early = _viewpoint(exam_id="SYNVP00", exam_date="20260105", ga_days=63)

    pregnancies = sequence_exams(_imogen(MRN)[:1] + [early]).pregnancies

    assert [len(p.visits) for p in pregnancies] == [1, 1]


def test_dating_shift_within_tolerance_is_noted():
    shifted = _viewpoint(exam_id="SYNVP01", exam_date="20260623", ga_days=144)

    (pregnancy,) = sequence_exams(_imogen(MRN) + [shifted]).pregnancies

    assert "SYNVP01: dating differs by 10 days" in pregnancy.notes


def test_an_undated_exam_joins_by_the_gap_rule():
    undated = _viewpoint(exam_id="SYNVP01", exam_date="20260630", ga_days=None)

    (pregnancy,) = sequence_exams(_imogen(MRN) + [undated]).pregnancies

    visit = next(v for v in pregnancy.visits if v.exams[0].exam_id == "SYNVP01")
    assert visit.gestational_age_days == 161
    assert "SYNVP01: no dating; placed by the gap rule" in pregnancy.notes


def test_an_undated_exam_past_term_starts_a_new_pregnancy():
    late = _viewpoint(exam_id="SYNVP09", exam_date="20270115", ga_days=None)

    pregnancies = sequence_exams(_imogen(MRN) + [late]).pregnancies

    assert [len(p.visits) for p in pregnancies] == [3, 1]


def test_undated_exams_far_apart_are_split_by_the_gap_rule():
    first = _viewpoint(exam_id="SYNVP01", exam_date="20250101", ga_days=None)
    second = _viewpoint(exam_id="SYNVP02", exam_date="20260205", ga_days=None)

    pregnancies = sequence_exams([first, second]).pregnancies

    assert [p.start for p in pregnancies] == [None, None]
    assert [len(p.visits) for p in pregnancies] == [1, 1]


def test_twin_timeline_follows_the_fetus_count():
    first = observer_exam_record(load_observer("Gwendolyn"))
    later = copy.deepcopy(load_observer("Gwendolyn"))
    later["exam"].update(
        exm_locator="SYNGWE01-U-1-2",
        exm_date="2026-07-20",
        ga_by_working_edd=27.0,
        fetus_count=1,
    )
    second = observer_exam_record(later)

    (pregnancy,) = sequence_exams([first, second]).pregnancies

    timelines = {
        t.fetus_number: [v.number for v in t.visits]
        for t in pregnancy.fetus_timelines()
    }
    assert timelines == {1: [1, 2], 2: [1]}
    assert "fetus count changes from 2 to 1 at visit 2" in pregnancy.notes


def test_mothers_are_kept_apart_by_key_kind_and_institution():
    records = [
        _viewpoint(exam_id="SYNVP01", exam_date="20260301", ga_days=140),
        ExamRecord(
            exam_id="SYNVP02",
            source_format=SourceFormat.VIEWPOINT_HL7,
            mother_key=MotherKey.local("9000000001"),
            exam_date=date(2026, 3, 1),
            gestational_age_days=140,
            fetus_count=1,
        ),
        ExamRecord(
            exam_id="SYNVP03",
            source_format=SourceFormat.VIEWPOINT_HL7,
            mother_key=MotherKey.mrn("9000000001", "Other synthetic site"),
            exam_date=date(2026, 3, 1),
            gestational_age_days=140,
            fetus_count=1,
        ),
    ]

    result = sequence_exams(records)

    assert len(result.pregnancies) == 3
    assert len(result.for_mother(MRN)) == 1


def test_records_that_cannot_be_placed_say_why():
    gyn = observer_exam_record(load_observer("Gwen"))
    no_key = ExamRecord(
        exam_id="SYN1",
        source_format=SourceFormat.VIEWPOINT_HL7,
        mother_key=None,
        exam_date=date(2026, 3, 1),
        gestational_age_days=140,
        fetus_count=1,
    )
    no_date = ExamRecord(
        exam_id="SYN2",
        source_format=SourceFormat.VIEWPOINT_HL7,
        mother_key=MRN,
        exam_date=None,
        gestational_age_days=140,
        fetus_count=1,
    )

    result = sequence_exams([gyn, no_key, no_date])

    assert result.pregnancies == ()
    assert {(u.exam.exam_id, u.reason) for u in result.unplaced} == {
        ("GYN00001-G-1", "not an obstetric exam"),
        ("SYN1", "no mother key"),
        ("SYN2", "no exam date"),
    }


def test_rules_are_configurable():
    shifted = _viewpoint(exam_id="SYNVP01", exam_date="20260623", ga_days=144)
    strict = SequencingRules(start_tolerance_days=5)

    imogen, odd = sequence_exams(_imogen(MRN) + [shifted], strict).pregnancies

    # The exam with odd dating stands alone; the three Imogen Sally visits
    # stay together, and both pregnancies are flagged as overlapping.
    assert [len(imogen.visits), len(odd.visits)] == [3, 1]
    assert "overlaps in time with pregnancy 2; check the dating" in imogen.notes
    assert "overlaps in time with pregnancy 1; check the dating" in odd.notes
