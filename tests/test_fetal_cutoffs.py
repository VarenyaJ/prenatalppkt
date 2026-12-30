"""Tests for the fetal cutoff table and its loader."""

import json
import re
import textwrap

import pytest
import yaml

from prenatalppkt.data_files import MAPPINGS_DIR
from prenatalppkt.etl.measurement_registry import REGISTRY
from prenatalppkt.measurements.fetal_cutoffs import (
    FETAL_CUTOFFS,
    Comparison,
    CutoffKind,
    Side,
    load_cutoffs,
)

_HEADER = (
    "finding\tmeasurement\tside\tkind\tcomparison\tvalue\tvalue_upper\t"
    "ga_from_weeks\tga_to_weeks\thpo_id\thpo_label\tdefinition_source\t"
    "definition_excerpt\n"
)
# HP:9000001 is not a real HPO term. The loader tests never look it up.
_GOOD_ROW = (
    "x\tHC\tlow\tpercentile\tlt\t3\t\t\t\tHP:9000001\tSmall\tHP:9000001\tbelow 3\n"
)
_WORD_NUMBERS = {"two": 2.0, "third": 3.0}
# Bins that disagree with the table today. The bins have integer percentile
# edges, so the femur 0-3 bin cannot stop at the 2.5th percentile.
_KNOWN_MISMATCHES = frozenset({("femur_length", "HP:0011428", 0, 3)})


@pytest.fixture(scope="module")
def hpo_terms(hp_json_path):
    """HPO ID -> (label, definition, deprecated) from the test ontology."""
    with open(hp_json_path, encoding="utf-8") as f:
        graph = json.load(f)["graphs"][0]
    terms = {}
    for node in graph["nodes"]:
        hpo_id = node["id"].rsplit("/", 1)[-1].replace("_", ":")
        meta = node.get("meta", {})
        terms[hpo_id] = (
            node.get("lbl"),
            " ".join(meta.get("definition", {}).get("val", "").split()),
            bool(meta.get("deprecated", False)),
        )
    return terms


def _numbers(text):
    found = {float(n) for n in re.findall(r"\d+(?:\.\d+)?", text)}
    found |= {v for word, v in _WORD_NUMBERS.items() if word in text.lower().split()}
    return found


def _write(tmp_path, body):
    path = tmp_path / "cutoffs.tsv"
    path.write_text(_HEADER + textwrap.dedent(body), encoding="utf-8")
    return path


class TestTableAgainstHpo:
    @pytest.mark.parametrize("cutoff", FETAL_CUTOFFS, ids=lambda c: c.finding)
    def test_terms_exist_are_current_and_labelled(self, cutoff, hpo_terms):
        for hpo_id in (cutoff.hpo_id, cutoff.definition_source):
            assert hpo_id in hpo_terms, f"{hpo_id} is not in the test ontology"
            assert not hpo_terms[hpo_id][2], f"{hpo_id} is deprecated"
        assert cutoff.hpo_label == hpo_terms[cutoff.hpo_id][0]

    @pytest.mark.parametrize("cutoff", FETAL_CUTOFFS, ids=lambda c: c.finding)
    def test_excerpt_is_from_the_definition(self, cutoff, hpo_terms):
        excerpt = " ".join(cutoff.definition_excerpt.split())
        assert excerpt in hpo_terms[cutoff.definition_source][1]

    @pytest.mark.parametrize("cutoff", FETAL_CUTOFFS, ids=lambda c: c.finding)
    def test_cutoff_matches_the_numbers_in_the_definition(self, cutoff):
        stated = _numbers(cutoff.definition_excerpt)
        expected = [
            abs(cutoff.value),
            cutoff.value_upper,
            cutoff.ga_from_weeks,
            cutoff.ga_to_weeks,
        ]
        for number in expected:
            if number is not None:
                assert float(number) in stated, f"{number} is not in the excerpt"


class TestBinsAgreeWithCutoffs:
    """A percentile bin that reports a table term lies on the right side of its cutoff."""

    def _checks(self):
        raw = yaml.safe_load((MAPPINGS_DIR / "biometry_hpo_mappings.yaml").read_text())
        for name, spec in REGISTRY.items():
            if spec.yaml_key is None:
                continue
            for bin_ in raw[spec.yaml_key]["bins"]:
                zones = [
                    c
                    for c in FETAL_CUTOFFS
                    if c.kind is CutoffKind.PERCENTILE
                    and c.measurement == name
                    and c.hpo_id == bin_["id"]
                ]
                if zones:
                    yield spec.yaml_key, bin_, zones

    @staticmethod
    def _inside(bin_, cutoff):
        if cutoff.side is Side.LOW:
            return bin_["max"] <= cutoff.value
        return bin_["min"] >= cutoff.value

    @staticmethod
    def _outside(bin_, cutoff):
        if cutoff.side is Side.LOW:
            return bin_["min"] >= cutoff.value
        return bin_["max"] <= cutoff.value

    def test_bins_lie_on_the_side_their_term_states(self):
        wrong = []
        for key, bin_, zones in self._checks():
            if bin_["normal"]:
                ok = all(self._outside(bin_, c) for c in zones)
            else:
                ok = any(self._inside(bin_, c) for c in zones)
            if (
                not ok
                and (key, bin_["id"], bin_["min"], bin_["max"]) not in _KNOWN_MISMATCHES
            ):
                wrong.append((key, bin_["id"], bin_["min"], bin_["max"]))
        assert wrong == []

    def test_known_mismatches_are_still_mismatches(self):
        found = {
            (key, bin_["id"], bin_["min"], bin_["max"])
            for key, bin_, zones in self._checks()
            if not bin_["normal"] and not any(self._inside(bin_, c) for c in zones)
        }
        assert _KNOWN_MISMATCHES <= found


class TestDefinitionBoundBins:
    """For these measurements the bins follow the HPO definitions exactly: a
    bin inside a percentile cutoff reports an observed term, and every other
    bin excludes the general term."""

    _MEASUREMENTS = ("HC", "BPD", "AC", "OFD", "TC")

    @pytest.mark.parametrize("name", _MEASUREMENTS)
    def test_bins_follow_the_definitions(self, name):
        raw = yaml.safe_load((MAPPINGS_DIR / "biometry_hpo_mappings.yaml").read_text())
        cutoffs = [
            c
            for c in FETAL_CUTOFFS
            if c.kind is CutoffKind.PERCENTILE and c.measurement == name
        ]
        for bin_ in raw[REGISTRY[name].yaml_key]["bins"]:
            inside = any(TestBinsAgreeWithCutoffs._inside(bin_, c) for c in cutoffs)
            assert bin_["normal"] is not inside, (name, bin_["min"], bin_["max"])


class TestIsMet:
    def _cutoff(self, finding):
        return next(c for c in FETAL_CUTOFFS if c.finding == finding)

    def test_strict_below(self):
        cutoff = self._cutoff("femur_bpd_ratio_low")
        assert cutoff.is_met(0.375)
        assert not cutoff.is_met(0.376)

    def test_at_or_above(self):
        cutoff = self._cutoff("cisterna_magna_high")
        assert cutoff.is_met(10.0)
        assert not cutoff.is_met(9.9)

    def test_between_is_inclusive(self):
        cutoff = self._cutoff("lateral_ventricle_left_mild")
        assert cutoff.is_met(10.0) and cutoff.is_met(15.0)
        assert not cutoff.is_met(15.1)

    def test_ratio_names_two_measurements(self):
        assert self._cutoff("tc_ac_ratio_low").measurements == ("TC", "AC")


class TestLoader:
    def test_valid_row(self, tmp_path):
        [cutoff] = load_cutoffs(_write(tmp_path, _GOOD_ROW))
        assert cutoff.comparison is Comparison.LT
        assert cutoff.value == 3.0
        assert cutoff.ga_from_weeks is None

    def test_comments_are_skipped(self, tmp_path):
        path = tmp_path / "cutoffs.tsv"
        path.write_text("# note\n" + _HEADER + _GOOD_ROW, encoding="utf-8")
        assert len(load_cutoffs(path)) == 1

    @pytest.mark.parametrize(
        "row, message",
        [
            (_GOOD_ROW.replace("percentile", "zscore"), "zscore"),
            (_GOOD_ROW.replace("\tlt\t", "\tgt\t"), "does not fit side"),
            (_GOOD_ROW.replace("\tlt\t3\t\t", "\tlt\t3\t5\t"), "only with between"),
            (_GOOD_ROW.replace("\t\t\t\tHP", "\t\t14\t\tHP"), "or neither"),
            (_GOOD_ROW.replace("\tHC\t", "\tHC/AC\t"), "two measurements"),
            (_GOOD_ROW.replace("\tHC\t", "\tSpleen\t"), "not in the registry"),
            (_GOOD_ROW.replace("HP:9000001\tSmall", "HP:1\tSmall"), "not an HPO ID"),
            (_GOOD_ROW.replace("below 3", ""), "definition_excerpt is empty"),
        ],
    )
    def test_malformed_row_raises(self, tmp_path, row, message):
        with pytest.raises(ValueError, match=message):
            load_cutoffs(_write(tmp_path, row))

    def test_duplicate_finding_raises(self, tmp_path):
        with pytest.raises(ValueError, match="duplicate finding"):
            load_cutoffs(_write(tmp_path, _GOOD_ROW + _GOOD_ROW))

    def test_wrong_header_raises(self, tmp_path):
        path = tmp_path / "cutoffs.tsv"
        path.write_text("finding\tvalue\n", encoding="utf-8")
        with pytest.raises(ValueError, match="header"):
            load_cutoffs(path)
