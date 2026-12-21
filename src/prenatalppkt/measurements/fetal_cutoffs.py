"""
Loads the fetal cutoff table: the cutoffs that define each fetal finding,
with the HPO term the finding reports and the words of the HPO definition
that state the cutoff.

The table is parsed once into `FetalCutoff` records. A record that loads is
complete and consistent: its kind, side and comparison are known, its
measurement names exist in the measurement registry, and a ratio row names
exactly two measurements. Code that reads a cutoff does not check it again.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Optional, Tuple

from prenatalppkt.data_files import MAPPINGS_DIR
from prenatalppkt.etl.measurement_registry import REGISTRY

DEFAULT_CUTOFFS_PATH = MAPPINGS_DIR / "fetal_cutoffs.tsv"

_COLUMNS = (
    "finding",
    "measurement",
    "side",
    "kind",
    "comparison",
    "value",
    "value_upper",
    "ga_from_weeks",
    "ga_to_weeks",
    "hpo_id",
    "hpo_label",
    "definition_source",
    "definition_excerpt",
)
_HPO_ID = re.compile(r"^HP:\d{7}$")


class CutoffKind(str, Enum):
    """What the cutoff value is measured in."""

    PERCENTILE = "percentile"
    SD = "sd"
    ABSOLUTE_MM = "absolute_mm"
    RATIO = "ratio"


class Side(str, Enum):
    """Which side of the normal range the finding is on."""

    LOW = "low"
    HIGH = "high"


class Comparison(str, Enum):
    """How a measured value compares with the cutoff when the finding is present."""

    LT = "lt"
    LE = "le"
    GT = "gt"
    GE = "ge"
    BETWEEN = "between"


_SIDE_COMPARISONS = {
    Side.LOW: {Comparison.LT, Comparison.LE},
    Side.HIGH: {Comparison.GT, Comparison.GE, Comparison.BETWEEN},
}


@dataclass(frozen=True)
class FetalCutoff:
    """One row of the fetal cutoff table."""

    finding: str
    measurement: str
    side: Side
    kind: CutoffKind
    comparison: Comparison
    value: float
    value_upper: Optional[float]
    ga_from_weeks: Optional[int]
    ga_to_weeks: Optional[int]
    hpo_id: str
    hpo_label: str
    definition_source: str
    definition_excerpt: str

    @property
    def measurements(self) -> Tuple[str, ...]:
        """The registry names the row reads: one, or two for a ratio."""
        return tuple(self.measurement.split("/"))

    def applies_at(self, ga_weeks: int) -> bool:
        """True when the cutoff holds at this many completed weeks of gestation."""
        if self.ga_from_weeks is None:
            return True
        return self.ga_from_weeks <= ga_weeks <= self.ga_to_weeks

    def is_met(self, measured: float) -> bool:
        """True when `measured` lies on the finding's side of the cutoff."""
        if self.comparison is Comparison.LT:
            return measured < self.value
        if self.comparison is Comparison.LE:
            return measured <= self.value
        if self.comparison is Comparison.GT:
            return measured > self.value
        if self.comparison is Comparison.GE:
            return measured >= self.value
        return self.value <= measured <= self.value_upper


def _optional_float(text: str) -> Optional[float]:
    return float(text) if text else None


def _optional_int(text: str) -> Optional[int]:
    return int(text) if text else None


def _check_bounds(
    where: str,
    side: Side,
    comparison: Comparison,
    value: float,
    value_upper: Optional[float],
    ga_from: Optional[int],
    ga_to: Optional[int],
) -> None:
    if comparison not in _SIDE_COMPARISONS[side]:
        raise ValueError(
            f"{where}: comparison {comparison.value} does not fit side {side.value}"
        )
    if (comparison is Comparison.BETWEEN) != (value_upper is not None):
        raise ValueError(
            f"{where}: value_upper is used with between, and only with between"
        )
    if value_upper is not None and value_upper <= value:
        raise ValueError(f"{where}: value_upper must be above value")
    if (ga_from is None) != (ga_to is None):
        raise ValueError(
            f"{where}: give both ga_from_weeks and ga_to_weeks, or neither"
        )
    if ga_from is not None and ga_from > ga_to:
        raise ValueError(f"{where}: ga_from_weeks is after ga_to_weeks")


def _check_names(where: str, row: dict, kind: CutoffKind) -> None:
    measurements = row["measurement"].split("/")
    if (kind is CutoffKind.RATIO) != (len(measurements) == 2) or len(measurements) > 2:
        raise ValueError(
            f"{where}: a ratio names two measurements as A/B, other kinds name one"
        )
    unknown = [m for m in measurements if m not in REGISTRY]
    if unknown:
        raise ValueError(f"{where}: measurements not in the registry: {unknown}")
    for column in ("hpo_id", "definition_source"):
        if not _HPO_ID.match(row[column]):
            raise ValueError(f"{where}: {column} {row[column]!r} is not an HPO ID")
    for column in ("finding", "hpo_label", "definition_excerpt"):
        if not row[column]:
            raise ValueError(f"{where}: {column} is empty")


def _parse_row(row: dict, line: int) -> FetalCutoff:
    where = f"fetal cutoffs line {line} ({row.get('finding') or 'no finding'})"
    try:
        side = Side(row["side"])
        kind = CutoffKind(row["kind"])
        comparison = Comparison(row["comparison"])
        value = float(row["value"])
        value_upper = _optional_float(row["value_upper"])
        ga_from = _optional_int(row["ga_from_weeks"])
        ga_to = _optional_int(row["ga_to_weeks"])
    except ValueError as e:
        raise ValueError(f"{where}: {e}") from e
    _check_bounds(where, side, comparison, value, value_upper, ga_from, ga_to)
    _check_names(where, row, kind)

    return FetalCutoff(
        finding=row["finding"],
        measurement=row["measurement"],
        side=side,
        kind=kind,
        comparison=comparison,
        value=value,
        value_upper=value_upper,
        ga_from_weeks=ga_from,
        ga_to_weeks=ga_to,
        hpo_id=row["hpo_id"],
        hpo_label=row["hpo_label"],
        definition_source=row["definition_source"],
        definition_excerpt=row["definition_excerpt"],
    )


def load_cutoffs(path: Optional[Path] = None) -> Tuple[FetalCutoff, ...]:
    """
    Load and check the fetal cutoff table.

    Lines that start with "#" are comments. The first other line is the
    header and must list the columns in the documented order.

    Raises:
        ValueError: If the header is wrong, a row is malformed, or two rows
            share a finding key
    """
    with open(path or DEFAULT_CUTOFFS_PATH, encoding="utf-8", newline="") as f:
        numbered = [
            (number, text)
            for number, text in enumerate(f, start=1)
            if text.strip() and not text.startswith("#")
        ]
    if not numbered:
        raise ValueError("fetal cutoffs: the table is empty")
    reader = csv.reader((text for _, text in numbered), delimiter="\t")
    header = next(reader)
    if tuple(header) != _COLUMNS:
        raise ValueError(
            f"fetal cutoffs: header must be {list(_COLUMNS)}, got {header}"
        )

    cutoffs = []
    seen = set()
    for (line, _), cells in zip(numbered[1:], reader):
        if len(cells) != len(_COLUMNS):
            raise ValueError(
                f"fetal cutoffs line {line}: expected {len(_COLUMNS)} cells"
            )
        cutoff = _parse_row(dict(zip(_COLUMNS, cells)), line)
        if cutoff.finding in seen:
            raise ValueError(
                f"fetal cutoffs line {line}: duplicate finding {cutoff.finding}"
            )
        seen.add(cutoff.finding)
        cutoffs.append(cutoff)
    return tuple(cutoffs)


FETAL_CUTOFFS: Tuple[FetalCutoff, ...] = load_cutoffs()
