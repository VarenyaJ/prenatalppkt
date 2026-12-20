"""Walk every segment of an HL7 v2 export, not only the OBX rows.

`etl.hl7_rows` turns OBX segments into typed rows and checks the shape of
every line. Some readers also need other segments: NTE notes, PID-3 (the
patient identifier list) or the exam type in OBR-4. This module yields each
segment split on its message's field separator, with the delimiters that
message declared. Call `read_hl7_rows` first when the input is untrusted:
it raises on a malformed line, and this walker assumes well-formed lines.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterator

from prenatalppkt.etl.hl7_rows import Hl7Encoding

_LINE_BREAK = re.compile(r"\r\n|\r|\n")


@dataclass(frozen=True)
class Hl7Segment:
    """One segment of an HL7 export.

    Attributes:
        message_index: 1-based message of the export.
        line_number: 1-based line, counted the same way as `read_hl7_rows`.
        segment_id: `MSH`, `PID`, `OBX`, `NTE`, ...
        fields: The line split on the field separator; `fields[n]` is field
            n of the segment (for MSH, `fields[n]` is MSH-(n+1)).
        encoding: The message's delimiters.
    """

    message_index: int
    line_number: int
    segment_id: str
    fields: tuple[str, ...]
    encoding: Hl7Encoding

    def field(self, position: int) -> str:
        """Field `position` of the segment, `""` when the sender left it out."""
        return self.fields[position] if position < len(self.fields) else ""


def _msh_encoding(line: str) -> Hl7Encoding:
    declared = line.split(line[3])[1]
    return Hl7Encoding(line[3], declared[0], declared[1], declared[2], declared[3])


def iter_hl7_segments(text: str) -> Iterator[Hl7Segment]:
    """Yield every segment of every message, in input order.

    Blank lines are skipped. Segments before the first MSH are skipped.
    """
    encoding = Hl7Encoding()
    message_index = 0
    for line_number, raw_line in enumerate(_LINE_BREAK.split(text), start=1):
        line = raw_line.strip().lstrip("﻿")
        if not line:
            continue
        if line.startswith("MSH") and len(line) > 3:
            encoding = _msh_encoding(line)
            message_index += 1
        if message_index == 0:
            continue
        yield Hl7Segment(
            message_index=message_index,
            line_number=line_number,
            segment_id=line[:3],
            fields=tuple(line.split(encoding.field)),
            encoding=encoding,
        )
