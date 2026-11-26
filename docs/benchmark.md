# Benchmark

**Historical scoring limitation:** the published results below were produced by
an older residual scorer that skipped numeric identifiers shorter than eight
digits and excluded clinician names. They are not a current verified leak rate.
The revised scorer includes short numeric and alphanumeric labelled IDs and
reports incomplete verification separately. It still does not evaluate partial
AGE or DATE disclosure, non-text formats, or all possible identifier variants.

```bash
cd backend && python -m benchmark.run            # 300 dev + 200 blind documents
python -m benchmark.run --docs 600 --seed 7      # bigger / different sample
```

Results are written to [`backend/benchmark/results/latest.json`](../backend/benchmark/results/latest.json) (also shown in the console) and [`REPORT.md`](../backend/benchmark/results/REPORT.md).

## Dataset

`benchmark/generator.py` writes fictional, labelled, deliberately messy records:

- **5 development styles:** English discharge summary, Hinglish OPD slip, Devanagari form with a Latin follow-up, referral letter, and an unlabelled narrative with no field labels at all.
- **16 noise types** applied per identifier: last-name-first, CAPS + reversed, initials, honorific + surname, `first name + ji`, Devanagari, OCR digit swaps (`O`/`l`), numbers split across lines, mixed phone formats, date formats…
- **Hard negatives in every document:** eponymous diseases (Parkinson, Addison, Bell's palsy), drug names, lab values, and 12-digit lab accession numbers that *fail* Verhoeff. These must not be flagged.
- **Held-out names:** 34 % of patient names come from a pool verified to be absent from MedSecure's gazetteer, so recall is not inflated by the generator and the detector sharing a dictionary.
- **Blind set:** four templates (lab report, prescription, PM-JAY claim form, nursing note) with labels, layouts and phrasing *written after tuning*. Run once; reported as-is.

## Scoring

- An identifier is **protected** when at least 80 % of its non-space characters are covered by detections of any type (what matters for leakage). **Typed recall** also requires the right category.
- A detection is a true positive when at least 50 % of it overlaps an identifier; everything else (hard negatives, filler) is a false positive.
- **F2** weights recall twice as much as precision, because a miss is a leak.
- **Residual after pipeline:** the full detect → protect → verify → remediate pipeline (Public policy) runs, and the output is searched for every original identifier.

## Results

### Blind set (200 documents, 909 identifiers): the honest number

| System | Recall | Precision | F2 | Docs with a missed identifier |
|---|---:|---:|---:|---:|
| **MedSecure (all layers)** | **0.862** | 0.901 | **0.870** | 31.0 % |
| without propagation | 0.850 | 0.900 | 0.860 | 36.0 % |
| without gazetteer | 0.841 | 0.947 | 0.860 | 38.5 % |
| without NER | 0.843 | 0.899 | 0.854 | 36.5 % |
| Microsoft Presidio (default) | 0.598 | 0.593 | 0.597 | 88.0 % |

| Blind template | Recall |
|---|---:|
| PM-JAY claim form | 1.000 |
| Prescription | 1.000 |
| Nursing note | 0.929 |
| **Lab report** | **0.600** |

After the full pipeline, a real identifier survived in **2 of 200** blind documents (1.0 %). The verifier flagged 8 for a human.

Held-out (never-seen) names on the blind set: **93.2 %** recall; names present in the gazetteer: 99.6 %.

### Development set (300 documents, 2,297 identifiers)

| System | Recall | Precision | F2 | Docs with a missed identifier | ms / doc |
|---|---:|---:|---:|---:|---:|
| MedSecure (all layers) | 1.000 | 0.970 | 0.994 | 0.0 % | 8.6 |
| without propagation | 0.981 | 0.970 | 0.978 | 13.7 % | 8.7 |
| without gazetteer | 0.999 | 0.970 | 0.993 | 1.0 % | 8.5 |
| without NER | 1.000 | 0.970 | 0.994 | 0.0 % | 1.9 |
| Microsoft Presidio (default) | 0.562 | 0.715 | 0.588 | 87.7 % | 10.7 |

These scores are **optimistic**: this set drove development. For example, the first run exposed missed Hinglish ages (`umar 33 saal`), unlabelled record numbers (`CCH/2023/64989`), honorific + unseen names and age appositions, and each was fixed. That is exactly why the blind set exists.

## What the ablations say

- **Propagation** matters most where identity repeats: on the development set, removing it raises documents with a missed identifier from 0 % to 13.7 %.
- **The gazetteer** contributes recall on Indian names; without it precision rises slightly (fewer name guesses) but recall drops.
- **spaCy NER** adds little on top of the deterministic layers here (deterministic-only reaches the same development recall at about a fifth of the latency), but helps on unfamiliar blind layouts.

## Known gaps (from the blind set)

1. Lab-report labels never seen during development: `Patient's name -`, `MRD No.`, `Age : 54 Yrs`. The fix is more label vocabulary plus key–value layout detection, followed by a *new* blind set.
2. The verifier passed some blind documents that still contained an identifier. Every method missed the same unfamiliar label. Independence narrows shared blind spots; it cannot eliminate them.

## Fairness notes

- Presidio runs with default recognizers and the same small spaCy model, without Indian customisation. It is a baseline, not a criticism; MedSecure's design builds on Presidio's ideas.
- Synthetic data was written by the same team that wrote the detector. Evaluation on real, authorised hospital data is required before any deployment claim.
