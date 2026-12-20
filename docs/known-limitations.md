# Known limitations

These are known problems in the current output. Each one has an issue with the plan to fix it. The examples use the synthetic Apple Sally fixture.

## Normal biometry results exclude terms that are too broad

A biometry value in a normal percentile bin is written as an excluded phenotypic feature. An excluded HPO term also excludes all of its descendants, so the term should describe only the size that the measurement checks. Today several normal bins use a term for a whole structure or system:

- a normal femur length excludes HP:0002823 "Abnormal femur morphology", which has 87 descendants in HPO 2026-09-01, including HP:0002980 "Femoral bowing";
- a normal abdominal circumference excludes HP:0034207 "Abnormal fetal gastrointestinal system morphology", which includes HP:0010943 "Echogenic fetal bowel";
- the same pattern affects crown-rump length, tibia, fibula, radius, ulna, foot and humerus lengths, the cerebellum, the nasal bone and the lateral ventricles.

A cohort search for one of those excluded descendants would wrongly count a fetus with a normal measurement as examined and negative. The fix is a size-specific term for each normal bin, or no excluded term, after clinical review. Issue: [#41](https://github.com/VarenyaJ/prenatalppkt/issues/41).

## Findings take their onset from each measurement's own age

The onset of each biometry finding is the gestational age that the single measurement implies, not the gestational age of the exam. For Apple Sally the exam is at 26w4d, but the findings say 26w6d and later. The subject's time at last encounter and the onsets of the narrative findings use the age of the first measurement that has one. A biometry finding whose measurement has no age has no onset. When no measurement has an age, the subject's time at last encounter and the narrative onsets are left out too. A warning is logged in both cases. No age is ever made up. Issue: [#42](https://github.com/VarenyaJ/prenatalppkt/issues/42).

## Measurements that map to the same term drop a value

Normal head circumference, biparietal diameter and occipitofrontal diameter map to the same excluded term. Deduplication keeps only the first feature for each term, so the other measurements and their values disappear from the output. Issue: [#43](https://github.com/VarenyaJ/prenatalppkt/issues/43).

## Measurements are not yet written as Measurement records

Values, units and centiles exist only in the feature description text. Writing every value as a Phenopacket Measurement, with the same source text as the feature, keeps the exact numbers. Issue: [#39](https://github.com/VarenyaJ/prenatalppkt/issues/39).

## Exam-level text goes to every fetus

The report comment and the sonographer comment belong to the whole exam. The export does not say which fetus a sentence is about, so in a twin exam every term from these two boxes goes on every fetus. The Gwendolyn Sally twins show this: the report comment says twin B lies in breech presentation, and both twins get HP:0001623 Breech presentation. Text in a fetus's own boxes (impression, anatomy and echo comments, procedure notes) goes on that fetus only. Issue: [#59](https://github.com/VarenyaJ/prenatalppkt/issues/59).

## Maternal text is read but not written

Consult notes and the notes on maternal ovarian masses, fibroids and gynecologic findings describe the mother. `read_observer_text_blocks` returns them in maternal scope, and the builder never puts them on a fetus. No output holds them yet. Issue: [#30](https://github.com/VarenyaJ/prenatalppkt/issues/30).

## Other

- Out-of-date links and counts in the docs, and no tagged release yet: [#45](https://github.com/VarenyaJ/prenatalppkt/issues/45).
