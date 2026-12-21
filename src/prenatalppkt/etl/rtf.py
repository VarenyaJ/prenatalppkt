"""Turn the RTF that report software stores next to plain text into plain text.

Observer 7 keeps most comment boxes as an object with `plain_text` and
`formatted_text`, and `formatted_text` holds RTF. Usually it is a second copy
of `plain_text`, but a box can hold only the RTF copy. `rtf_to_text` reads
that RTF back as plain text.

The converter is small on purpose. It reads text, paragraph and line breaks,
tabs, escaped characters (`\\'hh` in the document code page, `\\uN` Unicode)
and skips the groups that hold no text (font table, colour table, style
sheet, document info, pictures and every `{\\* ...}` group). It ignores all
formatting. It is deterministic: the same input always gives the same output.
"""

from __future__ import annotations

import codecs
import re
from typing import Optional

# Groups whose content is never text a person typed.
_SKIP_DESTINATIONS = frozenset(
    {
        "colortbl",
        "datastore",
        "fonttbl",
        "footer",
        "footerf",
        "footerl",
        "footerr",
        "header",
        "headerf",
        "headerl",
        "headerr",
        "info",
        "listoverridetable",
        "listtable",
        "object",
        "pict",
        "rsidtbl",
        "stylesheet",
        "themedata",
        "xmlnstbl",
    }
)

# Control words that stand for one character or a break.
_CONTROL_WORD_TEXT = {
    "par": "\n",
    "line": "\n",
    "sect": "\n",
    "page": "\n",
    "row": "\n",
    "cell": "\t",
    "tab": "\t",
    "emdash": "-",
    "endash": "-",
    "lquote": "'",
    "rquote": "'",
    "ldblquote": '"',
    "rdblquote": '"',
    "bullet": "*",
    "emspace": " ",
    "enspace": " ",
    "qmspace": " ",
}

# Control symbols (a backslash and one non-letter) that stand for a character.
_CONTROL_SYMBOL_TEXT = {"\\": "\\", "{": "{", "}": "}", "~": " ", "_": "-", "-": ""}

_TOKEN = re.compile(
    r"\\(?P<word>[a-zA-Z]+)(?P<param>-?\d+)? ?"
    r"|\\'(?P<hex>[0-9a-fA-F]{2})"
    r"|\\(?P<symbol>[^a-zA-Z])"
    r"|(?P<brace>[{}])"
    r"|(?P<newline>[\r\n]+)"
    r"|(?P<text>[^\\{}\r\n]+)",
    re.DOTALL,
)
_KINDS = ("word", "hex", "symbol", "brace", "newline", "text")

_DEFAULT_CODEPAGE = "cp1252"


def is_rtf(value: str) -> bool:
    """True when `value` starts like an RTF document."""
    return value.lstrip().startswith("{\\rtf")


def _codec_for(codepage: int) -> str:
    name = f"cp{codepage}"
    try:
        codecs.lookup(name)
    except LookupError:
        return _DEFAULT_CODEPAGE
    return name


class _RtfReader:
    """One pass over the RTF tokens, keeping the state of each group."""

    def __init__(self) -> None:
        self.out: list[str] = []
        self.codec = _DEFAULT_CODEPAGE
        # Saved (skip, unicode_skip_count) of each open outer group.
        self.stack: list[tuple[bool, int]] = []
        self.skip = False
        # Characters that stand in for a \uN character in older readers.
        self.unicode_skip_count = 1
        self.pending_fallback = 0
        self.group_start = False

    def emit(self, text: str) -> None:
        if not self.skip:
            self.out.append(text)

    def drop_fallback(self) -> bool:
        """Drop one fallback character after \\uN; True when it was dropped."""
        if self.pending_fallback:
            self.pending_fallback -= 1
            return True
        return False

    def brace(self, brace: str) -> None:
        if brace == "{":
            self.stack.append((self.skip, self.unicode_skip_count))
            self.group_start = True
        elif self.stack:
            self.skip, self.unicode_skip_count = self.stack.pop()
        self.pending_fallback = 0

    def word(self, word: str, param: Optional[str], starts_group: bool) -> None:
        if starts_group and word in _SKIP_DESTINATIONS:
            self.skip = True
        elif param is not None and word == "ansicpg":
            self.codec = _codec_for(int(param))
        elif param is not None and word == "uc":
            self.unicode_skip_count = int(param)
        elif param is not None and word == "u":
            code = int(param)
            self.emit(chr(code + 65536 if code < 0 else code))
            self.pending_fallback = self.unicode_skip_count
        elif word in _CONTROL_WORD_TEXT:
            self.pending_fallback = 0
            self.emit(_CONTROL_WORD_TEXT[word])

    def symbol(self, symbol: str, starts_group: bool) -> None:
        if symbol == "*":
            if starts_group:
                self.skip = True
        elif symbol in _CONTROL_SYMBOL_TEXT and not self.drop_fallback():
            self.emit(_CONTROL_SYMBOL_TEXT[symbol])

    def hex_char(self, hex_code: str) -> None:
        if not self.drop_fallback():
            self.emit(bytes([int(hex_code, 16)]).decode(self.codec, "replace"))

    def text(self, text: str) -> None:
        dropped = min(self.pending_fallback, len(text))
        self.pending_fallback -= dropped
        self.emit(text[dropped:])

    def read(self, rtf: str) -> str:
        for match in _TOKEN.finditer(rtf):
            kind = next(name for name in _KINDS if match.group(name) is not None)
            if kind == "brace":
                self.brace(match.group("brace"))
                continue
            starts_group, self.group_start = self.group_start, False
            if kind == "word":
                self.word(match.group("word"), match.group("param"), starts_group)
            elif kind == "symbol":
                self.symbol(match.group("symbol"), starts_group)
            elif kind == "hex":
                self.hex_char(match.group("hex"))
            elif kind == "text":
                self.text(match.group("text"))
            # Line breaks in the RTF source are not content.
        return "".join(self.out)


def rtf_to_text(rtf: str) -> str:
    """Return the plain text of an RTF document.

    A value that does not start with `{\\rtf` is returned unchanged. Line
    breaks in the RTF source are not content and are dropped; `\\par` and
    `\\line` become `\\n`.
    """
    if not is_rtf(rtf):
        return rtf
    return _RtfReader().read(rtf)
