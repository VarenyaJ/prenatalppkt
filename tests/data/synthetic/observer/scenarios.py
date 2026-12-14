"""Invented stories behind the synthetic Observer fixtures.

Every name, date, place, number and sentence here is made up. Each story
fixes one timeline (date of birth, dating, exam dates) and one set of
findings; `generate_observer_fixtures.py` computes every derived value
(ages, gestational ages, biometry, EFW, ratios) from it.

Free text is a list of (subject, sentence) pairs plus "\\r" / "\\r\\r" line
breaks. The subject tag says who the sentence is about:
"mother", "fetus:1", "fetus:2", "both_fetuses", "family", "procedure" or
"exam". The tags are the reference labels for maternal-versus-fetal
sentence tagging; the generated JSON carries no tags.

HPO terms per story (checked against hp.json) are listed in `HPO` so a
test can compare them with what the builder extracts. Terms marked
"excluded" are stated as absent in the text.

ICD-10-CM codes are checked against the CMS FY2026 code list.
"""

from __future__ import annotations

from datetime import date

SITE = "Synthetic Washington Heights MFM Unit"
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()


def date_words(day: date) -> str:
    return f"{MONTHS[day.month - 1]} {day.day} {day.year}"


def lmp(ctx) -> date:
    return date.fromisoformat(ctx.story["lmp"])


BR = "\r"
PARA = "\r\r"


def centile_words(p: float) -> str:
    if p < 1:
        return "below the 1st centile"
    if p < 3:
        return "below the 3rd centile"
    if p < 5:
        return "below the 5th centile"
    if p > 97:
        return "above the 97th centile"
    n = round(p)
    suffix = (
        "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    )
    return f"at the {n}{suffix} centile"


def efw_grams(ctx, i: int = 0) -> int:
    return round(ctx.bios[i]["efw"])


def efw_centile(ctx, i: int = 0) -> float:
    return ctx.bios[i]["efws"][0]["calculated_percentile"]


def centile_of(ctx, label: str, i: int = 0) -> float:
    return next(
        m["calculated_percentile"]
        for m in ctx.bios[i]["measurements"]
        if m["label"] == label
    )


# --- Farah Sally ------------------------------------------------------------
# 20w1d detailed anatomy scan. Mild left ventriculomegaly and an echogenic
# focus in the left ventricle; fetal echo the same day is normal otherwise.
# Treated maternal hypothyroidism appears in the consult only.


def farah_texts(ctx) -> dict:
    g, c = efw_grams(ctx), efw_centile(ctx)
    assert 20 < c < 80, c
    return {
        "general": [
            (
                "mother",
                "The patient is a 40-year-old G2P1 referred at 20 weeks 1 day for a "
                "detailed fetal anatomy scan on account of maternal age.",
            ),
            (
                "exam",
                "Dating is by last menstrual period and agrees with an 8-week scan.",
            ),
            PARA,
            (
                "fetus:1",
                f"Fetal growth is appropriate, with an estimated weight of {g} grams "
                f"({centile_words(c)}).",
            ),
            ("fetus:1", "Amniotic fluid is normal in amount."),
            PARA,
            (
                "fetus:1",
                "The atrium of the left lateral ventricle measures 11.0 mm, in keeping "
                "with mild ventriculomegaly.",
            ),
            (
                "fetus:1",
                "The right lateral ventricle measures 7.4 mm at the same level.",
            ),
            (
                "fetus:1",
                "The cavum septi pellucidi and the corpus callosum region look "
                "unremarkable for this age.",
            ),
            (
                "fetus:1",
                "A single small bright echo sits in the left ventricle of the heart, an "
                "echogenic intracardiac focus.",
            ),
            (
                "fetus:1",
                "There is no evidence of hydrops, ascites or pleural effusion.",
            ),
            PARA,
            (
                "procedure",
                "A fetal echocardiogram done at the same visit shows a structurally "
                "normal heart.",
            ),
            (
                "mother",
                "Transvaginal views of the cervix show a closed cervix 3.9 cm long "
                "with no funneling.",
            ),
            PARA,
            (
                "exam",
                "The mild ventricular enlargement may be an isolated variant but can go "
                "with chromosome differences, infection or other brain findings.",
            ),
            (
                "exam",
                "Genetic counseling took place today; the consult note has details.",
            ),
            (
                "exam",
                "Plan: repeat scan in 4 weeks, fetal brain MRI near 24 weeks if the "
                "atrium stays above 10 mm.",
            ),
        ],
        "sonographer": [
            ("exam", "Ventricle images stored in axial and coronal planes."),
            (
                "exam",
                "The first sweep of the face was limited by a hand near the mouth; later "
                "images were adequate.",
            ),
        ],
        "consult": [
            ("exam", "Genetic Counseling Note"),
            PARA,
            ("exam", "Reason for visit:"),
            BR,
            (
                "fetus:1",
                "Mild left ventriculomegaly (11.0 mm) and a left ventricular echogenic "
                "focus at 20 weeks 1 day.",
            ),
            PARA,
            ("exam", "Maternal history:"),
            BR,
            (
                "mother",
                "1. Hypothyroidism since age 31, on levothyroxine 75 mcg daily, with "
                "normal thyroid tests this trimester.",
            ),
            BR,
            ("mother", "2. One earlier term vaginal birth, uncomplicated."),
            BR,
            (
                "mother",
                "3. No fevers, rashes or known infectious contacts in this pregnancy.",
            ),
            PARA,
            ("exam", "Family history:"),
            BR,
            (
                "family",
                "Both sides of the family report no birth defects, learning problems or "
                "childhood hearing loss.",
            ),
            ("family", "The couple is not related by blood."),
            PARA,
            ("exam", "Fetal findings reviewed:"),
            BR,
            ("fetus:1", "1. Left lateral ventricle 11.0 mm at the atrium."),
            BR,
            ("fetus:1", "2. Echogenic focus, left ventricle."),
            BR,
            (
                "fetus:1",
                "3. No fluid collections in the fetal chest or abdomen and no skin "
                "edema.",
            ),
            PARA,
            ("exam", "Discussion:"),
            BR,
            (
                "exam",
                "We went over what mild ventricular enlargement can mean, from a normal "
                "variant to a sign of an underlying condition.",
            ),
            ("exam", "The options offered were:"),
            BR,
            (
                "procedure",
                "- amniocentesis for chromosomal microarray plus CMV and "
                "toxoplasma PCR;",
            ),
            BR,
            ("mother", "- maternal blood tests for CMV and toxoplasma antibodies;"),
            BR,
            ("procedure", "- serial ultrasound and fetal MRI."),
            PARA,
            ("exam", "Plan:"),
            BR,
            (
                "mother",
                "The patient had maternal serology drawn today and will decide about "
                "amniocentesis after the results return.",
            ),
        ],
    }


FARAH = {
    "name": "Farah",
    "dob": "1985-09-06",
    "lmp": "2025-12-29",
    "edd": "2026-10-05",
    "edd_from_lmp": True,
    "dating_label": "menstrual dates",
    "numbered": True,
    "site": SITE,
    "history": {"gravida": 2, "f_term": 1, "para": 1, "liv_children": 1},
    "referring": ["specimen"],
    "hpo": [
        ("HP:0010952", "Mild fetal ventriculomegaly", "fetus:1", "present"),
        ("HP:0010942", "Echogenic intracardiac focus", "fetus:1", "present"),
        ("HP:0001789", "Hydrops fetalis", "fetus:1", "excluded"),
        ("HP:0001541", "Ascites", "fetus:1", "excluded"),
        ("HP:0002202", "Pleural effusion", "fetus:1", "excluded"),
    ],
    "exams": [
        {
            "file": "Farah_Sally_pretty.json",
            "accession": "SYNFAR01-U-1-1",
            "code": "FAR11",
            "date": "2026-05-19",
            "ga": (20, 1),
            "icd10": [
                (
                    "O09.529",
                    "Supervision of elderly multigravida, unspecified trimester",
                )
            ],
            "orders": [
                "OB SONO DETAILED / HIGH RISK FETAL ANATOMY",
                "OB SONO TRANSVAGINAL ULTRASOUND",
            ],
            "probes": ["abdominal", "vaginal"],
            "staff_roles": {
                "examiner_one": "proba",
                "examiner_two": "exempla",
                "attending": "testa",
            },
            "general_rtf": True,
            "maternal": {
                "cervix.cervix": {
                    "done": 1,
                    "normal": "Normal",
                    "cervicx_length_supine": 3.9,
                    "funneling": "No",
                    "response_to_valsalva": "No",
                    "dynamic_chngs": "No",
                    "exam_performed_by_us": 1,
                },
                "uterus.uterus": {"done": 1, "seen": "Visualized"},
                "hist_phys_vitals.vital_signs": {
                    "initial_blood_pressure_sys": 112,
                    "initial_blood_pressure_dia": 70,
                    "initial_plood_uressurelse": 76,
                    "height_feet": 5,
                    "height_inches": 6,
                    "weight_lb": 158,
                    "time_vitals_rec_init": "08:50",
                    "bmi": 25.5,
                },
            },
            "texts": farah_texts,
            "fetuses": [
                {
                    "number": 1,
                    "growth": "Normal",
                    "iugr": "Possible",
                    "presentation": "Breech",
                    "gender": "Female",
                    "bpm": 148,
                    "biometry": {
                        "measurements": {
                            "AC": 48,
                            "BPD": 55,
                            "HC": 58,
                            "FL": 44,
                            "OFD": 60,
                            "Cerebellum": {
                                "value": 2.0,
                                "unit": "cm",
                                "decimal_places": 1,
                            },
                            "Cisterna Magna": {"value": 5.2, "unit": "mm"},
                            "Nuchal Fold": {"value": 4.3, "unit": "mm"},
                            "Lateral Vent left": {"value": 11.0, "unit": "mm"},
                            "Lateral Vent right": {"value": 7.4, "unit": "mm"},
                        }
                    },
                    "anatomy": {
                        "regions": {"Head": "Abnormal", "Heart": "Abnormal"},
                        "details": {
                            "Head": {"Lateral Ventricles": "Abnormal"},
                            "Heart": {"Four Chamber View": "Abnormal"},
                        },
                        "anomalies": {
                            "Head": ["Ventriculomegaly"],
                            "Heart": ["Echogenic Focus"],
                        },
                    },
                    "anomalies_flat": ["Ventriculomegaly", "Echogenic Focus"],
                    "impression_head": [
                        "Singleton IUP",
                        "Regular fetal heart rate of 148 bpm",
                        "Posterior placenta",
                    ],
                    "impression_tail": ["Ventriculomegaly", "Echogenic Focus"],
                    "fluid": {"volume": "Normal", "quadrants": [3.6, 3.9, 3.2, 3.4]},
                    "placenta": {
                        "posterior_pos": 1,
                        "grade": "I",
                        "previa": "No Previa",
                    },
                    "echo": {
                        "echo_text": "Fetal echo: situs solitus; apical and subcostal four-chamber "
                        "views symmetric; atrioventricular and ventriculoarterial connections "
                        "concordant; outflow tracts cross normally; aortic and ductal arches "
                        "left-sided; echogenic focus in the left ventricle; regular rhythm at "
                        "148 bpm."
                    },
                    "anatomy_comments": [
                        (
                            "fetus:1",
                            "Head: left lateral ventricle 11.0 mm at the atrium (mild "
                            "ventriculomegaly); right lateral ventricle 7.4 mm; midline intact.",
                        ),
                        BR,
                        (
                            "fetus:1",
                            "Heart: echogenic focus in the left ventricle; the four-chamber "
                            "view is otherwise normal.",
                        ),
                    ],
                    "echo_comments": [
                        ("exam", "Fetal Echo Summary:"),
                        BR,
                        ("fetus:1", "Structurally normal heart for 20 weeks."),
                        BR,
                        (
                            "fetus:1",
                            "Left ventricular echogenic focus without effect on function.",
                        ),
                        BR,
                        ("fetus:1", "Heart rhythm regular."),
                    ],
                    "fetus_general_comments": [
                        ("fetus:1", "Frequent fetal movement throughout the scan.")
                    ],
                }
            ],
        }
    ],
}

STORIES = [FARAH]
