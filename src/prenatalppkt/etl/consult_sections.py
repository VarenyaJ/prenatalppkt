"""Split a consult letter into sections at its headings.

A consult letter (a genetic counseling note, a maternal-fetal medicine
consult) mixes several people in one box: the fetus's scan findings, the
mother's own history, the father's history and the family history. Only
the fetal sections describe the fetus. `split_consult` cuts the letter at
its headings and gives each section a topic, so a caller can mine the fetal
sections and keep the rest apart.

The rules are deterministic, and the same text always gives the same
sections:

- A heading is a short label at the start of a line, followed by a colon:
  "Family history:" alone on its line, or "Findings: bilateral clubfoot"
  with text after it. The label starts with a letter, holds only letters,
  spaces and `' / & ( ) -` (a curly apostrophe counts as `'`), and has at most `MAX_HEADING_WORDS` words. A
  time ("10:30") or a list item ("1. Note: ...") is not a heading.
- The label, in lower case and with spaces collapsed, is matched in full
  against `HEADING_TOPICS`. A heading that matches no entry is a
  maternal section: the safe side, as maternal text never reaches a fetus.
- A section runs from its heading to the next heading or to the next blank
  line. Blank lines right after a heading that stands alone on its line
  are skipped, so its body may start one paragraph down.
- Text that is not under a heading (the opening lines, or a paragraph after
  a blank line) is a maternal section with no heading.
- A heading with no text under it gives no section.

Each section keeps its start and end offsets in the letter, so
`letter[section.start:section.end] == section.text`.
"""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from typing import Optional


class ConsultTopic(enum.Enum):
    """Who one section of a consult letter is about."""

    FETAL = "fetal"
    MATERNAL = "maternal"
    PATERNAL = "paternal"
    FAMILY = "family"


#: A label with more words than this before a colon is a sentence, not a
#: heading.
MAX_HEADING_WORDS = 6

#: Heading labels and their topics. Each pattern is matched in full against
#: the lower-case label with its spaces collapsed. Order does not matter:
#: no label matches two entries.
HEADING_TOPICS: tuple[tuple[re.Pattern[str], ConsultTopic], ...] = tuple(
    (re.compile(pattern), topic)
    for pattern, topic in (
        (
            r"(?:fetal |ultrasound |sonographic |scan |anatomy |imaging )?"
            r"findings(?: reviewed| today)?",
            ConsultTopic.FETAL,
        ),
        (
            r"fetal (?:anatomy|anatomy survey|echo|echocardiogram|"
            r"echocardiography|assessment|evaluation|imaging)",
            ConsultTopic.FETAL,
        ),
        (r"(?:today's )?(?:ultrasound|sonogram)(?: results)?", ConsultTopic.FETAL),
        (
            r"maternal (?:history|medical history|health|conditions?)",
            ConsultTopic.MATERNAL,
        ),
        (
            r"(?:past )?(?:medical|obstetric|surgical|gynecologic|pregnancy) "
            r"history",
            ConsultTopic.MATERNAL,
        ),
        (r"medications?|allergies|social history", ConsultTopic.MATERNAL),
        (
            r"(?:paternal|father's|partner's|father of (?:the )?baby's?) "
            r"(?:medical |health )?history",
            ConsultTopic.PATERNAL,
        ),
        (r"(?:maternal |paternal |extended )?family history", ConsultTopic.FAMILY),
        (r"(?:three-generation |3-generation )?pedigree", ConsultTopic.FAMILY),
    )
)

_HEADING = re.compile(r"[ \t]*(?P<label>[A-Za-z][A-Za-z'\u2019/&() -]*?)[ \t]*:")


@dataclass(frozen=True)
class ConsultSection:
    """One section of a consult letter."""

    heading: Optional[str]
    topic: ConsultTopic
    start: int
    end: int
    text: str


def heading_topic(label: str) -> ConsultTopic:
    """Return the topic of a heading label; unknown labels are maternal."""
    key = " ".join(label.lower().replace("\u2019", "'").split())
    for pattern, topic in HEADING_TOPICS:
        if pattern.fullmatch(key):
            return topic
    return ConsultTopic.MATERNAL


def _heading(line: str) -> Optional[re.Match[str]]:
    match = _HEADING.match(line)
    if match and len(match.group("label").split()) <= MAX_HEADING_WORDS:
        return match
    return None


class _Builder:
    """Collects sections while `split_consult` walks the lines."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.sections: list[ConsultSection] = []
        self._open(None, ConsultTopic.MATERNAL, waiting=False)

    def _open(
        self, heading: Optional[str], topic: ConsultTopic, *, waiting: bool
    ) -> None:
        self.heading = heading
        self.topic = topic
        # True while a heading that stands alone on its line has no body
        # yet; blank lines then do not end the section.
        self.waiting = waiting
        self.start: Optional[int] = None
        self.end = 0

    def add(self, start: int, end: int) -> None:
        """Add the span `start:end` (non-blank) to the open section."""
        if self.start is None:
            self.start = start
        self.end = end
        self.waiting = False

    def close(self) -> None:
        """Store the open section if it has a body."""
        if self.start is not None:
            self.sections.append(
                ConsultSection(
                    heading=self.heading,
                    topic=self.topic,
                    start=self.start,
                    end=self.end,
                    text=self.text[self.start : self.end],
                )
            )

    def blank(self) -> None:
        """A blank line ends the open section, unless it waits for a body."""
        if not self.waiting:
            self.close()
            self._open(None, ConsultTopic.MATERNAL, waiting=False)

    def heading_line(self, label: str, rest_start: int, line_end: int) -> None:
        """Start a new section at a heading; `rest` is the text after it."""
        self.close()
        rest = self.text[rest_start:line_end]
        self._open(label, heading_topic(label), waiting=not rest.strip())
        if rest.strip():
            lead = len(rest) - len(rest.lstrip())
            self.add(rest_start + lead, rest_start + len(rest.rstrip()))


def split_consult(text: str) -> list[ConsultSection]:
    """Split a consult letter (lines broken by `\\n`) into sections."""
    builder = _Builder(text)
    position = 0
    for line in text.split("\n"):
        line_start, line_end = position, position + len(line)
        position = line_end + 1
        if not line.strip():
            builder.blank()
            continue
        match = _heading(line)
        if match:
            builder.heading_line(
                match.group("label"), line_start + match.end(), line_end
            )
            continue
        lead = len(line) - len(line.lstrip())
        builder.add(line_start + lead, line_start + len(line.rstrip()))
    builder.close()
    return builder.sections
