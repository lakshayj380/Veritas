# Veritas
# MedSecure

**Protecting patient identity while preserving clinical value.**

MedSecure is an offline, CPU-only, LLM-free medical data privacy project built for **Track 3: Secret Wards**. It aims to help hospitals prepare synthetic healthcare records for research by removing sensitive personal information, linking records belonging to the same patient, and reducing the risk of re-identification without compromising clinically important information.

## About the Project

Hospital records often span multiple systems, formats, and languages. A patient may appear under different names, spellings, hospital identifiers, or scripts, while information such as age, location, diagnosis, and admission dates can reveal identity even after names are removed.

MedSecure addresses these challenges through a privacy-first processing pipeline designed for English, Hindi, and Hinglish hospital records. The project focuses on balancing **patient privacy**, **accurate record linkage**, and **preservation of medical data**.

## Project Goals

- Detect and remove personal identifiers across structured records and free-text notes.
- Recognize patient identities across hospitals, files, and language variations without incorrectly merging different individuals.
- Assign consistent, secret-keyed pseudonyms to linked records.
- Reduce indirect identification risks through privacy-aware data transformations.
- Preserve diagnoses, medications, dosages, vital signs, laboratory results, and clinical timelines.
- Produce valid, verifiable sanitized outputs and safely quarantine files that cannot be processed.

## Core Capabilities

| Component | What it is designed to do |
| --- | --- |
| Multi-format ingestion | Process CSV, TSV, JSON, FHIR R4, and clinical text records. |
| Multilingual PII detection | Identify names, phone numbers, addresses, Indian identifiers, and other personal data across English, Hindi, and Hinglish. |
| Context-aware analysis | Distinguish identifying information from doctors' names, diagnoses, medicines, and clinical measurements. |
| Patient record linkage | Match records across systems using normalized names, transliteration, contextual evidence, and conservative similarity checks. |
| Cryptographic pseudonymization | Generate stable patient aliases using HMAC and an externally supplied secret. |
| Re-identification defense | Apply consistent date shifting, age banding, geographic generalization, and selective suppression. |
| Clinical integrity verification | Check that essential medical information and valid record structures are preserved. |
| Secure output validation | Detect residual leaks, generate processing reports, and quarantine unsafe inputs. |

## How MedSecure Works

```text
Hospital Records (CSV / TSV / JSON / FHIR / Text)
                       |
                       v
            Secure File Ingestion
                       |
                       v
       Normalization & PII Detection
                       |
                       v
      Cross-Hospital Patient Linkage
                       |
                       v
     Pseudonymization & Anonymization
                       |
                       v
       Privacy & Clinical Verification
                       |
                  +----+----+
                  |         |
                Safe      Unsafe
                  |         |
                  v         v
             Export     Quarantine
```

MedSecure is intended to run locally, without internet access or generative AI. The project uses deterministic processing, language-aware rules, and lightweight statistical techniques where appropriate.

## Technology Overview

- **Language:** Python
- **Data formats:** CSV, TSV, JSON, FHIR R4, and text
- **Detection:** Pattern matching, multilingual normalization, gazetteers, context rules, and optional lightweight classical NLP
- **Record linkage:** Fuzzy matching, phonetic/transliteration matching, and evidence-based clustering
- **Privacy:** HMAC-SHA-256 pseudonyms, date shifting, generalization, and risk assessment
- **Quality and security:** Input validation, independent leak checks, quarantine, and automated tests

The final dependency list is maintained in `requirements.txt`.

## Repository Structure

```text
MedSecure/
├── README.md
├── main.py                 # Offline processing entry point
├── raksha.toml             # Hackathon runner configuration
├── requirements.txt        # Python dependencies
├── config/                 # Privacy policies
├── src/
│   ├── ingestion/          # File readers and validation
│   ├── detection/          # Multilingual PII detection
│   ├── linkage/            # Identity matching and pseudonyms
│   ├── privacy/            # Privacy transformations
│   ├── security/           # Leak checks and quarantine
│   └── export/             # Sanitized output and reports
├── tests/                  # Automated tests
└── docs/                   # Project documentation
```

*This is the intended repository layout; directories should reflect the implementation as it develops.*

## Getting Started

Clone this repository and install the dependencies:

```bash
git clone <YOUR_REPOSITORY_URL>
cd MedSecure
python3 -m pip install -r requirements.txt
```

Run the offline processing pipeline on **synthetic test data**:

```bash
export RAKSHA_SECRET='practice'
python3 main.py --input /path/to/input --output /path/to/output
```

The commands above describe the expected project interface. Replace the repository URL and paths as appropriate; the pipeline must be implemented and tested before these instructions can be considered verified.

## Expected Output

```text
output/
├── sanitized/       # Privacy-protected records
├── report.json      # Processing summary and file statuses
└── records.jsonl    # Record-to-pseudonym mappings
```

Sanitized records should retain their required formats and medically useful values. Unprocessable files must be reported and quarantined rather than released unchanged.

## Project Scope and Status

MedSecure is being developed as a hackathon project using **synthetic healthcare records only**. Its planned capabilities are described above; individual components, accuracy metrics, and security assurances should be considered unverified until supported by successful tests.

The core pipeline is designed for **offline operation on 2 CPUs with 4 GB RAM**, without LLMs or network requests during execution. An optional dashboard may be built for demonstrations but is not required to run the processing pipeline.

## Hackathon Context

MedSecure is our solution for **Track 3: Secret Wards**, focused on privacy engineering, multilingual information extraction, patient record linkage, and data security.

Official challenge toolkit: [Secret Wards ToolKit](https://github.com/Reinforce-SST/Secret-Wards-ToolKit).

---

**MedSecure — Safer medical data for meaningful research.**

