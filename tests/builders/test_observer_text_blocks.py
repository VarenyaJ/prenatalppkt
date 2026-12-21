"""The Observer builder reads every free-text block of an export.

Fetus and exam blocks reach the concept recognizer; maternal, paternal and
family blocks never do. Most tests use a small recognizer that records each text it is given
and returns fixed terms for fixed phrases, so they test the routing, not
the recognizer.
"""

from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from google.protobuf.timestamp_pb2 import Timestamp

from prenatalppkt.builders import build_observer_phenopacket
from prenatalppkt.etl.text_blocks import FETAL_SCOPES, read_observer_text_blocks
from prenatalppkt.hpo.hpo_cr import HpoConceptRecognizer
from prenatalppkt.hpo.simple_term import SimpleTerm

DATA_DIR = Path(__file__).parent.parent / "data"

NEWER_FIXTURES = [
    "Farah",
    "Gwendolyn",
    "Hermione",
    "Imogen1",
    "Imogen2",
    "Imogen3",
    "Joy",
    "Kalina",
]

# HP:9000001 and HP:9000002 are not real HPO terms. They mark phrases in the
# routing tests only.
SYNTHETIC_AMNIO_TERM = ("HP:9000001", "Synthetic amniocentesis marker")
SYNTHETIC_SONOGRAPHER_TERM = ("HP:9000002", "Synthetic sonographer marker")

# An invented consult letter with one section per scope. "SYNTHETIC TEST ONLY"
# marks it as not real.
SYNTHETIC_CONSULT = (
    "SYNTHETIC TEST ONLY\r\r"
    "Maternal history:\rHypothyroidism.\r\r"
    "Paternal history:\rHypothyroidism.\r\r"
    "Family history:\rVentricular septal defect.\r\r"
    "Fetal findings:\rPolyhydramnios."
)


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
    ts.FromDatetime(datetime.now(tz=timezone.utc))
    return ts


def _load(name: str) -> dict:
    return json.loads((DATA_DIR / f"{name}_Sally_pretty.json").read_text())


def _build_recorded(data: dict, now_ts, phrases=None):
    recognizer = RecordingRecognizer(phrases)
    pps = build_observer_phenopacket(data, StubParser(recognizer), now_ts)
    return pps, recognizer.calls


def _features(pp) -> dict[str, str]:
    return {pf.type.id: pf.description for pf in pp.phenotypic_features}


@pytest.mark.parametrize("name", NEWER_FIXTURES)
def test_every_fetus_and_exam_block_reaches_the_recognizer(name, now_ts):
    data = _load(name)
    blocks = read_observer_text_blocks(data)

    _, calls = _build_recorded(data, now_ts)

    seen = [call.replace("\r", "\n") for call in calls]
    for block in blocks:
        if block.spec.mine and block.scope in FETAL_SCOPES:
            assert any(block.text.strip() in call for call in seen), block.pointer


@pytest.mark.parametrize("name", NEWER_FIXTURES)
def test_maternal_blocks_never_reach_the_recognizer(name, now_ts):
    data = _load(name)
    maternal = [
        b for b in read_observer_text_blocks(data) if b.scope not in FETAL_SCOPES
    ]

    _, calls = _build_recorded(data, now_ts)

    seen = [call.replace("\r", "\n") for call in calls]
    for block in maternal:
        assert not any(block.text.strip() in call for call in seen), block.pointer


@pytest.mark.parametrize("name", NEWER_FIXTURES)
def test_block_text_reaches_the_recognizer_without_bare_carriage_returns(name, now_ts):
    data = _load(name)
    general_comment = data["finalize"]["generalComment"]["plain_text"].strip()

    _, calls = _build_recorded(data, now_ts)

    # The report comment still goes through its section parser unchanged.
    assert all("\r" not in call for call in calls if call != general_comment)


def test_rtf_only_sonographer_comment_reaches_the_recognizer(now_ts):
    """Joy Sally's sonographer comment exists only as RTF."""
    _, calls = _build_recorded(_load("Joy"), now_ts)

    assert "Feet imaged in sagittal and axial planes; both clips stored." in calls


def test_rtf_only_report_comment_falls_back_to_the_rtf(now_ts):
    """With plain_text emptied, Joy Sally's report comment is read from its
    RTF copy, as the section parser reads plain_text only."""
    data = copy.deepcopy(_load("Joy"))
    data["finalize"]["generalComment"]["plain_text"] = ""

    _, calls = _build_recorded(data, now_ts)

    assert any(call.startswith("Anatomy survey at 19 weeks 0 days") for call in calls)


def test_twin_fetus_blocks_go_to_their_own_fetus(now_ts):
    """Gwendolyn Sally: twin B's impression and amniocentesis note name twin
    B's own findings, so they go on fetus 2 only."""
    phrases = {
        "9. Hyperechoic bowel": ("HP:0010943", "Echogenic fetal bowel"),
        "Amniocentesis of the twin B sac": SYNTHETIC_AMNIO_TERM,
    }

    pps, _ = _build_recorded(_load("Gwendolyn"), now_ts, phrases)

    twin_a, twin_b = (_features(pp) for pp in pps)
    assert twin_b["HP:0010943"] == "Fetus impression"
    assert twin_b["HP:9000001"] == "Amniocentesis comment"
    assert "HP:0010943" not in twin_a
    assert "HP:9000001" not in twin_a


def test_exam_blocks_go_to_every_fetus(now_ts):
    """Known limit: an exam-level note names no fetus by structure, so its
    terms go on every fetus, the same as the report comment."""
    phrases = {"Membrane insertion imaged": SYNTHETIC_SONOGRAPHER_TERM}

    pps, _ = _build_recorded(_load("Gwendolyn"), now_ts, phrases)

    for pp in pps:
        assert _features(pp)["HP:9000002"] == "Sonographer comment"


def test_imogen2_fetus_impression_adds_growth_restriction(hpo_parser, now_ts):
    """Imogen2 Sally states the growth restriction only in the fetus
    impression box."""
    pps = build_observer_phenopacket(_load("Imogen2"), hpo_parser, now_ts)

    features = {pf.type.id: pf for pf in pps[0].phenotypic_features}
    assert features["HP:0001511"].description == "Fetus impression"
    assert features["HP:0001511"].excluded is False


def test_farah_consult_findings_stay_off_the_fetus(hpo_parser, hpo_cr, now_ts):
    """Farah Sally's consult names maternal hypothyroidism; the recognizer
    finds it there, but the fetus must not get it."""
    data = _load("Farah")
    consult = next(
        b for b in read_observer_text_blocks(data) if b.heading == "Maternal history"
    )
    assert "HP:0000821" in {t.hpo_id for t in hpo_cr.parse(consult.text)}

    pps = build_observer_phenopacket(data, hpo_parser, now_ts)

    assert "HP:0000821" not in _features(pps[0])  # Hypothyroidism


def test_hermione_ovarian_cyst_stays_off_the_fetus(hpo_parser, hpo_cr, now_ts):
    data = _load("Hermione")
    mass = next(
        b
        for b in read_observer_text_blocks(data)
        if b.block_id == "adnexal_mass_description"
    )
    assert "HP:0000138" in {t.hpo_id for t in hpo_cr.parse(mass.text)}

    pps = build_observer_phenopacket(data, hpo_parser, now_ts)

    assert "HP:0000138" not in _features(pps[0])  # Ovarian cyst


def test_consult_sections_are_routed_by_scope(now_ts):
    """Invented consult on a copy of Gwendolyn Sally (twins): the fetal
    section is exam scope and goes to both twins; the maternal, paternal and
    family sections never reach the recognizer."""
    data = copy.deepcopy(_load("Gwendolyn"))
    data["consult"] = {
        "plain_text": (
            "SYNTHETIC TEST ONLY\r\r"
            "Paternal history:\rSynthetic paternal marker.\r\r"
            "Family history:\rSynthetic family marker.\r\r"
            "Fetal findings:\rSynthetic fetal marker."
        ),
        "formatted_text": "",
    }
    phrases = {"Synthetic fetal marker": SYNTHETIC_AMNIO_TERM}

    pps, calls = _build_recorded(data, now_ts, phrases)

    assert "Synthetic fetal marker." in calls
    assert not any("paternal marker" in call for call in calls)
    assert not any("family marker" in call for call in calls)
    assert not any("SYNTHETIC TEST ONLY" in call for call in calls)
    for pp in pps:
        assert _features(pp)["HP:9000001"] == "Consult note (Fetal findings)"


def test_only_the_fetal_consult_section_reaches_the_fetus(hpo_parser, hpo_cr, now_ts):
    """Invented consult on a copy of Imogen1 Sally, under the real
    recognizer: the fetal section adds Polyhydramnios; the same recognizer
    finds Hypothyroidism and a ventricular septal defect in the maternal,
    paternal and family sections, but none of them reaches the fetus."""
    data = copy.deepcopy(_load("Imogen1"))
    data["consult"] = {"plain_text": SYNTHETIC_CONSULT, "formatted_text": ""}
    kept_apart = {
        b.heading: {t.hpo_id for t in hpo_cr.parse(b.text)}
        for b in read_observer_text_blocks(data)
        if b.block_id == "consult_note" and b.scope not in FETAL_SCOPES
    }
    assert kept_apart["Maternal history"] == {"HP:0000821"}  # Hypothyroidism
    assert kept_apart["Paternal history"] == {"HP:0000821"}
    assert kept_apart["Family history"] == {"HP:0001629"}  # VSD

    features = _features(build_observer_phenopacket(data, hpo_parser, now_ts)[0])

    assert features["HP:0001561"] == "Consult note (Fetal findings)"  # Polyhydramnios
    assert "HP:0000821" not in features
    assert "HP:0001629" not in features
