"""Synthetic ViewPoint messages for the pregnancy tests.

Every identifier is invented: MRNs start with 900, exam ids with SYN.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

DATA_DIR = Path(__file__).parent.parent / "data"


def load_observer(name: str) -> dict:
    return json.loads((DATA_DIR / f"{name}_Sally_pretty.json").read_text())


def viewpoint_message(
    *,
    exam_id: str,
    exam_date: str,
    ga_days: Optional[int],
    mrn: str = "9000000001",
    fetuses: int = 1,
    name: str = "Seq^Sally",
    birth_date: str = "19900101",
    edd: Optional[str] = None,
) -> str:
    """One ORU^R01 message with the fields the exam reader uses."""
    lines = [
        f"MSH|^~\\&|GE|ViewPoint|Discrete||{exam_date}120000||ORU^R01|{exam_id}|P|2.4",
        f"PID|||{mrn}^^^MRN||{name}||{birth_date}|F",
        f"OBR|1|{exam_id}|{exam_id}|IMGABS1^AABBSS^^X^Second Trimester Ultrasound"
        f"|||{exam_date}120000",
        f"OBX|1|ST|Exam.AccessNumber^Accession No.||{exam_id}",
        f"OBX|2|DT|Exam.ExamDate^Exam date||{exam_date}",
    ]
    if ga_days is not None:
        lines.append(
            f"OBX|3|NM|ExamOBDating.GestationalAgeDaysAgreed^Assigned GA||{ga_days}^x"
        )
    if edd is not None:
        lines.append(f"OBX|4|DT|EpisodeHistory.EDDAgreed^Assigned EDD||{edd}")
    for number in range(1, fetuses + 1):
        lines.append(
            f"OBX|{4 + number}|ST|Fetus.Identifier^Fetus Identifier"
            f"|Fetus{number}|{chr(64 + number)}"
        )
    return "\n".join(lines) + "\n"
