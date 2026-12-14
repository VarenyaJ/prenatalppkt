"""Generate the synthetic Observer 7 exam fixtures in tests/data/.

Every patient, provider, place, date and sentence in the output is invented.
Each exam follows one story from `scenarios.py`; this module turns a story
into an Observer-shaped JSON file. Nothing here reads real exam data.

Usage (from the repository root):

    uv run --frozen python tests/data/synthetic/observer/generate_observer_fixtures.py
    uv run --frozen python tests/data/synthetic/observer/generate_observer_fixtures.py --check

`--check` rebuilds every file in memory and exits 1 if any file on disk differs.

Sources for the computed numbers:

- HC, BPD, AC, FL, OFD: INTERGROWTH-21st fetal growth standards
  (Papageorghiou et al., Lancet 2014), read from the z-score tables in
  data/parsed/intergrowth_text/ and interpolated linearly by day and by z.
  `calculated_ega` is the age at which the value is the 0 SD (median) value.
- CRL to gestational age: Robinson and Fleming (1975),
  days = 8.052 * sqrt(CRL in mm) + 23.73.
- EFW: Hadlock et al. (1985) AC/FL/HC and AC/FL formulas, and the
  Shepard-style AC/BPD formula published by Hadlock et al. (1984).
- EFW centile: Hadlock et al. (1991) in-utero weight standard,
  ln(median grams) = 0.578 + 0.332 * GA - 0.00354 * GA^2, SD = 12.7% of median.
- AFI: Moore and Cayle (1990); polyhydramnios AFI >= 24 cm and
  oligohydramnios deepest pocket < 2 cm (SMFM definitions).
- MCA peak systolic velocity median: Mari et al. (2000),
  median cm/s = exp(2.31 + 0.046 * GA).
- Cerebellum: transverse diameter in mm close to the week of gestation
  between 15 and 25 weeks (Goldstein et al., 1987).
- Age-related trisomy 21 risk: Cuckle et al. (1987) term formula,
  0.000627 + exp(-16.2395 + 0.286 * (age at delivery - 0.5)).
"""

from __future__ import annotations

import argparse
import copy
import csv
import importlib.util
import json
import math
import random
import sys
from datetime import date, timedelta
from pathlib import Path
from statistics import NormalDist

HERE = Path(__file__).resolve().parent
TESTS_DATA = HERE.parents[1]
REPO_ROOT = HERE.parents[3]
TEMPLATE = TESTS_DATA / "Apple_Sally_pretty.json"
INTERGROWTH_DIR = REPO_ROOT / "data" / "parsed" / "intergrowth_text"
SEED_PREFIX = "observer-synthetic-v1"

_NORMAL = NormalDist()
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()

# Anatomy regions in export order, with their detail rows. The labels are the
# menu labels the Observer export uses.
ANATOMY_REGIONS = [
    (
        "Head",
        [
            "Calvarium",
            "BPD Level",
            "Lateral Ventricles",
            "Choroid Plexus",
            "Cerebellum",
            "Cisterna Magna",
        ],
    ),
    (
        "Face/Neck",
        [
            "Nuchal Fold",
            "Profile",
            "Nasal Bone",
            "Orbits",
            "Nose/Lips",
            "Palate",
            "Face",
        ],
    ),
    ("Th. Cav.", ["Lungs", "Diaphragm"]),
    (
        "Heart",
        [
            "Four Chamber View",
            "Proximal Left Outflow",
            "Proximal Right Outflow",
            "Distal Left Outflow",
            "Distal Right Outflow",
            "Short Axis of Greater Vessels",
            "Cardiac Axis",
            "Interventricular Septum",
            "Interatrial Septum",
            "IVC",
            "SVC",
            "Cardiac Position",
        ],
    ),
    ("Abd. Cav.", ["Spleen", "Liver", "Gall Bladder", "Bowel"]),
    ("Stomach", None),
    ("Right Kidney", None),
    ("Left Kidney", None),
    ("Bladder", None),
    ("Abd. Wall", None),
    ("Spine", ["Cervical Spine", "Thoracic Spine", "Lumbar Spine", "Sacrum"]),
    (
        "Extrems",
        [
            "Lt Humerus",
            "Rt Humerus",
            "Lt Forearm",
            "Rt Forearm",
            "Lt Hand",
            "Rt Hand",
            "Lt Fingers",
            "Rt Fingers",
            "Lt Femur",
            "Rt Femur",
            "Lt Low Leg",
            "Rt Low Leg",
            "Lt Foot",
            "Rt Foot",
            "Lt Toes",
            "Rt Toes",
        ],
    ),
    ("Genitalia", None),
    ("Placenta Appearance", None),
    ("Umbl. Cord", None),
    ("Plac Cord Insert", None),
]

# Machine template sentence per region and state.
MAIN_TXT = {
    "Head": {
        "Normal": "The fetal cranium appeared normal in shape. The choroid plexus was well "
        "visualized, the lateral ventricles were not dilated and the midline structures "
        "were not deviated. The cerebellum and cisterna magna were visualized and "
        "appeared normal.",
        "Abnormal": "Abnormalities in the head were noted during this scan; please see the "
        "anatomy comments.",
        "Unseen": "The head was not assessed during this scan due to fetal position.",
    },
    "Face/Neck": {
        "Normal": "The fetal face appears normal.",
        "Abnormal": "The face is abnormal; please see the anatomy comments.",
        "Unseen": "The face was not evaluated.",
    },
    "Th. Cav.": {
        "Normal": "The thoracic cavity appears normal.",
        "Abnormal": "The thoracic cavity is abnormal; please see the anatomy comments.",
        "Unseen": "The thoracic cavity was not evaluated.",
    },
    "Heart": {
        "Normal": "The cardiac size and structures appeared sonographically normal at the "
        "four chamber view, and cardiac rhythm was regular.",
        "Abnormal": "The heart is abnormal; please see the anatomy comments.",
        "Unseen": "The heart was not evaluated.",
    },
    "Abd. Cav.": {
        "Normal": "The abdominal cavity appears normal.",
        "Abnormal": "The abdominal cavity is abnormal; please see the anatomy comments.",
        "Unseen": "The abdominal cavity was not evaluated.",
    },
    "Stomach": {
        "Normal": "The stomach is normal.",
        "Abnormal": "The stomach is abnormal; please see the anatomy comments.",
        "Unseen": "The stomach was not evaluated.",
    },
    "Right Kidney": {
        "Normal": "The right kidney appears within normal limits.",
        "Abnormal": "The right kidney is abnormal; please see the anatomy comments.",
        "Unseen": "The right kidney was not evaluated.",
    },
    "Left Kidney": {
        "Normal": "The left kidney appears within normal limits.",
        "Abnormal": "The left kidney is abnormal; please see the anatomy comments.",
        "Unseen": "The left kidney was not evaluated.",
    },
    "Bladder": {
        "Normal": "The bladder is normal.",
        "Abnormal": "The bladder is abnormal; please see the anatomy comments.",
        "Unseen": "The bladder was not evaluated.",
    },
    "Abd. Wall": {
        "Normal": "The abdominal wall appears normal.",
        "Abnormal": "The abdominal wall is abnormal; please see the anatomy comments.",
        "Unseen": "The abdominal wall was not evaluated.",
    },
    "Spine": {
        "Normal": "The spine was visualized from cervical to sacral region, within the "
        "resolution of the ultrasound equipment, without evidence of a neural tube defect.",
        "Abnormal": "The spine is abnormal; please see the anatomy comments.",
        "Unseen": "The spine was not evaluated.",
    },
    "Extrems": {
        "Normal": "Active movement of the extremities was seen and fetal body motion was "
        "also observed during this examination.",
        "Abnormal": "The extremities are abnormal; please see the anatomy comments.",
        "Unseen": "The extremities were not evaluated.",
    },
    "Genitalia": {
        "Normal": "The <gender> genitalia appear normal.",
        "Abnormal": "The genitalia are abnormal; please see the anatomy comments.",
        "Unseen": "The genitalia was not evaluated.",
    },
    "Placenta Appearance": {
        "Normal": "The placenta appears within normal limits.",
        "Abnormal": "The placenta is abnormal; please see the anatomy comments.",
        "Unseen": "The placenta was not evaluated.",
    },
    "Umbl. Cord": {
        "Normal": "There is a 3 vessel cord with normal insertion site.",
        "Abnormal": "The umbilical cord is abnormal; please see the anatomy comments.",
        "Unseen": "The umbilical cord was not evaluated.",
    },
    "Plac Cord Insert": {
        "Normal": "The placenta cord insertion is normal.",
        "Abnormal": "The placenta cord insertion is abnormal; please see the anatomy comments.",
        "Unseen": "The placenta cord insertion was not evaluated.",
    },
}

ECHO_LABELS = [
    "Visceral/abdominal situs",
    "4 chamber view apical",
    "4 chamber view subcostal",
    "Atrial septum",
    "Ventricular septum",
    "LVOT",
    "RVOT",
    "3 Vessel-trachea view",
    "3 Vessel view",
    "Short Axis ventricles",
    "Short axis outflows",
    "Aortic Arch",
    "Ductal Arch",
    "Superior vena cava",
    "Inferior vena cava",
    "Pulmonary veins",
    "Foramen ovale",
    "Mitral valve",
    "Tricuspid valve",
    "Aortic valve",
    "Pulmonary valve",
    "M-mode/rhythm",
    "Umbilical artery",
    "Ductus venosus",
    "Umbilical vein",
]

# Invented order codes. The descriptions are the export's menu wording.
HL7_ORDER_CODES = {
    "OB SONO DETAILED / HIGH RISK FETAL ANATOMY": "SYNOB01",
    "OB SONO FOLLOW UP ANATOMY/GROWTH": "SYNOB02",
    "OB SONO TRANSVAGINAL ULTRASOUND": "SYNOB03",
    "OB SONO NUCHAL TRANSLUCENCY": "SYNOB04",
    "OB SONO INITIAL LESS THAN 14 WKS": "SYNOB05",
    "OB SONO CHORIONIC VILLUS SAMPLING": "SYNOB06",
    "OB SONO AMNIOCENTESIS": "SYNOB07",
    "OB SONO DOPPLER UMBILICAL ARTERY": "SYNOB08",
    "OB SONO DOPPLER MIDDLE CEREBRAL ARTERY": "SYNOB09",
    "OB SONO BPP WITH NST": "SYNOB10",
    "OB SONO LIMITED (VIABILITY, LOCATION, PRESENTATION, AFI)": "SYNOB11",
    "OB SONO ROUTINE / LOW RISK FETAL ANATOMY": "SYNOB12",
    "OB SONO BPP WITH UMB A DOPPLERS": "SYNOB13",
    "OB SONO NST ONLY": "SYNOB14",
}

# Invented staff. assgnd_id values match the ones the hand-made fixtures use
# for the attending (30) and the referring doctor (16).
STAFF = {
    "testa": ("Ada Testa", 30),
    "proba": ("Bea Proba", 41),
    "exempla": ("Cy Exempla", 42),
    "muster": ("Dee Muster", 43),
    "specimen": ("Eli Specimen", 16),
    "placebo": ("Fen Placebo", 17),
}


def person(key: str, examiner_no: int | None = None) -> dict:
    name, assgnd_id = STAFF[key]
    if examiner_no is None:
        return {"assgnd_id": assgnd_id, "name": name}
    return {"examiner_no": examiner_no, "assgnd_id": assgnd_id, "name": name}


PROBES = {
    "abdominal": {"label": "Abdominal Probe", "description": "abdominal"},
    "vaginal": {"label": "Vaginal Probe", "description": "vaginal"},
}

BIOMETRY_FILES = {
    "HC": "intergrowth21_hc_zs.tsv",
    "BPD": "intergrowth21_bpd_zs.tsv",
    "AC": "intergrowth21_ac_zs.tsv",
    "FL": "intergrowth21_fl_zs.tsv",
    "OFD": "intergrowth21_ofd_zs.tsv",
}
Z_COLUMNS = [-3, -2, -1, 0, 1, 2, 3]


# --- dates ------------------------------------------------------------------


def d(text: str) -> date:
    return date.fromisoformat(text)


def age_on(dob: date, day: date) -> int:
    return day.year - dob.year - ((day.month, day.day) < (dob.month, dob.day))


def weeks_days(days: int) -> tuple[int, int]:
    return days // 7, days % 7


def ga_text(days: int) -> str:
    w, dd = weeks_days(days)
    return f"{w} weeks and {dd} days"


def ga_short(days: int) -> str:
    w, dd = weeks_days(days)
    return f"{w} weeks {dd} day" + ("" if dd == 1 else "s")


def decimal_weeks(days: float) -> float:
    return round(days / 7, 1)


def edd_text(day: date) -> str:
    return f"{MONTHS[day.month - 1]} {day.day} {day.year}"


# --- references -------------------------------------------------------------


def _load_intergrowth() -> dict[str, dict[int, list[float]]]:
    tables: dict[str, dict[int, list[float]]] = {}
    for measure, name in BIOMETRY_FILES.items():
        rows: dict[int, list[float]] = {}
        with open(INTERGROWTH_DIR / name, newline="") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                week = int(row["Gestational Age (weeks)"])
                rows[week] = [
                    float(row[c])
                    for c in ["-3 SD", "-2 SD", "-1 SD", "0 SD", "1 SD", "2 SD", "3 SD"]
                ]
        tables[measure] = rows
    return tables


IG = _load_intergrowth()


def _ig_row(measure: str, ga_days: float) -> list[float]:
    table = IG[measure]
    weeks = ga_days / 7
    lo = max(min(int(math.floor(weeks)), max(table) - 1), min(table))
    frac = weeks - lo
    a, b = table[lo], table[lo + 1]
    return [x + (y - x) * frac for x, y in zip(a, b)]


def ig_value_mm(measure: str, ga_days: float, centile: float) -> float:
    z = _NORMAL.inv_cdf(centile / 100)
    row = _ig_row(measure, ga_days)
    z = max(-3.0, min(3.0, z))
    i = min(int(math.floor(z)) + 3, 5)
    frac = z - Z_COLUMNS[i]
    return row[i] + (row[i + 1] - row[i]) * frac


def ig_centile(measure: str, ga_days: float, value_mm: float) -> float:
    row = _ig_row(measure, ga_days)
    if value_mm <= row[0]:
        z = -3.0 - (row[0] - value_mm) / (row[1] - row[0])
    elif value_mm >= row[-1]:
        z = 3.0 + (value_mm - row[-1]) / (row[-1] - row[-2])
    else:
        i = next(k for k in range(6) if row[k] <= value_mm <= row[k + 1])
        z = Z_COLUMNS[i] + (value_mm - row[i]) / (row[i + 1] - row[i])
    return 100 * _NORMAL.cdf(z)


def ig_ega_weeks(measure: str, value_mm: float) -> float:
    """Gestational age (decimal weeks) at which value_mm is the median."""
    table = IG[measure]
    weeks = sorted(table)
    medians = [table[w][3] for w in weeks]
    if value_mm <= medians[0]:
        return float(weeks[0])
    for (w0, m0), (w1, m1) in zip(zip(weeks, medians), zip(weeks[1:], medians[1:])):
        if m0 <= value_mm <= m1:
            return w0 + (value_mm - m0) / (m1 - m0)
    return float(weeks[-1])


def crl_days(crl_mm: float) -> float:
    return 8.052 * math.sqrt(crl_mm) + 23.73


def hadlock_efw(ac: float, fl: float, hc: float, bpd: float) -> dict[str, float]:
    """Hadlock EFW in grams from AC/FL/HC/BPD in cm."""
    return {
        "AC\\FL\\HC": 10
        ** (1.326 - 0.00326 * ac * fl + 0.0107 * hc + 0.0438 * ac + 0.158 * fl),
        "AC\\FL": 10 ** (1.304 + 0.05281 * ac + 0.1938 * fl - 0.004 * ac * fl),
        "AC\\BPD": 10
        ** (
            1.1134
            + 0.05845 * ac
            - 0.000604 * ac * ac
            - 0.007365 * bpd * bpd
            + 0.000595 * bpd * ac
            + 0.1694 * bpd
        ),
    }


def efw_centile(grams: float, ga_days: float) -> float:
    ga = ga_days / 7
    median = math.exp(0.578 + 0.332 * ga - 0.00354 * ga * ga)
    return 100 * _NORMAL.cdf((grams / median - 1) / 0.127)


def mca_psv_median(ga_days: float) -> float:
    return math.exp(2.31 + 0.046 * ga_days / 7)


def t21_age_risk(age_at_delivery: int) -> int:
    p = 0.000627 + math.exp(-16.2395 + 0.286 * (age_at_delivery - 0.5))
    return round(1 / p)


def pct_display(p: float) -> str:
    if p < 3:
        return "<3%"
    if p > 97:
        return ">97%"
    return f"{round(p)}%"


def grams_to_lb_oz(grams: float) -> tuple[int, int]:
    oz_total = round(grams / 28.349523125)
    return oz_total // 16, oz_total % 16


# --- text -------------------------------------------------------------------


def join_text(parts) -> str:
    """Join tagged sentences into Observer free text.

    `parts` is a list of (subject, sentence) pairs and the strings "\\r" (line
    break) or "\\r\\r" (blank line). Sentences on one line are joined by one
    space. The subject tag is kept only in scenarios.py; the export has none.
    """
    out = ""
    for part in parts:
        if isinstance(part, str):
            out += part
            continue
        _subject, sentence = part
        if out and not out.endswith("\r"):
            out += " "
        out += sentence
    return out


def rtf(plain: str) -> str:
    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")

    lines = plain.split("\r")
    body = "\\par\r\n".join(esc(line) for line in lines)
    return (
        "{\\rtf1\\ansi\\ansicpg1252\\deff0{\\fonttbl{\\f0\\fswiss\\fcharset0 Arial;}}"
        "\r\n\\viewkind4\\uc1\\pard\\f0\\fs20 " + body + "\\par\r\n}\r\n"
    )


def comment(plain: str, *, with_rtf: bool) -> dict:
    return {"plain_text": plain, "formatted_text": rtf(plain) if with_rtf else ""}


# --- skeleton ---------------------------------------------------------------

KEEP_STR_KEYS = {"label", "required", "unit_of_measure"}
KEEP_STR_VALUES = {"Unspecified", "?"}
DROP_KEYS = {"required_condition_met"}


def blank(obj, key=None):
    """Reset every value of the template to an empty default."""
    if isinstance(obj, dict):
        return {k: blank(v, k) for k, v in obj.items() if k not in DROP_KEYS}
    if isinstance(obj, list):
        return []
    if isinstance(obj, str):
        if key in KEEP_STR_KEYS or obj in KEEP_STR_VALUES:
            return obj
        return ""
    if isinstance(obj, bool) or obj is None:
        return obj
    if isinstance(obj, (int, float)):
        return obj if key == "examiner_no" else 0
    return obj


def load_skeleton() -> dict:
    with open(TEMPLATE) as fh:
        template = json.load(fh)
    fetus = blank(template.pop("fetuses")[0])
    fetus["amioticfluid"]["amniotic_fluid"].pop("percentile_for_display", None)
    skel = blank(template)
    skel["fetus_template"] = fetus
    return skel


def insert_after(d_: dict, after: str, key: str, value) -> dict:
    out = {}
    for k, v in d_.items():
        out[k] = v
        if k == after:
            out[key] = value
    if key not in out:
        out[key] = value
    return out


# --- builders ---------------------------------------------------------------


class Ctx:
    """Shared state for one generated file."""

    def __init__(self, story: dict, exam: dict, rng: random.Random, recno: list[int]):
        self.story = story
        self.exam = exam
        self.rng = rng
        self.recno = recno
        self.dob = d(story["dob"])
        self.exam_date = d(exam["date"])
        self.edd = d(story["edd"])
        self.ga_days = 280 - (self.edd - self.exam_date).days
        if story["edd_from_lmp"]:
            assert d(story["lmp"]) + timedelta(days=280) == self.edd, story["name"]
        assert weeks_days(self.ga_days) == tuple(exam["ga"]), (
            exam["file"],
            self.ga_days,
        )
        if "crl_mm" in exam:
            assert round(crl_days(exam["crl_mm"])) == self.ga_days, exam["file"]
        self.bios: list[dict] = []


def build_measurement(ctx: Ctx, fetus_number: int, label: str, spec) -> dict:
    """One biometry row. `spec` is a target centile (INTERGROWTH measures) or a
    fixed value dict for measures without a growth chart."""
    rng = ctx.rng
    if label in ("AC", "BPD", "HC", "FL", "OFD"):
        mm = ig_value_mm(label, ctx.ga_days, spec)
        cm = round(mm / 10 + rng.uniform(-0.004, 0.004), 2)
        centile = ig_centile(label, ctx.ga_days, cm * 10)
        ega = round(ig_ega_weeks(label, cm * 10), 1)
        calculated = label != "OFD"
        return {
            "label": label,
            "value": cm,
            "decimal_places": 2,
            "unit_of_measure": "cm",
            "calculated_ega": ega if calculated else 0,
            "calculated_percentile": round(centile, 1) if calculated else 0,
            "percentile_for_display": pct_display(centile) if calculated else "",
            "include_in_avg_ga_calc": 1 if calculated else 0,
            "print_in_report": 1,
            "calculated_z_score": 0,
            "fetus_number": fetus_number,
        }
    value, unit = spec["value"], spec["unit"]
    if label == "CRL":
        return {
            "label": label,
            "value": value,
            "decimal_places": 2,
            "unit_of_measure": unit,
            "calculated_ega": decimal_weeks(round(crl_days(value * 10))),
            "calculated_percentile": 0,
            "percentile_for_display": "",
            "include_in_avg_ga_calc": 1,
            "print_in_report": 1,
            "calculated_z_score": 0,
            "fetus_number": fetus_number,
        }
    return {
        "label": label,
        "value": value,
        "decimal_places": spec.get("decimal_places", 2 if unit == "cm" else 1),
        "unit_of_measure": unit,
        "calculated_ega": spec.get("ega", 0),
        "calculated_percentile": 0,
        "percentile_for_display": "",
        "include_in_avg_ga_calc": spec.get("avg", 0),
        "print_in_report": 1,
        "calculated_z_score": 0,
        "fetus_number": fetus_number,
    }


def build_biometry(ctx: Ctx, fetus_number: int, spec: dict) -> dict:
    rows = [
        build_measurement(ctx, fetus_number, label, s)
        for label, s in spec["measurements"].items()
    ]
    by = {r["label"]: r for r in rows}
    out = {
        "measurements": rows,
        "efws": None,
        "ratios": None,
        "efw": None,
        "ga_us": None,
    }
    core = [by[k] for k in ("AC", "BPD", "HC", "FL") if k in by]
    if len(core) == 4:
        ega_days = round(sum(r["calculated_ega"] for r in core) / 4 * 7)
        out["ga_us"] = ega_days
        ac, bpd, hc, fl = (by[k]["value"] for k in ("AC", "BPD", "HC", "FL"))
        efws = hadlock_efw(ac, fl, hc, bpd)
        out["efw"] = efws["AC\\FL\\HC"]
        out["efws"] = [
            {
                "fetus_number": fetus_number,
                "label": f"EFW: {k}",
                "value": round(v, 3),
                "decimal_paces": 0,
                "calculated_percentile": round(efw_centile(v, ctx.ga_days), 1),
                "percentile_for_display": pct_display(efw_centile(v, ctx.ga_days)),
                "print_in_report": 1 if k == "AC\\FL\\HC" else 0,
                "range": "",
            }
            for k, v in sorted(efws.items(), key=lambda kv: kv[0] != "AC\\FL\\HC")
        ]
        # Expected ranges: INTERGROWTH-21st median ratio at this age, plus or
        # minus a fixed half-width. Cephalic index uses the age-independent
        # 70-86 range (Hadlock et al., 1981).
        med = {k: _ig_row(k, ctx.ga_days)[3] for k in ("HC", "AC", "FL", "BPD")}
        hc_ac, fl_ac, fl_bpd = (
            med["HC"] / med["AC"],
            med["FL"] / med["AC"] * 100,
            med["FL"] / med["BPD"] * 100,
        )
        ratios = [
            ("HC/AC", round(hc / ac, 3), 2, f"{hc_ac - 0.09:.2f} - {hc_ac + 0.09:.2f}"),
            ("FL/AC", round(fl / ac * 100, 3), 0, f"{fl_ac - 2:.0f} - {fl_ac + 2:.0f}"),
            (
                "FL/BPD",
                round(fl / bpd * 100, 3),
                0,
                f"{fl_bpd - 8:.0f} - {fl_bpd + 8:.0f}",
            ),
        ]
        if "OFD" in by:
            ratios.append(
                ("Ceph Index", round(bpd / by["OFD"]["value"] * 100, 3), 0, "70 - 86")
            )
        out["ratios"] = [
            {
                "label": label,
                "value": value,
                "decimal_paces": places,
                "calculated_percentile": 0,
                "percentile_for_display": "",
                "print_in_report": 1,
                "range": rng_text,
                "fetus_number": fetus_number,
            }
            for label, value, places, rng_text in ratios
        ]
    elif "CRL" in by:
        out["ga_us"] = round(crl_days(by["CRL"]["value"] * 10))
    return out


def build_anatomy(spec: dict, gender: str) -> tuple[list, str]:
    regions = []
    printed = []
    for label, details in ANATOMY_REGIONS:
        r = spec["regions"].get(label, spec.get("default", "Normal"))
        state, print_flag = (
            (r, None) if isinstance(r, str) else (r["state"], r.get("print"))
        )
        if print_flag is None:
            print_flag = 0 if state == "Unseen" else 1
        main_txt = MAIN_TXT[label][state]
        main = {
            "label": label,
            "anat_state": state,
            "print_in_report": print_flag,
            "main_txt": main_txt,
            "required": "No",
        }
        detail_states = spec.get("details", {}).get(label, {})
        detail = None
        if details is not None:
            detail = []
            for det in details:
                det_state = detail_states.get(
                    det, "Unseen" if state == "Unseen" else "Normal"
                )
                detail.append(
                    {
                        "label": det,
                        "anat_det_state": det_state,
                        "print_in_report": 0 if det_state == "Unseen" else 1,
                        "required": "No",
                    }
                )
        anomalies = spec.get("anomalies", {}).get(label)
        regions.append(
            {
                "main": main,
                "detail": detail,
                "anomalies": [
                    {"abnormal_or_normal_variant": "Abnormal", "description": a}
                    for a in anomalies
                ]
                if anomalies
                else None,
            }
        )
        if print_flag:
            text = main_txt
            if "<gender>" in text:
                text = (
                    text.replace("<gender>", gender.lower())
                    if gender != "Unspecified"
                    else text.replace("<gender> ", "")
                )
            printed.append(text)
    return regions, " ".join(printed)


def build_echo_anatomy(performed: bool) -> list:
    return [
        {
            "main": {
                "label": label,
                "anat_state": "Normal" if performed else "Unseen",
                "print_in_report": 1 if performed else 0,
                "main_txt": "",
                "required": "No",
            },
            "detail": None,
            "anomalies": None,
        }
        for label in ECHO_LABELS
    ]


def build_impression_text(ctx: Ctx, f: dict, bio: dict, numbered: bool) -> str:
    lines = list(f["impression_head"])
    if bio["ga_us"]:
        us_edd = ctx.exam_date + timedelta(days=280 - bio["ga_us"])
        lines.append(
            f"{ga_text(bio['ga_us'])} by this ultrasound. (EDD = {edd_text(us_edd)})"
        )
    if ctx.story.get("lmp_line"):
        lmp = d(ctx.story["lmp"])
        lines.append(
            f"{ga_text((ctx.exam_date - lmp).days)} by {ctx.story['dating_label']}. "
            f"(EDD = {edd_text(lmp + timedelta(days=280))})"
        )
    else:
        lines.append(
            f"{ga_text(ctx.ga_days)} by {ctx.story['dating_label']}. "
            f"(EDD = {edd_text(ctx.edd)})"
        )
    if bio["efw"]:
        g = bio["efw"]
        lb, oz = grams_to_lb_oz(g)
        lines.append(
            f"Estimated Fetal Weight = {round(g)} grams Hadlock 85 (AC, FL, HC)"
        )
        lines.append(
            f"Estimated Fetal Weight = {lb} lbs {oz} oz Hadlock 85 (AC, FL, HC)"
        )
    lines.extend(f.get("impression_tail", []))
    if numbered:
        lines = [f"{i}. {line}" for i, line in enumerate(lines, 1)]
    return "\r".join(lines) + "\r"


def fill_fluid(af: dict, fluid: dict) -> None:
    af.update(
        {
            "done": 1,
            "afi_done": 1 if "quadrants" in fluid else 0,
            "amniotic_fluid_volume": fluid["volume"],
        }
    )
    if "quadrants" in fluid:
        q = fluid["quadrants"]
        af["afi_total"] = round(sum(q), 1)
        for i, v in enumerate(q, 1):
            af[f"quadrant_{i}"] = v
    if "lvp" in fluid:
        af["largest_vertical_pocket"] = fluid["lvp"]


def checklist(items: list[str]) -> list[dict]:
    return [
        {"checked": 1, "description": t, "other_text": "", "outcome": 0} for t in items
    ]


def fill_procedures(fetus: dict, f: dict) -> None:
    if "amnio" in f:
        a = f["amnio"]
        am = fetus["amniocentesis"]
        am["amniocentesis"].update(a["fields"])
        am["amnio_types"] = checklist(a["types"])
        am["amnio_tests"] = checklist(a["tests"])
        am["amniocentesis_comment"] = comment(join_text(a["comment"]), with_rtf=True)
        am["performed_by"] = person(a["by"])
    if "cvs" in f:
        c = f["cvs"]
        fb = fetus["fbscvs"]
        fb["cvs"].update(c["fields"])
        fb["cvs_tests"] = checklist(c["tests"])
        fb["cvs_comment"] = comment(join_text(c["comment"]), with_rtf=False)
        fb["cvs_performed_by"] = person(c["by"])


def build_impression(ctx: Ctx, f: dict) -> dict:
    """Per-fetus impression: anomaly list plus comment boxes; {} when empty."""
    imp: dict = {}
    if f.get("anomalies_flat"):
        imp["fetus_anomalies"] = []
        for descr in f["anomalies_flat"]:
            imp["fetus_anomalies"].append(
                {"fh_rec_no": ctx.recno[0], "descr": descr, "abnom_or_nrml_var": 2}
            )
            ctx.recno[0] += 1
    for key in ("anatomy_comments", "echo_comments", "fetus_general_comments"):
        if key in f:
            imp[key] = comment(join_text(f[key]), with_rtf=False)
    return imp


def build_fetus(ctx: Ctx, skel: dict, f: dict) -> tuple[dict, dict]:
    fetus = copy.deepcopy(skel["fetus_template"])
    n = f["number"]
    bio = (
        build_biometry(ctx, n, f["biometry"])
        if f.get("biometry")
        else {
            "measurements": None,
            "efws": None,
            "ratios": None,
            "efw": None,
            "ga_us": None,
        }
    )
    anatomy, anatomy_text = build_anatomy(f["anatomy"], f["gender"])

    head = fetus["fetus"]
    head.update(
        {
            "fetus_number": n,
            "fetus_death": f.get("death", 0),
            "fetus_seen": 1,
            "fetus_growth": f["growth"],
            "fetus_presentation": f["presentation"],
            "multi_fetus_position_left_right": f.get("left_right", "Unspecified"),
            "gender": f["gender"],
            "ga_by_sonography": decimal_weeks(bio["ga_us"]) if bio["ga_us"] else 0,
            "heart_movement_seen": f.get("heart_seen", "Seen"),
            "heart_bpm": f["bpm"],
            "heart_rate_is": f.get("heart_rate_is", "Regular"),
            "fetal_echo_performed": 1 if f.get("echo") else 0,
            "impression_text": build_impression_text(
                ctx, f, bio, ctx.story["numbered"]
            ),
            "anatomy_text": anatomy_text,
            "echo_text": f.get("echo", {}).get("echo_text", ""),
        }
    )
    if "iugr" in f:
        fetus["fetus"] = insert_after(
            head, "fetus_growth", "iugr_possible_or_probable", f["iugr"]
        )
    fill_fluid(fetus["amioticfluid"]["amniotic_fluid"], f["fluid"])
    fill_procedures(fetus, f)
    fetus["anatomy"] = anatomy
    fetus["fetal_echo_anatomy"] = build_echo_anatomy(bool(f.get("echo")))
    if "bpp" in f:
        fetus["bpp"].update(f["bpp"])
    fetus["efws"] = bio["efws"]
    if "firsttrimester" in f:
        fetus["firsttrimester"].update(f["firsttrimester"])
    for vessel, values in f.get("vessels", {}).items():
        fetus["fetalvessels"][vessel].update(values)
    mca = fetus["fetalvessels"]["middle_cerebral_artery"]
    if mca["peak_systolic_velocity"]:
        mca["peak_systolic_velocity_mom"] = round(
            mca["peak_systolic_velocity"] / mca_psv_median(ctx.ga_days), 2
        )

    fetus["impression"] = build_impression(ctx, f)
    fetus["measurements"] = bio["measurements"]
    if "nst" in f:
        fetus["nst"].update(f["nst"])
    fetus["placenta"].update({"done": 1, **f["placenta"]})
    fetus["ratios"] = bio["ratios"]
    fetus["uards"]["uards"]["maternal_age_risk"] = t21_age_risk(
        age_on(ctx.dob, ctx.edd)
    )
    return fetus, bio


def build_exam_file(story: dict, exam: dict, skel: dict, recno: list[int]) -> dict:
    rng = random.Random(f"{SEED_PREFIX}:{exam['file']}")
    ctx = Ctx(story, exam, rng, recno)
    out = copy.deepcopy({k: v for k, v in skel.items() if k != "fetus_template"})

    fetuses, bios = [], []
    for f in exam["fetuses"]:
        f = f(ctx) if callable(f) else f
        fetus, bio = build_fetus(ctx, skel, f)
        fetuses.append(fetus)
        bios.append(bio)
    ctx.bios = bios

    lmp = story.get("lmp")
    e = out["exam"]
    e.update(
        {
            "site_name": story["site"],
            "patient": {
                "first_name": "Sally",
                "last_name": story["name"],
                "b_date": story["dob"],
            },
            "ob_gyn_history": {**e["ob_gyn_history"], **story["history"]},
            "scope_name": "Limited OB Exam",
            "accession_id": exam["accession"],
            "exm_locator": exam["accession"],
            "exm_date": exam["date"],
            "fetus_count": len(fetuses),
            "exm_signed": 1,
            "pt_age_at_exam": age_on(ctx.dob, ctx.exam_date),
            "lmp": lmp or "0001-01-01",
            "pt_age_at_edd": age_on(ctx.dob, ctx.edd),
            "disc_perc": exam.get("disc_perc", 0),
            "ga_by_dates": decimal_weeks((ctx.exam_date - d(lmp)).days) if lmp else 0,
            "ga_by_working_edd": decimal_weeks(ctx.ga_days),
            "examIcd10Indication": [
                {"code": c, "description": t} for c, t in exam["icd10"]
            ],
            "examReferring": [
                person(p) for p in exam.get("referring", story["referring"])
            ],
            "examTypes": None,
            "examHL7Orders": [
                {
                    "accession_num": f"SYNACC{exam['code']}{chr(65 + i)}",
                    "order_code": HL7_ORDER_CODES[descr],
                    "order_descr": descr,
                    "order_num": f"SYNORD{exam['code']}{chr(65 + i)}",
                }
                for i, descr in enumerate(exam["orders"])
            ],
        }
    )

    # Menu defaults for maternal sections the story leaves untouched.
    out["cervix"]["cervix"]["normal"] = "Unspecified"
    out["uterus"]["uterus"]["seen"] = "Unspecified"
    for section, values in exam.get("maternal", {}).items():
        target = out
        for part in section.split("."):
            target = target[part]
        if isinstance(values, dict):
            target.update(values)

    if "fibroids" in exam:
        out["uterus"] = insert_after(
            out["uterus"], "uterus_anomalies", "fibroid", exam["fibroids"]
        )
    if "masses" in exam:
        out["adnexa"]["masses"] = exam["masses"]

    texts = exam["texts"](ctx) if callable(exam["texts"]) else exam["texts"]
    out["finalize"] = build_finalize(exam, texts, out["finalize"])

    ordered = {}
    for k, v in out.items():
        ordered[k] = v
        if k == "finalize" and "consult" in texts:
            ordered["consult"] = comment(
                join_text(texts["consult"]), with_rtf=exam.get("consult_rtf", False)
            )
    ordered["fetuses"] = fetuses
    return ordered


def build_finalize(exam: dict, texts: dict, fz: dict) -> dict:
    new_fz = {
        "generalComment": comment(
            join_text(texts["general"]), with_rtf=exam.get("general_rtf", False)
        )
    }
    if "sonographer" in texts:
        s = texts["sonographer"]
        if s == "":
            new_fz["sonographerComment"] = {"plain_text": "", "formatted_text": ""}
        elif isinstance(s, dict) and s.get("rtf_only"):
            new_fz["sonographerComment"] = {
                "plain_text": "",
                "formatted_text": rtf(join_text(s["parts"])),
            }
        else:
            new_fz["sonographerComment"] = comment(join_text(s), with_rtf=False)
    new_fz["recommendations"] = []
    new_fz["probes"] = [PROBES[p] for p in exam["probes"]]
    staff = exam["staff_roles"]
    if "examiner_one" in staff:
        new_fz["examinerOne"] = person(staff["examiner_one"], examiner_no=1)
    new_fz["examinerTwo"] = person(staff["examiner_two"], examiner_no=2)
    new_fz["attendingMD"] = person(staff["attending"], examiner_no=3)
    new_fz["examIcd10Diagnosis"] = fz["examIcd10Diagnosis"]
    new_fz["signingHistory"] = {"unsigned_reason": ""}
    return new_fz


def render(obj: dict) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def load_scenarios():
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(
        "observer_scenarios", HERE / "scenarios.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def generate() -> dict[str, str]:
    scenarios = load_scenarios()
    skel = load_skeleton()
    recno = [900001]
    files: dict[str, str] = {}
    for story in scenarios.STORIES:
        for exam in story["exams"]:
            files[exam["file"]] = render(build_exam_file(story, exam, skel, recno))
    return files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit 1 if any generated file differs from the file on disk",
    )
    args = parser.parse_args(argv)
    files = generate()
    stale = []
    for name, text in files.items():
        path = TESTS_DATA / name
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(name)
        else:
            path.write_text(text, encoding="utf-8")
    if args.check:
        for name in stale:
            sys.stdout.write(f"out of date: {name}\n")
        return 1 if stale else 0
    sys.stdout.write(f"wrote {len(files)} files to {TESTS_DATA}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
