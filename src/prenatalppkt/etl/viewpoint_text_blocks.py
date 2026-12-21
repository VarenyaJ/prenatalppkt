"""Every free-text value of a ViewPoint HL7 export, registered or not.

A ViewPoint discrete export sends each value as an OBX segment. Typed text
comes in three ways:

- OBX with value type `TX` (text) or `FT` (formatted text): always text.
- OBX with value type `ST` (string): a short menu answer ("normal",
  "Hadlock") or a typed sentence, told apart by the shape of the value.
- NTE segments: notes that follow an OBX (about that observation), an OBR or
  ORC (about the order) or a PID (about the patient).

`VIEWPOINT_TEXT_BLOCKS` lists the OBX-3 identifiers known to hold text, as
glob patterns (`*` = any characters), with a scope, a kind and a `mine`
flag, the same way `etl.text_blocks` does for Observer. NTE notes use the
identifier `NTE:<parent>`, where the parent is the OBX-3 identifier of the
observation they follow, or the segment id (`OBR`, `ORC`, `PID`).

`read_viewpoint_text` returns:

- `blocks`: every non-empty value at a registered identifier,
- `unregistered`: every `TX`/`FT` value, every text-shaped `ST` value and
  every note at an identifier the registry does not know, and
- `unknown_identifiers`: those identifiers with their value type and count,
  so a new ViewPoint version's new fields are seen, not lost.

Scope: a registered maternal, paternal or family entry keeps its scope, so
text about the mother, the father or relatives never becomes fetal. A note
that follows such an entry takes the same scope. Otherwise an OBX-4 sub-id
`Fetus<N>` puts the value on fetus N, and without one the registry scope
applies (exam or fetus). A note takes the fetus of the OBX it follows.

Text handling: `ST` keeps its first component, `CE`/`CWE` their text
component. Repetitions (`~`) become line breaks. HL7 escapes are decoded
(`\\F\\`, `\\S\\`, `\\T\\`, `\\R\\`, `\\E\\`, `\\Xhh\\`), `\\.br\\` and
`\\.sp\\` become line breaks, and other formatting commands are dropped.
Offsets in `text` therefore index the decoded text, not the HL7 line.

Identity fields (names, address, phone, record numbers, logins) are never
returned. Exports carry patient data, so `report_row()` leaves the text out.
"""

from __future__ import annotations

import fnmatch
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Optional, Sequence

from prenatalppkt.etl.hl7_rows import Hl7Encoding, Hl7Row, read_hl7_rows
from prenatalppkt.etl.hl7_segments import iter_hl7_segments
from prenatalppkt.etl.text_blocks import FETAL_SCOPES, TextKind, TextScope
from prenatalppkt.etl.text_discovery import (
    DEFAULT_DISCOVERY_CONFIG,
    DiscoveryConfig,
    text_shape,
)


@dataclass(frozen=True)
class ViewpointTextSpec:
    """One registered free-text identifier family of a ViewPoint export.

    Attributes:
        block_id: Stable id of the entry.
        identifiers: OBX-3 identifier glob patterns, or `NTE:<parent>`
            patterns for notes.
        scope: Scope when OBX-4 names no fetus. A maternal, paternal or
            family scope applies even when OBX-4 names one.
        kind: What the value holds.
        label: The box's name, used as the feature description.
        mine: Whether concept recognition should read it.
        section_parser: The section parser that already reads it for the
            ViewPoint builder, or None.
    """

    block_id: str
    identifiers: tuple[str, ...]
    scope: TextScope
    kind: TextKind
    label: str
    mine: bool
    section_parser: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.identifiers or not all(self.identifiers):
            raise ValueError(f"{self.block_id}: identifiers must not be empty")

    def matches(self, identifier: str) -> bool:
        """True when the identifier fits one of this entry's patterns."""
        return any(fnmatch.fnmatchcase(identifier, p) for p in self.identifiers)


_EXAM = TextScope.EXAM
_FETUS = TextScope.FETUS
_MATERNAL = TextScope.MATERNAL
_FAMILY = TextScope.FAMILY
_IMPRESSION_PARSER = "parse_clinical_impression"
_ANATOMY_PARSER = "parse_fetal_anatomy"

#: Every known free-text identifier of a ViewPoint 6 export. First match wins.
VIEWPOINT_TEXT_BLOCKS: tuple[ViewpointTextSpec, ...] = (
    # Read by parse_clinical_impression: any OBX-3 holding these words.
    ViewpointTextSpec(
        "impression",
        ("*Impression*", "*Interpretation*"),
        _EXAM,
        TextKind.NARRATIVE,
        "Clinical impression",
        mine=True,
        section_parser=_IMPRESSION_PARSER,
    ),
    ViewpointTextSpec(
        "relevant_clinical_info",
        ("*RelevantClinicalInfo*",),
        _EXAM,
        TextKind.NARRATIVE,
        "Relevant clinical information",
        mine=True,
        section_parser=_IMPRESSION_PARSER,
    ),
    # Why the exam was ordered: a reason, not a finding.
    ViewpointTextSpec(
        "exam_indication",
        ("ExamAddData.ExamIndication", "RequestedProcedure.Indication"),
        _EXAM,
        TextKind.NARRATIVE,
        "Exam indication",
        mine=False,
    ),
    ViewpointTextSpec(
        "order_diagnosis",
        ("RequestedProcedure.Diagnosis",),
        _EXAM,
        TextKind.NARRATIVE,
        "Order diagnosis",
        mine=False,
    ),
    ViewpointTextSpec(
        "order_comment",
        (
            "RequestedProcedure.PlacerComment",
            "RequestedProcedure.AdditionalInformation",
        ),
        _EXAM,
        TextKind.OTHER_ENTRY,
        "Order comment",
        mine=False,
    ),
    ViewpointTextSpec(
        "coded_diagnosis",
        ("CodingDiagnosis.Description", "ExamCodingIndication.Indication"),
        _EXAM,
        TextKind.CODED_LABEL,
        "Coded diagnosis or indication",
        mine=False,
    ),
    ViewpointTextSpec(
        "warning_message",
        ("WarningMessage", "*.WarningMessage"),
        _EXAM,
        TextKind.OTHER_ENTRY,
        "Warning message",
        mine=False,
    ),
    # Family history describes relatives, never the fetus.
    ViewpointTextSpec(
        "family_history_details",
        ("PatientFamilyHistory.*",),
        _FAMILY,
        TextKind.NARRATIVE,
        "Family history details",
        mine=False,
    ),
    # The four Details fields parse_fetal_anatomy reads.
    ViewpointTextSpec(
        "anatomy_details_parsed",
        (
            "*.CerebellumDetails",
            "*.LateralVentricleLDetails",
            "*.LateralVentricleRDetails",
            "*.ThoracicDescAortaDetails",
        ),
        _FETUS,
        TextKind.PICKLIST,
        "Fetal anatomy",
        mine=True,
        section_parser=_ANATOMY_PARSER,
    ),
    # Summary text ViewPoint renders from the structured fields.
    ViewpointTextSpec(
        "rendered_summary",
        ("*.VP_*Details_Mask",),
        _FETUS,
        TextKind.NARRATIVE,
        "Rendered summary",
        mine=False,
    ),
    ViewpointTextSpec(
        "echo_details",
        ("HeartFetus.*Details", "FetalEchocardiography.*Details"),
        _FETUS,
        TextKind.PICKLIST,
        "Fetal echo details",
        mine=True,
    ),
    ViewpointTextSpec(
        "anatomy_details",
        ("*Fetus.*Details",),
        _FETUS,
        TextKind.PICKLIST,
        "Fetal anatomy details",
        mine=True,
    ),
    # Notes. Order and patient notes are kept apart from fetal findings.
    ViewpointTextSpec(
        "order_note",
        ("NTE:OBR", "NTE:ORC"),
        _EXAM,
        TextKind.NARRATIVE,
        "Order note",
        mine=False,
    ),
    ViewpointTextSpec(
        "patient_note",
        ("NTE:PID", "NTE:PV1"),
        _MATERNAL,
        TextKind.NARRATIVE,
        "Patient note",
        mine=False,
    ),
    ViewpointTextSpec(
        "observation_note",
        ("NTE:*.*",),
        _EXAM,
        TextKind.NARRATIVE,
        "Observation note",
        mine=True,
    ),
)

#: ST identifiers whose values are generated or chosen from a menu, even
#: when they are long ("based on the LMP, selected on ...").
VIEWPOINT_STRUCTURED_IDENTIFIERS: tuple[str, ...] = (
    "Exam.*",
    "EpisodeHistory.AgreedDatingString",
    "EpisodeHistory.MenstrualCycle",
    "EpisodeHistory.TypeOfGestation",
    "ExamAddData.ExamState",
    "ExamOBDating.MethodOfDating*",
    "ExamStateHistory.*",
    "ImagingParameters.*",
    "MaternalScreeningTests.Print",
    "RequestedProcedure.OrderingFacility",
    "RequestedProcedure.PregnantActualHISValue",
    "RequestedProcedure.Priority",
    "RequestedProcedure.RequestedProcedureCode",
    "RequestedProcedure.RequestedProcedureName",
    "UmbilicalCordFetus.CordVessels",
    "*.VP_*_Author",
)

#: Identity fields: never returned, never mined.
VIEWPOINT_IDENTITY_IDENTIFIERS: tuple[str, ...] = (
    "PatientHistory.*",
    "Exam.AccessNumber",
    "RequestedProcedure.PlacerContact*",
    "RequestedProcedure.PlacerOrderNumber",
    "RequestedProcedure.RequestedProcedureID",
    "*UserLoginName",
    "*StationName",
    "*Physician*",
    "*Referring*",
    "*FirstName",
    "*LastName",
    "*Surname",
    "*Address*",
    "*Phone*",
    "*BirthDate*",
    "*DateOfBirth*",
    "*NationalInsuranceNumber*",
    "*Email*",
)

_TEXT_VALUE_TYPES = frozenset({"TX", "FT"})
_CODED_VALUE_TYPES = frozenset({"CE", "CWE", "CNE"})


def _matches_any(identifier: str, patterns: Sequence[str]) -> bool:
    return any(fnmatch.fnmatchcase(identifier, p) for p in patterns)


def is_identity_identifier(identifier: str) -> bool:
    """True for a name, address, phone, record-number or login identifier."""
    if identifier.startswith("NTE:"):
        identifier = identifier[4:]
    return _matches_any(identifier, VIEWPOINT_IDENTITY_IDENTIFIERS)


def _unescape(text: str, encoding: Hl7Encoding) -> str:
    """Decode HL7 escape sequences and formatting commands."""
    esc = re.escape(encoding.escape)
    pattern = re.compile(f"{esc}([^{esc}]*){esc}")
    simple = {
        "F": encoding.field,
        "S": encoding.component,
        "T": encoding.subcomponent,
        "R": encoding.repetition,
        "E": encoding.escape,
        "H": "",
        "N": "",
    }

    def replace(match: re.Match) -> str:
        body = match.group(1)
        if body in simple:
            return simple[body]
        if body == ".br" or body.startswith(".sp"):
            return "\n"
        if body.startswith("X") and re.fullmatch(r"X(?:[0-9A-Fa-f]{2})+", body):
            return bytes.fromhex(body[1:]).decode("latin-1")
        # Other formatting commands (.in, .ti, .ce, .fi, .nf, .sk) and
        # locally defined escapes (Z...) carry no text.
        return ""

    return pattern.sub(replace, text)


def decode_hl7_text(value: str, value_type: str, encoding: Hl7Encoding) -> str:
    """Return the readable text of an OBX-5 or NTE-3 value.

    >>> decode_hl7_text("Line one\\\\.br\\\\Line two", "FT", Hl7Encoding())
    'Line one\\nLine two'
    >>> decode_hl7_text("A~B", "TX", Hl7Encoding())
    'A\\nB'
    >>> decode_hl7_text("Q21.0^Ventricular septal defect^I10", "CE", Hl7Encoding())
    'Ventricular septal defect'
    """
    lines = []
    for repetition in value.split(encoding.repetition):
        components = repetition.split(encoding.component)
        if value_type in _CODED_VALUE_TYPES:
            part = components[1] if len(components) > 1 and components[1] else ""
            part = part or components[0]
        elif value_type in _TEXT_VALUE_TYPES:
            part = encoding.component.join(components)
        else:
            part = components[0]
        lines.append(_unescape(part, encoding))
    return "\n".join(lines).strip()


@dataclass(frozen=True)
class ViewpointTextBlock:
    """One non-empty text value of a ViewPoint export.

    Attributes:
        spec: Its registry entry, or None when unregistered.
        identifier: OBX-3 first component, or `NTE:<parent>` for a note.
        segment: `OBX` or `NTE`.
        value_type: OBX-2 (`FT` for a note).
        scope: Fetus when OBX-4 names one, else the registry scope (exam for
            an unregistered value).
        fetus_number: N of an OBX-4 `Fetus<N>`, else None.
        message_index: 1-based message of the export.
        line_number: 1-based line of the segment in the export.
        reasons: Shape features that flagged an unregistered `ST` value, or
            `("text_type",)` / `("note",)`. Empty for registered values.
        text: Decoded text. Hidden from `repr`.
    """

    spec: Optional[ViewpointTextSpec]
    identifier: str
    segment: str
    value_type: str
    scope: TextScope
    fetus_number: Optional[int]
    message_index: int
    line_number: int
    reasons: tuple = ()
    text: str = field(default="", repr=False, compare=False)

    @property
    def registered(self) -> bool:
        """True when a registry entry covers this value."""
        return self.spec is not None

    @property
    def label(self) -> str:
        """The registry label, or the identifier when unregistered."""
        return self.spec.label if self.spec else self.identifier

    @property
    def location(self) -> str:
        """Where the value sits: message, line and HL7 field."""
        field_name = "NTE-3" if self.segment == "NTE" else "OBX-5"
        return f"message {self.message_index}, line {self.line_number}, {field_name}"

    def report_row(self) -> dict:
        """A report line for this value, without the text."""
        return {
            "identifier": self.identifier,
            "block_id": self.spec.block_id if self.spec else "",
            "segment": self.segment,
            "value_type": self.value_type,
            "scope": self.scope.value,
            "fetus_number": self.fetus_number,
            "location": self.location,
            "length": len(self.text),
            "reasons": ",".join(self.reasons),
        }


@dataclass(frozen=True)
class UnknownIdentifier:
    """An identifier that held unregistered text, with its count."""

    identifier: str
    segment: str
    value_type: str
    count: int


@dataclass(frozen=True)
class ViewpointTextReport:
    """The text values of one ViewPoint export."""

    blocks: tuple[ViewpointTextBlock, ...]
    unregistered: tuple[ViewpointTextBlock, ...]
    unknown_identifiers: tuple[UnknownIdentifier, ...]


def _spec_for(
    identifier: str, registry: Sequence[ViewpointTextSpec]
) -> Optional[ViewpointTextSpec]:
    for spec in registry:
        if spec.matches(identifier):
            return spec
    return None


@dataclass(frozen=True)
class _Value:
    identifier: str
    segment: str
    value_type: str
    raw: str
    fetus_number: Optional[int]
    message_index: int
    line_number: int
    encoding: Hl7Encoding


def _note_values(text: str, rows_by_line: dict[int, Hl7Row]) -> list[_Value]:
    """Read every NTE segment with the segment it follows."""
    values: list[_Value] = []
    parent_id, parent_fetus = "", None
    for segment in iter_hl7_segments(text):
        if segment.segment_id == "NTE":
            values.append(
                _Value(
                    identifier=f"NTE:{parent_id}",
                    segment="NTE",
                    value_type="FT",
                    raw=segment.field(3),
                    fetus_number=parent_fetus,
                    message_index=segment.message_index,
                    line_number=segment.line_number,
                    encoding=segment.encoding,
                )
            )
        elif segment.line_number in rows_by_line:
            row = rows_by_line[segment.line_number]
            parent_id, parent_fetus = row.observation_id, row.fetus_number
        else:
            parent_id, parent_fetus = segment.segment_id, None
    return values


def _obx_values(rows: Sequence[Hl7Row]) -> list[_Value]:
    return [
        _Value(
            identifier=row.observation_id,
            segment="OBX",
            value_type=row.value_type,
            raw=row.value,
            fetus_number=row.fetus_number,
            message_index=row.message_index,
            line_number=row.line_number,
            encoding=row.encoding,
        )
        for row in rows
    ]


def _unregistered_reasons(
    value: _Value, text: str, config: DiscoveryConfig
) -> tuple[str, ...]:
    if value.segment == "NTE":
        return ("note",)
    if value.value_type in _TEXT_VALUE_TYPES:
        return ("text_type",)
    if value.value_type == "ST":
        return text_shape(text).reasons(config)
    return ()


def _value_scope(
    value: _Value,
    spec: Optional[ViewpointTextSpec],
    registry: Sequence[ViewpointTextSpec],
) -> TextScope:
    """Return the scope of one value (see the module docstring)."""
    owners = [spec]
    if value.segment == "NTE":
        owners.append(_spec_for(value.identifier.removeprefix("NTE:"), registry))
    for owner in owners:
        if owner is not None and owner.scope not in FETAL_SCOPES:
            return owner.scope
    if value.fetus_number is not None:
        return TextScope.FETUS
    return spec.scope if spec else TextScope.EXAM


def read_viewpoint_text(
    hl7: str,
    registry: Sequence[ViewpointTextSpec] = VIEWPOINT_TEXT_BLOCKS,
    config: DiscoveryConfig = DEFAULT_DISCOVERY_CONFIG,
) -> ViewpointTextReport:
    """Collect every text value of a ViewPoint HL7 export.

    Values come in export order. Raises `Hl7ParseError` for a malformed
    export, the same as `read_hl7_rows`.
    """
    rows = read_hl7_rows(hl7)
    values = _obx_values(rows) + _note_values(hl7, {r.line_number: r for r in rows})
    values.sort(key=lambda v: v.line_number)

    blocks: list[ViewpointTextBlock] = []
    unregistered: list[ViewpointTextBlock] = []
    for value in values:
        if not value.raw.strip() or is_identity_identifier(value.identifier):
            continue
        spec = _spec_for(value.identifier, registry)
        if spec is None and value.segment == "OBX":
            if value.value_type not in _TEXT_VALUE_TYPES | {"ST"}:
                continue
            if _matches_any(value.identifier, VIEWPOINT_STRUCTURED_IDENTIFIERS):
                continue
        text = decode_hl7_text(value.raw, value.value_type, value.encoding)
        if not text:
            continue
        reasons = () if spec else _unregistered_reasons(value, text, config)
        if spec is None and not reasons:
            continue
        block = ViewpointTextBlock(
            spec=spec,
            identifier=value.identifier,
            segment=value.segment,
            value_type=value.value_type,
            scope=_value_scope(value, spec, registry),
            fetus_number=value.fetus_number,
            message_index=value.message_index,
            line_number=value.line_number,
            reasons=reasons,
            text=text,
        )
        (blocks if spec else unregistered).append(block)

    counts = Counter((b.identifier, b.segment, b.value_type) for b in unregistered)
    unknown = tuple(
        UnknownIdentifier(identifier, segment, value_type, count)
        for (identifier, segment, value_type), count in sorted(counts.items())
    )
    return ViewpointTextReport(tuple(blocks), tuple(unregistered), unknown)
