"""Observer JSON -> Phenopacket v2 builder.

One Observer JSON file describes one exam with one or more fetuses. This
module stitches `extract_all_fetuses` output together with the exam-level
section parses (impression, anatomy, EFW) and the other free-text blocks
of `etl.text_blocks`, and returns one `Phenopacket` per fetus. The caller
decides what to do with fetuses that yielded no phenotypic features
(UNKNOWN scan type, missing biometry).

GA-resolution, feature-construction, dedup, and id-formatting helpers live
in `builders/_shared.py`, shared with the ViewPoint builder.
"""

from __future__ import annotations

from typing import Mapping, Optional

import phenopackets.schema.v2 as pps2
from google.protobuf.timestamp_pb2 import Timestamp

from prenatalppkt.builders._shared import (
    biometry_feature,
    check_termination_fetuses,
    dedup_by_hpo_id,
    exam_ga_from_days,
    gestational_age_element,
    hpo_resource,
    narrative_feature,
    phenopacket_id,
    ratio_features,
    resolve_subject_ga,
    subject_id,
    termination_vital_status,
)
from prenatalppkt.etl.extractors import observer
from prenatalppkt.etl.sections import (
    parse_clinical_impression,
    parse_estimated_fetal_weight,
    parse_fetal_anatomy,
)
from prenatalppkt.etl.text_blocks import (
    FETAL_SCOPES,
    TextBlock,
    TextScope,
    read_observer_text_blocks,
)
from prenatalppkt.gestational_age import GestationalAge
from prenatalppkt.hpo import HpoParser
from prenatalppkt.measurements.fetal_ratios import ratio_findings
from prenatalppkt.pregnancy.readers import observer_exam_record


def _block_needs_recognition(block: TextBlock) -> bool:
    # A box a section parser already reads is left to that parser, unless
    # only its RTF copy is filled: the section parsers read plain_text only.
    # Maternal, paternal and family text is never a fetal finding.
    if not block.spec.mine or block.scope not in FETAL_SCOPES:
        return False
    return block.spec.section_parser is None or block.from_rtf


def _block_terms(blocks: list[TextBlock], hpo_cr) -> list[tuple[str, object]]:
    return [
        (block.label, term)
        for block in blocks
        if _block_needs_recognition(block)
        for term in hpo_cr.parse(block.text)
    ]


def _exam_ga(data: dict):
    try:
        return exam_ga_from_days(observer_exam_record(data).gestational_age_days)
    except ValueError:
        # No exam section, or no exam id: the exam age is not known.
        return None


def build_observer_phenopacket(
    data: dict,
    hpo_parser: HpoParser,
    created_at: Timestamp,
    *,
    accession_id: Optional[str] = None,
    termination_ga_by_fetus: Optional[Mapping[int, GestationalAge]] = None,
) -> list[pps2.Phenopacket]:
    """Build one Phenopacket per fetus from an Observer JSON dict.

    Args:
        data: Parsed Observer JSON dictionary.
        hpo_parser: Loaded HpoParser for the concept recognizer + resource version.
        created_at: Timestamp to stamp into each Phenopacket's MetaData.
        accession_id: Optional exam accession to use as the subject-id prefix.
        termination_ga_by_fetus: Optional fetus_number -> gestational age at
            which the pregnancy of that fetus was terminated. The export
            holds no such field, so the caller supplies it. Each fetus named
            here gets vitalStatus DECEASED, timeOfDeath at that age and
            causeOfDeath HP:0030449 Therapeutic abortion. No disease is
            added or changed.

    Returns:
        One Phenopacket per fetus in `data["fetuses"]`. A fetus whose
        extraction yielded no term bins (UNKNOWN scan type, or T1 with
        no parseable CRL/NT) produces a Phenopacket with no phenotypic
        features so the caller can decide whether to drop it.

    Raises:
        ValueError: If termination_ga_by_fetus names a fetus the exam does
            not have.
    """
    hpo_cr = hpo_parser.get_hpo_concept_recognizer()

    bins_by_fetus = observer.extract_all_fetuses(data)
    # Clinical impression (finalize.generalComment) is a single exam-level
    # sign-off note in the Observer schema - there is no per-fetus version
    # to read, so it is computed once and applied to every fetus below.
    impression = parse_clinical_impression(data, "observer_json", hpo_cr=hpo_cr)
    parse_estimated_fetal_weight(data, "observer_json")  # Plan 2 hook
    # TODO(@VarenyaJ): Measurement enrichment -
    # emitting Measurement is unblocked, but turning an abnormal reading
    # into a PhenotypicFeature needs a percentile/z-score threshold from
    # Ron/Michael/Peter, and TermBin only stores a binned PercentileRange
    # (not the raw percentile) while phenopackets' ReferenceRange expects
    # low/high in the same unit as the value (mm) - percentile-as-a-
    # ReferenceRange doesn't map cleanly yet either.

    hp_resource = hpo_resource(hpo_parser)
    impression_terms = impression.get("hpo_terms", [])
    # Ratios of two measurements of one fetus. An Observer export is one
    # exam, so the onset of each ratio finding is the exam's gestational age.
    exam_ga = _exam_ga(data)
    values_by_fetus = observer.measurement_values_by_fetus(data)
    terminations = check_termination_fetuses(termination_ga_by_fetus, bins_by_fetus)

    # Every other free-text box of the export. Exam-scope boxes go to every
    # fetus, the same as the report comment above. Fetus-scope boxes go to
    # their own fetus only. A consult letter comes split at its headings:
    # its fetal sections are exam scope, and its maternal, paternal and
    # family sections are never mined. Maternal-scope boxes (ovarian masses,
    # fibroids) describe the mother and are never fetal findings either;
    # read_observer_text_blocks returns all of them for a caller that needs
    # them.
    text_blocks = read_observer_text_blocks(data)
    exam_block_terms = _block_terms(
        [b for b in text_blocks if b.scope is TextScope.EXAM], hpo_cr
    )

    phenopackets: list[pps2.Phenopacket] = []
    for fetus_index, fetus_data in enumerate(data.get("fetuses", [])):
        fetus_number = fetus_data.get("fetus", {}).get("fetus_number", 1)
        term_bins = bins_by_fetus.get(fetus_number, [])
        # Anatomy (structured findings + free-text narrative) is stored per
        # fetus in the Observer schema, so it is read per fetus here too -
        # a twin exam's second fetus must not inherit the first fetus's
        # anatomy findings.
        anatomy = parse_fetal_anatomy(
            data, "observer_json", hpo_cr=hpo_cr, fetus_index=fetus_index
        )
        anatomy_terms = anatomy.get("hpo_terms", [])

        subject_ga = resolve_subject_ga(term_bins)
        features: list[pps2.PhenotypicFeature] = [
            biometry_feature(tb) for tb in term_bins
        ]
        features += ratio_features(
            ratio_findings(values_by_fetus.get(fetus_number, {}), exam_ga),
            exam_ga,
            hpo_parser.get_ontology(),
        )
        for term in impression_terms:
            features.append(
                narrative_feature(
                    term, f"Clinical impression: {term.hpo_label}", subject_ga
                )
            )
        for term in anatomy_terms:
            features.append(narrative_feature(term, "Fetal anatomy", subject_ga))
        # Text blocks come after the section parsers, so where a block
        # repeats a term they already found, dedup keeps their feature.
        fetus_block_terms = _block_terms(
            [b for b in text_blocks if b.fetus_index == fetus_index], hpo_cr
        )
        for label, term in exam_block_terms + fetus_block_terms:
            features.append(narrative_feature(term, label, subject_ga))
        features = dedup_by_hpo_id(features)

        pp = pps2.Phenopacket(
            id=phenopacket_id(accession_id, fetus_number),
            subject=pps2.Individual(
                id=subject_id(accession_id, fetus_number),
                time_at_last_encounter=gestational_age_element(subject_ga),
                vital_status=(
                    termination_vital_status(terminations[fetus_number])
                    if fetus_number in terminations
                    else None
                ),
            ),
            phenotypic_features=features,
            meta_data=pps2.MetaData(
                created=created_at,
                created_by="prenatalppkt",
                resources=[hp_resource],
                phenopacket_schema_version="2.0",
            ),
        )
        phenopackets.append(pp)

    return phenopackets
