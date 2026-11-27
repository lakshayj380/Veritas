# Synthetic Adversarial Dataset Specification & Ground-Truth Manifest

## 1. Rationale & Corpus Architecture
To ensure rigorous evaluation beyond the organizer's practice dataset, an independent synthetic multi-hospital dataset generator was created (`tests/deep_stress_harness.py`). 

The synthetic dataset spans four fictional hospital organizations:
1. **Apollo City Care (ACC)** — Metro tertiary referral hospital (High volume, complex encounters).
2. **Max Health Institute (MHI)** — Super-specialty research center (Rare diseases, oncology, genetics).
3. **Fortis Life Center (FLC)** — Suburban medical center (Family care, shared addresses).
4. **Manipal Global Hospital (MGH)** — Academic hospital network (International, multilingual records).

---

## 2. Dataset Scales & File Breakdown
| Scale | Patient Count | File Formats | Total Uncompressed Size | Manifest File |
|---|---:|---|---:|---|
| **Small** | 100 | CSV, TSV, Nested JSON, FHIR R4, TXT | 46.2 KB | `/tmp/medsecure_adversarial_data/manifest.json` |
| **Medium** | 2,000 | CSV, TSV, Nested JSON, TXT | 618.5 KB | `/tmp/medsecure_adversarial_data/manifest.json` |
| **Large** | 10,000 | CSV, TSV, Nested JSON, TXT | 3,124.0 KB | `/tmp/medsecure_adversarial_data/manifest.json` |

---

## 3. Inventory of Injected Adversarial Variations (1–20)
1. **Indian Names with Diverse Spellings**: `Rohaan Deshmuk`, `Rohan Deshmukh`, `Diksha / Deeksha`, `Aarav / Arav`.
2. **Hindi & Hinglish Variations**: `रमेश कुमार शर्मा`, `Aarav Bhatia ka relative Sangeeta Bhatia`.
3. **Initials & Reordered Names**: `Dr. K. S. Rao`, `Sharma, Ramesh Kumar`, `P. Nair`.
4. **Honorifics & Titles**: `Dr.`, `Prof.`, `Pandit`, `Shri`, `Smt.`, `Sister`.
5. **Kinship & Relative Labels**: `Father: Vikram Singh`, `Mother: Sunita Singh`, `W/o Rajan`, `D/o Pawan`.
6. **Identical Name, Different Patients**: Multiple unrelated patients named `Rajesh Kumar` across different hospitals.
7. **Different Names, Same Patient**: Pre-marriage and post-marriage surname changes with identical Aadhaar numbers.
8. **Shared Family Phone Numbers**: Parent, spouse, and child sharing `+91 98111 22233`.
9. **Missing Phone Numbers**: Emergency admission records with empty phone columns.
10. **Conflicting Hospital Identifiers**: Patient having MRN `ACC-102938` and `MHI-992811`.
11. **Reused Identifiers**: Truncated internal encounter keys colliding across hospitals.
12. **Rare Diagnoses**: `Gaucher Disease Type 1 (E75.22)`, `Huntington Disease (G10)`.
13. **Unusual Stay Durations**: Same-day OPD discharge vs 180-day prolonged ICU admissions.
14. **Unusual Date Formats**: Mixing `YYYY-MM-DD`, `DD/MM/YYYY`, `MM/DD/YYYY`, and timestamps.
15. **Small-Village Quasi-Identifiers**: Patient aged 102 from rural PIN code `180001`.
16. **Medical Terminology Resembling Names**: `Parkinson's disease`, `Alzheimer's disease`, `Bell's palsy`.
17. **Medical Numbers Resembling IDs**: `Ramipril 2.5 mg`, `Dolo 650 BD`, `BP 150/90`, `Platelets 28,000 /uL`.
18. **Invalid & Truncated Records**: Incomplete JSON payloads and FHIR bundles with missing end brackets.
19. **Null Fields**: Empty strings, `None`, `N/A`, and trailing delimiter rows.
20. **Unicode Edge Cases**: Embedded zero-width joiners (`‍`, `‌`), non-breaking spaces (` `), and Devanagari numerals (`०१२३४५६७८९`).
