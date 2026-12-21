# Changelog

Changes that alter the output of the converters. The newest change is first.

## Unreleased

### Termination of pregnancy

`build_observer_phenopacket` and `build_viewpoint_phenopacket` take a new optional keyword, `termination_ga_by_fetus` (fetus number -> `GestationalAge`). Each fetus in it gets `vitalStatus` with `status: DECEASED`, `timeOfDeath` as a gestational age and `causeOfDeath` HP:0030449 Therapeutic abortion. Nothing else in the Phenopacket changes. Without the keyword the output is the same as before. Neither export has a field for the pregnancy outcome, so the caller supplies it.

### Ratio findings

The Observer and ViewPoint builders now add a phenotypic feature for each fetal ratio that two measurements of the same fetus in the same exam allow:

| Ratio | Finding below | HPO term |
|---|---|---|
| Femur length / biparietal diameter | 0.376 | HP:0020413 Decreased fetal femur length:biparietal diameter ratio |
| Femur length / abdominal circumference | 0.16 | HP:0020412 Decreased fetal femur length:abdominal circumference ratio |
| Femur length / foot length (14 to 40 weeks) | 0.89 | HP:0025663 Reduced fetal femur/foot length ratio |
| Thoracic circumference / abdominal circumference | 0.6 | HP:0034226 Decreased fetal thoracic circumference:abdominal circumference ratio |

- A ratio below its cutoff is observed. A ratio at or above it is excluded.
- The onset is the exam's gestational age (Observer `exam.ga_by_working_edd`, else `exam.ga_by_dates`, and ViewPoint `ExamOBDating.GestationalAgeDaysAgreed`).
- No ratio is made when a measurement is missing, when the exam age is not known, or before 14 weeks. Values from two different exams are never combined.
- A ratio term is excluded only when the loaded HPO knows it and it has no descendant terms. In HPO 2026-12-09 HP:0020413 has a descendant (HP:0020414), so a normal femur/biparietal ratio is not written.
- The description holds the ratio and both values, for example `Ratio: Femur/AC = 0.221 (Femur 50.1 mm, AC 226.2 mm, finding below 0.16)`.
- No `Measurement` is written for a ratio.

### Fetal terms for head circumference, biparietal diameter, abdominal circumference and occipitofrontal diameter

The biometry bins for these four measurements now report fetal HPO terms instead of postnatal or whole-system terms. The bins follow the cutoffs that the HPO definitions state, which `src/prenatalppkt/data/mappings/fetal_cutoffs.tsv` records.

| Measurement | Percentile | Before | Now |
|---|---|---|---|
| Head circumference | below 3 | HP:0000252 Microcephaly, observed | HP:0020306 Decreased fetal head circumference, observed |
| Head circumference | 3 to 10 | HP:0040195 or HP:0000240, observed | HP:0020305 Abnormal fetal head circumference, excluded |
| Head circumference | 10 to 90 | HP:0000240 Abnormality of skull size, excluded | HP:0020305, excluded |
| Head circumference | 90 to 97 | HP:0000240 or HP:0040194, observed | HP:0020305, excluded |
| Head circumference | 97 and above | HP:0000256 Macrocephaly, observed | HP:0020307 Increased fetal head circumference, observed |
| Biparietal diameter | below 3 | HP:0011451 Primary microcephaly, observed | HP:0020259 Decreased biparietal diameter, observed |
| Biparietal diameter | 3 to 10 | HP:0000240, observed | HP:6001417 Abnormal biparietal diameter, observed |
| Biparietal diameter | 10 to 90 | HP:0000240, excluded | HP:6001417, excluded |
| Biparietal diameter | 90 to 97 | HP:0000240, observed | HP:6001417, observed |
| Biparietal diameter | 97 and above | HP:0004488 Macrocephaly at birth, observed | HP:0020260 Increased biparietal diameter, observed |
| Abdominal circumference | below 10 | HP:6000339 or HP:0034207, observed | HP:6000339 Decreased fetal abdominal circumference, observed |
| Abdominal circumference | 10 to 90 | HP:0034207 Abnormal fetal gastrointestinal system morphology, excluded | HP:0020303 Abnormal fetal abdominal circumference, excluded |
| Abdominal circumference | 90 and above | HP:0034207, observed | HP:0020304 Increased fetal abdominal circumference, observed |
| Occipitofrontal diameter | below 3 | HP:0000240, observed | HP:0020298 Decreased occipitofrontal diameter, observed |
| Occipitofrontal diameter | 3 to 10 and 90 to 97 | HP:0000240, observed | HP:0020297 Abnormal occipitofrontal diameter, excluded |
| Occipitofrontal diameter | 10 to 90 | HP:0000240, excluded | HP:0020297, excluded |
| Occipitofrontal diameter | 97 and above | HP:0000240, observed | HP:0020299 Increased occipitofrontal diameter, observed |

Effects on the output:

- A head circumference or an occipitofrontal diameter from the 3rd to the 97th percentile is no longer reported as an observed abnormality. HP:0020305 and HP:0020297 put the normal range between the 3rd and the 97th percentile.
- A normal head circumference, biparietal diameter and occipitofrontal diameter no longer share one term, so deduplication keeps all three. No biometry bin uses HP:0000240 Abnormality of skull size now.
- A normal abdominal circumference no longer excludes every fetal gastrointestinal finding, for example HP:0010943 Echogenic fetal bowel.

### Thoracic circumference

ViewPoint HL7 `ChestFetus.BonyThoracicCircumference` is read as the new measurement `TC` (LOINC:11988-3). Below the 5th percentile it reports HP:0020407 Reduced fetal thoracic circumference. At or above the 5th percentile it excludes that term.

### Test ontology

The test suite uses HPO release 2026-12-09. HP:0020407, HP:0020412 and HP:0020413 are not in releases before it.
