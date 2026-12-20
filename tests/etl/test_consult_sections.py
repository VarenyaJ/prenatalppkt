"""Tests for prenatalppkt.etl.consult_sections."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from prenatalppkt.etl.consult_sections import ConsultTopic, heading_topic, split_consult

DATA_DIR = Path(__file__).parent.parent / "data"

FETAL = ConsultTopic.FETAL
MATERNAL = ConsultTopic.MATERNAL
PATERNAL = ConsultTopic.PATERNAL
FAMILY = ConsultTopic.FAMILY


def _consult(name: str) -> str:
    data = json.loads((DATA_DIR / f"{name}_Sally_pretty.json").read_text())
    return data["consult"]["plain_text"].replace("\r", "\n")


def _outline(text: str) -> list[tuple]:
    return [(s.heading, s.topic) for s in split_consult(text)]


def test_farah_consult_splits_at_its_headings():
    assert _outline(_consult("Farah")) == [
        (None, MATERNAL),
        ("Reason for visit", MATERNAL),
        ("Maternal history", MATERNAL),
        ("Family history", FAMILY),
        ("Fetal findings reviewed", FETAL),
        ("Discussion", MATERNAL),
        ("Plan", MATERNAL),
    ]


def test_farah_sections_hold_the_right_text():
    sections = {s.heading: s.text for s in split_consult(_consult("Farah"))}

    assert sections[None] == "Genetic Counseling Note"
    assert sections["Maternal history"].startswith("1. Hypothyroidism since age 31")
    assert sections["Maternal history"].endswith("in this pregnancy.")
    assert sections["Fetal findings reviewed"] == (
        "1. Left lateral ventricle 11.0 mm at the atrium.\n"
        "2. Echogenic focus, left ventricle.\n"
        "3. No fluid collections in the fetal chest or abdomen and no skin edema."
    )
    assert "Hypothyroidism" not in sections["Fetal findings reviewed"]


def test_joy_inline_findings_heading_ends_at_the_blank_line():
    """Joy Sally: the paragraph after "Findings:" names the father's brother's
    clubfoot. It has no heading, so it must not join the fetal section."""
    sections = split_consult(_consult("Joy"))

    assert [(s.heading, s.topic) for s in sections] == [
        (None, MATERNAL),
        ("Findings", FETAL),
        (None, MATERNAL),
        ("Choices reviewed", MATERNAL),
    ]
    findings = sections[1]
    assert findings.text == "bilateral clubfoot; otherwise normal anatomy at 19 weeks."
    assert "brother treated for clubfoot" in sections[2].text


def test_kalina_consult_without_known_headings_stays_maternal():
    assert {topic for _, topic in _outline(_consult("Kalina"))} == {MATERNAL}


@pytest.mark.parametrize("name", ["Farah", "Joy", "Kalina"])
def test_section_offsets_index_the_letter(name):
    text = _consult(name)
    for section in split_consult(text):
        assert text[section.start : section.end] == section.text
        assert section.text == section.text.strip()


# Invented letters below. "SYNTHETIC TEST ONLY" marks them as not real.


def test_paternal_family_and_fetal_headings_any_case():
    text = (
        "SYNTHETIC TEST ONLY\n"
        "PATERNAL HISTORY:\n"
        "Father has a synthetic condition A.\n"
        "father's history: synthetic condition B.\n"
        "Partner's medical history:\n"
        "Synthetic condition C.\n"
        "Family History:\n"
        "Maternal aunt has synthetic condition D.\n"
        "Paternal family history: synthetic condition E.\n"
        "FETAL ANATOMY:\n"
        "Synthetic fetal finding F.\n"
        "Ultrasound findings: synthetic fetal finding G."
    )

    assert _outline(text) == [
        (None, MATERNAL),
        ("PATERNAL HISTORY", PATERNAL),
        ("father's history", PATERNAL),
        ("Partner's medical history", PATERNAL),
        ("Family History", FAMILY),
        ("Paternal family history", FAMILY),
        ("FETAL ANATOMY", FETAL),
        ("Ultrasound findings", FETAL),
    ]


def test_unknown_heading_is_maternal():
    text = "Counselor impressions:\nSYNTHETIC TEST ONLY. Synthetic finding."

    assert _outline(text) == [("Counselor impressions", MATERNAL)]


@pytest.mark.parametrize(
    ("label", "topic"),
    [
        ("Fetal findings", FETAL),
        ("findings today", FETAL),
        ("Fetal echocardiogram", FETAL),
        ("Today’s ultrasound", FETAL),
        ("Maternal medical history", MATERNAL),
        ("Obstetric history", MATERNAL),
        ("Medications", MATERNAL),
        ("Father of the baby's history", PATERNAL),
        ("Three-generation pedigree", FAMILY),
        ("Reason for visit", MATERNAL),
        ("Fetal and maternal findings", MATERNAL),
    ],
)
def test_heading_topics(label, topic):
    assert heading_topic(label) is topic


def test_heading_alone_keeps_its_body_across_blank_lines():
    text = "Fetal findings:\n\nSYNTHETIC TEST ONLY. Synthetic fetal finding."

    sections = split_consult(text)

    assert [(s.heading, s.topic, s.text) for s in sections] == [
        ("Fetal findings", FETAL, "SYNTHETIC TEST ONLY. Synthetic fetal finding.")
    ]


def test_a_blank_line_ends_a_fetal_section():
    text = (
        "Fetal findings:\n"
        "SYNTHETIC TEST ONLY. Synthetic fetal finding.\n"
        "\n"
        "The father has a synthetic condition."
    )

    assert _outline(text) == [("Fetal findings", FETAL), (None, MATERNAL)]


def test_times_list_items_and_sentences_are_not_headings():
    text = (
        "SYNTHETIC TEST ONLY. Seen at 10:30 today.\n"
        "1. Note: synthetic list item.\n"
        "- Findings: synthetic dash item.\n"
        "The couple asked about these options at the end of the visit: none."
    )

    assert _outline(text) == [(None, MATERNAL)]


def test_heading_without_body_gives_no_section():
    text = "Fetal findings:\nFamily history:\nSYNTHETIC TEST ONLY."

    assert _outline(text) == [("Family history", FAMILY)]


def test_empty_letter_gives_no_section():
    assert split_consult("") == []
    assert split_consult("\n \n") == []
