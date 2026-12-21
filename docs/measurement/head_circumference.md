# Head Circumference

## Data sources
Head circumference percentile calculations use validated growth standards from:
- **NICHD fetal growth standards** (U.S. multi-ethnic prospective cohort).
- **INTERGROWTH-21st** (international, multi-site, population-agnostic standards).

Users may select which source to use depending on the dataset they are analyzing (e.g., NICHD may be appropriate for U.S. cohorts, while INTERGROWTH is designed for global application).  
The library defaults to **INTERGROWTH-21st** but supports both.

## Mapping strategy
1. Load reference centiles or z-scores for the chosen data source.
2. Look up expected distribution for the given gestational age.
3. Calculate:
  - **Z-score:** `(observed_value - mean) / sd`
  - **Percentile:** convert z-score to percentile via cumulative normal distribution.
4. Apply thresholds to infer ontology terms:
  - `< 3rd percentile` -> Decreased fetal head circumference (HP:0020306)
  - `> 97th percentile` -> Increased fetal head circumference (HP:0020307)
  - Otherwise, Abnormal fetal head circumference (HP:0020305) is excluded.

## Extensions
- Supports multiple biometric measures (BPD, AC, FL, OFD, EFW).
- Integration with **Observer** and **Viewpoint** data, which may reference either NICHD or INTERGROWTH tables.