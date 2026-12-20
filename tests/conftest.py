# tests/conftest.py
import gzip
import os
import shutil
from pathlib import Path
import pytest
from prenatalppkt.hpo import HpoParser


DATA_DIR = Path(__file__).parent / "data"
HP_JSON_GZ = DATA_DIR / "hp.json.gz"
# Set this to a local hp.json to run the suite against another HPO release.
# Unset, the suite uses the bundled hp.json.gz.
TEST_HP_JSON_ENV = "PRENATALPPKT_TEST_HP_JSON"


@pytest.fixture(scope="session")
def hp_json_path(tmp_path_factory) -> str:
    """Return the path of a session copy of hp.json.

    The copy comes from ``$PRENATALPPKT_TEST_HP_JSON`` when that is set,
    otherwise from the bundled hp.json.gz. Tests get a copy, so they never
    change the original file.
    """
    tmp_dir = tmp_path_factory.mktemp("hpo")
    json_path = tmp_dir / "hp.json"

    override = os.environ.get(TEST_HP_JSON_ENV)
    if override:
        if not os.path.isfile(override):
            raise FileNotFoundError(
                f"{TEST_HP_JSON_ENV} points to a missing file: {override}"
            )
        shutil.copyfile(override, json_path)
        return str(json_path)

    with (
        gzip.open(HP_JSON_GZ, "rt", encoding="utf-8") as f_in,
        open(json_path, "w", encoding="utf-8") as f_out,
    ):
        f_out.write(f_in.read())

    return str(json_path)


@pytest.fixture(scope="session")
def hpo_parser(hp_json_path) -> HpoParser:
    """Shared fixture: load and parse the bundled hp.json once per test session."""
    return HpoParser(hpo_json_file=hp_json_path)


@pytest.fixture(scope="session")
def hpo_cr(hpo_parser):
    return hpo_parser.get_hpo_concept_recognizer()
