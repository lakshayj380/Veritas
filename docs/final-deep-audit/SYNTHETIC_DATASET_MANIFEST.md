# Synthetic Adversarial Dataset Manifest

## 1. Overview
To ensure independent verification without relying solely on organizer practice data, a synthetic multi-hospital medical corpus was generated with reproducible seeds.

## 2. Participating Fictional Hospitals
1. **Apollo City Care (ACC)**: Tertiary multi-specialty hospital.
2. **Max Health Institute (MHI)**: Research and super-specialty hospital.
3. **Fortis Life Center (FLC)**: Suburban community healthcare facility.
4. **Manipal Global Hospital (MGH)**: Academic medical center.

## 3. Dataset Scales & Formats
| Scale | Record Count | Formats Included | Total Size |
|---|---|---|---|
| **Small** | 100 records | CSV, TSV, Nested JSON, FHIR R4, Plain-text notes | ~45 KB |
| **Medium** | 2,000 records | CSV, TSV, Nested JSON, Plain-text notes | ~620 KB |
| **Large** | 10,000 records | CSV, TSV, Nested JSON, Plain-text notes | ~3.1 MB |

## 4. Adversarial Variations Injected
- **Multilingual Names**: Hindi/Devanagari, Latin Indian names, Hinglish transliterations.
- **Contextual Ambiguity**: `C/O Ramesh` (relative) vs `C/O fever` (medical complaint).
- **Dosage False Flag Resistance**: `Dolo 650 BD`, `Ramipril 2.5 mg OD`, `Metformin 500 mg TDS`.
- **Identity Linkage Traps**: Transitive clustering traps, Father & Son with identical names, Twins sharing DOB and phone numbers.
