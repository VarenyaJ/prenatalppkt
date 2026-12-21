"""ViewPoint HL7 -> Phenopacket v2 builder.

One ViewPoint HL7 message describes one exam with one or more fetuses.
This module stitches `extract_all_fetuses` output together with the
exam-level section parses (impression, anatomy) and the registered text
values of `etl.viewpoint_text_blocks`, and returns one `Phenopacket` per
fetus. The caller decides what to do with fetuses that
yielded no phenotypic features.

GA-resolution, feature-construction, dedup, and id-formatting helpers live
in `builders/_shared.py`, shared with the Observer builder.
"""

from __future__ import annotations

from typing import Mapping, Optional, Sequence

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
from prenatalppkt.etl.extractors import viewpoint_hl7
from prenatalppkt.etl.hl7_segments import iter_hl7_segments
from prenatalppkt.etl.sections import parse_clinical_impression, parse_fetal_anatomy
from prenatalppkt.etl.text_blocks import FETAL_SCOPES, TextScope
from prenatalppkt.etl.viewpoint_text_blocks import (
    ViewpointTextBlock,
    read_viewpoint_text,
)
from prenatalppkt.gestational_age import GestationalAge
from prenatalppkt.hpo import HpoParser
from prenatalppkt.measurements.fetal_ratios import ratio_findings
from prenatalppkt.pregnancy.readers import viewpoint_exam_records


def _block_needs_recognition(block: ViewpointTextBlock) -> bool:
    # A value a section parser already reads is left to that parser.
    # Maternal, paternal and family text is never a fetal finding.
    spec = block.spec
    return (
        spec is not None
        and spec.mine
        and spec.section_parser is None
        and block.scope in FETAL_SCOPES
    )


def _goes_to(block: ViewpointTextBlock, fetus_number: int, fetus_count: int) -> bool:
    """True when a mined text value belongs on this fetus."""
    if block.scope is TextScope.EXAM:
        return True
    if block.fetus_number is None:
        # A fetus-scope value without a Fetus<N> sub-id: placed only when
        # the exam has one fetus.
        return fetus_count == 1
    return block.fetus_number == fetus_number


def _block_terms(
    blocks: Sequence[ViewpointTextBlock], hpo_cr
) -> list[tuple[ViewpointTextBlock, list]]:
    return [
        (block, hpo_cr.parse(block.text))
        for block in blocks
        if _block_needs_recognition(block)
    ]


def _exams_for_ratios(
    data: str,
) -> list[tuple[Optional[GestationalAge], dict[int, dict[str, float]]]]:
    """(exam age, measurement values by fetus) for each message of the export.

    One HL7 message is one exam: a ratio uses two values of one message, and
    its onset is that message's gestational age.
    """
    # viewpoint_exam_records gives one record per message, in message order.
    indexes = sorted({segment.message_index for segment in iter_hl7_segments(data)})
    records = viewpoint_exam_records(data, source="viewpoint_hl7")
    ga_by_index = {
        index: exam_ga_from_days(record.gestational_age_days)
        for index, record in zip(indexes, records)
    }
    return [
        (ga_by_index.get(index), by_fetus)
        for index, by_fetus in sorted(
            viewpoint_hl7.measurement_values_by_exam(data).items()
        )
    ]


def build_viewpoint_phenopacket(
    data: str,
    hpo_parser: HpoParser,
    created_at: Timestamp,
    *,
    accession_id: Optional[str] = None,
    termination_ga_by_fetus: Optional[Mapping[int, GestationalAge]] = None,
) -> list[pps2.Phenopacket]:
    """Build one Phenopacket per fetus from a ViewPoint HL7 message string.

    Args:
        data: ViewPoint HL7 message content as string.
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
        One Phenopacket per fetus found in `data`. A fetus whose
        extraction yielded no term bins produces a Phenopacket with no
        phenotypic features so the caller can decide whether to drop it.

    Raises:
        ValueError: If termination_ga_by_fetus names a fetus the exam does
            not have.
    """
    hpo_cr = hpo_parser.get_hpo_concept_recognizer()

    bins_by_fetus = viewpoint_hl7.extract_all_fetuses(data)
    impression = parse_clinical_impression(data, "viewpoint_hl7", hpo_cr=hpo_cr)

    hp_resource = hpo_resource(hpo_parser)
    impression_terms = impression.get("hpo_terms", [])

    # Registered text values that no section parser reads (heart and other
    # Details fields, observation notes). Exam-scope values go to every
    # fetus, fetus-scope values to their own fetus. Maternal, paternal and
    # family values are never mined.
    block_terms = _block_terms(read_viewpoint_text(data).blocks, hpo_cr)
    terminations = check_termination_fetuses(termination_ga_by_fetus, bins_by_fetus)
    exams = _exams_for_ratios(data)
    ontology = hpo_parser.get_ontology()

    phenopackets: list[pps2.Phenopacket] = []
    for fetus_number, term_bins in bins_by_fetus.items():
        # Anatomy OBX segments carry the same "Fetus1"/"Fetus2" sub-id
        # biometry segments do, so each fetus reads only its own findings -
        # a twin exam's second fetus must not inherit the first fetus's.
        anatomy = parse_fetal_anatomy(
            data, "viewpoint_hl7", hpo_cr=hpo_cr, fetus_number=fetus_number
        )
        anatomy_terms = anatomy.get("hpo_terms", [])

        subject_ga = resolve_subject_ga(term_bins)
        features: list[pps2.PhenotypicFeature] = [
            biometry_feature(tb) for tb in term_bins
        ]
        for exam_ga, by_fetus in exams:
            findings = ratio_findings(by_fetus.get(fetus_number, {}), exam_ga)
            features += ratio_features(findings, exam_ga, ontology)
        for term in impression_terms:
            features.append(
                narrative_feature(
                    term, f"Clinical impression: {term.hpo_label}", subject_ga
                )
            )
        for term in anatomy_terms:
            features.append(narrative_feature(term, "Fetal anatomy", subject_ga))
        # Text values come after the section parsers, so where a value
        # repeats a term they already found, dedup keeps their feature.
        for block, terms in block_terms:
            if _goes_to(block, fetus_number, len(bins_by_fetus)):
                for term in terms:
                    features.append(narrative_feature(term, block.label, subject_ga))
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
