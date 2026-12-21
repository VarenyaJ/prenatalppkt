"""Tests for ratio findings and the raw measurement values they read."""

import json
from pathlib import Path

import pytest

from prenatalppkt.etl.extractors import observer, viewpoint_hl7
from prenatalppkt.gestational_age import GestationalAge
from prenatalppkt.measurements.fetal_ratios import RATIO_CUTOFFS, ratio_findings

DATA_DIR = Path(__file__).parent / "data"
GA_22 = GestationalAge(weeks=22, days=3)


def _by_id(findings):
    return {f.cutoff.hpo_id: f for f in findings}


class TestRatioFindings:
    def test_table_has_the_four_ratios(self):
        assert {c.measurement for c in RATIO_CUTOFFS} == {
            "Femur/BPD",
            "Femur/AC",
            "Femur/Foot",
            "TC/AC",
        }

    def test_short_femur_ratios_are_observed(self):
        values = {"Femur": 20.0, "BPD": 60.0, "AC": 180.0, "Foot": 30.0}
        found = _by_id(ratio_findings(values, GA_22))
        assert found["HP:0020413"].observed  # 0.333 < 0.376
        assert found["HP:0020412"].observed  # 0.111 < 0.16
        assert found["HP:0025663"].observed  # 0.667 < 0.89
        assert "HP:0034226" not in found  # no TC measured

    def test_normal_ratios_are_not_observed(self):
        values = {"Femur": 38.0, "BPD": 54.0, "AC": 170.0, "Foot": 38.0, "TC": 140.0}
        findings = ratio_findings(values, GA_22)
        assert len(findings) == 4
        assert not any(f.observed for f in findings)

    def test_cutoff_itself_is_not_below_it(self):
        # 0.6 * 200 = 120: a TC/AC ratio of exactly 0.6 is not "less than 0.6".
        [finding] = ratio_findings({"TC": 120.0, "AC": 200.0}, GA_22)
        assert finding.ratio == pytest.approx(0.6)
        assert not finding.observed

    @pytest.mark.parametrize(
        "values",
        [{"Femur": 38.0}, {"Femur": 0.0, "BPD": 54.0}, {"Femur": 38.0, "BPD": -1.0}],
    )
    def test_missing_or_empty_values_give_no_finding(self, values):
        assert ratio_findings(values, GA_22) == []

    def test_no_findings_without_an_exam_age(self):
        assert ratio_findings({"Femur": 20.0, "BPD": 60.0}, None) == []

    def test_no_findings_before_14_weeks(self):
        values = {"Femur": 8.0, "BPD": 22.0}
        assert ratio_findings(values, GestationalAge(weeks=13, days=6)) == []
        assert len(ratio_findings(values, GestationalAge(weeks=14, days=0))) == 1

    def test_femur_foot_only_up_to_40_weeks(self):
        values = {"Femur": 70.0, "Foot": 80.0, "BPD": 90.0}
        found = _by_id(ratio_findings(values, GestationalAge(weeks=41, days=0)))
        assert "HP:0025663" not in found
        assert "HP:0020413" in found

    def test_description_names_both_values_and_the_cutoff(self):
        [finding] = ratio_findings({"Femur": 30.0, "BPD": 87.0}, GA_22)
        assert finding.describe() == (
            "Femur/BPD = 0.345 (Femur 30.0 mm, BPD 87.0 mm, finding below 0.376)"
        )


class TestObserverValues:
    def test_apple_sally_values_in_mm(self):
        data = json.loads((DATA_DIR / "Apple_Sally_pretty.json").read_text())
        values = observer.measurement_values_by_fetus(data)[1]
        assert values["Femur"] == pytest.approx(50.1)
        assert values["BPD"] == pytest.approx(66.8)
        assert values["AC"] == pytest.approx(226.2)

    def test_values_without_a_percentile_are_kept(self):
        fetus = {
            "fetus": {"fetus_number": 2},
            "measurements": [
                {"label": "FL", "value": 3.1, "unit_of_measure": "cm"},
                {"label": "Foot", "value": 34, "unit_of_measure": "mm"},
            ],
        }
        values = observer.measurement_values_by_fetus({"fetuses": [fetus]})
        assert values == {2: {"Femur": pytest.approx(31.0), "Foot": 34.0}}

    @pytest.mark.parametrize(
        "measurement",
        [
            {"label": "Femur", "value": 0, "unit_of_measure": "cm"},
            {"label": "Femur", "value": None, "unit_of_measure": "cm"},
            {"label": "Femur", "value": "3.1", "unit_of_measure": "cm"},
            {"label": "Femur", "value": 3.1, "unit_of_measure": "inch"},
            {"label": "Spleen", "value": 3.1, "unit_of_measure": "cm"},
        ],
    )
    def test_unusable_values_are_left_out(self, measurement):
        fetus = {"fetus": {"fetus_number": 1}, "measurements": [measurement]}
        assert observer.measurement_values_by_fetus({"fetuses": [fetus]}) == {1: {}}

    def test_two_different_values_are_left_out(self):
        fetus = {
            "fetus": {"fetus_number": 1},
            "measurements": [
                {"label": "Femur", "value": 3.1, "unit_of_measure": "cm"},
                {"label": "FL", "value": 3.4, "unit_of_measure": "cm"},
                {"label": "BPD", "value": 5.0, "unit_of_measure": "cm"},
            ],
        }
        values = observer.measurement_values_by_fetus({"fetuses": [fetus]})[1]
        assert values == {"BPD": pytest.approx(50.0)}


def _hl7(*messages):
    lines = []
    for control_id, obx in messages:
        lines.append(
            f"MSH|^~\\&|GE|ViewPoint|||20260101120000||ORU^R01|{control_id}|P|2.4"
        )
        lines.extend(obx)
    return "\r\n".join(lines)


_FL = "OBX|1|NM|ExtremitiesFetus.FemurLength^FL|Fetus1|34^34.0|mm&millimeters"
_BPD = "OBX|2|NM|SkullFetus.BiParietalDiameter^BPD|Fetus1|53^53.0|mm&millimeters"
_AC_FETUS2 = (
    "OBX|3|NM|AbdomenFetus.AbdominalCircumference^AC|Fetus2|17^17.0|cm&centimeters"
)


class TestViewpointValues:
    def test_values_per_message_and_fetus(self):
        values = viewpoint_hl7.measurement_values_by_exam(
            _hl7(("1", [_FL, _AC_FETUS2]), ("2", [_BPD]))
        )
        assert values == {
            1: {1: {"Femur": 34.0}, 2: {"AC": 170.0}},
            2: {1: {"BPD": 53.0}},
        }

    def test_value_without_a_unit_is_left_out(self):
        row = "OBX|1|NM|ExtremitiesFetus.FemurLength^FL|Fetus1|34^34.0|"
        assert viewpoint_hl7.measurement_values_by_exam(_hl7(("1", [row]))) == {
            1: {1: {}}
        }
