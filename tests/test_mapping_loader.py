"""
test_mapping_loader.py - Tests for BiometryMappingLoader
"""

import re

import pytest
import yaml
from pathlib import Path
from prenatalppkt.mapping_loader import BiometryMappingLoader
from prenatalppkt.measurement_eval import DEFAULT_MAPPINGS_FILE


def test_load_mappings():
    """Test loading mappings from YAML."""
    yaml_path = DEFAULT_MAPPINGS_FILE

    if not yaml_path.exists():
        pytest.skip("YAML file not found")

    mappings = BiometryMappingLoader.load(yaml_path)

    # Check all measurement types present
    assert "head_circumference" in mappings
    assert "biparietal_diameter" in mappings
    assert "femur_length" in mappings
    assert "abdominal_circumference" in mappings
    assert "occipitofrontal_diameter" in mappings

    # Check HC has 8 bins
    hc_bins = mappings["head_circumference"]
    assert len(hc_bins) == 8

    # Check first bin structure
    first_bin = hc_bins[0]
    assert first_bin.hpo_id == "HP:0020306"
    assert first_bin.hpo_label == "Decreased fetal head circumference"
    assert first_bin.normal is False


def test_load_nonexistent_file():
    """Test error handling for missing file."""
    with pytest.raises(FileNotFoundError):
        BiometryMappingLoader.load(Path("nonexistent.yaml"))


def test_loinc_propagates_to_bins(tmp_path):
    """A measurement with a `loinc:` block stamps every bin with that LOINC."""
    yaml_text = """\
head_circumference:
  loinc:
    id: "LOINC:11984-2"
    label: "Fetal Head Circumference US"
  bins:
    - min: 50
      max: 90
      id: "HP:0000240"
      label: "Abnormality of skull size"
      normal: true
    - min: 97
      max: 100
      id: "HP:0000256"
      label: "Macrocephaly"
      normal: false
"""
    p = tmp_path / "m.yaml"
    p.write_text(yaml_text, encoding="utf-8")

    mappings = BiometryMappingLoader.load(p)
    bins = mappings["head_circumference"]
    assert len(bins) == 2
    assert all(b.loinc_code == "LOINC:11984-2" for b in bins)
    assert all(b.loinc_label == "Fetal Head Circumference US" for b in bins)


def test_legacy_list_shape_still_supported(tmp_path):
    """Top-level entries that are plain lists (no `loinc:` block) still load."""
    yaml_text = """\
occipitofrontal_diameter:
  - min: 50
    max: 90
    id: "HP:0000240"
    label: "Abnormality of skull size"
    normal: true
"""
    p = tmp_path / "m.yaml"
    p.write_text(yaml_text, encoding="utf-8")

    mappings = BiometryMappingLoader.load(p)
    bins = mappings["occipitofrontal_diameter"]
    assert len(bins) == 1
    assert bins[0].loinc_code is None
    assert bins[0].loinc_label is None


def test_bundled_yaml_has_loinc_for_four_core_measurements():
    """The shipped YAML carries verified LOINC codes for HC/BPD/AC/FL."""
    yaml_path = DEFAULT_MAPPINGS_FILE
    if not yaml_path.exists():
        pytest.skip("YAML file not found")

    mappings = BiometryMappingLoader.load(yaml_path)
    expected = {
        "head_circumference": "LOINC:11984-2",
        "biparietal_diameter": "LOINC:11820-8",
        "abdominal_circumference": "LOINC:11979-2",
        "femur_length": "LOINC:11963-6",
    }
    for measurement_type, expected_code in expected.items():
        bins = mappings[measurement_type]
        assert bins, f"no bins loaded for {measurement_type}"
        assert all(b.loinc_code == expected_code for b in bins), (
            f"{measurement_type} bins missing LOINC {expected_code}"
        )


# Codes checked against the NLM Clinical Tables LOINC search: each is a fetal
# length measured by ultrasound.
VERIFIED_EXTRA_LOINC = {
    "occipitofrontal_diameter": "LOINC:11851-3",
    "tibia_length": "LOINC:11968-5",
    "fibula_length": "LOINC:11964-4",
    "radius_length": "LOINC:11967-7",
    "ulna_length": "LOINC:11969-3",
    "foot_length": "LOINC:11965-1",
}

_LOINC_ID = re.compile(r"^LOINC:(\d{1,7})-(\d)$")


def _bundled_yaml_entries():
    if not DEFAULT_MAPPINGS_FILE.exists():
        pytest.skip("YAML file not found")
    with open(DEFAULT_MAPPINGS_FILE, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _loinc_check_digit(number: str) -> int:
    """LOINC mod-10 check digit: double every other digit from the right."""
    total = 0
    for position, char in enumerate(reversed(number)):
        digit = int(char)
        if position % 2 == 0:
            digit *= 2
            digit = digit // 10 + digit % 10
        total += digit
    return (10 - total % 10) % 10


def test_every_bundled_entry_has_loinc_or_a_reason():
    """Each measurement names its LOINC code, or says why it has none."""
    for measurement_type, entry in _bundled_yaml_entries().items():
        assert isinstance(entry, dict), (
            f"{measurement_type} uses the legacy list shape, which cannot carry a LOINC code"
        )
        loinc_id = (entry.get("loinc") or {}).get("id")
        reason = (entry.get("no_loinc_reason") or "").strip()
        assert bool(loinc_id) != bool(reason), (
            f"{measurement_type} needs exactly one of loinc.id or no_loinc_reason"
        )


def test_bundled_loinc_codes_are_well_formed_and_unique():
    """Every LOINC id has a valid check digit, a label, and one measurement."""
    seen = {}
    for measurement_type, entry in _bundled_yaml_entries().items():
        loinc = entry.get("loinc") if isinstance(entry, dict) else None
        if not loinc:
            continue
        match = _LOINC_ID.match(loinc["id"])
        assert match, f"{measurement_type}: malformed LOINC id {loinc['id']!r}"
        number, check_digit = match.groups()
        assert _loinc_check_digit(number) == int(check_digit), (
            f"{measurement_type}: {loinc['id']} fails the LOINC check digit"
        )
        assert (loinc.get("label") or "").strip(), (
            f"{measurement_type}: LOINC label is empty"
        )
        assert loinc["id"] not in seen, (
            f"{loinc['id']} is used by both {seen[loinc['id']]} and {measurement_type}"
        )
        seen[loinc["id"]] = measurement_type


def test_loinc_check_digit_rejects_a_typo():
    """The check-digit helper is not trivially true."""
    assert _loinc_check_digit("11851") == 3
    assert _loinc_check_digit("11815") != 3


@pytest.mark.parametrize(
    "measurement_type, expected_code", sorted(VERIFIED_EXTRA_LOINC.items())
)
def test_bundled_yaml_has_loinc_for_ofd_long_bones_and_foot(
    measurement_type, expected_code
):
    """OFD, the lower- and upper-limb long bones and the foot carry their LOINC."""
    mappings = BiometryMappingLoader.load(DEFAULT_MAPPINGS_FILE)
    bins = mappings[measurement_type]
    assert bins, f"no bins loaded for {measurement_type}"
    assert all(b.loinc_code == expected_code for b in bins)
