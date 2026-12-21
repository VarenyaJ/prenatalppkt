"""Tests for prenatalppkt.etl.text_blocks."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import pytest

from prenatalppkt.etl.text_blocks import (
    FETAL_SCOPES,
    OBSERVER_TEXT_BLOCKS,
    TextBlockSpec,
    TextKind,
    TextScope,
    read_observer_text_blocks,
)

DATA_DIR = Path(__file__).parent.parent / "data"

ALL_FIXTURES = sorted(p.name for p in DATA_DIR.glob("*_Sally_pretty.json"))

# Free-text blocks each newer fixture holds, as (block id, fetus index): count.
# Read by hand from the fixture files. Region menu phrases are left out here
# and counted separately in test_region_phrases_are_found.
EXPECTED_BLOCKS = {
    "Farah": {
        ("general_comment", None): 1,
        ("sonographer_comment", None): 1,
        ("exam_indication", None): 1,
        # One block per consult section (see test_consult_is_split_by_scope).
        ("consult_note", None): 7,
        ("fetus_impression", 0): 1,
        ("fetus_anatomy_text", 0): 1,
        ("fetus_echo_text", 0): 1,
        ("anatomy_comments", 0): 1,
        ("echo_comments", 0): 1,
        ("fetus_general_comments", 0): 1,
        ("anatomy_anomaly", 0): 2,
        ("fetus_anomaly_summary", 0): 2,
    },
    "Gwendolyn": {
        ("general_comment", None): 1,
        ("sonographer_comment", None): 1,
        ("exam_indication", None): 3,
        ("fetus_impression", 0): 1,
        ("fetus_impression", 1): 1,
        ("fetus_anatomy_text", 0): 1,
        ("fetus_anatomy_text", 1): 1,
        ("anatomy_anomaly", 1): 1,
        ("fetus_anomaly_summary", 1): 1,
        ("amniocentesis_comment", 1): 1,
    },
    "Hermione": {
        ("general_comment", None): 1,
        ("exam_indication", None): 3,
        ("adnexal_mass_description", None): 1,
        ("fetus_impression", 0): 1,
        ("fetus_anatomy_text", 0): 1,
        ("cvs_comment", 0): 1,
    },
    "Imogen1": {
        ("general_comment", None): 1,
        ("sonographer_comment", None): 1,
        ("exam_indication", None): 2,
        ("fetus_impression", 0): 1,
        ("fetus_anatomy_text", 0): 1,
        ("anatomy_comments", 0): 1,
    },
    "Imogen2": {
        ("general_comment", None): 1,
        ("sonographer_comment", None): 1,
        ("exam_indication", None): 2,
        ("fetus_impression", 0): 1,
        ("fetus_anatomy_text", 0): 1,
    },
    "Imogen3": {
        ("general_comment", None): 1,
        ("sonographer_comment", None): 1,
        ("exam_indication", None): 1,
        ("fetus_impression", 0): 1,
    },
    "Joy": {
        ("general_comment", None): 1,
        ("sonographer_comment", None): 1,
        ("exam_indication", None): 2,
        ("consult_note", None): 4,
        ("fetus_impression", 0): 1,
        ("fetus_anatomy_text", 0): 1,
        ("anatomy_anomaly", 0): 1,
        ("fetus_anomaly_summary", 0): 1,
    },
    "Kalina": {
        ("general_comment", None): 1,
        ("exam_indication", None): 3,
        ("consult_note", None): 4,
        ("fetus_impression", 0): 1,
        ("fetus_anatomy_text", 0): 1,
    },
}

# String fields that hold names, menu choices or labels, not typed text.
STRUCTURED_STRING_PATHS = frozenset(
    {
        "adnexa.masses[].colr_dop",
        "exam.examHL7Orders[].order_descr",
        "exam.examReferring[].name",
        "exam.scope_name",
        "exam.site_name",
        "fetuses[].amniocentesis.amniocentesis.fluid_char",
        "fetuses[].amniocentesis.performed_by.name",
        "fetuses[].anatomy[].detail[].label",
        "fetuses[].anatomy[].main.anat_state",
        "fetuses[].anatomy[].main.label",
        "fetuses[].efws[].label",
        "fetuses[].fbscvs.cvs_performed_by.name",
        "fetuses[].fetal_echo_anatomy[].main.label",
        "fetuses[].fetus.fetus_growth",
        "fetuses[].fetus.heart_movement_seen",
        "fetuses[].measurements[].label",
        "fetuses[].placenta.previa",
        "fetuses[].ratios[].label",
        "fetuses[].ratios[].range",
        "finalize.attendingMD.name",
        "finalize.examinerOne.name",
        "finalize.examinerTwo.name",
        "finalize.probes[].label",
        "uterus.fibroid[].color_doppler",
    }
)


def _load(name: str) -> dict:
    return json.loads((DATA_DIR / name).read_text())


def _strings(node, path=""):
    """Yield (collapsed path, value) for every string in the export."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _strings(value, f"{path}.{key}" if path else key)
    elif isinstance(node, list):
        for value in node:
            yield from _strings(value, f"{path}[]")
    elif isinstance(node, str):
        yield path, node


def _registry_patterns() -> list[re.Pattern]:
    patterns = []
    for spec in OBSERVER_TEXT_BLOCKS:
        for path in filter(None, (spec.path, spec.rtf_path)):
            regex = re.escape(path).replace(r"\*", r"[^.\[]+")
            patterns.append(re.compile(f"^{regex}$"))
    return patterns


def _resolve(data, pointer: str):
    node = data
    for token in pointer.lstrip("/").split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        node = node[int(token)] if isinstance(node, list) else node[token]
    return node


@pytest.mark.parametrize("name", sorted(EXPECTED_BLOCKS))
def test_every_free_text_block_in_the_newer_fixtures_is_found(name):
    blocks = read_observer_text_blocks(_load(f"{name}_Sally_pretty.json"))

    found = Counter(
        (b.block_id, b.fetus_index)
        for b in blocks
        if b.block_id != "anatomy_region_phrase"
    )

    assert found == Counter(EXPECTED_BLOCKS[name])


@pytest.mark.parametrize("fixture", ALL_FIXTURES)
def test_no_typed_text_field_is_left_out_of_the_registry(fixture):
    """Any string with a space at a path that is neither registered nor a
    known structured field fails here, so a new text box is not missed."""
    patterns = _registry_patterns()
    missed = {
        path
        for path, value in _strings(_load(fixture))
        if value.strip() and re.search(r"\s", value.strip())
        if path not in STRUCTURED_STRING_PATHS
        if not any(p.match(path) for p in patterns)
    }
    assert missed == set()


@pytest.mark.parametrize("fixture", ALL_FIXTURES)
def test_region_phrases_are_found(fixture):
    raw = _load(fixture)
    expected = sum(
        1
        for fetus in raw.get("fetuses") or []
        for region in fetus.get("anatomy") or []
        if (region.get("main") or {}).get("main_txt", "").strip()
    )

    blocks = read_observer_text_blocks(raw)

    assert sum(b.block_id == "anatomy_region_phrase" for b in blocks) == expected


@pytest.mark.parametrize("fixture", ALL_FIXTURES)
def test_pointers_resolve_and_text_keeps_offsets(fixture):
    raw = _load(fixture)
    for block in read_observer_text_blocks(raw):
        value = _resolve(raw, block.pointer)
        assert "\r" not in block.text
        if block.from_rtf:
            assert block.pointer.endswith("/formatted_text")
            assert value.startswith("{\\rtf")
        elif block.heading is not None or block.section_scope is not None:
            # A section of a split box: a slice of the box text at its offset.
            whole = value.replace("\r", "\n")
            assert whole[block.offset : block.offset + len(block.text)] == block.text
        else:
            # One \n for each \r, so an offset into the text is an offset
            # into the export's value.
            assert block.offset == 0
            assert block.text == value.replace("\r", "\n")
            assert len(block.text) == len(value)


def test_bare_carriage_returns_become_line_breaks():
    blocks = read_observer_text_blocks(_load("Farah_Sally_pretty.json"))
    impression = next(b for b in blocks if b.block_id == "fetus_impression")

    assert impression.text.startswith("1. Singleton IUP\n2. Regular fetal heart rate")


def test_rtf_only_comment_is_read_from_the_rtf():
    blocks = read_observer_text_blocks(_load("Joy_Sally_pretty.json"))
    sonographer = next(b for b in blocks if b.block_id == "sonographer_comment")

    assert sonographer.from_rtf is True
    assert sonographer.pointer == "/finalize/sonographerComment/formatted_text"
    assert (
        sonographer.text
        == "Feet imaged in sagittal and axial planes; both clips stored."
    )
    assert [b.block_id for b in blocks if b.from_rtf] == ["sonographer_comment"]


def test_plain_text_wins_over_its_rtf_copy():
    blocks = read_observer_text_blocks(_load("Joy_Sally_pretty.json"))
    general = next(b for b in blocks if b.block_id == "general_comment")

    assert general.from_rtf is False
    assert general.pointer == "/finalize/generalComment/plain_text"


def test_empty_comment_object_gives_no_block():
    """Kalina Sally has a sonographer comment object with both copies empty."""
    raw = _load("Kalina_Sally_pretty.json")
    assert raw["finalize"]["sonographerComment"] == {
        "plain_text": "",
        "formatted_text": "",
    }

    blocks = read_observer_text_blocks(raw)

    assert "sonographer_comment" not in {b.block_id for b in blocks}


def test_whitespace_null_and_non_string_values_are_skipped():
    data = {
        "finalize": {
            "generalComment": {"plain_text": " \r \r", "formatted_text": ""},
            "sonographerComment": None,
        },
        "consult": {"plain_text": 5, "formatted_text": None},
        "fetuses": [{"fetus": {"fetus_number": 1, "impression_text": ""}}],
    }

    assert read_observer_text_blocks(data) == []


def test_maternal_blocks_are_tagged_maternal():
    farah = read_observer_text_blocks(_load("Farah_Sally_pretty.json"))
    hermione = read_observer_text_blocks(_load("Hermione_Sally_pretty.json"))

    consult = next(b for b in farah if b.heading == "Maternal history")
    mass = next(b for b in hermione if b.block_id == "adnexal_mass_description")

    for block in (consult, mass):
        assert block.scope is TextScope.MATERNAL
        assert block.fetus_index is None
        assert block.fetus_number is None
    assert "Hypothyroidism since age 31" in consult.text
    assert mass.pointer == "/adnexa/masses/0/descr"


def test_twin_blocks_carry_their_fetus():
    blocks = read_observer_text_blocks(_load("Gwendolyn_Sally_pretty.json"))
    amnio = next(b for b in blocks if b.block_id == "amniocentesis_comment")
    impressions = [b for b in blocks if b.block_id == "fetus_impression"]

    assert (amnio.fetus_index, amnio.fetus_number) == (1, 2)
    assert amnio.pointer == "/fetuses/1/amniocentesis/amniocentesis_comment/plain_text"
    assert [(b.fetus_index, b.fetus_number) for b in impressions] == [(0, 1), (1, 2)]
    assert "2. Twin A\n" in impressions[0].text
    assert "2. Twin B\n" in impressions[1].text


def test_every_key_wildcard_reads_each_m_mode_comment():
    data = {
        "fetuses": [
            {"fetus": {"fetus_number": 1}},
            {
                "fetus": {"fetus_number": 2},
                "dm_echo": {
                    "left_ventricle": {
                        "comment": {
                            "plain_text": "SYNTHETIC TEST ONLY.",
                            "formatted_text": "",
                        }
                    },
                    "right_ventricle": {
                        "comment": {"plain_text": "", "formatted_text": ""}
                    },
                    "heart_rate": 140,
                },
            },
        ]
    }

    blocks = read_observer_text_blocks(data)

    assert [(b.block_id, b.pointer, b.fetus_index, b.fetus_number) for b in blocks] == [
        (
            "m_mode_echo_comment",
            "/fetuses/1/dm_echo/left_ventricle/comment/plain_text",
            1,
            2,
        )
    ]


def test_registry_ids_are_unique():
    ids = [spec.block_id for spec in OBSERVER_TEXT_BLOCKS]
    assert len(ids) == len(set(ids))


def test_registry_scope_must_fit_the_path():
    with pytest.raises(ValueError, match="does not fit path"):
        TextBlockSpec(
            "bad", "consult.plain_text", TextScope.FETUS, TextKind.NARRATIVE, "x", True
        )
    with pytest.raises(ValueError, match="does not fit path"):
        TextBlockSpec(
            "bad",
            "fetuses[].fetus.impression_text",
            TextScope.EXAM,
            TextKind.NARRATIVE,
            "x",
            True,
        )


def test_registry_rejects_malformed_paths():
    with pytest.raises(ValueError, match="malformed"):
        TextBlockSpec(
            "bad", "consult..plain_text", TextScope.EXAM, TextKind.NARRATIVE, "x", True
        )
    with pytest.raises(ValueError, match="end on a key"):
        TextBlockSpec(
            "bad", "consult.notes[]", TextScope.EXAM, TextKind.NARRATIVE, "x", True
        )
    with pytest.raises(ValueError, match="sibling"):
        TextBlockSpec(
            "bad",
            "consult.plain_text",
            TextScope.EXAM,
            TextKind.NARRATIVE,
            "x",
            True,
            rtf_path="finalize.formatted_text",
        )


def test_consult_is_split_by_scope():
    """Farah Sally's consult letter: the fetal section is exam scope, the
    family history is family scope, and the rest is maternal."""
    blocks = read_observer_text_blocks(_load("Farah_Sally_pretty.json"))
    consult = [b for b in blocks if b.block_id == "consult_note"]

    assert [(b.heading, b.scope) for b in consult] == [
        (None, TextScope.MATERNAL),
        ("Reason for visit", TextScope.MATERNAL),
        ("Maternal history", TextScope.MATERNAL),
        ("Family history", TextScope.FAMILY),
        ("Fetal findings reviewed", TextScope.EXAM),
        ("Discussion", TextScope.MATERNAL),
        ("Plan", TextScope.MATERNAL),
    ]
    fetal = consult[4]
    assert fetal.label == "Consult note (Fetal findings reviewed)"
    assert fetal.pointer == "/consult/plain_text"
    assert fetal.text.startswith("1. Left lateral ventricle 11.0 mm")
    assert all(b.fetus_index is None for b in consult)


def test_joy_paternal_paragraph_without_heading_stays_maternal():
    """Joy Sally's consult names the father's brother's clubfoot in a
    paragraph with no heading: it is kept in maternal scope, not fetal."""
    blocks = read_observer_text_blocks(_load("Joy_Sally_pretty.json"))
    consult = [b for b in blocks if b.block_id == "consult_note"]

    uncle = next(b for b in consult if "brother treated for clubfoot" in b.text)
    findings = next(b for b in consult if b.heading == "Findings")
    assert uncle.scope is TextScope.MATERNAL
    assert findings.scope is TextScope.EXAM
    assert findings.text == "bilateral clubfoot; otherwise normal anatomy at 19 weeks."


def test_paternal_and_family_sections_are_tagged():
    data = {
        "consult": {
            "plain_text": (
                "SYNTHETIC TEST ONLY\r\r"
                "Paternal history:\rFather has synthetic condition A.\r\r"
                "Family history:\rAunt has synthetic condition B.\r\r"
                "Fetal findings:\rSynthetic fetal finding C."
            ),
            "formatted_text": "",
        }
    }

    blocks = read_observer_text_blocks(data)

    assert [(b.heading, b.scope, b.text) for b in blocks] == [
        (None, TextScope.MATERNAL, "SYNTHETIC TEST ONLY"),
        ("Paternal history", TextScope.PATERNAL, "Father has synthetic condition A."),
        ("Family history", TextScope.FAMILY, "Aunt has synthetic condition B."),
        ("Fetal findings", TextScope.EXAM, "Synthetic fetal finding C."),
    ]
    assert [b.scope in FETAL_SCOPES for b in blocks] == [False, False, False, True]


def test_rtf_only_consult_is_split_too():
    """Joy Sally's consult with plain_text emptied is read from its RTF copy
    and still split at its headings."""
    data = _load("Joy_Sally_pretty.json")
    data["consult"]["plain_text"] = ""

    consult = [
        b for b in read_observer_text_blocks(data) if b.block_id == "consult_note"
    ]

    assert all(b.from_rtf for b in consult)
    assert all(b.pointer == "/consult/formatted_text" for b in consult)
    assert [(b.heading, b.scope) for b in consult] == [
        (None, TextScope.MATERNAL),
        ("Findings", TextScope.EXAM),
        (None, TextScope.MATERNAL),
        ("Choices reviewed", TextScope.MATERNAL),
    ]


def test_only_a_maternal_box_may_be_split():
    with pytest.raises(ValueError, match="split box must be maternal"):
        TextBlockSpec(
            "bad",
            "finalize.generalComment.plain_text",
            TextScope.EXAM,
            TextKind.NARRATIVE,
            "x",
            True,
            split_sections=True,
        )
