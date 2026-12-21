"""Shared helpers for the Observer and ViewPoint Phenopacket builders.

These two builders both build one Phenopacket per fetus from a term-bin
list plus narrative HPO terms, so the GA-resolution, feature-construction,
dedup, and id-formatting logic is identical between them. The gyn builder
has no fetus concept and only reuses `hpo_resource` from here; its own
narrative/id helpers stay local to gyn_phenopacket.py.
"""

from __future__ import annotations

import logging
from typing import Iterable, Mapping, Optional

import hpotk
import phenopackets.schema.v2 as pps2

from prenatalppkt.gestational_age import GestationalAge
from prenatalppkt.hpo import HpoParser
from prenatalppkt.measurements.fetal_ratios import RatioFinding
from prenatalppkt.measurements.term_bin import TermBin

logger = logging.getLogger(__name__)


def term_bin_ga(tb: TermBin) -> Optional[GestationalAge]:
    # The extractor stores the parsed age as weeks plus days / 7, which
    # from_weeks turns back into the same weeks and days.
    if tb.gestational_age_weeks is None:
        return None
    return GestationalAge.from_weeks(tb.gestational_age_weeks)


def resolve_subject_ga(term_bins: list[TermBin]) -> Optional[GestationalAge]:
    for tb in term_bins:
        ga = term_bin_ga(tb)
        if ga is not None:
            return ga
    logger.warning(
        "No measurement has a gestational age; the subject's time at last "
        "encounter and the narrative feature onsets are left out"
    )
    return None


def gestational_age_element(ga: Optional[GestationalAge]) -> Optional[pps2.TimeElement]:
    if ga is None:
        return None
    return pps2.TimeElement(
        gestational_age=pps2.GestationalAge(weeks=ga.weeks, days=ga.days)
    )


def biometry_feature(tb: TermBin) -> pps2.PhenotypicFeature:
    # Known limitation: the onset is the age that this one measurement
    # implies, not the gestational age of the exam. See
    # docs/known-limitations.md.
    ga = term_bin_ga(tb)
    if ga is None:
        logger.warning(
            f"No gestational age for {tb.description!r}; the feature has no onset"
        )
    return pps2.PhenotypicFeature(
        type=pps2.OntologyClass(id=tb.hpo_id, label=tb.hpo_label),
        excluded=tb.normal,
        description=f"Biometry: {tb.description}",
        onset=gestational_age_element(ga),
    )


def exam_ga_from_days(days: Optional[int]) -> Optional[GestationalAge]:
    """The exam's gestational age from an exam record's day count."""
    if days is None:
        return None
    return GestationalAge(weeks=days // 7, days=days % 7)


def _can_exclude(hpo_id: str, ontology: hpotk.MinimalOntology) -> bool:
    # An excluded term also excludes all of its descendants. A ratio term is
    # excluded only when the loaded HPO knows it and it has no descendants,
    # so a normal ratio never rules out an unrelated finding filed under it.
    if ontology.get_term(hpo_id) is None:
        return False
    return next(iter(ontology.graph.get_children(hpo_id)), None) is None


def ratio_features(
    findings: Iterable[RatioFinding],
    exam_ga: Optional[GestationalAge],
    ontology: hpotk.MinimalOntology,
) -> list[pps2.PhenotypicFeature]:
    """One feature per ratio finding, with the exam's age as its onset.

    A ratio below its cutoff is observed. A ratio on the other side is
    excluded, unless excluding its term would also exclude other terms.
    """
    features = []
    for finding in findings:
        if not finding.observed and not _can_exclude(finding.cutoff.hpo_id, ontology):
            logger.info(
                f"Not excluding {finding.cutoff.hpo_id}: it is unknown to the loaded "
                "HPO or has descendant terms"
            )
            continue
        features.append(
            pps2.PhenotypicFeature(
                type=pps2.OntologyClass(
                    id=finding.cutoff.hpo_id, label=finding.cutoff.hpo_label
                ),
                excluded=not finding.observed,
                description=f"Ratio: {finding.describe()}",
                onset=gestational_age_element(exam_ga),
            )
        )
    return features


def narrative_feature(
    term, description_prefix: str, subject_ga: Optional[GestationalAge]
) -> pps2.PhenotypicFeature:
    return pps2.PhenotypicFeature(
        type=pps2.OntologyClass(id=term.hpo_id, label=term.hpo_label),
        excluded=term.excluded,
        description=description_prefix,
        onset=gestational_age_element(subject_ga),
    )


def dedup_by_hpo_id(
    features: list[pps2.PhenotypicFeature],
) -> list[pps2.PhenotypicFeature]:
    # Known limitation: this keeps the first feature for each HPO ID and drops
    # the rest. When two measurements map to the same term (for example normal
    # head circumference and normal biparietal diameter), the second
    # measurement and its description are lost from the output. See
    # docs/known-limitations.md.
    seen: set[str] = set()
    out: list[pps2.PhenotypicFeature] = []
    for pf in features:
        if pf.type.id in seen:
            continue
        seen.add(pf.type.id)
        out.append(pf)
    return out


#: Cause of death written for a termination of pregnancy. HPO defines it as
#: delivery by therapeutic termination of pregnancy, for a fetal anomaly or by
#: choice, so it needs no ontology beyond HPO.
TERMINATION_CAUSE = pps2.OntologyClass(id="HP:0030449", label="Therapeutic abortion")


def termination_vital_status(ga: GestationalAge) -> pps2.VitalStatus:
    """Vital status of a fetus whose pregnancy was terminated at `ga`.

    The cause of death is the termination itself. A disease that led to the
    termination belongs in the Phenopacket's diseases, not here.
    """
    return pps2.VitalStatus(
        status=pps2.VitalStatus.DECEASED,
        time_of_death=gestational_age_element(ga),
        cause_of_death=TERMINATION_CAUSE,
    )


def check_termination_fetuses(
    termination_ga_by_fetus: Optional[Mapping[int, GestationalAge]],
    fetus_numbers: Iterable[int],
) -> Mapping[int, GestationalAge]:
    """Return the termination ages, or raise when one names an unknown fetus."""
    terminations = dict(termination_ga_by_fetus or {})
    unknown = set(terminations) - set(fetus_numbers)
    if unknown:
        raise ValueError(
            f"termination given for fetuses not in the exam: {sorted(unknown)}"
        )
    return terminations


def hpo_resource(hpo_parser: HpoParser) -> pps2.Resource:
    return pps2.Resource(
        id="hp",
        name="human phenotype ontology",
        url="http://purl.obolibrary.org/obo/hp.owl",
        version=hpo_parser.get_version() or "unknown",
        namespace_prefix="HP",
        iri_prefix="http://purl.obolibrary.org/obo/HP_",
    )


def phenopacket_id(accession_id: Optional[str], fetus_number: int) -> str:
    if accession_id:
        return f"{accession_id.lower().replace('_', '-')}-fetus-{fetus_number}"
    return f"fetus-{fetus_number}"


def subject_id(accession_id: Optional[str], fetus_number: int) -> str:
    # TODO(@VarenyaJ): this accession-segment split is reverse-engineered
    # from Columbia/CUIMC Observer exports only (confirmed via Derek's
    # email). We have no real Observer samples from Broad, Charite, or
    # UNSW - confirm this shape holds there before trusting subject.id
    # grouping on non-CUIMC data.
    if accession_id:
        parts = accession_id.lower().replace("_", "-").split("-")
        patient = parts[0]
        if len(parts) > 2:
            return f"{patient}-preg{parts[2]}-fetus-{fetus_number}"
        return f"{patient}-fetus-{fetus_number}"
    return f"fetus-{fetus_number}"
