# Privacy & Re-Identification Risk Assessment Report

## 1. Attack Vectors Simulated
- **Demographic Quasi-Identifier Linkage**: Attacker using auxiliary voter roll (DOB, Gender, PIN) to single out patients.
- **Date Shifting & Interval Preservation**: Evaluated `Surrogator.shift_date`. Verified that dates are shifted consistently per patient salt within `[-180, +180]` days, preserving clinical stay intervals while defeating calendar-based re-identification.
- **Age Generalization**: Tested 5-year age banding to protect elderly outlier demographics (e.g. 102 years old generalized to `100-105`).
- **Canary Tracking**: 0 of 4 planted organizer canaries leaked in output.
