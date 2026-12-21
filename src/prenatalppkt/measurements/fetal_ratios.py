"""
Ratio findings computed from two measurements of the same fetus in one exam.

The ratios, their cutoffs and their HPO terms come from the ratio rows of the
fetal cutoff table. A ratio is computed only when both measurements were
measured in the same exam of the same fetus and both are above zero. Nothing
is estimated or carried over from another exam.

Before 14 weeks of gestation the body proportions differ, and the HPO
definitions give no ratio cutoff for that period. The only definition that
names an age range (femur/foot) starts at 14 weeks. No ratio finding is
therefore made before 14 weeks, or when the exam's gestational age is not
known.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Mapping, Optional, Tuple

from prenatalppkt.gestational_age import GestationalAge
from prenatalppkt.measurements.fetal_cutoffs import (
    FETAL_CUTOFFS,
    Comparison,
    CutoffKind,
    FetalCutoff,
)

#: First completed week of gestation at which ratio findings are made.
MIN_RATIO_GA_WEEKS = 14

_WORDS = {
    Comparison.LT: "below",
    Comparison.LE: "at or below",
    Comparison.GT: "above",
    Comparison.GE: "at or above",
}

RATIO_CUTOFFS: Tuple[FetalCutoff, ...] = tuple(
    c for c in FETAL_CUTOFFS if c.kind is CutoffKind.RATIO
)


@dataclass(frozen=True)
class RatioFinding:
    """One ratio of two measurements, judged against its cutoff."""

    cutoff: FetalCutoff
    numerator_mm: float
    denominator_mm: float

    @property
    def ratio(self) -> float:
        """The numerator divided by the denominator."""
        return self.numerator_mm / self.denominator_mm

    @property
    def observed(self) -> bool:
        """True when the ratio lies on the finding's side of the cutoff."""
        return self.cutoff.is_met(self.ratio)

    def describe(self) -> str:
        """For example "Femur/BPD = 0.345 (Femur 30.0 mm, BPD 87.0 mm, finding below 0.376)"."""
        numerator, denominator = self.cutoff.measurements
        return (
            f"{self.cutoff.measurement} = {self.ratio:.3f} "
            f"({numerator} {self.numerator_mm:.1f} mm, {denominator} "
            f"{self.denominator_mm:.1f} mm, finding "
            f"{_WORDS[self.cutoff.comparison]} {self.cutoff.value:g})"
        )


def ratio_findings(
    values_mm: Mapping[str, float],
    exam_ga: Optional[GestationalAge],
    cutoffs: Iterable[FetalCutoff] = RATIO_CUTOFFS,
) -> List[RatioFinding]:
    """
    Judge every ratio whose two measurements are both in `values_mm`.

    Args:
        values_mm: One fetus's measurements from one exam, in millimeters,
            keyed by registry name ("Femur", "BPD", ...)
        exam_ga: The exam's gestational age, or None when it is not known
        cutoffs: Ratio rows of the cutoff table

    Returns:
        One finding per ratio that could be computed, in table order. Empty
        when the exam age is unknown or before MIN_RATIO_GA_WEEKS.
    """
    if exam_ga is None or exam_ga.weeks < MIN_RATIO_GA_WEEKS:
        return []
    findings = []
    for cutoff in cutoffs:
        if not cutoff.applies_at(exam_ga.weeks):
            continue
        numerator, denominator = cutoff.measurements
        a = values_mm.get(numerator)
        b = values_mm.get(denominator)
        if a is None or b is None or a <= 0 or b <= 0:
            continue
        findings.append(RatioFinding(cutoff, a, b))
    return findings
