"""Termination of pregnancy as the subject's vital status."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import phenopackets.schema.v2 as pps2
import pytest
from google.protobuf.json_format import MessageToDict
from google.protobuf.timestamp_pb2 import Timestamp

from prenatalppkt.builders import (
    build_observer_phenopacket,
    build_viewpoint_phenopacket,
)
from prenatalppkt.gestational_age import GestationalAge

DATA_DIR = Path(__file__).parent.parent / "data"
GA_TOP = GestationalAge(weeks=27, days=2)


@pytest.fixture
def now_ts() -> Timestamp:
    ts = Timestamp()
    ts.FromDatetime(datetime(2026, 1, 1, tzinfo=timezone.utc))
    return ts


def _observer(name):
    return json.loads((DATA_DIR / f"{name}_pretty.json").read_text())


def test_no_vital_status_by_default(hpo_parser, now_ts):
    pp = build_observer_phenopacket(_observer("Apple_Sally"), hpo_parser, now_ts)[0]

    assert not pp.subject.HasField("vital_status")


def test_termination_is_recorded_as_vital_status(hpo_parser, now_ts):
    pp = build_observer_phenopacket(
        _observer("Apple_Sally"),
        hpo_parser,
        now_ts,
        termination_ga_by_fetus={1: GA_TOP},
    )[0]

    assert MessageToDict(pp.subject.vital_status) == {
        "status": "DECEASED",
        "timeOfDeath": {"gestationalAge": {"weeks": 27, "days": 2}},
        "causeOfDeath": {"id": "HP:0030449", "label": "Therapeutic abortion"},
    }
    assert pp.subject.vital_status.status == pps2.VitalStatus.DECEASED


def test_termination_changes_nothing_else(hpo_parser, now_ts):
    data = _observer("Apple_Sally")
    plain = build_observer_phenopacket(data, hpo_parser, now_ts)[0]
    ended = build_observer_phenopacket(
        data, hpo_parser, now_ts, termination_ga_by_fetus={1: GA_TOP}
    )[0]

    ended.subject.ClearField("vital_status")
    assert ended == plain
    # The disease that led to the termination is the caller's to add.
    assert list(ended.diseases) == []


def test_only_the_named_twin_gets_the_termination(hpo_parser, now_ts):
    pps = build_observer_phenopacket(
        _observer("Gwendolyn_Sally"),
        hpo_parser,
        now_ts,
        termination_ga_by_fetus={2: GA_TOP},
    )

    by_subject = {pp.subject.id: pp.subject for pp in pps}
    assert not by_subject["fetus-1"].HasField("vital_status")
    assert by_subject["fetus-2"].vital_status.status == pps2.VitalStatus.DECEASED


def test_unknown_fetus_raises(hpo_parser, now_ts):
    with pytest.raises(ValueError, match=r"not in the exam: \[3\]"):
        build_observer_phenopacket(
            _observer("Apple_Sally"),
            hpo_parser,
            now_ts,
            termination_ga_by_fetus={3: GA_TOP},
        )


def test_viewpoint_termination(hpo_parser, now_ts):
    data = (DATA_DIR / "viewpoint_hl7_twins_test.txt").read_text()

    fetus1, fetus2 = build_viewpoint_phenopacket(
        data, hpo_parser, now_ts, termination_ga_by_fetus={1: GA_TOP}
    )

    assert fetus1.subject.vital_status.cause_of_death.id == "HP:0030449"
    assert fetus1.subject.vital_status.time_of_death.gestational_age.weeks == 27
    assert not fetus2.subject.HasField("vital_status")


def test_viewpoint_unknown_fetus_raises(hpo_parser, now_ts):
    data = (DATA_DIR / "viewpoint_hl7_twins_test.txt").read_text()

    with pytest.raises(ValueError, match="not in the exam"):
        build_viewpoint_phenopacket(
            data, hpo_parser, now_ts, termination_ga_by_fetus={5: GA_TOP}
        )
