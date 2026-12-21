"""The builders that report, and on request mine, text no parser reads.

Routing tests use a recognizer that records each text it gets and returns
fixed terms for fixed phrases. HP:9000003 to HP:9000005 are not real HPO
terms; they mark phrases in these tests only. End-to-end tests use the
bundled recognizer with HP:0001561 Polyhydramnios and HP:0010943 Echogenic
fetal bowel.
"""

from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from google.protobuf.json_format import MessageToDict
from google.protobuf.timestamp_pb2 import Timestamp

from prenatalppkt.builders import (
    build_observer_phenopacket,
    build_viewpoint_phenopacket,
)
from prenatalppkt.builders.discovered_text import (
    _target_fetuses,
    build_observer_phenopacket_with_discovery,
    build_viewpoint_phenopacket_with_text,
)
from prenatalppkt.etl.text_blocks import TextScope
from prenatalppkt.etl.text_discovery import DiscoveryConfig
from prenatalppkt.hpo.hpo_cr import HpoConceptRecognizer
from prenatalppkt.hpo.simple_term import SimpleTerm

DATA_DIR = Path(__file__).parent.parent / "data"
TEXT_FIXTURE = DATA_DIR / "synthetic" / "viewpoint" / "twin_text_blocks.hl7"
MINE = DiscoveryConfig(mine_unregistered=True)

NEWER_FIXTURES = ["Farah", "Gwendolyn", "Hermione", "Imogen1", "Joy", "Kalina"]
VIEWPOINT_FIXTURES = [
    "Discrete_HL7_Messages_Sample.txt",
    "viewpoint_hl7_anatomy_test.txt",
    "viewpoint_hl7_full_exam_test.txt",
    "viewpoint_hl7_test.txt",
    "viewpoint_hl7_twins_test.txt",
]

# Not real HPO terms: markers for routing tests only.
NEW_BOX_TERM = ("HP:9000003", "Synthetic new box marker")
HEART_TERM = ("HP:9000004", "Synthetic heart note marker")
NOTE_TERM = ("HP:9000005", "Synthetic observation note marker")

FETUS_NOTE = "SYNTHETIC TEST ONLY. Polyhydramnios around this fetus."
EXAM_NOTE = "SYNTHETIC TEST ONLY. Marker phrase in an exam note."
MATERNAL_NOTE = "SYNTHETIC TEST ONLY. Marker phrase in a maternal note."


class RecordingRecognizer(HpoConceptRecognizer):
    def __init__(self, phrases: dict[str, tuple[str, str]] | None = None) -> None:
        self.phrases = phrases or {}
        self.calls: list[str] = []

    def parse(self, cell_contents, custom_d=None) -> list[SimpleTerm]:
        self.calls.append(cell_contents)
        return [
            SimpleTerm(hpo_id, label)
            for phrase, (hpo_id, label) in self.phrases.items()
            if phrase in cell_contents
        ]


class NoTerms:
    """An ontology with no terms, so the builders exclude no ratio term."""

    def get_term(self, term_id):
        return None


class StubParser:
    def __init__(self, recognizer: RecordingRecognizer) -> None:
        self._recognizer = recognizer

    def get_hpo_concept_recognizer(self) -> RecordingRecognizer:
        return self._recognizer

    def get_version(self) -> str:
        return "stub"

    def get_ontology(self) -> NoTerms:
        return NoTerms()


@pytest.fixture
def now_ts() -> Timestamp:
    ts = Timestamp()
    ts.FromDatetime(datetime(2026, 1, 1, tzinfo=timezone.utc))
    return ts


def _load(name: str) -> dict:
    return json.loads((DATA_DIR / f"{name}_Sally_pretty.json").read_text())


def _dicts(pps) -> list[dict]:
    return [MessageToDict(pp) for pp in pps]


def _ids(pp) -> dict[str, str]:
    return {pf.type.id: pf.description for pf in pp.phenotypic_features}


def _with_boxes(name: str) -> dict:
    data = copy.deepcopy(_load(name))
    data["fetuses"][-1]["fetus"]["site_remarks"] = FETUS_NOTE
    data["finalize"]["attendingComment"] = {"plain_text": EXAM_NOTE}
    data["uterus"]["cervix_note"] = MATERNAL_NOTE
    return data


@pytest.mark.parametrize("name", NEWER_FIXTURES)
def test_default_observer_output_is_unchanged(name, hpo_parser, now_ts):
    data = _with_boxes(name)

    build = build_observer_phenopacket_with_discovery(data, hpo_parser, now_ts)

    plain = build_observer_phenopacket(data, hpo_parser, now_ts)
    assert _dicts(build.phenopackets) == _dicts(plain)
    assert len(build.observer_unregistered) == 3
    assert build.mined == []


def test_default_observer_never_sends_unregistered_text(now_ts):
    recognizer = RecordingRecognizer()

    build_observer_phenopacket_with_discovery(
        _with_boxes("Joy"), StubParser(recognizer), now_ts
    )

    assert not any("SYNTHETIC" in call for call in recognizer.calls)


def test_mined_fetus_box_reaches_only_its_twin(now_ts):
    recognizer = RecordingRecognizer({"Polyhydramnios": NEW_BOX_TERM})

    build = build_observer_phenopacket_with_discovery(
        _with_boxes("Gwendolyn"), StubParser(recognizer), now_ts, config=MINE
    )

    twin_a, twin_b = build.phenopackets
    assert NEW_BOX_TERM[0] not in _ids(twin_a)
    assert _ids(twin_b)[NEW_BOX_TERM[0]] == (
        "Unregistered text (fetuses[].fetus.site_remarks)"
    )


def test_exam_box_in_a_twin_exam_is_not_placed_and_maternal_never(now_ts):
    recognizer = RecordingRecognizer()

    build = build_observer_phenopacket_with_discovery(
        _with_boxes("Gwendolyn"), StubParser(recognizer), now_ts, config=MINE
    )

    reasons = {u.source: u.reason for u in build.unplaced}
    assert reasons == {
        "/finalize/attendingComment/plain_text": (
            "no fetus named in a multiple-fetus exam"
        ),
        "/uterus/cervix_note": "maternal scope is never mined",
    }
    assert not any(
        EXAM_NOTE in call or MATERNAL_NOTE in call for call in recognizer.calls
    )


def test_exam_box_in_a_single_fetus_exam_is_mined(now_ts):
    recognizer = RecordingRecognizer({"Marker phrase": NEW_BOX_TERM})

    build = build_observer_phenopacket_with_discovery(
        _with_boxes("Joy"), StubParser(recognizer), now_ts, config=MINE
    )

    (pp,) = build.phenopackets
    assert _ids(pp)[NEW_BOX_TERM[0]] == (
        "Unregistered text (finalize.attendingComment.plain_text)"
    )
    assert {m.source for m in build.mined} == {
        "/fetuses/0/fetus/site_remarks",
        "/finalize/attendingComment/plain_text",
    }


def test_mined_new_box_gives_a_real_term_on_its_fetus(hpo_parser, now_ts):
    build = build_observer_phenopacket_with_discovery(
        _with_boxes("Gwendolyn"), hpo_parser, now_ts, config=MINE
    )

    twin_a, twin_b = build.phenopackets
    assert "HP:0001561" not in _ids(twin_a)
    assert _ids(twin_b)["HP:0001561"] == (
        "Unregistered text (fetuses[].fetus.site_remarks)"
    )
    assert twin_b.phenotypic_features[-1].onset == twin_b.subject.time_at_last_encounter


@pytest.mark.parametrize("name", VIEWPOINT_FIXTURES)
def test_viewpoint_fixtures_keep_their_output(name, hpo_parser, now_ts):
    data = (DATA_DIR / name).read_text(encoding="latin-1")

    build = build_viewpoint_phenopacket_with_text(data, hpo_parser, now_ts)

    plain = build_viewpoint_phenopacket(data, hpo_parser, now_ts)
    assert _dicts(build.phenopackets) == _dicts(plain)


def _viewpoint_recorded(config=DiscoveryConfig(), phrases=None):
    recognizer = RecordingRecognizer(phrases)
    ts = Timestamp()
    build = build_viewpoint_phenopacket_with_text(
        TEXT_FIXTURE.read_text(), StubParser(recognizer), ts, config=config
    )
    return build, recognizer.calls


def test_viewpoint_registered_notes_reach_their_twin_only():
    build, calls = _viewpoint_recorded(
        phrases={"Echogenic focus": HEART_TERM, "Bright bowel": NOTE_TERM}
    )

    twin_a, twin_b = build.phenopackets
    assert HEART_TERM[0] not in _ids(twin_a) and NOTE_TERM[0] not in _ids(twin_a)
    assert _ids(twin_b)[HEART_TERM[0]] == "Fetal echo details"
    assert _ids(twin_b)[NOTE_TERM[0]] == "Observation note"
    assert any("Lemon-shaped skull" in call for call in calls)


def test_viewpoint_order_patient_and_unknown_text_stay_out_by_default():
    _, calls = _viewpoint_recorded()

    for phrase in (
        "Prefers morning appointments",
        "Order placed",
        "Twin pregnancy reviewed",
        "Polyhydramnios around this twin",
    ):
        assert not any(phrase in call for call in calls), phrase


def test_viewpoint_unknown_fetus_text_is_mined_on_request(hpo_parser, now_ts):
    build = build_viewpoint_phenopacket_with_text(
        TEXT_FIXTURE.read_text(), hpo_parser, now_ts, config=MINE
    )

    twin_a, twin_b = build.phenopackets
    assert "HP:0001561" not in _ids(twin_a)
    assert _ids(twin_b)["HP:0001561"] == (
        "Unregistered text (SiteFormFetus.NewRemarks)"
    )
    assert [u.reason for u in build.unplaced] == [
        "no fetus named in a multiple-fetus exam"
    ]


@pytest.mark.parametrize(
    "scope", [TextScope.MATERNAL, TextScope.PATERNAL, TextScope.FAMILY]
)
def test_maternal_paternal_and_family_text_is_never_placed(scope):
    """Even in a single-fetus exam, where exam text is placed."""
    assert _target_fetuses(scope, None, [1]) == (
        [],
        f"{scope.value} scope is never mined",
    )
    assert _target_fetuses(TextScope.EXAM, None, [1]) == ([1], "")
