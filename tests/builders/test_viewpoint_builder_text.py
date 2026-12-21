"""The default ViewPoint builder mines the registered ViewPoint text values.

`synthetic/viewpoint/twin_text_blocks.hl7` is an invented twin exam (see
`tests/etl/test_viewpoint_text_blocks.py`). Routing tests use a recognizer
that records each text it gets and returns fixed terms for fixed phrases.
HP:9000004 to HP:9000006 are not real HPO terms; they mark phrases in these
tests only. The end-to-end test uses the bundled recognizer with
HP:0001629 Ventricular septal defect.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest
from google.protobuf.timestamp_pb2 import Timestamp

from prenatalppkt.builders import build_viewpoint_phenopacket
from prenatalppkt.hpo.hpo_cr import HpoConceptRecognizer
from prenatalppkt.hpo.simple_term import SimpleTerm

DATA_DIR = Path(__file__).parent.parent / "data"
TEXT_FIXTURE = DATA_DIR / "synthetic" / "viewpoint" / "twin_text_blocks.hl7"

# Not real HPO terms: markers for routing tests only.
HEART_TERM = ("HP:9000004", "Synthetic heart note marker")
NOTE_TERM = ("HP:9000005", "Synthetic observation note marker")
SKULL_TERM = ("HP:9000006", "Synthetic skull note marker")

# An invented family history value with a fetus sub-id, and a note after it.
FAMILY_LINES = (
    "OBX|20|TX|PatientFamilyHistory.PatientFamilyHistoryDetails^Family history"
    "|Fetus1|SYNTHETIC TEST ONLY. Aunt had a heart defect.\n"
    "NTE|1|L|SYNTHETIC TEST ONLY. Cousin had a heart defect.\n"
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
    ts.FromDatetime(datetime(2026, 1, 1, tzinfo=timezone.utc))
    return ts


def _ids(pp) -> dict[str, str]:
    return {pf.type.id: pf.description for pf in pp.phenotypic_features}


def _build_recorded(data: str, now_ts, phrases=None):
    recognizer = RecordingRecognizer(phrases)
    pps = build_viewpoint_phenopacket(data, StubParser(recognizer), now_ts)
    return pps, recognizer.calls


def test_registered_fetus_values_reach_their_own_twin(now_ts):
    phrases = {
        "Echogenic focus": HEART_TERM,
        "Bright bowel": NOTE_TERM,
        "Lemon-shaped skull": SKULL_TERM,
    }

    twin_a, twin_b = (
        _ids(pp) for pp in _build_recorded(TEXT_FIXTURE.read_text(), now_ts, phrases)[0]
    )

    assert twin_b[HEART_TERM[0]] == "Fetal echo details"
    assert twin_b[NOTE_TERM[0]] == "Observation note"
    assert twin_a[SKULL_TERM[0]] == "Fetal anatomy details"
    assert HEART_TERM[0] not in twin_a and NOTE_TERM[0] not in twin_a
    assert SKULL_TERM[0] not in twin_b


def test_order_patient_and_unknown_text_stay_out(now_ts):
    _, calls = _build_recorded(TEXT_FIXTURE.read_text(), now_ts)

    for phrase in (
        "Prefers morning appointments",
        "Order placed",
        "Twin pregnancy reviewed",
        "Polyhydramnios around this twin",
    ):
        assert not any(phrase in call for call in calls), phrase


def test_family_history_and_its_note_never_reach_the_recognizer(now_ts):
    _, calls = _build_recorded(TEXT_FIXTURE.read_text() + FAMILY_LINES, now_ts)

    assert not any("heart defect" in call for call in calls)


def test_fetus_value_without_a_sub_id_is_not_placed_in_a_twin_exam(now_ts):
    data = TEXT_FIXTURE.read_text().replace(
        "HeartFetus.HeartDetails^Heart|Fetus2|", "HeartFetus.HeartDetails^Heart||"
    )

    pps, _ = _build_recorded(data, now_ts, {"Echogenic focus": HEART_TERM})

    assert all(HEART_TERM[0] not in _ids(pp) for pp in pps)


def test_registered_value_gives_a_real_term_on_its_twin(hpo_parser, now_ts):
    data = TEXT_FIXTURE.read_text().replace(
        "SYNTHETIC TEST ONLY. Echogenic focus\\.br\\in the left ventricle "
        "\\T\\ normal rhythm.",
        "SYNTHETIC TEST ONLY. Ventricular septal defect.",
    )
    assert "Ventricular septal defect" in data

    twin_a, twin_b = build_viewpoint_phenopacket(data, hpo_parser, now_ts)

    assert _ids(twin_b)["HP:0001629"] == "Fetal echo details"
    assert "HP:0001629" not in _ids(twin_a)
    feature = next(
        pf for pf in twin_b.phenotypic_features if pf.type.id == "HP:0001629"
    )
    assert feature.onset == twin_b.subject.time_at_last_encounter
