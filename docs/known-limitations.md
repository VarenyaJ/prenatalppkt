# Known limitations

These are known problems in the current output. Each one has an issue with the plan to fix it. The examples use the synthetic Apple Sally fixture.

## Normal biometry results exclude terms that are too broad

A biometry value in a normal percentile bin is written as an excluded phenotypic feature. An excluded HPO term also excludes all of its descendants, so the term should describe only the size that the measurement checks. Today several normal bins use a term for a whole structure or system:

- a normal femur length excludes HP:0002823 "Abnormal femur morphology", which has 87 descendants in HPO 2026-09-01, including HP:0002980 "Femoral bowing";
- the same pattern affects crown-rump length, tibia, fibula, radius, ulna, foot and humerus lengths, the cerebellum, the nasal bone and the lateral ventricles.

A cohort search for one of those excluded descendants would wrongly count a fetus with a normal measurement as examined and negative. The fix is a size-specific term for each normal bin, or no excluded term, after clinical review. Head circumference, biparietal diameter, abdominal circumference, occipitofrontal diameter and thoracic circumference already use fetal size-specific terms: HP:0020305, HP:6001417, HP:0020303, HP:0020297 and HP:0020407. Issue: [#41](https://github.com/VarenyaJ/prenatalppkt/issues/41).

## Findings take their onset from each measurement's own age

The onset of each biometry finding is the gestational age that the single measurement implies, not the gestational age of the exam. For Apple Sally the exam is at 26w4d, but the findings say 26w6d and later. The subject's time at last encounter and the onsets of the narrative findings use the age of the first measurement that has one. A biometry finding whose measurement has no age has no onset. When no measurement has an age, the subject's time at last encounter and the narrative onsets are left out too. A warning is logged in both cases. No age is ever made up. Issue: [#42](https://github.com/VarenyaJ/prenatalppkt/issues/42).

## Measurements that map to the same term drop a value

Deduplication keeps only the first feature for each term. When two measurements map to the same term, the other measurement and its value disappear from the output. Head circumference, biparietal diameter and occipitofrontal diameter now have their own fetal terms, so all three normal values are kept. The two lateral ventricles still share their terms. Issue: [#43](https://github.com/VarenyaJ/prenatalppkt/issues/43).

## Femur length bins do not stop at the 2.5th percentile

HP:0011428 "Short fetal femur length" is defined as below the 2.5th percentile. The percentile bins have integer edges, so the bin from the 0th to the 3rd percentile reports HP:0011428 for a femur at the 2.5th to the 3rd percentile too. `fetal_cutoffs.tsv` holds the 2.5 cutoff, and a test lists this bin as a known mismatch.

## Measurements are not yet written as Measurement records

Values, units and centiles exist only in the feature description text. Writing every value as a Phenopacket Measurement, with the same source text as the feature, keeps the exact numbers. Issue: [#39](https://github.com/VarenyaJ/prenatalppkt/issues/39).

## Exam-level text goes to every fetus

The report comment, the sonographer comment and the fetal sections of a consult letter belong to the whole exam. The export does not say which fetus a sentence is about, so in a twin exam every term from these boxes goes on every fetus. The Gwendolyn Sally twins show this: the report comment says twin B lies in breech presentation, and both twins get HP:0001623 Breech presentation. Text in a fetus's own boxes (impression, anatomy and echo comments, procedure notes) goes on that fetus only. In a ViewPoint export, a note on a value without a `Fetus<N>` sub-id is exam-level text too, and a fetus value without a sub-id is not mined in a twin exam. Issue: [#59](https://github.com/VarenyaJ/prenatalppkt/issues/59).

## Maternal, paternal and family text is read but not written

The notes on maternal ovarian masses, fibroids and gynecologic findings describe the mother. A consult letter is split at its headings: a fetal section ("Fetal findings:", "Findings:") is mined for the fetus, and the maternal history, father's history and family history sections get maternal, paternal and family scope. `read_observer_text_blocks` returns all of these blocks with their scope, and the builder never puts them on a fetus. No output holds them yet. Issue: [#30](https://github.com/VarenyaJ/prenatalppkt/issues/30).

## Consult headings come from a fixed list

The consult split knows a short list of headings. A section under a heading that is not on the list, and text under no heading, is kept in maternal scope, so it never reaches a fetus. A fetal finding or a father's history written under such a heading is therefore not mined and not tagged as paternal. Each section also ends at a blank line, so a paragraph after a blank line has no heading.

## Ratio findings

The builders compute four fetal ratios from two measurements of the same fetus in the same exam (see `src/prenatalppkt/data/mappings/fetal_cutoffs.tsv`). The cutoffs come from the HPO definitions. Three limits apply:

- The HPO definitions give no age range for the femur/biparietal, femur/abdominal and thoracic/abdominal cutoffs. No ratio finding is made before 14 weeks or when the exam's gestational age is not known.
- In HPO 2026-12-09, HP:0020414 "Increased fetal cardiac circumference:thoracic circumference ratio" is filed under HP:0020413 "Decreased fetal femur length:biparietal diameter ratio". Excluding HP:0020413 would also rule out HP:0020414, so a normal femur/biparietal ratio is left out instead of excluded.
- A ratio is a feature only. No `Measurement` holds the ratio value, the same as for the other biometry values (issue [#39](https://github.com/VarenyaJ/prenatalppkt/issues/39)).

## Pregnancy outcome is not in the exports

Neither the Observer nor the ViewPoint export has a field that records the outcome of the pregnancy or a termination. The Observer field `fetuses[].fetus.fetus_death` is not mapped, and `exam.ob_gyn_history.s_abort` and `t_abort` count earlier pregnancies of the mother. The builders therefore record a termination only when the caller passes `termination_ga_by_fetus`.

## Other

- Out-of-date links and counts in the docs, and no tagged release yet: [#45](https://github.com/VarenyaJ/prenatalppkt/issues/45).
