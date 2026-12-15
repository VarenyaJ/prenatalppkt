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

from datetime import date, timedelta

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


# --- Gwendolyn Sally --------------------------------------------------------
# IVF dichorionic-diamniotic twins at 23w0d. Twin A normal. Twin B has
# hyperechoic bowel and is about 14% lighter; amniocentesis of twin B's sac.


def gwendolyn_texts(ctx) -> dict:
    ga_, gb = efw_grams(ctx, 0), efw_grams(ctx, 1)
    disc = round((ga_ - gb) / ga_ * 100)
    assert 10 <= disc < 20, disc
    assert efw_centile(ctx, 1) >= 10, efw_centile(ctx, 1)
    assert disc == ctx.exam["disc_perc"], (disc, ctx.exam["disc_perc"])
    return {
        "general": [
            (
                "mother",
                "The patient is a 39-year-old G1P0 carrying twins after IVF with a "
                "day-5 embryo transfer on "
                + date_words(lmp(ctx) + timedelta(days=19))
                + ".",
            ),
            (
                "exam",
                "This visit is for detailed anatomy and growth at 23 weeks 0 days.",
            ),
            (
                "both_fetuses",
                "The pregnancy is dichorionic and diamniotic, with a thick "
                "dividing membrane and a twin peak sign.",
            ),
            PARA,
            (
                "fetus:1",
                f"Twin A lies on the maternal right in cephalic presentation; the "
                f"estimated weight is {ga_} grams ({centile_words(efw_centile(ctx, 0))}).",
            ),
            ("fetus:1", "Twin A anatomy looks normal on every view obtained."),
            BR,
            (
                "fetus:2",
                f"Twin B lies on the maternal left in breech presentation; the "
                f"estimated weight is {gb} grams ({centile_words(efw_centile(ctx, 1))}).",
            ),
            (
                "fetus:2",
                "Twin B bowel is hyperechoic, about as bright as the iliac bone.",
            ),
            ("fetus:2", "The rest of the twin B anatomy looks normal."),
            BR,
            (
                "both_fetuses",
                f"The weight difference is {disc}%, under the 20% discordance cut-off.",
            ),
            ("both_fetuses", "No hydrops in either twin."),
            ("both_fetuses", "Each sac has a normal deepest pocket of fluid."),
            PARA,
            (
                "procedure",
                "An amniocentesis of the twin B sac was done today for chromosomal "
                "microarray and CMV PCR.",
            ),
            PARA,
            (
                "exam",
                "Hyperechoic bowel may be isolated but is also seen with chromosome "
                "differences, cystic fibrosis, CMV and swallowed blood.",
            ),
            ("mother", "Cystic fibrosis carrier screening is advised for the patient."),
            ("family", "Carrier screening of the partner is advised as well."),
            ("exam", "Growth scans every 2 weeks are planned."),
        ],
        "sonographer": [
            ("exam", "Membrane insertion imaged before and after the procedure.")
        ],
    }


def gwendolyn_amnio_comment() -> list:
    return [
        (
            "procedure",
            "Amniocentesis of the twin B sac (maternal left) under continuous "
            "ultrasound guidance with a 22-gauge needle, one pass.",
        ),
        BR,
        (
            "procedure",
            "20 mL of clear fluid sent for rapid FISH, chromosomal microarray and "
            "CMV PCR.",
        ),
        BR,
        (
            "both_fetuses",
            "The dividing membrane was seen clearly before and after the needle "
            "was withdrawn.",
        ),
        BR,
        ("fetus:2", "Twin B heart rate after the procedure: 146 bpm."),
    ]


GWENDOLYN = {
    "name": "Gwendolyn",
    "dob": "1986-10-07",
    "lmp": "2026-01-12",
    "edd": "2026-10-19",
    "edd_from_lmp": True,
    "dating_label": "IVF transfer",
    "numbered": True,
    "site": SITE,
    "history": {"gravida": 1},
    "referring": ["placebo"],
    "hpo": [
        ("HP:0010943", "Echogenic fetal bowel", "fetus:2", "present"),
        ("HP:0001789", "Hydrops fetalis", "fetus:1", "excluded"),
        ("HP:0001789", "Hydrops fetalis", "fetus:2", "excluded"),
    ],
    "exams": [
        {
            "file": "Gwendolyn_Sally_pretty.json",
            "accession": "SYNGWE01-U-1-1",
            "code": "GWE11",
            "date": "2026-06-22",
            "ga": (23, 0),
            "disc_perc": 14,
            "icd10": [
                (
                    "O09.819",
                    "Supervision of pregnancy resulting from assisted reproductive "
                    "technology, unspecified trimester",
                ),
                (
                    "O09.519",
                    "Supervision of elderly primigravida, unspecified trimester",
                ),
                (
                    "O35.8XX0",
                    "Maternal care for other (suspected) fetal abnormality and damage, "
                    "not applicable or unspecified",
                ),
            ],
            "orders": [
                "OB SONO DETAILED / HIGH RISK FETAL ANATOMY",
                "OB SONO AMNIOCENTESIS",
                "OB SONO DOPPLER UMBILICAL ARTERY",
            ],
            "probes": ["abdominal"],
            "staff_roles": {
                "examiner_one": "muster",
                "examiner_two": "proba",
                "attending": "testa",
            },
            "maternal": {
                "cervix.cervix": {
                    "done": 1,
                    "normal": "Normal",
                    "cervicx_length_supine": 3.6,
                    "funneling": "No",
                    "exam_performed_by_us": 1,
                },
                "uterus.uterus": {"done": 1, "seen": "Visualized"},
            },
            "texts": gwendolyn_texts,
            "fetuses": [
                {
                    "number": 1,
                    "growth": "Normal",
                    "iugr": "Possible",
                    "presentation": "Cephalic",
                    "left_right": "Right",
                    "gender": "Male",
                    "bpm": 152,
                    "biometry": {
                        "measurements": {
                            "AC": 70,
                            "BPD": 62,
                            "HC": 60,
                            "FL": 72,
                            "OFD": 50,
                        }
                    },
                    "anatomy": {"regions": {}},
                    "impression_head": [
                        "Twin IUP, dichorionic diamniotic",
                        "Twin A",
                        "Regular fetal heart rate of 152 bpm",
                        "Anterior placenta",
                    ],
                    "fluid": {"volume": "Normal", "lvp": 5.2},
                    "placenta": {
                        "anterior_pos": 1,
                        "grade": "I",
                        "previa": "No Previa",
                    },
                    "vessels": {
                        "umbilical_artery": {
                            "done": 1,
                            "systolic_diastolic_ratio": 3.3,
                            "resistance_index": 0.7,
                            "pulsatility_index": 1.12,
                            "absent_end_diastolic_velocity": "No",
                            "reverse_flow": "No",
                        }
                    },
                },
                {
                    "number": 2,
                    "growth": "Normal",
                    "iugr": "Possible",
                    "presentation": "Breech",
                    "gender": "Female",
                    "bpm": 146,
                    "biometry": {
                        "measurements": {
                            "AC": 20,
                            "BPD": 34,
                            "HC": 36,
                            "FL": 28,
                            "OFD": 30,
                        }
                    },
                    "anatomy": {
                        "regions": {"Abd. Cav.": "Abnormal"},
                        "details": {"Abd. Cav.": {"Bowel": "Abnormal"}},
                        "anomalies": {"Abd. Cav.": ["Hyperechoic bowel"]},
                    },
                    "anomalies_flat": ["Hyperechoic bowel"],
                    "impression_head": [
                        "Twin IUP, dichorionic diamniotic",
                        "Twin B",
                        "Regular fetal heart rate of 146 bpm",
                        "Posterior placenta",
                    ],
                    "impression_tail": ["Hyperechoic bowel"],
                    "fluid": {"volume": "Normal", "lvp": 4.8},
                    "placenta": {
                        "posterior_pos": 1,
                        "grade": "I",
                        "previa": "No Previa",
                    },
                    "vessels": {
                        "umbilical_artery": {
                            "done": 1,
                            "systolic_diastolic_ratio": 3.5,
                            "resistance_index": 0.71,
                            "pulsatility_index": 1.18,
                            "absent_end_diastolic_velocity": "No",
                            "reverse_flow": "No",
                        }
                    },
                    "amnio": {
                        "fields": {
                            "done": 1,
                            "us_guidance": 1,
                            "attempts": 1,
                            "needle_gauge": 22,
                            "cc_fluid_wd": 20,
                            "fluid_char": "Clear Fluid",
                            "trans_plac": "No",
                            "comps": "No",
                            "post_procedure_fetal_heart_motion": "Yes",
                            "post_procedure_rh_factor": "Positive",
                            "post_procedure_rhogam_admin": "No",
                        },
                        "types": ["Genetic"],
                        "tests": ["FISH", "Genetic", "Other"],
                        "comment": gwendolyn_amnio_comment(),
                        "by": "testa",
                    },
                },
            ],
        }
    ],
}


# --- Hermione Sally ---------------------------------------------------------
# First-trimester scan. Uncertain LMP gives 14w0d; CRL 58 mm gives 12w1d, so
# the pregnancy is redated. NT 3.9 mm, nasal bone seen, transabdominal CVS.
# Maternal right corpus luteum cyst.


def hermione_texts(ctx) -> dict:
    return {
        "general": [
            (
                "mother",
                "The patient is a 38-year-old G1P0 seen for a first-trimester "
                "assessment.",
            ),
            (
                "mother",
                "The patient is unsure of the last menstrual period, which would put "
                "the pregnancy at 14 weeks 0 days.",
            ),
            PARA,
            (
                "fetus:1",
                "One live intrauterine embryo is seen with a crown-rump length of "
                "58 mm, equal to 12 weeks 1 day.",
            ),
            (
                "exam",
                "The two estimates differ by more than 7 days, so the due date is reset "
                "by crown-rump length to " + date_words(ctx.edd) + ".",
            ),
            PARA,
            ("fetus:1", "The nuchal translucency is increased at 3.9 mm."),
            ("fetus:1", "The nasal bone is present."),
            (
                "fetus:1",
                "Stomach, bladder and abdominal wall look as expected for 12 weeks.",
            ),
            ("fetus:1", "No hydrops is seen."),
            PARA,
            (
                "mother",
                "The right ovary holds a 3.1 cm thick-walled cyst with a ring of "
                "peripheral flow, most likely a corpus luteum cyst.",
            ),
            ("mother", "The left ovary looks normal."),
            PARA,
            (
                "procedure",
                "After counseling, transabdominal chorionic villus sampling was "
                "done today without problems.",
            ),
            (
                "exam",
                "A detailed anatomy scan and a fetal echocardiogram are booked for 18 to "
                "20 weeks.",
            ),
        ]
    }


def hermione_cvs_comment() -> list:
    return [
        (
            "procedure",
            "Transabdominal CVS through the anterior placenta with an 18-gauge "
            "needle under continuous ultrasound guidance.",
        ),
        BR,
        (
            "procedure",
            "About 25 mg of villi taken in one pass for rapid FISH, karyotype and "
            "chromosomal microarray.",
        ),
        BR,
        ("fetus:1", "Fetal heart motion seen after the procedure."),
    ]


HERMIONE_MASS = {
    "apprnce": "Complex",
    "calc_size_a": 0,
    "calc_size_b": 0,
    "calc_size_c": 0,
    "calc_vol": 0,
    "calcfcn": 0,
    "colr_dop": "Increased Flow",
    "descr": "Thick-walled right ovarian cyst with peripheral flow, likely corpus luteum.",
    "done": 1,
    "dop_pi": 0,
    "dop_ri": 0,
    "echogen_descr": "0",
    "fld_type": "Unspecified",
    "foll_diam": 0,
    "homo_hetro": 0,
    "lining": "Smooth",
    "loc_side": "Right",
    "location": "",
    "mass_no": 1,
    "mass_type": "Cystic",
    "pi_nrml": 0,
    "ri_nrml": 0,
    "sep_thkness": 0,
    "sep_thkness_nrml": 0,
    "septated": 0,
    "size_a": 3.1,
    "size_b": 2.6,
    "size_c": 2.4,
    "volume": 10.1,
}

HERMIONE = {
    "name": "Hermione",
    "dob": "1987-11-08",
    "lmp": "2026-03-27",
    "edd": "2027-01-14",
    "edd_from_lmp": False,
    "dating_label": "menstrual dates",
    "lmp_line": True,
    "numbered": True,
    "site": SITE,
    "history": {"gravida": 1},
    "referring": ["specimen"],
    "hpo": [
        ("HP:0010880", "Increased nuchal translucency", "fetus:1", "present"),
        ("HP:0025706", "Absent fetal nasal bone", "fetus:1", "excluded"),
        ("HP:0001789", "Hydrops fetalis", "fetus:1", "excluded"),
    ],
    "exams": [
        {
            "file": "Hermione_Sally_pretty.json",
            "accession": "SYNHER01-U-1-1",
            "code": "HER11",
            "date": "2026-07-03",
            "ga": (12, 1),
            "crl_mm": 58,
            "icd10": [
                (
                    "O09.519",
                    "Supervision of elderly primigravida, unspecified trimester",
                ),
                (
                    "O35.9XX0",
                    "Maternal care for (suspected) fetal abnormality and damage, "
                    "unspecified, not applicable or unspecified",
                ),
                ("O26.849", "Uterine size-date discrepancy, unspecified trimester"),
            ],
            "orders": [
                "OB SONO INITIAL LESS THAN 14 WKS",
                "OB SONO NUCHAL TRANSLUCENCY",
                "OB SONO CHORIONIC VILLUS SAMPLING",
            ],
            "probes": ["abdominal"],
            "staff_roles": {
                "examiner_one": "exempla",
                "examiner_two": "muster",
                "attending": "testa",
            },
            "maternal": {"uterus.uterus": {"done": 1, "seen": "Visualized"}},
            "masses": [HERMIONE_MASS],
            "texts": hermione_texts,
            "fetuses": [
                {
                    "number": 1,
                    "growth": "Unspecified",
                    "presentation": "Unspecified",
                    "gender": "Unspecified",
                    "bpm": 158,
                    "biometry": {
                        "measurements": {
                            "CRL": {"value": 5.8, "unit": "cm"},
                            "NT": {"value": 3.9, "unit": "mm"},
                            "Nasal Bone": {"value": 2.1, "unit": "mm"},
                        }
                    },
                    "anatomy": {
                        "default": "Unseen",
                        "regions": {
                            "Face/Neck": "Normal",
                            "Stomach": "Normal",
                            "Bladder": "Normal",
                            "Abd. Wall": "Normal",
                        },
                        "details": {
                            "Face/Neck": {
                                "Nuchal Fold": "Unseen",
                                "Orbits": "Unseen",
                                "Nose/Lips": "Unseen",
                                "Palate": "Unseen",
                                "Face": "Unseen",
                            }
                        },
                    },
                    "impression_head": [
                        "Singleton IUP",
                        "Regular fetal heart rate of 158 bpm",
                        "Anterior placenta",
                    ],
                    "impression_tail": [
                        "Nuchal translucency 3.9 mm",
                        "Nasal bone present",
                    ],
                    "fluid": {"volume": "Normal"},
                    "placenta": {"anterior_pos": 1, "amnion_seen": "Seen"},
                    "firsttrimester": {
                        "done": 1,
                        "yolk_sac_pres": "Seen",
                        "yolk_sac_size_a": 0.4,
                        "fetal_pole": "Normal",
                        "gest_sac_shape": "Normal",
                    },
                    "cvs": {
                        "fields": {
                            "done": 1,
                            "trans_abd_cvs": 1,
                            "us_guidance": 1,
                            "villi_ob": 1,
                            "attempts": 1,
                            "needle_gauge": 18,
                            "mg_of_villi": 25,
                            "trans_plac": "Yes",
                            "comps": "No",
                        },
                        "tests": ["FISH", "Karyotype", "Other"],
                        "comment": hermione_cvs_comment(),
                        "by": "testa",
                    },
                }
            ],
        }
    ],
}


# --- Imogen Sally -----------------------------------------------------------
# Early-onset fetal growth restriction over three visits of one pregnancy:
# 20w0d (suspected FGR, raised UA PI, marginal previa), 24w0d (EFW below the
# 1st centile, absent end-diastolic flow, oligohydramnios, previa resolved,
# new maternal hypertension), 26w0d (intrauterine fetal demise).


def imogen1_texts(ctx) -> dict:
    ac, c = centile_of(ctx, "AC"), efw_centile(ctx)
    hc = centile_of(ctx, "HC")
    assert ac < 3 and c < 5 and 10 < hc < 30, (ac, c, hc)
    return {
        "general": [
            (
                "mother",
                "The patient is a 37-year-old G2P0 with one earlier first-trimester "
                "miscarriage.",
            ),
            (
                "exam",
                "This detailed anatomy scan is at 20 weeks 0 days by last menstrual "
                "period, which matched an 8-week scan.",
            ),
            PARA,
            (
                "fetus:1",
                f"The abdominal circumference is {centile_words(ac)} and the "
                f"estimated weight is {efw_grams(ctx)} grams ({centile_words(c)}).",
            ),
            (
                "fetus:1",
                f"Head size is relatively preserved ({centile_words(hc)} for head "
                "circumference).",
            ),
            ("fetus:1", "Suspected early-onset fetal growth restriction."),
            (
                "fetus:1",
                "The umbilical artery pulsatility index is raised at 1.68, with "
                "forward flow in diastole.",
            ),
            ("fetus:1", "Fetal anatomy appears normal and the fluid volume is normal."),
            PARA,
            (
                "mother",
                "The placenta is posterior and its lower edge reaches the internal "
                "os, a marginal placenta previa.",
            ),
            (
                "mother",
                "Uterine artery Doppler shows an early diastolic notch on both sides.",
            ),
            ("mother", "Blood pressure today is 118/74."),
            PARA,
            (
                "exam",
                "Possible causes reviewed with the patient include placental "
                "dysfunction, chromosome differences and infection.",
            ),
            ("procedure", "Amniocentesis was offered and declined."),
            (
                "mother",
                "The patient will continue low-dose aspirin and avoid intercourse "
                "while the previa is present.",
            ),
            (
                "exam",
                "Weekly umbilical artery Doppler at the referring clinic and a repeat "
                "growth scan here in 4 weeks are planned.",
            ),
        ],
        "sonographer": [
            (
                "exam",
                "AC re-measured three times; smallest reproducible value reported.",
            )
        ],
    }


def imogen2_texts(ctx) -> dict:
    ac, c = centile_of(ctx, "AC"), efw_centile(ctx)
    us_weeks = ctx.bios[0]["ga_us"] // 7
    assert ac < 1 and c < 1 and us_weeks in (20, 21, 22), (ac, c, us_weeks)
    return {
        "general": [
            ("exam", "Follow-up of early-onset growth restriction at 24 weeks 0 days."),
            PARA,
            (
                "fetus:1",
                f"The estimated weight is {efw_grams(ctx)} grams "
                f"({centile_words(c)}) and the abdominal circumference is "
                f"{centile_words(ac)}.",
            ),
            ("fetus:1", f"Biometry fits about {us_weeks} weeks."),
            (
                "fetus:1",
                "Umbilical artery Doppler now shows absent end-diastolic flow, "
                "without reversal.",
            ),
            (
                "fetus:1",
                "The middle cerebral artery pulsatility index is low at 1.21, a "
                "brain-sparing pattern.",
            ),
            ("fetus:1", "The ductus venosus waveform is normal."),
            ("fetus:1", "Oligohydramnios is present, deepest pocket 1.6 cm."),
            (
                "fetus:1",
                "The fetal stomach, kidneys and bladder are seen and look normal.",
            ),
            PARA,
            (
                "mother",
                "The lower placental edge is now 2.4 cm from the internal os, so the "
                "previa has resolved.",
            ),
            PARA,
            (
                "mother",
                "Blood pressure is 152/98 and 148/96 on two readings, new since the "
                "last visit.",
            ),
            (
                "mother",
                "The patient went straight to the obstetric triage unit for a preeclampsia "
                "workup.",
            ),
            PARA,
            (
                "exam",
                "The outlook for severe growth restriction this early was discussed, "
                "including the limits of survival.",
            ),
            (
                "exam",
                "Neonatology will meet the patient to talk through steroids and the "
                "timing of delivery.",
            ),
        ],
        "sonographer": [
            (
                "exam",
                "Doppler waveforms saved for the umbilical artery, middle cerebral artery "
                "and ductus venosus.",
            )
        ],
    }


def imogen3_texts(ctx) -> dict:
    return {
        "general": [
            (
                "mother",
                "The patient came in at 26 weeks 0 days after two days of reduced "
                "fetal movement.",
            ),
            PARA,
            (
                "fetus:1",
                "No fetal heart motion is seen on real-time imaging or with color "
                "Doppler, confirming an intrauterine fetal demise.",
            ),
            ("exam", "Biometry was not repeated."),
            ("fetus:1", "Little amniotic fluid remains."),
            PARA,
            ("mother", "Blood pressure is 146/94 on labetalol."),
            (
                "exam",
                "The attending physician went over the findings with the patient and "
                "partner in person.",
            ),
            (
                "exam",
                "Options for delivery, autopsy, placental examination and genetic "
                "testing of fetal tissue were discussed.",
            ),
            (
                "mother",
                "The patient was offered bereavement support and a social work visit.",
            ),
        ],
        "sonographer": [
            (
                "exam",
                "Cardiac area imaged in two planes with color Doppler; no flow seen.",
            )
        ],
    }


IMOGEN_VITALS_1 = {
    "initial_blood_pressure_sys": 118,
    "initial_blood_pressure_dia": 74,
    "initial_plood_uressurelse": 80,
    "height_feet": 5,
    "height_inches": 4,
    "weight_lb": 146,
    "time_vitals_rec_init": "10:05",
    "bmi": 25.1,
}
IMOGEN_VITALS_2 = {
    "initial_blood_pressure_sys": 152,
    "initial_blood_pressure_dia": 98,
    "initial_plood_uressurelse": 88,
    "later_bp_sys": 148,
    "later_bp_dia": 96,
    "later_pulse": 86,
    "height_feet": 5,
    "height_inches": 4,
    "weight_lb": 151,
    "time_vitals_rec_init": "09:35",
    "bmi": 25.9,
}
IMOGEN_VITALS_3 = {
    "initial_blood_pressure_sys": 146,
    "initial_blood_pressure_dia": 94,
    "initial_plood_uressurelse": 92,
    "height_feet": 5,
    "height_inches": 4,
    "weight_lb": 153,
    "time_vitals_rec_init": "14:20",
    "bmi": 26.3,
}

IMOGEN_STAFF = {
    "examiner_one": "muster",
    "examiner_two": "exempla",
    "attending": "testa",
}

IMOGEN = {
    "name": "Imogen",
    "dob": "1988-12-09",
    "lmp": "2026-01-20",
    "edd": "2026-10-27",
    "edd_from_lmp": True,
    "dating_label": "menstrual dates",
    "numbered": True,
    "site": SITE,
    "history": {"gravida": 2, "s_abort": 1},
    "referring": ["specimen"],
    "hpo": [
        (
            "HP:0001511",
            "Intrauterine growth retardation",
            "fetus:1",
            "present (all scans)",
        ),
        (
            "HP:0034223",
            "Elevated umbilical artery pulsatility",
            "fetus:1",
            "present (scan 1)",
        ),
        (
            "HP:0034224",
            "Absent end-diastolic umbilical artery flow",
            "fetus:1",
            "present (scan 2)",
        ),
        ("HP:0001562", "Oligohydramnios", "fetus:1", "present (scans 2 and 3)"),
        (
            "HP:0430070",
            "Placenta previa",
            "mother",
            "present (scan 1), excluded (scan 2)",
        ),
        ("HP:0034241", "Prenatal death", "fetus:1", "present (scan 3)"),
        ("HP:0008071", "Maternal hypertension", "mother", "present (scans 2 and 3)"),
    ],
    "exams": [
        {
            "file": "Imogen1_Sally_pretty.json",
            "accession": "SYNIMO01-U-1-1",
            "code": "IMO11",
            "date": "2026-06-09",
            "ga": (20, 0),
            "icd10": [
                (
                    "O09.529",
                    "Supervision of elderly multigravida, unspecified trimester",
                ),
                (
                    "O36.5990",
                    "Maternal care for other known or suspected poor fetal growth, "
                    "unspecified trimester, not applicable or unspecified",
                ),
            ],
            "orders": [
                "OB SONO DETAILED / HIGH RISK FETAL ANATOMY",
                "OB SONO DOPPLER UMBILICAL ARTERY",
                "OB SONO TRANSVAGINAL ULTRASOUND",
            ],
            "probes": ["abdominal", "vaginal"],
            "staff_roles": IMOGEN_STAFF,
            "maternal": {
                "cervix.cervix": {
                    "done": 1,
                    "normal": "Normal",
                    "cervicx_length_supine": 3.7,
                    "funneling": "No",
                    "exam_performed_by_us": 1,
                },
                "uterus.uterus": {"done": 1, "seen": "Visualized"},
                "hist_phys_vitals.vital_signs": IMOGEN_VITALS_1,
            },
            "texts": imogen1_texts,
            "fetuses": [
                {
                    "number": 1,
                    "growth": "Asymmetric FGR",
                    "iugr": "Possible",
                    "presentation": "Breech",
                    "gender": "Male",
                    "bpm": 146,
                    "biometry": {
                        "measurements": {
                            "AC": 1.5,
                            "BPD": 20,
                            "HC": 18,
                            "FL": 6,
                            "OFD": 20,
                            "Cerebellum": {
                                "value": 1.9,
                                "unit": "cm",
                                "decimal_places": 1,
                            },
                            "Cisterna Magna": {"value": 4.6, "unit": "mm"},
                        }
                    },
                    "anatomy": {"regions": {}},
                    "impression_head": [
                        "Singleton IUP",
                        "Regular fetal heart rate of 146 bpm",
                        "Posterior placenta, marginal previa",
                    ],
                    "impression_tail": [
                        "Suspected early-onset fetal growth restriction",
                        "Raised umbilical artery pulsatility index",
                    ],
                    "fluid": {"volume": "Normal", "quadrants": [3.4, 3.1, 2.8, 3.3]},
                    "placenta": {
                        "posterior_pos": 1,
                        "low_lyng_pos": 1,
                        "grade": "I",
                        "previa": "Previa",
                    },
                    "vessels": {
                        "umbilical_artery": {
                            "done": 1,
                            "systolic_diastolic_ratio": 5.6,
                            "resistance_index": 0.82,
                            "pulsatility_index": 1.68,
                            "absent_end_diastolic_velocity": "No",
                            "reverse_flow": "No",
                        }
                    },
                    "anatomy_comments": [
                        (
                            "fetus:1",
                            "Biometry: abdominal circumference and femur length small "
                            "for dates; head measurements relatively spared.",
                        ),
                        BR,
                        (
                            "mother",
                            "Placenta: posterior, lower edge at the internal os "
                            "(marginal previa).",
                        ),
                    ],
                }
            ],
        },
        {
            "file": "Imogen2_Sally_pretty.json",
            "accession": "SYNIMO01-U-1-2",
            "code": "IMO12",
            "date": "2026-07-07",
            "ga": (24, 0),
            "icd10": [
                (
                    "O09.529",
                    "Supervision of elderly multigravida, unspecified trimester",
                ),
                (
                    "O36.5990",
                    "Maternal care for other known or suspected poor fetal growth, "
                    "unspecified trimester, not applicable or unspecified",
                ),
            ],
            "orders": [
                "OB SONO FOLLOW UP ANATOMY/GROWTH",
                "OB SONO DOPPLER UMBILICAL ARTERY",
                "OB SONO DOPPLER MIDDLE CEREBRAL ARTERY",
            ],
            "probes": ["abdominal"],
            "staff_roles": IMOGEN_STAFF,
            "maternal": {
                "uterus.uterus": {"done": 1, "seen": "Visualized"},
                "hist_phys_vitals.vital_signs": IMOGEN_VITALS_2,
            },
            "texts": imogen2_texts,
            "fetuses": [
                {
                    "number": 1,
                    "growth": "Asymmetric FGR",
                    "iugr": "Possible",
                    "presentation": "Transverse",
                    "gender": "Male",
                    "bpm": 138,
                    "biometry": {
                        "measurements": {
                            "AC": 0.3,
                            "BPD": 6,
                            "HC": 5,
                            "FL": 1.5,
                            "OFD": 8,
                        }
                    },
                    "anatomy": {
                        "default": "Unseen",
                        "regions": {
                            "Head": "Normal",
                            "Heart": "Normal",
                            "Stomach": "Normal",
                            "Right Kidney": "Normal",
                            "Left Kidney": "Normal",
                            "Bladder": "Normal",
                            "Placenta Appearance": "Normal",
                            "Umbl. Cord": "Normal",
                        },
                    },
                    "impression_head": [
                        "Singleton IUP",
                        "Regular fetal heart rate of 138 bpm",
                        "Posterior placenta, no previa",
                    ],
                    "impression_tail": [
                        "Severe early-onset fetal growth restriction",
                        "Absent end-diastolic flow in the umbilical artery",
                        "Oligohydramnios",
                    ],
                    "fluid": {
                        "volume": "Oligohydramnios",
                        "quadrants": [1.2, 0.9, 1.6, 0.5],
                        "lvp": 1.6,
                    },
                    "placenta": {
                        "posterior_pos": 1,
                        "grade": "I",
                        "previa": "No Previa",
                    },
                    "vessels": {
                        "umbilical_artery": {
                            "done": 1,
                            "systolic_diastolic_ratio": 0,
                            "resistance_index": 1.0,
                            "pulsatility_index": 2.35,
                            "absent_end_diastolic_velocity": "Yes",
                            "reverse_flow": "No",
                        },
                        "middle_cerebral_artery": {
                            "done": 1,
                            "systolic_diastolic_ratio": 3.2,
                            "resistance_index": 0.69,
                            "pulsatility_index": 1.21,
                            "peak_systolic_velocity": 31.5,
                        },
                        "ductus_venosus": {"done": 1, "reverse_flow": "No"},
                    },
                }
            ],
        },
        {
            "file": "Imogen3_Sally_pretty.json",
            "accession": "SYNIMO01-U-1-3",
            "code": "IMO13",
            "date": "2026-07-21",
            "ga": (26, 0),
            "icd10": [
                (
                    "O36.5990",
                    "Maternal care for other known or suspected poor fetal growth, "
                    "unspecified trimester, not applicable or unspecified",
                )
            ],
            "orders": ["OB SONO LIMITED (VIABILITY, LOCATION, PRESENTATION, AFI)"],
            "probes": ["abdominal"],
            "staff_roles": IMOGEN_STAFF,
            "maternal": {
                "uterus.uterus": {"done": 1, "seen": "Visualized"},
                "hist_phys_vitals.vital_signs": IMOGEN_VITALS_3,
            },
            "texts": imogen3_texts,
            "fetuses": [
                {
                    "number": 1,
                    "death": 1,
                    "growth": "Unspecified",
                    "iugr": "Possible",
                    "presentation": "Breech",
                    "gender": "Male",
                    "bpm": 0,
                    "heart_seen": "Not Seen",
                    "heart_rate_is": "Unspecified",
                    "biometry": None,
                    "anatomy": {"default": "Unseen", "regions": {}},
                    "impression_head": [
                        "Singleton IUP",
                        "No fetal cardiac activity",
                        "Intrauterine fetal demise",
                        "Posterior placenta",
                    ],
                    "fluid": {"volume": "Oligohydramnios", "lvp": 1.3},
                    "placenta": {"posterior_pos": 1},
                }
            ],
        },
    ],
}


# --- Joy Sally --------------------------------------------------------------
# 19w0d anatomy scan dated by an earlier first-trimester scan (LMP left as the
# placeholder, as in the hand-made fixtures). Bilateral talipes equinovarus.


def joy_texts(ctx) -> dict:
    c = efw_centile(ctx)
    assert 20 < c < 80, c
    return {
        "general": [
            (
                "exam",
                "Anatomy survey at 19 weeks 0 days, dated by a first-trimester scan.",
            ),
            BR,
            (
                "fetus:1",
                "Both fetal feet stay turned inward and pointed down on repeated "
                "views, consistent with bilateral talipes equinovarus.",
            ),
            PARA,
            ("fetus:1", "The hands, long bones and spine look normal."),
            (
                "fetus:1",
                "Biometry and fluid volume are normal for the gestational age.",
            ),
            ("fetus:1", "No other structural differences were found."),
            PARA,
            (
                "exam",
                "Isolated clubfoot is usually corrected after birth with serial casting.",
            ),
            (
                "exam",
                "A small share of cases come with chromosome or neuromuscular "
                "conditions.",
            ),
            ("exam", "Genetic counseling took place today; see the consult note."),
            ("exam", "A growth and movement check at 28 to 30 weeks is planned."),
        ],
        "sonographer": {
            "rtf_only": True,
            "parts": [
                ("exam", "Feet imaged in sagittal and axial planes; both clips stored.")
            ],
        },
        "consult": [
            ("exam", "Genetic counseling visit after today's anatomy scan."),
            PARA,
            (
                "fetus:1",
                "Findings: bilateral clubfoot; otherwise normal anatomy at 19 weeks.",
            ),
            PARA,
            (
                "mother",
                "The patient is 37 years old, in a first pregnancy, with no chronic "
                "illness and no medicines except a prenatal vitamin.",
            ),
            ("mother", "Cell-free DNA screening earlier in pregnancy was low risk."),
            (
                "family",
                "The father of the baby had a brother treated for clubfoot as an "
                "infant.",
            ),
            ("family", "No other relatives have limb, muscle or nerve conditions."),
            PARA,
            (
                "exam",
                "Choices reviewed: amniocentesis with microarray now, or newborn "
                "assessment after birth.",
            ),
            ("mother", "The patient chose not to have amniocentesis."),
            (
                "exam",
                "Referral to pediatric orthopedics before delivery was offered and "
                "accepted.",
            ),
        ],
    }


JOY = {
    "name": "Joy",
    "dob": "1989-01-10",
    "lmp": None,
    "edd": "2026-12-07",
    "edd_from_lmp": False,
    "dating_label": "first-trimester scan",
    "numbered": False,
    "site": SITE,
    "history": {"gravida": 1},
    "referring": ["placebo"],
    "hpo": [("HP:0001776", "Bilateral talipes equinovarus", "fetus:1", "present")],
    "exams": [
        {
            "file": "Joy_Sally_pretty.json",
            "accession": "SYNJOY01-U-1-1",
            "code": "JOY11",
            "date": "2026-07-13",
            "ga": (19, 0),
            "icd10": [
                (
                    "O09.519",
                    "Supervision of elderly primigravida, unspecified trimester",
                ),
                (
                    "O35.8XX0",
                    "Maternal care for other (suspected) fetal abnormality and damage, "
                    "not applicable or unspecified",
                ),
            ],
            "orders": ["OB SONO ROUTINE / LOW RISK FETAL ANATOMY"],
            "probes": ["abdominal"],
            "staff_roles": {"examiner_two": "proba", "attending": "testa"},
            "general_rtf": True,
            "consult_rtf": True,
            "maternal": {"uterus.uterus": {"done": 1, "seen": "Visualized"}},
            "texts": joy_texts,
            "fetuses": [
                {
                    "number": 1,
                    "growth": "Normal",
                    "presentation": "Variable",
                    "gender": "Male",
                    "bpm": 150,
                    "biometry": {
                        "measurements": {
                            "AC": 45,
                            "BPD": 50,
                            "HC": 52,
                            "FL": 40,
                            "OFD": 50,
                            "Cerebellum": {
                                "value": 1.9,
                                "unit": "cm",
                                "decimal_places": 1,
                            },
                            "Cisterna Magna": {"value": 4.8, "unit": "mm"},
                            "Nuchal Fold": {"value": 3.6, "unit": "mm"},
                        }
                    },
                    "anatomy": {
                        "regions": {"Extrems": "Abnormal"},
                        "details": {
                            "Extrems": {"Lt Foot": "Abnormal", "Rt Foot": "Abnormal"}
                        },
                        "anomalies": {"Extrems": ["Talipes"]},
                    },
                    "anomalies_flat": ["Talipes"],
                    "impression_head": [
                        "Singleton IUP",
                        "Regular fetal heart rate of 150 bpm",
                        "Anterior placenta",
                    ],
                    "impression_tail": ["Talipes"],
                    "fluid": {"volume": "Normal", "quadrants": [3.2, 3.6, 3.0, 3.5]},
                    "placenta": {
                        "anterior_pos": 1,
                        "grade": "0",
                        "previa": "No Previa",
                    },
                }
            ],
        }
    ],
}


# --- Kalina Sally -----------------------------------------------------------
# 33w0d growth scan with BPP and NST. Maternal pregestational type 2 diabetes,
# chronic hypertension, BMI 40.9, one prior cesarean, posterior fibroid.
# Large-for-gestational-age fetus with polyhydramnios; many views limited.


def kalina_texts(ctx) -> dict:
    c, ac = efw_centile(ctx), centile_of(ctx, "AC")
    assert 93 < c < 98 and ac > 97, (c, ac)
    return {
        "general": [
            ("exam", "Growth scan at 33 weeks 0 days."),
            ("fetus:1", "The fetus is head down."),
            (
                "mother",
                "The patient has pregestational type 2 diabetes treated with insulin.",
            ),
            (
                "fetus:1",
                f"The estimated weight is {efw_grams(ctx)} grams "
                f"({centile_words(c)}), and the abdominal circumference is "
                f"{centile_words(ac)}.",
            ),
            (
                "mother",
                "The patient also has chronic hypertension; blood pressure today is "
                "138/86.",
            ),
            (
                "fetus:1",
                "The amniotic fluid index is 27.4 cm, which is polyhydramnios.",
            ),
            (
                "fetus:1",
                "The biophysical profile is 10 of 10 and the non-stress test is "
                "reactive.",
            ),
            PARA,
            (
                "exam",
                "Views of the face, chest, heart, spine and limbs were limited by fetal "
                "position, late gestation and maternal habitus.",
            ),
            ("fetus:1", "The referring clinic reported normal anatomy at 20 weeks."),
            PARA,
            (
                "mother",
                "A posterior intramural fibroid in the uterine body measures 5.2 x 4.6 "
                "x 4.9 cm and does not block the lower uterine segment.",
            ),
            (
                "fetus:1",
                "The fetus is large for gestational age, most likely from maternal "
                "diabetes.",
            ),
            ("exam", "See the consult note for recommendations."),
        ],
        "sonographer": "",
        "consult": [
            ("exam", "Maternal-Fetal Medicine Consultation"),
            PARA,
            ("mother", "The patient is 36 years old, G3P2, at 33 weeks 0 days."),
            (
                "mother",
                "The patient has had type 2 diabetes for six years and uses insulin "
                "glargine at night with insulin lispro at meals.",
            ),
            (
                "mother",
                "Fasting glucose readings this week ran 95 to 110 mg/dL and 2-hour "
                "readings after meals ran 140 to 165 mg/dL.",
            ),
            (
                "mother",
                "The patient has chronic hypertension on nifedipine 60 mg daily and "
                "takes low-dose aspirin.",
            ),
            ("mother", "BMI is 40.9."),
            (
                "mother",
                "The first birth was a low transverse cesarean for arrest of dilation; "
                "the second was a vaginal birth after cesarean.",
            ),
            PARA,
            (
                "fetus:1",
                "Today the fetus is large for gestational age with polyhydramnios.",
            ),
            ("mother", "The fibroid is posterior and away from the cervix."),
            PARA,
            ("exam", "Recommendations:"),
            BR,
            ("mother", "1. Tighter glucose targets with the endocrinology team."),
            BR,
            (
                "fetus:1",
                "2. Non-stress tests twice a week and an amniotic fluid check every "
                "week.",
            ),
            BR,
            ("fetus:1", "3. Growth scan in 3 to 4 weeks."),
            BR,
            (
                "exam",
                "4. Delivery at 37 to 38 weeks, with the route decided after the next "
                "growth scan.",
            ),
            BR,
            ("mother", "5. Anesthesia visit before delivery."),
        ],
    }


KALINA_FIBROID = {
    "anterior": 0,
    "appearance_calcified": 0,
    "appearance_echogenic": 0,
    "appearance_echolucent": 0,
    "appearance_heterogeneous": 0,
    "appearance_hyperechoic": 0,
    "appearance_hypoechoic": 1,
    "color_doppler": "Not Increased",
    "done": 1,
    "fibroid_number": 1,
    "general_note": "",
    "intracavitary_percent": 0,
    "lateral": 0,
    "left": 0,
    "location": "",
    "middle": 1,
    "myo_location": "",
    "posterior": 1,
    "region": "Corpus",
    "right": 0,
    "size_a": 5.2,
    "size_b": 4.6,
    "size_c": 4.9,
    "volume": 61.4,
}

KALINA = {
    "name": "Kalina",
    "dob": "1990-02-11",
    "lmp": "2026-02-16",
    "edd": "2026-11-23",
    "edd_from_lmp": True,
    "dating_label": "menstrual dates",
    "numbered": True,
    "site": SITE,
    "history": {"gravida": 3, "f_term": 2, "para": 2, "liv_children": 2},
    "referring": ["specimen", "placebo"],
    "hpo": [
        ("HP:0001520", "Large for gestational age", "fetus:1", "present"),
        ("HP:0001561", "Polyhydramnios", "fetus:1", "present"),
        ("HP:0008071", "Maternal hypertension", "mother", "present"),
        ("HP:0009800", "Maternal diabetes", "mother", "present"),
        ("HP:0034855", "Maternal obesity during pregnancy", "mother", "present"),
        ("HP:0000131", "Uterine leiomyoma", "mother", "present"),
    ],
    "exams": [
        {
            "file": "Kalina_Sally_pretty.json",
            "accession": "SYNKAL01-U-1-1",
            "code": "KAL11",
            "date": "2026-10-05",
            "ga": (33, 0),
            "icd10": [
                ("O99.210", "Obesity complicating pregnancy, unspecified trimester"),
                (
                    "O34.219",
                    "Maternal care for unspecified type scar from previous cesarean "
                    "delivery",
                ),
                ("O26.843", "Uterine size-date discrepancy, third trimester"),
            ],
            "orders": [
                "OB SONO FOLLOW UP ANATOMY/GROWTH",
                "OB SONO BPP WITH NST",
                "OB SONO NST ONLY",
                "OB SONO LIMITED (VIABILITY, LOCATION, PRESENTATION, AFI)",
                "OB SONO DOPPLER UMBILICAL ARTERY",
                "OB SONO BPP WITH UMB A DOPPLERS",
            ],
            "probes": ["abdominal"],
            "staff_roles": {"examiner_two": "muster", "attending": "testa"},
            "maternal": {
                "uterus.uterus": {"done": 1, "seen": "Visualized"},
                "hist_phys_vitals.vital_signs": {
                    "initial_blood_pressure_sys": 138,
                    "initial_blood_pressure_dia": 86,
                    "initial_plood_uressurelse": 92,
                    "later_bp_sys": 134,
                    "later_bp_dia": 84,
                    "later_pulse": 90,
                    "height_feet": 5,
                    "height_inches": 5,
                    "weight_lb": 246,
                    "time_vitals_rec_init": "09:20",
                    "bmi": 40.9,
                },
            },
            "fibroids": [KALINA_FIBROID],
            "texts": kalina_texts,
            "fetuses": [
                {
                    "number": 1,
                    "growth": "Macrosomia",
                    "presentation": "Cephalic",
                    "gender": "Unspecified",
                    "bpm": 142,
                    "biometry": {
                        "measurements": {
                            "AC": 99.5,
                            "BPD": 88,
                            "HC": 90,
                            "FL": 95,
                            "OFD": 70,
                        }
                    },
                    "anatomy": {
                        "regions": {
                            "Face/Neck": {"state": "Unseen", "print": 1},
                            "Th. Cav.": {"state": "Unseen", "print": 1},
                            "Heart": {"state": "Unseen", "print": 1},
                            "Spine": {"state": "Unseen", "print": 1},
                            "Extrems": {"state": "Unseen", "print": 1},
                            "Genitalia": {"state": "Unseen", "print": 1},
                            "Plac Cord Insert": {"state": "Unseen", "print": 1},
                        }
                    },
                    "impression_head": [
                        "Singleton IUP",
                        "Regular fetal heart rate of 142 bpm",
                        "Anterior fundal placenta",
                    ],
                    "impression_tail": [
                        "Large for gestational age",
                        "Polyhydramnios",
                        "Biophysical profile 10/10 with reactive NST",
                    ],
                    "fluid": {
                        "volume": "Polyhydramnios",
                        "quadrants": [7.6, 6.8, 6.5, 6.5],
                        "lvp": 8.4,
                    },
                    "placenta": {
                        "anterior_pos": 1,
                        "fundal_pos": 1,
                        "grade": "I",
                        "previa": "No Previa",
                    },
                    "bpp": {
                        "breathing": 2,
                        "mvmnt": 2,
                        "tone": 2,
                        "afv": 2,
                        "nst": 2,
                        "total": 10,
                    },
                    "nst": {"reactive": 1, "time_start": "09:40", "time_end": "10:05"},
                    "vessels": {
                        "umbilical_artery": {
                            "done": 1,
                            "systolic_diastolic_ratio": 2.4,
                            "resistance_index": 0.58,
                            "pulsatility_index": 0.88,
                            "absent_end_diastolic_velocity": "No",
                            "reverse_flow": "No",
                        }
                    },
                }
            ],
        }
    ],
}

STORIES = [FARAH, GWENDOLYN, HERMIONE, IMOGEN, JOY, KALINA]
