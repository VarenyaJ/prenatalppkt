"""The HPO labels in biometry_hpo_mappings.yaml agree with each other.

The file has the active bins and, above them, a commented reference table of
the same mappings. A row of the reference table must use the label that the
active bins use for the same HPO id, so that a reader who copies a row gets
the HPO label and not a synonym.
"""

import re

import yaml

from prenatalppkt.data_files import MAPPINGS_DIR

MAPPINGS_FILE = MAPPINGS_DIR / "biometry_hpo_mappings.yaml"
REFERENCE_ROW = re.compile(r'"id":\s*"(HP:\d{7})",\s*"label":\s*"([^"]*)"')


def _bin_labels():
    labels = {}
    for entry in yaml.safe_load(MAPPINGS_FILE.read_text(encoding="utf-8")).values():
        for row in entry["bins"]:
            labels.setdefault(row["id"], set()).add(row["label"])
    return labels


def test_each_hpo_id_has_one_label_in_the_bins():
    assert {k: v for k, v in _bin_labels().items() if len(v) > 1} == {}


def test_reference_table_uses_the_bin_labels():
    bins = _bin_labels()
    rows = [
        match.groups()
        for line in MAPPINGS_FILE.read_text(encoding="utf-8").splitlines()
        if line.lstrip().startswith("#")
        for match in [REFERENCE_ROW.search(line)]
        if match
    ]
    assert rows
    assert [
        (hpo_id, label)
        for hpo_id, label in rows
        if hpo_id in bins and label not in bins[hpo_id]
    ] == []
