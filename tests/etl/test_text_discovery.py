"""Tests for prenatalppkt.etl.text_discovery.

The variants below add invented boxes to copies of the Sally fixtures, the
way a later Observer version might. Every invented text starts with
"SYNTHETIC TEST ONLY."
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from prenatalppkt.etl.text_blocks import TextScope
from prenatalppkt.etl.text_discovery import (
    DiscoveryConfig,
    discover_observer_text,
    is_identity_path,
    looks_like_free_text,
    path_pattern,
    summarize_unregistered,
    text_shape,
)
from prenatalppkt.etl.text_blocks import OBSERVER_TEXT_BLOCKS

DATA_DIR = Path(__file__).parent.parent / "data"
ALL_FIXTURES = sorted(p.name for p in DATA_DIR.glob("*_Sally_pretty.json"))

# Paths that hold typed text in real Observer 7 exports, judged by structure
# only (length, spaces, sentences, line breaks; no values). Each one must be
# covered by the registry, as its plain value or its RTF copy.
REAL_EXPORT_TEXT_PATHS = (
    "consult.formatted_text",
    "consult.plain_text",
    "exam.examIcd10Indication[].description",
    "fetuses[].amniocentesis.amniocentesis_comment.formatted_text",
    "fetuses[].amniocentesis.amniocentesis_comment.plain_text",
    "fetuses[].anatomy[].anomalies[].description",
    "fetuses[].anatomy[].main.main_txt",
    "fetuses[].dm_echo.left_ventricle.comment.plain_text",
    "fetuses[].fbscvs.cvs_comment.formatted_text",
    "fetuses[].fbscvs.cvs_comment.plain_text",
    "fetuses[].fetal_echo_anatomy[].anomalies[].description",
    "fetuses[].fetus.anatomy_text",
    "fetuses[].fetus.echo_text",
    "fetuses[].fetus.impression_text",
    "fetuses[].impression.anatomy_comments.plain_text",
    "fetuses[].impression.echo_comments.plain_text",
    "fetuses[].impression.fetus_anomalies[].descr",
    "fetuses[].impression.fetus_general_comments.plain_text",
    "fetuses[].otherprocs.fetal_reduction.comment.plain_text",
    "fetuses[].otherprocs.fetal_transfusion.comment.plain_text",
    "finalize.generalComment.formatted_text",
    "finalize.generalComment.plain_text",
    "finalize.sonographerComment.formatted_text",
    "finalize.sonographerComment.plain_text",
    "adnexa.masses[].descr",
    "uterus.fibroid[].general_note",
    "uterus.uterus_anomalies[].description",
)

# Person fields in real exports that look like short text.
REAL_EXPORT_PERSON_PATHS = (
    "exam.examReferring[].name",
    "exam.patient.first_name",
    "exam.patient.last_name",
    "fetuses[].amniocentesis.performed_by.name",
    "fetuses[].fbscvs.cvs_performed_by.name",
    "finalize.attendingMD.name",
    "finalize.examinerOne.name",
)

NEW_FETUS_NOTE = "SYNTHETIC TEST ONLY. Echogenic bowel.\r2. Follow-up scan."
NEW_EXAM_NOTE = "SYNTHETIC TEST ONLY. Reviewed with the attending today."
NEW_MATERNAL_NOTE = "SYNTHETIC TEST ONLY. Short cervix noted on this visit."
SYNTHETIC_RTF = r"{\rtf1\ansi SYNTHETIC TEST ONLY.\par Bright bowel noted.}"


def _load(name: str) -> dict:
    return json.loads((DATA_DIR / name).read_text())


def _variant(name: str = "Joy_Sally_pretty.json") -> dict:
    """A copy of a fixture with invented boxes at three scopes."""
    data = copy.deepcopy(_load(name))
    data["fetuses"][0]["impression"] = data["fetuses"][0].get("impression") or {}
    data["fetuses"][0]["impression"]["site_notes"] = {
        "plain_text": NEW_FETUS_NOTE,
        "formatted_text": "",
    }
    data["finalize"]["attendingComment"] = {"plain_text": NEW_EXAM_NOTE}
    data["uterus"]["cervix_note"] = NEW_MATERNAL_NOTE
    return data


def test_every_real_export_text_path_is_registered():
    patterns = [
        path_pattern(path)
        for spec in OBSERVER_TEXT_BLOCKS
        for path in (spec.path, spec.rtf_path)
        if path
    ]
    missing = [
        path
        for path in REAL_EXPORT_TEXT_PATHS
        if not any(pattern.match(path) for pattern in patterns)
    ]
    assert missing == []


@pytest.mark.parametrize("path", REAL_EXPORT_PERSON_PATHS)
def test_person_fields_are_identity_paths(path):
    assert is_identity_path(path)


@pytest.mark.parametrize(
    "path", ["exam.scope_name", "exam.site_name", "fetuses[].fetus.impression_text"]
)
def test_other_fields_are_not_identity_paths(path):
    assert not is_identity_path(path)


@pytest.mark.parametrize("fixture", ALL_FIXTURES)
def test_fixtures_hold_no_unregistered_text(fixture):
    assert discover_observer_text(_load(fixture)) == []


def test_new_boxes_are_found_with_path_pointer_and_scope():
    found = {hit.path: hit for hit in discover_observer_text(_variant())}

    assert set(found) == {
        "fetuses[].impression.site_notes.plain_text",
        "finalize.attendingComment.plain_text",
        "uterus.cervix_note",
    }
    fetus = found["fetuses[].impression.site_notes.plain_text"]
    assert fetus.pointer == "/fetuses/0/impression/site_notes/plain_text"
    assert (fetus.scope, fetus.fetus_index, fetus.fetus_number) == (
        TextScope.FETUS,
        0,
        1,
    )
    assert fetus.text == NEW_FETUS_NOTE.replace("\r", "\n")
    assert {"line_break", "list_marker", "sentence"} <= set(fetus.reasons)
    assert found["finalize.attendingComment.plain_text"].scope is TextScope.EXAM
    assert found["uterus.cervix_note"].scope is TextScope.MATERNAL


def test_twin_box_carries_its_own_fetus():
    data = copy.deepcopy(_load("Gwendolyn_Sally_pretty.json"))
    data["fetuses"][1]["fetus"]["site_remarks"] = NEW_FETUS_NOTE

    (hit,) = discover_observer_text(data)

    assert hit.path == "fetuses[].fetus.site_remarks"
    assert (hit.fetus_index, hit.fetus_number) == (1, 2)


def test_strings_in_a_new_list_are_found():
    data = copy.deepcopy(_load("Joy_Sally_pretty.json"))
    data["fetuses"][0]["extra_findings"] = ["Normal", NEW_EXAM_NOTE]

    (hit,) = discover_observer_text(data)

    assert hit.path == "fetuses[].extra_findings[]"
    assert hit.pointer == "/fetuses/0/extra_findings/1"


def test_rtf_only_box_is_read_from_the_rtf():
    data = copy.deepcopy(_load("Joy_Sally_pretty.json"))
    data["finalize"]["reviewComment"] = {
        "plain_text": "",
        "formatted_text": SYNTHETIC_RTF,
    }

    (hit,) = discover_observer_text(data)

    assert hit.path == "finalize.reviewComment.formatted_text"
    assert hit.from_rtf and "rtf" in hit.reasons
    assert hit.text == "SYNTHETIC TEST ONLY.\nBright bowel noted."


def test_rtf_copy_of_a_filled_plain_text_is_not_found_twice():
    data = copy.deepcopy(_load("Joy_Sally_pretty.json"))
    data["finalize"]["reviewComment"] = {
        "plain_text": NEW_EXAM_NOTE,
        "formatted_text": SYNTHETIC_RTF,
    }

    hits = discover_observer_text(data)

    assert [hit.path for hit in hits] == ["finalize.reviewComment.plain_text"]


def test_identity_menu_and_short_values_are_not_reported():
    data = copy.deepcopy(_load("Joy_Sally_pretty.json"))
    data["exam"]["patient"]["middle_name"] = "Synthetic Middle Name Here Too"
    data["finalize"]["reviewer"] = {"name": "Dr. Synthetic Reviewer Name"}
    data["exam"]["scope_name"] = "Limited OB Exam With A Long Menu Label"
    data["fetuses"][0]["fetus"]["new_menu_choice"] = "Not seen"

    assert discover_observer_text(data) == []


def test_registered_paths_are_never_reported():
    data = copy.deepcopy(_load("Joy_Sally_pretty.json"))
    data["fetuses"][0]["fetus"]["echo_text"] = NEW_EXAM_NOTE

    assert discover_observer_text(data) == []


def test_report_rows_and_summary_hold_no_text():
    hits = discover_observer_text(_variant())
    rows = [hit.report_row() for hit in hits] + summarize_unregistered(hits)

    flat = json.dumps(rows)
    assert "SYNTHETIC" not in flat
    assert "Echogenic" not in flat
    assert "SYNTHETIC" not in repr(hits)


def test_summary_counts_each_path_once_per_export():
    hits = discover_observer_text(_variant()) + discover_observer_text(_variant())

    summary = {line["path"]: line for line in summarize_unregistered(hits)}

    assert summary["uterus.cervix_note"]["count"] == 2
    assert summary["uterus.cervix_note"]["scope"] == "maternal"
    assert summary["uterus.cervix_note"]["max_len"] == len(NEW_MATERNAL_NOTE)


@pytest.mark.parametrize(
    "value, expected",
    [
        ("SYNTHETIC TEST ONLY. Echogenic bowel.", True),
        ("first line\rsecond line", True),
        ("1. one item", True),
        (SYNTHETIC_RTF, True),
        ("three short words", False),
        ("these four words here make it long", True),
        ("Hadlock", False),
        ("3 vessel cord", False),
        ("Normal", False),
    ],
)
def test_text_shape(value, expected):
    assert looks_like_free_text(value) is expected


def test_thresholds_come_from_the_config():
    value = "three short words"

    assert not looks_like_free_text(value)
    assert looks_like_free_text(value, DiscoveryConfig(min_length=10, min_words=3))


def test_shape_holds_no_text():
    shape = text_shape(NEW_FETUS_NOTE)

    assert "SYNTHETIC" not in repr(shape)
    assert shape.lines == 2
