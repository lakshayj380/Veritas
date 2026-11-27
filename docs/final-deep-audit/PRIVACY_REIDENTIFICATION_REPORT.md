# Privacy & Re-Identification Risk Assessment Report

## 1. Threat Model & Attacker Capabilities
An adversarial attacker is simulated who possesses:
1. Public voter registries (Containing Name, Age, Gender, District, and PIN Code).
2. Knowledge of specific target hospital admission dates (e.g., observing a public figure entering Apollo City Care).
3. Access to sanitized research datasets released under the Secret Wards competition.

---

## 2. Defense Mechanisms & Attack Simulations

### A. Direct Identifier Recovery
- Automated regex and fuzzy scanners searched output files for names, Aadhaar, phone numbers, and canaries.
- **Result**: **0 of 4 planted canaries found**. Direct identifiers replaced with keyed pseudonyms (`PSN-XXXX`) or entity tags (`[PATIENT_NAME]`).

### B. Temporal Linkage Defense (Date Shifting)
- **Mechanism**: `Surrogator.shift_date` computes a patient-specific offset $\Delta_D \in [-180, +180]$ days using an HMAC of the patient's identity salt.
- **Property**: All dates for a given patient are shifted by the exact same offset.
- **Verification**:
  - Visit 1: `2024-01-10` $ightarrow$ Shifted: `2024-03-01`
  - Visit 2: `2024-01-17` $ightarrow$ Shifted: `2024-03-08`
  - Difference: Exactly 7 days in both raw and sanitized output.
  - *Impact*: Attacker cannot correlate hospital records against real-world news reports or calendar events.

### C. Demographic Uniqueness & Age Generalization
- Evaluated extreme outlier demographics (e.g. 102-year-old male with rare metabolic disorder).
- MedSecure applies 5-year age banding (`100-105`), preventing unique single-individual identification in small village records.
