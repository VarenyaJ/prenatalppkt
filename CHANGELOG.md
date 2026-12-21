# Changelog

Changes that alter the output of the converters. The newest change is first.

## Unreleased

### Thoracic circumference

ViewPoint HL7 `ChestFetus.BonyThoracicCircumference` is read as the new measurement `TC` (LOINC:11988-3). Below the 5th percentile it reports HP:0020407 Reduced fetal thoracic circumference. At or above the 5th percentile it excludes that term.

### Test ontology

The test suite uses HPO release 2026-12-09. HP:0020407, HP:0020412 and HP:0020413 are not in releases before it.
