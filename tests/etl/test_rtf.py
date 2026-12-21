"""Tests for prenatalppkt.etl.rtf."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from prenatalppkt.etl.rtf import is_rtf, rtf_to_text

DATA_DIR = Path(__file__).parent.parent / "data"

_HEADER = (
    "{\\rtf1\\ansi\\ansicpg1252\\deff0{\\fonttbl{\\f0\\fswiss\\fcharset0 Arial;}}\r\n"
    "\\viewkind4\\uc1\\pard\\f0\\fs20 "
)


def _comment_objects(node, pointer=""):
    """Yield (pointer, object) for every {plain_text, formatted_text} object."""
    if isinstance(node, dict):
        if "plain_text" in node and "formatted_text" in node:
            yield pointer, node
        for key, value in node.items():
            yield from _comment_objects(value, f"{pointer}/{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _comment_objects(value, f"{pointer}/{index}")


def test_joy_sally_rtf_only_sonographer_comment():
    raw = json.loads((DATA_DIR / "Joy_Sally_pretty.json").read_text())
    comment = raw["finalize"]["sonographerComment"]
    assert comment["plain_text"] == ""

    text = rtf_to_text(comment["formatted_text"])

    assert (
        text.strip() == "Feet imaged in sagittal and axial planes; both clips stored."
    )


@pytest.mark.parametrize(
    "fixture", sorted(p.name for p in DATA_DIR.glob("*_Sally_pretty.json"))
)
def test_rtf_copy_reads_back_as_the_plain_text(fixture):
    """Where a fixture holds both copies, the RTF reads back to plain_text
    with each bare \\r as a line break."""
    raw = json.loads((DATA_DIR / fixture).read_text())
    for pointer, obj in _comment_objects(raw):
        if obj["plain_text"] and obj["formatted_text"]:
            expected = obj["plain_text"].replace("\r", "\n").strip()
            assert rtf_to_text(obj["formatted_text"]).strip() == expected, pointer


def test_rtf_copies_exist_in_the_newer_fixtures():
    """Guard for the test above: it must compare real RTF copies."""
    pairs = 0
    for name in ("Farah", "Gwendolyn", "Joy"):
        raw = json.loads((DATA_DIR / f"{name}_Sally_pretty.json").read_text())
        pairs += sum(
            1
            for _, obj in _comment_objects(raw)
            if obj["plain_text"] and obj["formatted_text"]
        )
    assert pairs == 4


def test_paragraphs_lines_and_tabs():
    rtf = _HEADER + "One\\par\r\nTwo\\line Three\\tab Four\\par\r\n}\r\n"
    assert rtf_to_text(rtf) == "One\nTwo\nThree\tFour\n"


def test_escaped_characters_and_code_page():
    rtf = _HEADER + "Caf\\'e9 \\{x\\} back\\\\slash\\par}"
    assert rtf_to_text(rtf) == "Café {x} back\\slash\n"


def test_unicode_escape_drops_its_fallback_characters():
    rtf = _HEADER + "a\\u8211?b\\uc2\\u8212\\'3f\\'3fc\\par}"
    assert rtf_to_text(rtf) == "a\u2013b\u2014c\n"


def test_groups_without_text_are_skipped():
    rtf = (
        "{\\rtf1\\ansi{\\fonttbl{\\f0 Arial;}}{\\colortbl;\\red0\\green0\\blue0;}"
        "{\\*\\generator Some Writer;}{\\info{\\author Someone}}"
        "\\pard Kept{\\b  bold} text.\\par}"
    )
    assert rtf_to_text(rtf) == "Kept bold text.\n"


def test_plain_text_is_returned_unchanged():
    assert not is_rtf("Plain note.\rSecond line.")
    assert rtf_to_text("Plain note.\rSecond line.") == "Plain note.\rSecond line."
