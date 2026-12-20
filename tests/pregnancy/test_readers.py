"""Tests for prenatalppkt.pregnancy.exam_record and prenatalppkt.pregnancy.readers."""

from __future__ import annotations

import copy
from datetime import date

import pytest

from prenatalppkt.etl.hl7_rows import Hl7ParseError
from prenatalppkt.pregnancy.exam_record import (
    ExamKind,
    ExamRecord,
    MotherKey,
    MotherKeyKind,
    SourceFormat,
)
from prenatalppkt.pregnancy.readers import observer_exam_record, viewpoint_exam_records
from .helpers import DATA_DIR, load_observer, viewpoint_message


class _GuardedExam(dict):
    """An exam section that fails the test if anything reads `patient`."""

    def __getitem__(self, key):
        assert key != "patient", "the reader read exam.patient"
        return super().__getitem__(key)

    def get(self, key, default=None):
        assert key != "patient", "the reader read exam.patient"
        return super().get(key, default)


def test_observer_record_fields_for_imogen2_sally():
    record = observer_exam_record(load_observer("Imogen2"), source="Imogen2")

    assert record == ExamRecord(
        exam_id="SYNIMO01-U-1-2",
        source_format=SourceFormat.OBSERVER_JSON,
        mother_key=MotherKey.local("SYNIMO01"),
        exam_date=date(2026, 7, 7),
        gestational_age_days=168,
        fetus_count=1,
        exam_type="Limited OB Exam",
        exam_kind=ExamKind.OBSTETRIC,
        lmp=date(2026, 1, 20),
        pregnancy_hint="1",
        source="Imogen2",
    )
    assert record.pregnancy_start == date(2026, 1, 20)


def test_observer_ga_is_decimal_weeks_and_lmp_placeholder_is_dropped():
    record = observer_exam_record(load_observer("Charm"))

    # 35.7 weeks is 35 weeks and 4 days.
    assert record.gestational_age_days == 35 * 7 + 4
    assert record.lmp is None


def test_observer_gyn_exam_is_gynecologic():
    record = observer_exam_record(load_observer("Gwen"))

    assert (record.exam_kind, record.fetus_count) == (ExamKind.GYNECOLOGIC, 0)


def test_observer_mrn_comes_from_the_accession_id():
    data = copy.deepcopy(load_observer("Joy"))
    data["exam"]["accession_id"] = "9000000001_20260713"

    record = observer_exam_record(data, institution="Synthetic site")

    assert record.mother_key == MotherKey.mrn("9000000001", "Synthetic site")


def test_observer_caller_key_wins():
    key = MotherKey.mrn("9000000002")

    assert observer_exam_record(load_observer("Joy"), mother_key=key).mother_key == key


def test_observer_reader_never_reads_the_patient_section():
    data = copy.deepcopy(load_observer("Imogen1"))
    data["exam"] = _GuardedExam(data["exam"])

    observer_exam_record(data)


def test_observer_without_exam_section_raises():
    with pytest.raises(ValueError):
        observer_exam_record({"fetuses": []})


def test_viewpoint_record_fields_for_the_first_trimester_dummy():
    (record,) = viewpoint_exam_records(
        (DATA_DIR / "viewpoint_hl7_test.txt").read_text(encoding="latin-1")
    )

    assert record.exam_id == "VISIT26535"
    assert record.mother_key == MotherKey.mrn("MRN0000005")
    assert record.exam_date == date(2025, 12, 30)
    assert record.gestational_age_days == 87
    assert record.edd == date(2026, 6, 7)
    assert record.lmp == date(2025, 10, 1)
    assert record.fetus_count == 1
    assert record.exam_kind is ExamKind.OBSTETRIC
    assert record.exam_type == "First Trimester Ultrasound"


def test_viewpoint_twin_count_comes_from_fetus_rows():
    (record,) = viewpoint_exam_records(
        (DATA_DIR / "viewpoint_hl7_twins_test.txt").read_text()
    )

    assert record.fetus_count == 2
    assert record.exam_date == date(2026, 1, 15)


def test_viewpoint_reads_one_record_per_message():
    text = viewpoint_message(
        exam_id="SYNVP01", exam_date="20260301", ga_days=140
    ) + viewpoint_message(exam_id="SYNVP02", exam_date="20260329", ga_days=168)

    records = viewpoint_exam_records(text)

    assert [(r.exam_id, r.exam_date, r.gestational_age_days) for r in records] == [
        ("SYNVP01", date(2026, 3, 1), 140),
        ("SYNVP02", date(2026, 3, 29), 168),
    ]


def test_viewpoint_names_and_birth_dates_do_not_change_the_record():
    one = viewpoint_message(exam_id="SYNVP01", exam_date="20260301", ga_days=140)
    other = viewpoint_message(
        exam_id="SYNVP01",
        exam_date="20260301",
        ga_days=140,
        name="Other^Synthetic",
        birth_date="19800505",
    )

    assert viewpoint_exam_records(one) == viewpoint_exam_records(other)


def test_viewpoint_pid3_without_mrn_type_gives_a_local_key():
    text = viewpoint_message(exam_id="SYNVP01", exam_date="20260301", ga_days=140)
    text = text.replace("9000000001^^^MRN", "SYNLOCAL7^^^SITE^PI")

    (record,) = viewpoint_exam_records(text)

    assert record.mother_key == MotherKey.local("SYNLOCAL7")


def test_viewpoint_malformed_export_raises():
    with pytest.raises(Hl7ParseError):
        viewpoint_exam_records("not hl7 at all\n")


def test_mrn_and_local_keys_with_the_same_value_differ():
    assert MotherKey.mrn("9000000001") != MotherKey.local("9000000001")
    assert MotherKey.mrn("9000000001").kind is MotherKeyKind.MRN


@pytest.mark.parametrize(
    "kwargs",
    [
        {"exam_id": ""},
        {"gestational_age_days": 400},
        {"gestational_age_days": -1},
        {"fetus_count": -1},
    ],
)
def test_exam_record_rejects_bad_values(kwargs):
    fields = {
        "exam_id": "SYN1",
        "source_format": SourceFormat.VIEWPOINT_HL7,
        "mother_key": None,
        "exam_date": None,
        "gestational_age_days": None,
        "fetus_count": None,
    }
    with pytest.raises(ValueError):
        ExamRecord(**{**fields, **kwargs})


def test_mother_key_must_not_be_empty():
    with pytest.raises(ValueError):
        MotherKey.mrn("  ")


def test_pregnancy_start_prefers_ga_then_edd_then_lmp():
    base = {
        "exam_id": "SYN1",
        "source_format": SourceFormat.VIEWPOINT_HL7,
        "mother_key": None,
        "fetus_count": 1,
    }
    by_ga = ExamRecord(
        **base,
        exam_date=date(2026, 6, 9),
        gestational_age_days=140,
        edd=date(2030, 1, 1),
    )
    by_edd = ExamRecord(
        **base,
        exam_date=date(2026, 6, 9),
        gestational_age_days=None,
        edd=date(2026, 10, 27),
        lmp=date(2020, 1, 1),
    )
    by_lmp = ExamRecord(
        **base, exam_date=None, gestational_age_days=None, lmp=date(2026, 1, 20)
    )

    assert by_ga.pregnancy_start == date(2026, 1, 20)
    assert by_edd.pregnancy_start == date(2026, 1, 20)
    assert by_lmp.pregnancy_start == date(2026, 1, 20)
