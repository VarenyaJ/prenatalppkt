"""Every free-text block an Observer 7 export can hold, and a reader for them.

An Observer report is a form. Most boxes hold numbers or pick-list choices,
but some hold text a person typed: the report comment, the sonographer's
note, a consult letter, each fetus's impression and anatomy comments, the
notes written during an amniocentesis or CVS, notes on a maternal ovarian
mass or fibroid, and more. `OBSERVER_TEXT_BLOCKS` lists each of those boxes
once, with:

- `path` - where the box sits (dotted keys, `[]` for every list item, `*`
  for every key of an object),
- `scope` - whose box it is: the whole exam, one fetus, or the mother,
- `kind` - free narrative, a pick-list phrase, a coded label, or the free
  entry behind an "Other" choice,
- `mine` - whether concept recognition should read it,
- `rtf_path` - for comment objects, the sibling that holds the RTF copy.

`read_observer_text_blocks` walks one export and returns a `TextBlock` for
every non-empty box, with its JSON Pointer (RFC 6901), fetus index and fetus
number (fetus scope only), scope and plain text.

Text handling:

- A bare `\\r` (the line break Observer writes) becomes `\\n`. Each `\\r`
  is replaced by one `\\n`, so the text keeps its length and an offset into
  `TextBlock.text` is the same offset into the export's value.
- A box whose `plain_text` is empty but whose RTF copy is set is read from
  the RTF (`rtf_to_text`), with `from_rtf=True` and the pointer on the RTF
  field. Offsets then index the converted text, not the RTF source.
- A value that is missing, not a string, or only whitespace is skipped.

Blocks in maternal scope describe the mother (consult letters, ovarian
masses, fibroids, gyn findings). Callers keep them apart from fetal findings.

A consult letter is split at its headings (`etl.consult_sections`) and gives
one block per section, each with the box's pointer, the section heading and
the section's offset in the box text:

- a fetal section ("Fetal findings reviewed:", "Findings:") is in exam
  scope: it is about the fetus, but no structure says which one;
- a maternal history section is in maternal scope;
- a father's history section is in paternal scope;
- a family history section is in family scope;
- a section under an unknown heading, or under no heading, is in maternal
  scope.

Blocks in maternal, paternal and family scope are never fetal findings. A
writer for a pregnancy-level record reads them by scope.
"""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass, field, replace
from typing import Iterator, Optional, Sequence, Union

from prenatalppkt.etl.consult_sections import ConsultTopic, split_consult
from prenatalppkt.etl.rtf import rtf_to_text


class TextScope(enum.Enum):
    """Whose box a text block is."""

    EXAM = "exam"
    FETUS = "fetus"
    MATERNAL = "maternal"
    PATERNAL = "paternal"
    FAMILY = "family"


#: Scopes whose text may become a fetal finding. Text in any other scope
#: describes the mother, the father or relatives.
FETAL_SCOPES = frozenset({TextScope.EXAM, TextScope.FETUS})

_TOPIC_SCOPE = {
    ConsultTopic.FETAL: TextScope.EXAM,
    ConsultTopic.MATERNAL: TextScope.MATERNAL,
    ConsultTopic.PATERNAL: TextScope.PATERNAL,
    ConsultTopic.FAMILY: TextScope.FAMILY,
}


class TextKind(enum.Enum):
    """What kind of text a box holds."""

    NARRATIVE = "narrative"
    PICKLIST = "picklist"
    CODED_LABEL = "coded_label"
    OTHER_ENTRY = "other_entry"


_LIST = object()
_ANY_KEY = object()
_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

PathStep = Union[str, object]


def _parse_path(path: str) -> tuple[PathStep, ...]:
    steps: list[PathStep] = []
    for part in path.split("."):
        is_list = part.endswith("[]")
        key = part[:-2] if is_list else part
        if key == "*":
            steps.append(_ANY_KEY)
        elif _KEY.match(key):
            steps.append(key)
        else:
            raise ValueError(f"malformed text block path {path!r}")
        if is_list:
            steps.append(_LIST)
    return tuple(steps)


@dataclass(frozen=True)
class TextBlockSpec:
    """One registered free-text box of an export."""

    block_id: str
    path: str
    scope: TextScope
    kind: TextKind
    label: str
    mine: bool
    rtf_path: Optional[str] = None
    # Name of the section parser that already reads this box for the
    # Observer builder, or None when the builder reads it from the block.
    section_parser: Optional[str] = None
    # True for a consult letter: the reader splits it at its headings and
    # gives each section its own scope. The spec's own scope must then be
    # maternal, the scope of text under no heading or an unknown one.
    split_sections: bool = False
    steps: tuple[PathStep, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        steps = _parse_path(self.path)
        if not isinstance(steps[-1], str):
            raise ValueError(f"text block path must end on a key: {self.path!r}")
        starts_in_fetus = steps[:2] == ("fetuses", _LIST)
        if (self.scope is TextScope.FETUS) != starts_in_fetus:
            raise ValueError(
                f"{self.block_id}: scope {self.scope.value} "
                f"does not fit path {self.path!r}"
            )
        if self.split_sections and self.scope is not TextScope.MATERNAL:
            raise ValueError(f"{self.block_id}: a split box must be maternal scope")
        if self.rtf_path is not None:
            rtf_steps = _parse_path(self.rtf_path)
            if rtf_steps[:-1] != steps[:-1] or not isinstance(rtf_steps[-1], str):
                raise ValueError(f"{self.block_id}: rtf_path must be a sibling of path")
        object.__setattr__(self, "steps", steps)


@dataclass(frozen=True)
class TextBlock:
    """One non-empty free-text box, or one section of a split box.

    For a section, `text` is a slice of the box text: it starts at `offset`,
    and `heading` is the section heading as written (None for text under no
    heading). For a whole box, `offset` is 0.
    """

    spec: TextBlockSpec
    pointer: str
    text: str
    fetus_index: Optional[int] = None
    fetus_number: Optional[int] = None
    from_rtf: bool = False
    heading: Optional[str] = None
    offset: int = 0
    section_scope: Optional[TextScope] = None

    @property
    def block_id(self) -> str:
        """The registry id of the box."""
        return self.spec.block_id

    @property
    def scope(self) -> TextScope:
        """Whose text this is: the section's scope, else the box's."""
        return self.section_scope or self.spec.scope

    @property
    def label(self) -> str:
        """The box's name, used as the feature description."""
        if self.heading:
            return f"{self.spec.label} ({self.heading})"
        return self.spec.label


def _comment(
    block_id: str,
    base: str,
    scope: TextScope,
    label: str,
    *,
    section_parser: Optional[str] = None,
    split_sections: bool = False,
) -> TextBlockSpec:
    """A `{plain_text, formatted_text}` comment object, RTF in the second."""
    return TextBlockSpec(
        block_id=block_id,
        path=f"{base}.plain_text",
        rtf_path=f"{base}.formatted_text",
        scope=scope,
        kind=TextKind.NARRATIVE,
        label=label,
        mine=True,
        section_parser=section_parser,
        split_sections=split_sections,
    )


_EXAM = TextScope.EXAM
_FETUS = TextScope.FETUS
_MATERNAL = TextScope.MATERNAL

#: Every free-text box of an Observer 7 export, in reading order.
OBSERVER_TEXT_BLOCKS: tuple[TextBlockSpec, ...] = (
    # Exam scope: the report as a whole.
    _comment(
        "general_comment",
        "finalize.generalComment",
        _EXAM,
        "Clinical impression",
        section_parser="parse_clinical_impression",
    ),
    _comment(
        "sonographer_comment",
        "finalize.sonographerComment",
        _EXAM,
        "Sonographer comment",
    ),
    TextBlockSpec(
        "exam_indication",
        "exam.examIcd10Indication[].description",
        _EXAM,
        TextKind.CODED_LABEL,
        "ICD-10 indication",
        mine=False,
    ),
    # Fetus scope: one fetus each.
    TextBlockSpec(
        "fetus_impression",
        "fetuses[].fetus.impression_text",
        _FETUS,
        TextKind.NARRATIVE,
        "Fetus impression",
        mine=True,
    ),
    TextBlockSpec(
        "fetus_anatomy_text",
        "fetuses[].fetus.anatomy_text",
        _FETUS,
        TextKind.NARRATIVE,
        "Fetal anatomy",
        mine=True,
        section_parser="parse_fetal_anatomy",
    ),
    TextBlockSpec(
        "fetus_echo_text",
        "fetuses[].fetus.echo_text",
        _FETUS,
        TextKind.NARRATIVE,
        "Fetal echo",
        mine=True,
    ),
    _comment(
        "anatomy_comments",
        "fetuses[].impression.anatomy_comments",
        _FETUS,
        "Anatomy comments",
    ),
    _comment(
        "echo_comments", "fetuses[].impression.echo_comments", _FETUS, "Echo comments"
    ),
    _comment(
        "fetus_general_comments",
        "fetuses[].impression.fetus_general_comments",
        _FETUS,
        "Fetus comments",
    ),
    TextBlockSpec(
        "anatomy_anomaly",
        "fetuses[].anatomy[].anomalies[].description",
        _FETUS,
        TextKind.PICKLIST,
        "Fetal anatomy",
        mine=True,
        section_parser="parse_fetal_anatomy",
    ),
    # A near-copy of the anatomy anomalies above, so it is not read twice.
    TextBlockSpec(
        "fetus_anomaly_summary",
        "fetuses[].impression.fetus_anomalies[].descr",
        _FETUS,
        TextKind.PICKLIST,
        "Fetus anomaly summary",
        mine=False,
    ),
    # Menu phrase per anatomy region; most sit on regions marked Unseen.
    TextBlockSpec(
        "anatomy_region_phrase",
        "fetuses[].anatomy[].main.main_txt",
        _FETUS,
        TextKind.PICKLIST,
        "Anatomy region phrase",
        mine=False,
    ),
    TextBlockSpec(
        "echo_anatomy_anomaly",
        "fetuses[].fetal_echo_anatomy[].anomalies[].description",
        _FETUS,
        TextKind.PICKLIST,
        "Fetal echo anatomy",
        mine=True,
    ),
    TextBlockSpec(
        "echo_anatomy_region_phrase",
        "fetuses[].fetal_echo_anatomy[].main.main_txt",
        _FETUS,
        TextKind.PICKLIST,
        "Echo anatomy region phrase",
        mine=False,
    ),
    _comment(
        "m_mode_echo_comment",
        "fetuses[].dm_echo.*.comment",
        _FETUS,
        "M-mode echo comment",
    ),
    TextBlockSpec(
        "fetal_pole_anomaly",
        "fetuses[].firsttrimester.fet_pole_anom_txt",
        _FETUS,
        TextKind.NARRATIVE,
        "Fetal pole anomaly",
        mine=True,
    ),
    _comment(
        "amniocentesis_comment",
        "fetuses[].amniocentesis.amniocentesis_comment",
        _FETUS,
        "Amniocentesis comment",
    ),
    _comment("cvs_comment", "fetuses[].fbscvs.cvs_comment", _FETUS, "CVS comment"),
    _comment(
        "fetal_reduction_comment",
        "fetuses[].otherprocs.fetal_reduction.comment",
        _FETUS,
        "Fetal reduction comment",
    ),
    _comment(
        "fetal_transfusion_comment",
        "fetuses[].otherprocs.fetal_transfusion.comment",
        _FETUS,
        "Fetal transfusion comment",
    ),
    TextBlockSpec(
        "amniocentesis_test_other",
        "fetuses[].amniocentesis.amnio_tests[].other_text",
        _FETUS,
        TextKind.OTHER_ENTRY,
        "Amniocentesis test (other)",
        mine=False,
    ),
    TextBlockSpec(
        "amniocentesis_type_other",
        "fetuses[].amniocentesis.amnio_types[].other_text",
        _FETUS,
        TextKind.OTHER_ENTRY,
        "Amniocentesis type (other)",
        mine=False,
    ),
    TextBlockSpec(
        "cvs_test_other",
        "fetuses[].fbscvs.cvs_tests[].other_text",
        _FETUS,
        TextKind.OTHER_ENTRY,
        "CVS test (other)",
        mine=False,
    ),
    TextBlockSpec(
        "fetal_blood_sampling_site_other",
        "fetuses[].fbscvs.fetal_blood_sampling.samp_site_txt",
        _FETUS,
        TextKind.OTHER_ENTRY,
        "Fetal blood sampling site (other)",
        mine=False,
    ),
    TextBlockSpec(
        "fetal_transfusion_type_other",
        "fetuses[].otherprocs.fetal_transfusion.type_text",
        _FETUS,
        TextKind.OTHER_ENTRY,
        "Fetal transfusion type (other)",
        mine=False,
    ),
    # Maternal scope: about the mother, never a fetal finding. The consult
    # letter is split at its headings; its fetal sections are exam scope.
    _comment("consult_note", "consult", _MATERNAL, "Consult note", split_sections=True),
    TextBlockSpec(
        "adnexal_mass_description",
        "adnexa.masses[].descr",
        _MATERNAL,
        TextKind.NARRATIVE,
        "Adnexal mass description",
        mine=True,
    ),
    TextBlockSpec(
        "fibroid_note",
        "uterus.fibroid[].general_note",
        _MATERNAL,
        TextKind.NARRATIVE,
        "Fibroid note",
        mine=True,
    ),
    TextBlockSpec(
        "uterine_anomaly",
        "uterus.uterus_anomalies[].description",
        _MATERNAL,
        TextKind.PICKLIST,
        "Uterine anomaly",
        mine=True,
    ),
    TextBlockSpec(
        "gyn_anomaly",
        "endomyocds.gyn_anomalies[].description",
        _MATERNAL,
        TextKind.PICKLIST,
        "Gynecologic anomaly",
        mine=True,
    ),
    TextBlockSpec(
        "endometrial_contents",
        "endomyocds.endo_contents[].description",
        _MATERNAL,
        TextKind.PICKLIST,
        "Endometrial contents",
        mine=False,
    ),
    TextBlockSpec(
        "endometrial_comment",
        "endomyocds.gyn_data.gen_comment",
        _MATERNAL,
        TextKind.NARRATIVE,
        "Endometrium comment",
        mine=True,
    ),
    TextBlockSpec(
        "endometrial_fluid_other",
        "endomyocds.gyn_data.cds_fld_other_txt",
        _MATERNAL,
        TextKind.OTHER_ENTRY,
        "Cul-de-sac fluid (other)",
        mine=False,
    ),
    TextBlockSpec(
        "endometrial_contents_other",
        "endomyocds.gyn_data.endo_cont_other_txt",
        _MATERNAL,
        TextKind.OTHER_ENTRY,
        "Endometrial contents (other)",
        mine=False,
    ),
    TextBlockSpec(
        "sonohysterography_fluid_other",
        "gyn_procedure.gyn_procedure.sonohystgrpy_fld_type_txt",
        _MATERNAL,
        TextKind.OTHER_ENTRY,
        "Sonohysterography fluid (other)",
        mine=False,
    ),
    TextBlockSpec(
        "sonohysterography_catheter_other",
        "gyn_procedure.gyn_procedure.sonohystgrpy_cath_type_txt",
        _MATERNAL,
        TextKind.OTHER_ENTRY,
        "Sonohysterography catheter (other)",
        mine=False,
    ),
)


def _pointer_token(token: Union[str, int]) -> str:
    return str(token).replace("~", "~0").replace("/", "~1")


def _walk(
    node: object, steps: Sequence[PathStep], trail: tuple[Union[str, int], ...]
) -> Iterator[tuple[tuple[Union[str, int], ...], dict]]:
    """Yield (trail, parent object) for every object the steps reach.

    The last step is not taken: the caller reads the last key (and the RTF
    sibling) from the parent object.
    """
    if not steps:
        if isinstance(node, dict):
            yield trail, node
        return
    step, rest = steps[0], steps[1:]
    if step is _LIST:
        if isinstance(node, list):
            for index, item in enumerate(node):
                yield from _walk(item, rest, trail + (index,))
    elif step is _ANY_KEY:
        if isinstance(node, dict):
            for key, value in node.items():
                yield from _walk(value, rest, trail + (key,))
    elif isinstance(node, dict) and step in node:
        yield from _walk(node[step], rest, trail + (step,))


def _non_empty(value: object) -> Optional[str]:
    if isinstance(value, str) and value.strip():
        return value
    return None


def _fetus_number(data: dict, fetus_index: int) -> Optional[int]:
    fetus = data["fetuses"][fetus_index].get("fetus")
    number = fetus.get("fetus_number") if isinstance(fetus, dict) else None
    return number if isinstance(number, int) else None


def _box_text(
    parent: dict, key: str, rtf_key: Optional[str]
) -> Optional[tuple[str, str, bool]]:
    """Return (text, key read, read from RTF) for one box, or None if empty."""
    plain = _non_empty(parent.get(key))
    if plain is not None:
        return plain.replace("\r", "\n"), key, False
    rtf = _non_empty(parent.get(rtf_key)) if rtf_key else None
    if rtf is None:
        return None
    text = rtf_to_text(rtf).replace("\r", "\n").strip()
    return (text, rtf_key, True) if text else None


def _sections(block: TextBlock) -> list[TextBlock]:
    """Split one consult box into one block per section."""
    return [
        replace(
            block,
            text=section.text,
            heading=section.heading,
            offset=section.start,
            section_scope=_TOPIC_SCOPE[section.topic],
        )
        for section in split_consult(block.text)
    ]


def read_observer_text_blocks(
    data: dict, registry: Sequence[TextBlockSpec] = OBSERVER_TEXT_BLOCKS
) -> list[TextBlock]:
    """Return every non-empty registered free-text block of one export.

    Blocks come in registry order, and in export order within one entry. A
    box with `split_sections` gives one block per section, in letter order.
    """
    blocks: list[TextBlock] = []
    for spec in registry:
        key = spec.steps[-1]
        rtf_key = spec.rtf_path.rsplit(".", 1)[-1] if spec.rtf_path else None
        for trail, parent in _walk(data, spec.steps[:-1], ()):
            read = _box_text(parent, key, rtf_key)
            if read is None:
                continue
            text, used_key, from_rtf = read
            pointer = "".join(f"/{_pointer_token(t)}" for t in trail + (used_key,))
            fetus_index = trail[1] if spec.scope is TextScope.FETUS else None
            block = TextBlock(
                spec=spec,
                pointer=pointer,
                text=text,
                fetus_index=fetus_index,
                fetus_number=(
                    _fetus_number(data, fetus_index)
                    if fetus_index is not None
                    else None
                ),
                from_rtf=from_rtf,
            )
            blocks.extend(_sections(block) if spec.split_sections else [block])
    return blocks
