"""Builders that also report, and on request mine, text no parser reads.

`build_observer_phenopacket_with_discovery` runs the Observer builder, then
looks for typed text at paths the text registry does not cover
(`etl.text_discovery`). `build_viewpoint_phenopacket_with_text` runs the
ViewPoint builder, which already mines the registered ViewPoint text values,
then reports every ViewPoint text value (`etl.viewpoint_text_blocks`),
registered or not.

Unregistered text is only reported unless `DiscoveryConfig.mine_unregistered`
is set. When it is set, the placement rules are:

- fetus scope: that fetus only;
- exam scope: the fetus of a single-fetus exam; in a multiple-fetus exam the
  text is not placed, since no rule says which fetus it is about;
- maternal, paternal and family scope: never mined.

Each mined term becomes a feature with the box's label (or
`Unregistered text (<path or identifier>)`) as its description and the
fetus's gestational age as its onset. Features found earlier by the plain
builder win when the same term repeats.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import phenopackets.schema.v2 as pps2
from google.protobuf.timestamp_pb2 import Timestamp

from prenatalppkt.builders._shared import dedup_by_hpo_id
from prenatalppkt.builders.observer_phenopacket import build_observer_phenopacket
from prenatalppkt.builders.viewpoint_phenopacket import build_viewpoint_phenopacket
from prenatalppkt.etl.extractors import viewpoint_hl7
from prenatalppkt.etl.text_blocks import FETAL_SCOPES, TextScope
from prenatalppkt.etl.text_discovery import (
    DEFAULT_DISCOVERY_CONFIG,
    DiscoveryConfig,
    UnregisteredText,
    discover_observer_text,
)
from prenatalppkt.etl.viewpoint_text_blocks import (
    ViewpointTextReport,
    read_viewpoint_text,
)
from prenatalppkt.hpo import HpoParser


@dataclass(frozen=True)
class MinedText:
    """Where one mined text went and which terms it gave."""

    source: str
    fetus_numbers: tuple[int, ...]
    hpo_ids: tuple[str, ...]


@dataclass(frozen=True)
class UnplacedText:
    """Text that was not mined, and why. Holds no text."""

    source: str
    reason: str


@dataclass
class TextBuild:
    """Phenopackets plus what happened to the text around them."""

    phenopackets: list[pps2.Phenopacket]
    mined: list[MinedText] = field(default_factory=list)
    unplaced: list[UnplacedText] = field(default_factory=list)
    observer_unregistered: list[UnregisteredText] = field(default_factory=list)
    viewpoint_text: Optional[ViewpointTextReport] = None


def _target_fetuses(
    scope: TextScope, fetus_number: Optional[int], fetus_numbers: list[int]
) -> tuple[list[int], str]:
    """Return the fetuses a text goes to, or none and the reason."""
    if scope not in FETAL_SCOPES:
        return [], f"{scope.value} scope is never mined"
    if scope is TextScope.FETUS:
        if fetus_number is None:
            if len(fetus_numbers) == 1:
                return list(fetus_numbers), ""
            return [], "fetus value without a fetus number in a multiple-fetus exam"
        if fetus_number in fetus_numbers:
            return [fetus_number], ""
        return [], "fetus not in the exam"
    if len(fetus_numbers) == 1:
        return list(fetus_numbers), ""
    return [], "no fetus named in a multiple-fetus exam"


def _add_terms(pp: pps2.Phenopacket, terms, description: str) -> None:
    onset = pp.subject.time_at_last_encounter
    for term in terms:
        feature = pps2.PhenotypicFeature(
            type=pps2.OntologyClass(id=term.hpo_id, label=term.hpo_label),
            excluded=term.excluded,
            description=description,
        )
        if pp.subject.HasField("time_at_last_encounter"):
            feature.onset.CopyFrom(onset)
        pp.phenotypic_features.append(feature)
    kept = dedup_by_hpo_id(list(pp.phenotypic_features))
    del pp.phenotypic_features[:]
    pp.phenotypic_features.extend(kept)


def _mine(
    build: TextBuild,
    by_fetus: dict[int, pps2.Phenopacket],
    hpo_cr,
    *,
    source: str,
    text: str,
    description: str,
    scope: TextScope,
    fetus_number: Optional[int],
) -> None:
    targets, reason = _target_fetuses(scope, fetus_number, list(by_fetus))
    if not targets:
        build.unplaced.append(UnplacedText(source, reason))
        return
    terms = hpo_cr.parse(text)
    for number in targets:
        _add_terms(by_fetus[number], terms, description)
    build.mined.append(
        MinedText(source, tuple(targets), tuple(t.hpo_id for t in terms))
    )


def build_observer_phenopacket_with_discovery(
    data: dict,
    hpo_parser: HpoParser,
    created_at: Timestamp,
    *,
    accession_id: Optional[str] = None,
    config: DiscoveryConfig = DEFAULT_DISCOVERY_CONFIG,
) -> TextBuild:
    """Build the Observer Phenopackets and report unregistered text.

    With the default config the Phenopackets equal those of
    `build_observer_phenopacket`.
    """
    phenopackets = build_observer_phenopacket(
        data, hpo_parser, created_at, accession_id=accession_id
    )
    found = discover_observer_text(data, config=config)
    build = TextBuild(phenopackets=phenopackets, observer_unregistered=found)
    if not config.mine_unregistered or not found:
        return build
    # The builder makes one Phenopacket per entry of `fetuses`, in order, so
    # a fetus index is a position in that list. Index + 1 keys the map.
    by_fetus = {index + 1: pp for index, pp in enumerate(phenopackets)}
    hpo_cr = hpo_parser.get_hpo_concept_recognizer()
    for hit in found:
        _mine(
            build,
            by_fetus,
            hpo_cr,
            source=hit.pointer,
            text=hit.text,
            description=f"Unregistered text ({hit.path})",
            scope=hit.scope,
            fetus_number=None if hit.fetus_index is None else hit.fetus_index + 1,
        )
    return build


def build_viewpoint_phenopacket_with_text(
    data: str,
    hpo_parser: HpoParser,
    created_at: Timestamp,
    *,
    accession_id: Optional[str] = None,
    config: DiscoveryConfig = DEFAULT_DISCOVERY_CONFIG,
) -> TextBuild:
    """Build the ViewPoint Phenopackets and read every text value.

    `build_viewpoint_phenopacket` already mines the registered text values.
    Values at unknown identifiers are reported, and mined only when
    `config.mine_unregistered` is set. With the default config the
    Phenopackets equal those of `build_viewpoint_phenopacket`.
    """
    phenopackets = build_viewpoint_phenopacket(
        data, hpo_parser, created_at, accession_id=accession_id
    )
    report = read_viewpoint_text(data, config=config)
    build = TextBuild(phenopackets=phenopackets, viewpoint_text=report)
    # The builder makes one Phenopacket per fetus of extract_all_fetuses,
    # in that order.
    fetus_numbers = list(viewpoint_hl7.extract_all_fetuses(data))
    by_fetus = dict(zip(fetus_numbers, phenopackets))
    hpo_cr = hpo_parser.get_hpo_concept_recognizer()
    if config.mine_unregistered:
        for block in report.unregistered:
            _mine(
                build,
                by_fetus,
                hpo_cr,
                source=f"{block.identifier} ({block.location})",
                text=block.text,
                description=f"Unregistered text ({block.identifier})",
                scope=block.scope,
                fetus_number=block.fetus_number,
            )
    return build
