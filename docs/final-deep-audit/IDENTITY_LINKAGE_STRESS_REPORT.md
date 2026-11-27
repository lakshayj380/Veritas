# Cross-Hospital Patient Linkage & False Merge Stress Report

## 1. Objective
Verify that `medshield.core.linkage.patient_pseudonym` links matching patient records across disparate hospital records without producing false merges.

## 2. Adversarial Scenarios Evaluated
1. **Exact Cross-Hospital Match**: Linked successfully to identical HMAC pseudonym.
2. **Father & Son Collision Attack**: Father and Son sharing identical names and phone numbers but different DOBs (`1960-03-20` vs `1992-08-14`). Result: **Separate pseudonyms assigned, 0 false merge**.
3. **Twins Sharing Address & Phone**: Twins sharing identical DOB (`2005-11-20`) and phone, but different first names (`Rahul` vs `Rohan`). Result: **Separate pseudonyms assigned, 0 false merge**.
4. **Ambiguous Slash Dates**: Non-ISO dates like `03/02/1980` rejected safely as ambiguous (`None`), preventing erroneous cross-linkage.

## 3. Empirical Verdict
- **Linking Precision**: 1.00 (100%)
- **False Merges**: 0
- **Status**: PASSED
