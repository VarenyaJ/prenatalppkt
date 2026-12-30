"""Gestational age in the Observer and ViewPoint builders.

The age comes from the numeric value on each TermBin, never from the
description text. With no age the onset is left out and a warning is
logged. The builders never invent an age.
"""

from __future__ import annotations

import copy
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest
from google.protobuf.timestamp_pb2 import Timestamp

from prenatalppkt.builders import (
    build_observer_phenopacket,
    build_viewpoint_phenopacket,
)
from prenatalppkt.builders._shared import biometry_feature, resolve_subject_ga
from prenatalppkt.etl.extractors import observer

DATA_DIR = Path(__file__).parent.parent / "data"


@pytest.fixture
def now_ts() -> Timestamp:
    ts = Timestamp()
    ts.FromDatetime(datetime.now(tz=timezone.utc))
    return ts


def _apple_sally_ac():
    bins = observer.extract_from_file(DATA_DIR / "Apple_Sally_pretty.json")
    return next(b for b in bins if b.description.startswith("AC:"))


def _with_other_age_in_text(tb):
    # Apple Sally's AC is 26w6d. The copy keeps that number but says 30w2d
    # in its text, so a reader of the text would get the wrong age.
    changed = copy.copy(tb)
    changed.description = tb.description.replace("at 26w6d", "at 30w2d")
    assert changed.description != tb.description
    return changed


def test_onset_does_not_depend_on_the_description_text():
    tb = _with_other_age_in_text(_apple_sally_ac())

    onset = biometry_feature(tb).onset.gestational_age

    assert (onset.weeks, onset.days) == (26, 6)


def test_subject_age_does_not_depend_on_the_description_text():
    tb = _with_other_age_in_text(_apple_sally_ac())

    ga = resolve_subject_ga([tb])

    assert (ga.weeks, ga.days) == (26, 6)


def _ga(time_element):
    return (time_element.gestational_age.weeks, time_element.gestational_age.days)


def _assert_no_age_anywhere(pp):
    assert pp.phenotypic_features
    for pf in pp.phenotypic_features:
        assert not pf.HasField("onset"), pf.description
    assert not pp.subject.HasField("time_at_last_encounter")


def test_apple_sally_keeps_the_ages_it_has(hpo_parser, now_ts):
    raw = json.loads((DATA_DIR / "Apple_Sally_pretty.json").read_text())

    pp = build_observer_phenopacket(raw, hpo_parser, now_ts)[0]

    assert _ga(pp.subject.time_at_last_encounter) == (26, 6)
    onsets = {pf.description: _ga(pf.onset) for pf in pp.phenotypic_features}
    # Apple Sally's femur has calculated_ega 27.0, so 27w0d is a real value here.
    assert onsets["Biometry: Femur: 50.1 mm (46.8%) at 27w0d [Fetus 1]"] == (27, 0)
    assert onsets["Fetal anatomy"] == (26, 6)
    # Ratio findings take the exam's own age, 26w4d, from the exam section.
    ratios = [
        pf for pf in pp.phenotypic_features if pf.description.startswith("Ratio: ")
    ]
    assert ratios
    assert {_ga(pf.onset) for pf in ratios} == {(26, 4)}


def test_observer_without_ega_omits_onset_and_warns(hpo_parser, now_ts, caplog):
    raw = json.loads((DATA_DIR / "Apple_Sally_pretty.json").read_text())
    # Observer writes calculated_ega 0 when it did not calculate an age.
    for fetus in raw["fetuses"]:
        for m in fetus["measurements"]:
            m["calculated_ega"] = 0
    # Without an exam age too, no ratio finding is made.
    raw["exam"].pop("ga_by_working_edd", None)
    raw["exam"].pop("ga_by_dates", None)

    with caplog.at_level(logging.WARNING):
        pp = build_observer_phenopacket(raw, hpo_parser, now_ts)[0]

    _assert_no_age_anywhere(pp)
    assert "no gestational age" in caplog.text.lower()


def test_viewpoint_without_ga_omits_onset_and_warns(hpo_parser, now_ts, caplog):
    hl7 = (DATA_DIR / "viewpoint_hl7_twins_test.txt").read_text()
    without_ga = "\n".join(
        line for line in hl7.splitlines() if not re.search(r"\.VP_\w+_GA\|", line)
    )
    assert without_ga.count("\n") < hl7.count("\n")

    with caplog.at_level(logging.WARNING):
        pps = build_viewpoint_phenopacket(without_ga, hpo_parser, now_ts)

    assert len(pps) == 2
    for pp in pps:
        _assert_no_age_anywhere(pp)
    assert "no gestational age" in caplog.text.lower()


def test_diva_sally_without_biometry_gets_no_invented_age(hpo_parser, now_ts, caplog):
    # Diva Sally's only measurement (CRL) has no calculated percentile, so it
    # gives no term bin, and nothing else carries an age.
    raw = json.loads((DATA_DIR / "Diva_Sally_pretty.json").read_text())

    with caplog.at_level(logging.WARNING):
        pp = build_observer_phenopacket(raw, hpo_parser, now_ts)[0]

    _assert_no_age_anywhere(pp)
    assert "no measurement has a gestational age" in caplog.text.lower()
