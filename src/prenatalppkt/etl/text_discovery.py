"""Find typed text in an Observer export that no registry entry covers.

`etl.text_blocks` lists every free-text box known today. A later Observer
version, or another site's setup, can add a box that is not on that list.
Without this pass such a box is dropped without a trace. This module walks
the whole export, schema-free, and returns every string that:

- is not at a registered path (`OBSERVER_TEXT_BLOCKS`, plain or RTF copy),
- is not at a known structured path (menu choices, labels, codes),
- is not an identity field (names, birth dates, record numbers), and
- looks like typed text by its shape: RTF, a line break, a list marker, a
  sentence, or enough words and characters.

Each hit is an `UnregisteredText` with the collapsed path, a JSON Pointer
(RFC 6901), a scope guess (fetus when under `fetuses[]`, maternal when under
a maternal section, else exam) and the shape features that flagged it. Its
`report_row()` leaves the text out, so a report can list new boxes without
copying patient text.

The text itself is kept on the object (hidden from `repr`) so a caller can
mine it when `DiscoveryConfig.mine_unregistered` is set. That switch is off
by default: an unknown exam-level box in a twin exam cannot be placed on the
right fetus, and an unknown box may hold maternal or family history.

The shape test (`text_shape`) is shared with the ViewPoint text reader.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterator, Optional, Sequence, Union

from prenatalppkt.etl.rtf import is_rtf, rtf_to_text
from prenatalppkt.etl.text_blocks import OBSERVER_TEXT_BLOCKS, TextBlockSpec, TextScope


@dataclass(frozen=True)
class DiscoveryConfig:
    """Settings for the search for unregistered text.

    Attributes:
        mine_unregistered: Send unregistered text to concept recognition.
            Off by default; the text is only reported.
        min_length: Fewest characters for a one-line string without sentence
            punctuation to count as text.
        min_words: Fewest words for such a string to count as text.
    """

    mine_unregistered: bool = False
    min_length: int = 20
    min_words: int = 3


DEFAULT_DISCOVERY_CONFIG = DiscoveryConfig()


@dataclass(frozen=True)
class TextShape:
    """Shape features of one string. Holds no part of the string."""

    length: int
    words: int
    lines: int
    is_rtf: bool
    has_sentence: bool
    has_list_marker: bool
    has_heading: bool

    def reasons(self, config: DiscoveryConfig = DEFAULT_DISCOVERY_CONFIG) -> tuple:
        """The features that make the string look like typed text."""
        found = []
        if self.is_rtf:
            found.append("rtf")
        if self.lines > 1:
            found.append("line_break")
        if self.has_list_marker:
            found.append("list_marker")
        if self.has_heading:
            found.append("heading")
        if self.has_sentence and self.words >= 2:
            found.append("sentence")
        if self.words >= config.min_words and self.length >= config.min_length:
            found.append("long_phrase")
        return tuple(found)


_SENTENCE_END = re.compile(r"[a-z)\]][.!?](?:\s|$)", re.IGNORECASE)
_LIST_MARKER = re.compile(r"(?:^|\n)\s*(?:\d{1,2}[.)]|[-*•])\s+\S")
_HEADING = re.compile(r"(?:^|\n)\s*[A-Z][A-Za-z /]{2,40}:(?:\s|$)")
_LINE_BREAK = re.compile(r"\r\n|\r|\n")


def text_shape(value: str) -> TextShape:
    """Measure the shape of a string. RTF is measured after conversion."""
    rtf = is_rtf(value)
    text = rtf_to_text(value) if rtf else value
    text = _LINE_BREAK.sub("\n", text).strip()
    return TextShape(
        length=len(text),
        words=len(text.split()),
        lines=len([line for line in text.split("\n") if line.strip()]),
        is_rtf=rtf,
        has_sentence=bool(_SENTENCE_END.search(text)),
        has_list_marker=bool(_LIST_MARKER.search(text)),
        has_heading=bool(_HEADING.search(text)),
    )


def looks_like_free_text(
    value: str, config: DiscoveryConfig = DEFAULT_DISCOVERY_CONFIG
) -> bool:
    """True when a string's shape says a person typed it.

    >>> looks_like_free_text("Echogenic bowel seen. Follow-up in 4 weeks.")
    True
    >>> looks_like_free_text("Hadlock")
    False
    """
    return bool(text_shape(value).reasons(config))


# String paths that hold menu choices, labels or codes, not typed text.
# Paths are in the registry syntax: dotted keys, `[]` for every list item.
OBSERVER_STRUCTURED_STRING_PATHS: frozenset[str] = frozenset(
    {
        "adnexa.masses[].colr_dop",
        "adnexa.masses[].echogen_descr",
        "exam.examTypes[].descr",
        "exam.scope_name",
        "exam.site_name",
        "fetuses[].amioticfluid.amniotic_fluid.amniotic_fluid_volume",
        "fetuses[].amniocentesis.amnio_tests[].description",
        "fetuses[].amniocentesis.amnio_types[].description",
        "fetuses[].amniocentesis.amniocentesis.fluid_char",
        "fetuses[].anatomy[].anomalies[].abnormal_or_normal_variant",
        "fetuses[].anatomy[].detail[].label",
        "fetuses[].anatomy[].main.anat_state",
        "fetuses[].anatomy[].main.label",
        "fetuses[].efws[].label",
        "fetuses[].fbscvs.cvs_tests[].description",
        "fetuses[].fetal_echo_anatomy[].main.label",
        "fetuses[].fetus.fetus_growth",
        "fetuses[].fetus.heart_movement_seen",
        "fetuses[].firsttrimester.fetal_pole",
        "fetuses[].firsttrimester.yolk_sac_pres",
        "fetuses[].measurements[].label",
        "fetuses[].otherprocs.fetal_reduction.outcome",
        "fetuses[].otherprocs.fetal_reduction.type",
        "fetuses[].otherprocs.fetal_transfusion.success",
        "fetuses[].otherprocs.fetal_transfusion.type",
        "fetuses[].placenta.previa",
        "fetuses[].ratios[].label",
        "fetuses[].ratios[].range",
        "finalize.probes[].description",
        "finalize.probes[].label",
        "uterus.bladder.description",
        "uterus.fibroid[].color_doppler",
        "uterus.fibroid[].region",
        "uterus.uterus.seen",
    }
)

# Identity fields: never reported, never mined. A path is an identity field
# when it is under one of these prefixes, or its last key is a name, a birth
# date or a record number.
OBSERVER_IDENTITY_PREFIXES: tuple[str, ...] = (
    "exam.patient",
    "exam.accession_id",
    "exam.exm_locator",
    "exam.examHL7Orders[]",
)
_IDENTITY_KEY = re.compile(
    r"^(?:name|b_date|birth_date|dob|mrn|ssn|address|phone|email|zip|postcode)$"
    r"|(?:first|last|middle|maiden|full|patient)_name$",
    re.IGNORECASE,
)

# Top-level sections about the mother, not a fetus.
OBSERVER_MATERNAL_SECTIONS: frozenset[str] = frozenset(
    {
        "adnexa",
        "cervix",
        "consult",
        "endomyocds",
        "gyn_procedure",
        "hist_phys_vitals",
        "ovaries",
        "uterus",
    }
)


@dataclass(frozen=True)
class UnregisteredText:
    """A string that looks like typed text at a path no registry entry covers.

    Attributes:
        path: Collapsed path, `[]` for every list item
            (`fetuses[].impression.site_notes.plain_text`).
        pointer: RFC 6901 JSON Pointer to the value
            (`/fetuses/0/impression/site_notes/plain_text`).
        scope: Guessed scope: fetus under `fetuses[]`, maternal under a
            maternal section, else exam.
        fetus_index: Position in `fetuses` (fetus scope only).
        fetus_number: `fetus.fetus_number` of that fetus, when it is an int.
        shape: The string's shape features.
        reasons: The features that flagged it.
        from_rtf: The value is RTF; `text` is its plain-text conversion.
        text: The text, `\\r` turned into `\\n`. Hidden from `repr`.
    """

    path: str
    pointer: str
    scope: TextScope
    shape: TextShape
    reasons: tuple
    fetus_index: Optional[int] = None
    fetus_number: Optional[int] = None
    from_rtf: bool = False
    text: str = field(default="", repr=False, compare=False)

    def report_row(self) -> dict:
        """A report line for this hit, without the text."""
        return {
            "path": self.path,
            "pointer": self.pointer,
            "scope": self.scope.value,
            "fetus_number": self.fetus_number,
            "length": self.shape.length,
            "lines": self.shape.lines,
            "reasons": ",".join(self.reasons),
            "from_rtf": self.from_rtf,
        }


def path_pattern(path: str) -> re.Pattern:
    """Compile a registry-syntax path (`*` = any one key) to a regex."""
    escaped = re.escape(path).replace(r"\*", r"[^.\[]+")
    return re.compile(f"^{escaped}$")


def _registered_patterns(registry: Sequence[TextBlockSpec]) -> list[re.Pattern]:
    return [
        path_pattern(path)
        for spec in registry
        for path in (spec.path, spec.rtf_path)
        if path
    ]


def is_identity_path(path: str) -> bool:
    """True for a name, birth date or record-number path."""
    for prefix in OBSERVER_IDENTITY_PREFIXES:
        if path == prefix or path.startswith((prefix + ".", prefix + "[]")):
            return True
    last_key = re.split(r"[.\[\]]+", path.rstrip("[]"))[-1]
    return bool(_IDENTITY_KEY.search(last_key))


Trail = tuple[Union[str, int], ...]


def _string_leaves(
    node: object, path: str, trail: Trail
) -> Iterator[tuple[str, Trail, str, object]]:
    """Yield (collapsed path, trail, value, parent) for every string leaf."""
    if isinstance(node, dict):
        for key, value in node.items():
            child = f"{path}.{key}" if path else str(key)
            if isinstance(value, str):
                yield child, trail + (key,), value, node
            else:
                yield from _string_leaves(value, child, trail + (key,))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            if isinstance(value, str):
                yield f"{path}[]", trail + (index,), value, node
            else:
                yield from _string_leaves(value, f"{path}[]", trail + (index,))


def _pointer(trail: Trail) -> str:
    return "".join(
        "/" + str(token).replace("~", "~0").replace("/", "~1") for token in trail
    )


def _scope_and_fetus(
    data: dict, trail: Trail
) -> tuple[TextScope, Optional[int], Optional[int]]:
    if len(trail) >= 2 and trail[0] == "fetuses" and isinstance(trail[1], int):
        fetus = data["fetuses"][trail[1]]
        inner = fetus.get("fetus") if isinstance(fetus, dict) else None
        number = inner.get("fetus_number") if isinstance(inner, dict) else None
        return TextScope.FETUS, trail[1], number if isinstance(number, int) else None
    if trail and trail[0] in OBSERVER_MATERNAL_SECTIONS:
        return TextScope.MATERNAL, None, None
    return TextScope.EXAM, None, None


def _is_rtf_copy(value: str, parent: object) -> bool:
    """An RTF value whose `plain_text` sibling is filled is a second copy."""
    if not is_rtf(value) or not isinstance(parent, dict):
        return False
    plain = parent.get("plain_text")
    return isinstance(plain, str) and bool(plain.strip())


def discover_observer_text(
    data: dict,
    registry: Sequence[TextBlockSpec] = OBSERVER_TEXT_BLOCKS,
    config: DiscoveryConfig = DEFAULT_DISCOVERY_CONFIG,
    *,
    structured_paths: frozenset[str] = OBSERVER_STRUCTURED_STRING_PATHS,
) -> list[UnregisteredText]:
    """Return every typed-looking string at a path the registry does not cover.

    Hits come in export order. Registered paths, structured paths, identity
    fields, empty strings and RTF copies of a filled `plain_text` are skipped.
    """
    registered = _registered_patterns(registry)
    found: list[UnregisteredText] = []
    for path, trail, value, parent in _string_leaves(data, "", ()):
        if not value.strip() or path in structured_paths or is_identity_path(path):
            continue
        if any(pattern.match(path) for pattern in registered):
            continue
        if _is_rtf_copy(value, parent):
            continue
        shape = text_shape(value)
        reasons = shape.reasons(config)
        if not reasons:
            continue
        scope, fetus_index, fetus_number = _scope_and_fetus(data, trail)
        text = rtf_to_text(value).strip() if shape.is_rtf else value
        found.append(
            UnregisteredText(
                path=path,
                pointer=_pointer(trail),
                scope=scope,
                shape=shape,
                reasons=reasons,
                fetus_index=fetus_index,
                fetus_number=fetus_number,
                from_rtf=shape.is_rtf,
                text=text.replace("\r", "\n"),
            )
        )
    return found


def summarize_unregistered(found: Sequence[UnregisteredText]) -> list[dict]:
    """One line per path: scope, count and longest length. No text.

    A conversion report over many exports can add these lines up.
    """
    by_path: dict[tuple[str, str], dict] = {}
    for hit in found:
        key = (hit.path, hit.scope.value)
        line = by_path.setdefault(
            key, {"path": hit.path, "scope": hit.scope.value, "count": 0, "max_len": 0}
        )
        line["count"] += 1
        line["max_len"] = max(line["max_len"], hit.shape.length)
    return [by_path[key] for key in sorted(by_path)]
