# Benchmark report

Generated 2026-11-24T05:43:04+00:00. Development set: 300 documents, 2297 labelled spans (seed 2026, used while tuning). Blind set: 200 documents, 909 spans (seed 9027, templates never tuned on).

## Blind set (the honest number)

| System | Recall | Precision | F2 | Docs with a missed identifier |
|---|---:|---:|---:|---:|
| MedSecure (all layers) | 0.862 | 0.901 | 0.870 | 31.0% |
| MedSecure without propagation | 0.850 | 0.900 | 0.860 | 36.0% |
| MedSecure without gazetteer | 0.841 | 0.947 | 0.860 | 38.5% |
| MedSecure without NER | 0.843 | 0.899 | 0.854 | 36.5% |
| Microsoft Presidio (default) | 0.598 | 0.593 | 0.597 | 88.0% |

## Development set

| System | Recall | Precision | F2 | Docs with a missed identifier | ms/doc |
|---|---:|---:|---:|---:|---:|
| MedSecure (all layers) | 1.000 | 0.970 | 0.994 | 0.0% | 8.63 |
| MedSecure without propagation | 0.981 | 0.970 | 0.978 | 13.7% | 8.66 |
| MedSecure without gazetteer | 0.999 | 0.970 | 0.993 | 1.0% | 8.45 |
| MedSecure without NER | 1.000 | 0.970 | 0.994 | 0.0% | 1.85 |
| Microsoft Presidio (default) | 0.562 | 0.715 | 0.588 | 87.7% | 10.73 |

## MedSecure on the blind set, by template and noise

| Template / noise | Recall | Support |
|---|---:|---:|
| blind:claim_form | 1.000 | 306 |
| blind:lab_report | 0.600 | 270 |
| blind:nursing_note | 0.929 | 141 |
| blind:prescription | 1.000 | 192 |
| caps+reversed | 0.900 | 10 |
| clean | 0.778 | 487 |
| devanagari | 0.824 | 17 |
| first-name+ji | 1.000 | 16 |
| format | 1.000 | 51 |
| honorific+surname | 1.000 | 19 |
| initials | 1.000 | 10 |
| last-name-first | 0.870 | 23 |
| line-split | 1.000 | 22 |
| ocr | 1.000 | 28 |
| relative | 1.000 | 51 |
| repeat | 1.000 | 51 |
| spacing | 1.000 | 77 |
| unlabelled-relative | 0.936 | 47 |

## MedSecure recall by category

| Category | Recall | Typed recall | Support |
|---|---:|---:|---:|
| ADDRESS | 1.000 | 0.985 | 195 |
| AGE | 1.000 | 0.953 | 300 |
| CLINICIAN | 1.000 | 1.000 | 195 |
| DATE | 1.000 | 0.635 | 252 |
| EMAIL | 1.000 | 1.000 | 48 |
| ID | 1.000 | 1.000 | 325 |
| NAME | 1.000 | 0.994 | 682 |
| PHONE | 1.000 | 0.957 | 300 |

## MedSecure recall by noise

| Noise | Recall | Support |
|---|---:|---:|
| caps+reversed | 1.000 | 21 |
| clean | 1.000 | 1266 |
| devanagari | 1.000 | 79 |
| first-name+ji | 1.000 | 31 |
| format | 1.000 | 97 |
| honorific | 1.000 | 48 |
| honorific+surname | 1.000 | 28 |
| initials | 1.000 | 21 |
| last-name-first | 1.000 | 63 |
| latin-mention | 1.000 | 48 |
| line-split | 1.000 | 66 |
| ocr | 1.000 | 76 |
| relative | 1.000 | 82 |
| spacing | 1.000 | 257 |
| unlabelled | 1.000 | 57 |
| unlabelled-relative | 1.000 | 57 |

## MedSecure recall by writing style

| Style | Recall | Support |
|---|---:|---:|
| devanagari | 1.000 | 336 |
| english | 1.000 | 820 |
| hinglish | 1.000 | 520 |
| referral | 1.000 | 336 |
| unlabelled | 1.000 | 285 |

Names in gazetteer: recall 1.0 (n=458) · held-out names: recall 1.0 (n=224)

## After the full pipeline (Public policy)

Development set: residual identifier in **0 of 300 documents** (0.0%). Verifier outcomes: {'PASSED_REQUIRED_CHECKS': 300}.

Blind set: residual identifier in **2 of 200 documents** (1.0%). Verifier outcomes: {'PASSED_REQUIRED_CHECKS': 192, 'HITL_REQUIRED': 8}.

## Notes

- Synthetic data written by the same team that wrote the detector. The development set was used while tuning (its scores are optimistic); the blind set uses templates written afterwards and never tuned on.
- Held-out names (never in the gazetteer) guard against dictionary overlap; real hospital data will differ.
- Clinician names are scored separately and excluded from the PII recall: policies may keep them.
- Presidio is run with its default recognizers and the same small spaCy model, without Indian customisation; it is a baseline, not a criticism of Presidio, which MedSecure's design builds on.
