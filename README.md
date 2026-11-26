# MedSecure

**A proposed offline pipeline for protecting patient privacy while preserving the value of medical records.**

MedSecure is a concept for **Track 3: Secret Wards**. It aims to help prepare synthetic healthcare records for research by detecting identifying information, linking records that appear to belong to the same patient, and reducing indirect identification risks while retaining clinically useful data.

> **Project status:** Planning stage. This repository currently contains a project brief and this README; the processing pipeline, dependencies, and tests have not yet been added. The capabilities below are design goals, not verified results. Do not use this project to process real patient data.

## The problem

Hospital records may be spread across systems, formats, and languages. One patient can appear under different spellings or hospital identifiers, while names, contact details, and family information may be embedded in clinical notes. Removing direct identifiers alone may not be enough: combinations such as age, location, dates, and a rare diagnosis can still reveal a person.

A useful solution must protect privacy without unnecessarily removing diagnoses, medicines, laboratory values, or the relationships between records.

## Proposed approach

1. **Ingest and validate** records in CSV, TSV, JSON, FHIR R4, and plain text.
2. **Detect identifiers** in structured fields and free text, including English, Hindi, and Hinglish variants.
3. **Link records conservatively** using normalized names, transliteration, and supporting evidence; keep uncertain matches separate.
4. **Pseudonymize and transform** records using secret-keyed patient codes and appropriate date shifting, age banding, geographic generalization, or suppression.
5. **Check privacy and clinical integrity**, then export records that pass validation and quarantine inputs that cannot be handled safely.

```text
Input records -> Validate -> Detect identifiers -> Link records
                                              -> Transform -> Verify
                                                               |-> Export
                                                               |-> Quarantine
```

The proposed design runs locally, without network access or LLMs, and targets a machine with 2 CPUs and 4 GB of RAM. These constraints and the effectiveness of each stage still need to be validated.

## Design priorities

| Priority | Intended behavior |
| --- | --- |
| Privacy | Detect direct identifiers and reduce risks from combinations of indirect identifiers. |
| Careful linkage | Assign consistent pseudonyms to confidently linked records without merging uncertain matches. |
| Clinical utility | Preserve relevant diagnoses, treatments, dosages, vital signs, laboratory values, and timelines. |
| Safe handling | Avoid leaking sensitive data in logs or errors and quarantine files that fail processing or checks. |
| Offline operation | Process records on local hardware without sending data to external services. |

Pseudonymization alone does not make a dataset anonymous. Residual re-identification risk and clinical integrity will need evaluation against representative synthetic data before any claims can be made.

## Repository contents

- [Project brief](Project_Brief_Updated.pdf) - a concise overview of the problem, proposed workflow, and boundaries.
- [README](README.md) - project scope and implementation priorities.

There is no runnable application or installation procedure in this repository yet. Clone the repository to review the documents:

```bash
git clone https://github.com/lakshayj380/Veritas.git
cd Veritas
```

## Next steps

- Define input schemas, output contracts, and privacy policy configuration.
- Implement and test ingestion, identifier detection, conservative linkage, and privacy transformations.
- Add independent leakage and clinical-integrity checks, including quarantine behavior.
- Measure accuracy, residual risk, and resource use using synthetic records; document limitations and reproducible results.
- Add setup and execution instructions once the pipeline exists and has been verified.

## Challenge context

MedSecure is a proposed solution for **Track 3: Secret Wards**. See the [Secret Wards Toolkit](https://github.com/Reinforce-SST/Secret-Wards-ToolKit) for the challenge context.
