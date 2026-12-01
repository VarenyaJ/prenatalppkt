"""Gestational age in the Observer and ViewPoint builders.

The age comes from the numeric value on each TermBin, never from the
description text.
"""

from __future__ import annotations

import copy
from pathlib import Path

from prenatalppkt.builders._shared import biometry_feature, resolve_subject_ga
from prenatalppkt.etl.extractors import observer

DATA_DIR = Path(__file__).parent.parent / "data"


def _apple_sally_ac():
    bins = observer.extract_from_file(DATA_DIR / "Apple_Sally_pretty.json")
    return next(b for b in bins if b.description.startswith("AC:"))


def _with_other_age_in_text(tb):
    # Apple Sally's AC is 26w6d. The copy keeps that number but says 30w2d
    # in its text, so a reader of the text would get the wrong age.
    changed = copy.copy(tb)
    changed.description = tb.description.replace("at 26w6d", "at 30w2d")
    assert changed.description != tb.description
    return changed


def test_onset_does_not_depend_on_the_description_text():
    tb = _with_other_age_in_text(_apple_sally_ac())

    onset = biometry_feature(tb).onset.gestational_age

    assert (onset.weeks, onset.days) == (26, 6)


def test_subject_age_does_not_depend_on_the_description_text():
    tb = _with_other_age_in_text(_apple_sally_ac())

    ga = resolve_subject_ga({}, [tb])

    assert (ga.weeks, ga.days) == (26, 6)
