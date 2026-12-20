"""Tests for prenatalppkt.etl.viewpoint_text_blocks.

`synthetic/viewpoint/twin_text_blocks.hl7` is an invented twin exam. It
holds a TX impression, an FT heart note on twin B with HL7 escapes, a CE
coded diagnosis, notes after the PID, the OBR and an OBX, an identity
field, a long menu answer, and two identifiers no registry knows (a TX site
comment and an ST remark on twin B). Every typed text starts with
"SYNTHETIC TEST ONLY."
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from prenatalppkt.etl.hl7_rows import Hl7Encoding, Hl7ParseError
from prenatalppkt.etl.text_blocks import TextKind, TextScope
from prenatalppkt.etl.viewpoint_text_blocks import (
    VIEWPOINT_TEXT_BLOCKS,
    ViewpointTextSpec,
    decode_hl7_text,
    is_identity_identifier,
    read_viewpoint_text,
)

DATA_DIR = Path(__file__).parent.parent / "data"
TEXT_FIXTURE = DATA_DIR / "synthetic" / "viewpoint" / "twin_text_blocks.hl7"
EXISTING_FIXTURES = [
    "Discrete_HL7_Messages_Sample.txt",
    "viewpoint_hl7_anatomy_test.txt",
    "viewpoint_hl7_full_exam_test.txt",
    "viewpoint_hl7_test.txt",
    "viewpoint_hl7_twins_test.txt",
]


def _read(name: str):
    return read_viewpoint_text((DATA_DIR / name).read_text(encoding="latin-1"))


@pytest.fixture(scope="module")
def report():
    return read_viewpoint_text(TEXT_FIXTURE.read_text())


def test_registered_blocks_have_their_scope_and_fetus(report):
    found = {
        b.identifier: (b.spec.block_id, b.scope, b.fetus_number) for b in report.blocks
    }

    assert found == {
        "NTE:PID": ("patient_note", TextScope.MATERNAL, None),
        "NTE:OBR": ("order_note", TextScope.EXAM, None),
        "ExamAddData.ExamImpression": ("impression", TextScope.EXAM, None),
        "CodingDiagnosis.Description": ("coded_diagnosis", TextScope.EXAM, None),
        "SkullFetus.HeadShapeDetails": ("anatomy_details", TextScope.FETUS, 1),
        "HeartFetus.HeartDetails": ("echo_details", TextScope.FETUS, 2),
        "NTE:GastrointestinalTractFetus.GastrointestinalTractAppearance": (
            "observation_note",
            TextScope.FETUS,
            2,
        ),
    }


def test_unknown_identifiers_are_reported_with_type_and_count(report):
    unknown = [
        (u.identifier, u.segment, u.value_type, u.count)
        for u in report.unknown_identifiers
    ]

    assert unknown == [
        ("SiteFormFetus.NewRemarks", "OBX", "ST", 1),
        ("U_SiteNotes_F_1.FreeComment", "OBX", "TX", 1),
    ]


def test_unregistered_values_carry_a_scope_guess(report):
    found = {b.identifier: b for b in report.unregistered}

    remark = found["SiteFormFetus.NewRemarks"]
    assert (remark.scope, remark.fetus_number) == (TextScope.FETUS, 2)
    assert {"sentence", "long_phrase"} <= set(remark.reasons)
    comment = found["U_SiteNotes_F_1.FreeComment"]
    assert (comment.scope, comment.fetus_number) == (TextScope.EXAM, None)
    assert comment.reasons == ("text_type",)


def test_text_is_decoded(report):
    text = {b.identifier: b.text for b in report.blocks}

    assert text["ExamAddData.ExamImpression"] == (
        "SYNTHETIC TEST ONLY. Dichorionic twins.\nFollow-up in 4 weeks."
    )
    assert text["HeartFetus.HeartDetails"] == (
        "SYNTHETIC TEST ONLY. Echogenic focus\nin the left ventricle & normal rhythm."
    )
    assert text["CodingDiagnosis.Description"] == "Twin pregnancy"


def test_identity_menu_and_short_values_are_left_out(report):
    every = report.blocks + report.unregistered
    identifiers = {b.identifier for b in every}

    assert "PatientHistory.Address" not in identifiers
    assert "ExamOBDating.MethodOfDating" not in identifiers
    assert "Fetus.Identifier" not in identifiers
    assert not any("Test Street" in b.text for b in every)


def test_report_rows_hold_no_text(report):
    rows = [b.report_row() for b in report.blocks + report.unregistered]

    assert "SYNTHETIC" not in json.dumps(rows)
    assert "SYNTHETIC" not in repr(report)


@pytest.mark.parametrize("name", EXISTING_FIXTURES)
def test_existing_fixtures_hold_no_unknown_text(name):
    result = _read(name)

    assert result.unregistered == ()
    assert result.unknown_identifiers == ()


def test_anatomy_fixture_details_are_registered_per_fetus():
    result = _read("viewpoint_hl7_anatomy_test.txt")

    assert [(b.identifier, b.fetus_number, b.text) for b in result.blocks] == [
        ("BrainFetus.CerebellumDetails", 1, "cerebellar hypoplasia"),
        ("ChestFetus.ThoracicDescAortaDetails", 1, "mild aortic arch narrowing"),
    ]
    assert all(b.spec.section_parser == "parse_fetal_anatomy" for b in result.blocks)


def test_patient_identity_fields_never_come_back():
    result = _read("Discrete_HL7_Messages_Sample.txt")

    every = result.blocks + result.unregistered
    assert not any(b.identifier.startswith("PatientHistory.") for b in every)
    assert not any(
        "Placer" in b.identifier and "Contact" in b.identifier for b in every
    )


def test_a_note_after_an_identity_field_is_left_out():
    hl7 = (
        "MSH|^~\\&|GE|ViewPoint|Discrete||20260301120000||ORU^R01|1|P|2.4\n"
        "OBX|1|ST|PatientHistory.Name^Last name||Synthetic\n"
        "NTE|1|L|SYNTHETIC TEST ONLY. Name spelled two ways.\n"
    )

    result = read_viewpoint_text(hl7)

    assert result.blocks == () and result.unregistered == ()


def test_unregistered_note_and_coded_values():
    hl7 = (
        "MSH|^~\\&|GE|ViewPoint|Discrete||20260301120000||ORU^R01|1|P|2.4\n"
        "NTE|1|L|SYNTHETIC TEST ONLY. Note right after the header.\n"
        "OBX|1|CE|SiteForm.NewCode^New code||Q99.9^Synthetic coded label^I10\n"
        "OBX|2|NM|SiteForm.NewNumber^New number||12\n"
    )

    result = read_viewpoint_text(hl7)

    assert result.blocks == ()
    assert [(b.identifier, b.reasons) for b in result.unregistered] == [
        ("NTE:MSH", ("note",))
    ]


def test_malformed_export_raises():
    with pytest.raises(Hl7ParseError):
        read_viewpoint_text("OBX|1|ST|A.B||text before any header\n")


@pytest.mark.parametrize(
    "value, value_type, expected",
    [
        ("a\\F\\b\\S\\c\\T\\d\\R\\e\\E\\f", "TX", "a|b^c&d~e\\f"),
        ("one\\.br\\two\\.sp 2\\three", "FT", "one\ntwo\nthree"),
        ("\\H\\bold\\N\\ text\\.in+4\\", "FT", "bold text"),
        ("\\X41\\BC", "FT", "ABC"),
        ("first~second", "TX", "first\nsecond"),
        ("first^second", "ST", "first"),
        ("code^Coded label^SYS", "CE", "Coded label"),
        ("code-only", "CWE", "code-only"),
    ],
)
def test_decode_hl7_text(value, value_type, expected):
    assert decode_hl7_text(value, value_type, Hl7Encoding()) == expected


@pytest.mark.parametrize(
    "identifier, block_id",
    [
        ("HeartFetus.HeartDetails", "echo_details"),
        ("FetalEchocardiography.AorticArchDetails", "echo_details"),
        ("BrainFetus.CerebellumDetails", "anatomy_details_parsed"),
        ("SkullFetus.HeadDetails", "anatomy_details"),
        ("Fetus.VP_AmnioticFluidDetails_Mask", "rendered_summary"),
        ("PatientFamilyHistory.PatientFamilyHistoryDetails", "family_history_details"),
        ("RequestedProcedure.RelevantClinicalInfo", "relevant_clinical_info"),
        ("ExamAddData.ExamImpression", "impression"),
        ("NTE:OBR", "order_note"),
        ("NTE:SkullFetus.HeadCircumference", "observation_note"),
    ],
)
def test_first_matching_registry_entry_wins(identifier, block_id):
    spec = next(s for s in VIEWPOINT_TEXT_BLOCKS if s.matches(identifier))

    assert spec.block_id == block_id


def test_registry_ids_are_unique():
    ids = [spec.block_id for spec in VIEWPOINT_TEXT_BLOCKS]

    assert len(ids) == len(set(ids))


def test_registry_entry_needs_an_identifier():
    with pytest.raises(ValueError):
        ViewpointTextSpec("x", (), TextScope.EXAM, TextKind.NARRATIVE, "X", mine=False)


@pytest.mark.parametrize(
    "identifier",
    [
        "PatientHistory.FirstName",
        "RequestedProcedure.PlacerContactLastName",
        "ExamStateHistory.UserLoginName",
        "NTE:PatientHistory.Address",
    ],
)
def test_identity_identifiers(identifier):
    assert is_identity_identifier(identifier)


# An invented family history value with a fetus sub-id, and a note after it.
FAMILY_LINES = (
    "OBX|20|TX|PatientFamilyHistory.PatientFamilyHistoryDetails^Family history"
    "|Fetus1|SYNTHETIC TEST ONLY. Aunt had a heart defect.\n"
    "NTE|1|L|SYNTHETIC TEST ONLY. Cousin had a heart defect.\n"
)


def test_family_history_keeps_family_scope_and_passes_it_to_its_note():
    """A family history value is about relatives even with a Fetus<N>
    sub-id, and so is a note that follows it."""
    report = read_viewpoint_text(TEXT_FIXTURE.read_text() + FAMILY_LINES)

    found = {b.identifier: b for b in report.blocks}
    family = found["PatientFamilyHistory.PatientFamilyHistoryDetails"]
    note = found["NTE:PatientFamilyHistory.PatientFamilyHistoryDetails"]
    assert (family.spec.block_id, family.scope) == (
        "family_history_details",
        TextScope.FAMILY,
    )
    assert (note.spec.block_id, note.scope) == ("observation_note", TextScope.FAMILY)
    assert note.text == "SYNTHETIC TEST ONLY. Cousin had a heart defect."
