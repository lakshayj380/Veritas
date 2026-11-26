# Compliance mapping

MedSecure is designed to **support** an organisation's obligations. Compliance is a property of a deployment (people, processes, contracts), not of software. Clause references below should be checked against the official texts before they are relied on.

## India

| Requirement | What it asks | MedSecure control |
|---|---|---|
| **DPDP Act 2023, s.8(5)**: reasonable security safeguards | Data fiduciaries must protect personal data to prevent breaches | Envelope encryption, RLS tenant isolation, RBAC with separation of duties, sandboxed parsing, honeytokens, rate alerts |
| **DPDP Act 2023**: penalties | Up to ₹250 crore for failing to take reasonable security safeguards | The business case: verified de-identification before any sharing |
| **DPDP Rules 2025**: security safeguards | Measures such as encryption, obfuscation or masking, use of virtual tokens, access control, and logs to detect unauthorised access, retained for a defined period | AES-256-GCM, surrogates / masks / tokens by policy, RBAC + step-up, hash-chained audit log (automated retention schedules are roadmap) |
| **DPDP Rules 2025**: breach intimation | Inform the Data Protection Board and affected people; detailed report within 72 hours | Alerts with timestamps; the audit trail shows exactly which documents an actor touched; leak tracing identifies the export and recipient |
| **DPDP**: purpose limitation and erasure | Use data only for the stated purpose; erase when no longer needed | Purpose recorded per upload and per export; deletion of live keys, blobs and document rows with an optional audited reason; independent backups require separate retention/erasure |
| **ABDM Health Data Management Policy** | Consent, data minimisation, de-identification for secondary use | Research policy (surrogates, date shift, generalisation), ABHA number / address detection, purpose-bound approval and export |

## HIPAA Safe Harbor: used as a coverage checklist

Not a certification claim. It is an internationally recognised list of identifiers to check coverage against.

| # | Safe Harbor identifier | MedSecure entity types |
|---|---|---|
| 1 | Names | PATIENT_NAME, RELATIVE_NAME, PERSON (+ propagation) |
| 2 | Geographic subdivisions smaller than a state | ADDRESS, PIN_CODE (Public policy removes; Research generalises to city / 3-digit PIN) |
| 3 | Dates (except year) and ages over 89 | DATE, DATE_OF_BIRTH (Public keeps year only), AGE (90+ capped) |
| 4 | Telephone numbers | PHONE |
| 5 | Fax numbers | PHONE (landline patterns) |
| 6 | E-mail addresses | EMAIL |
| 7 | Social security numbers (India: Aadhaar, PAN, VID) | AADHAAR, AADHAAR_VID, AADHAAR_MASKED, PAN |
| 8 | Medical record numbers | MEDICAL_RECORD_NUMBER (UHID, MRN, IPD/OPD, Reg. No., tenant patterns) |
| 9 | Health plan beneficiary numbers | INSURANCE_ID (PM-JAY, CGHS, ESIC, TPA), ABHA_NUMBER |
| 10 | Account numbers | BANK_ACCOUNT, IFSC, UPI_ID |
| 11 | Certificate / licence numbers | DRIVING_LICENCE, VOTER_ID, PASSPORT, CLINICIAN_ID |
| 12 | Vehicle identifiers | VEHICLE_REG |
| 13 | Device identifiers and serial numbers | tenant-defined patterns (no generic rule) |
| 14 | URLs | URL (never fetched) |
| 15 | IP addresses | IP_ADDRESS |
| 16 | Biometric identifiers | out of scope for text; images go through face detection |
| 17 | Full-face photographs | FACE (embedded images) |
| 18 | Any other unique identifier | QR_CODE payloads, ABHA_ADDRESS, BED_WARD (quasi), tenant patterns, reviewer additions |

## Security verification baselines

The API follows OWASP ASVS / API Top 10 practices relevant to its scope: object-level authorisation checks on every content endpoint, strict input models (Pydantic), parameterised SQL (SQLAlchemy), rate limits, CSRF protection, a restrictive CSP, no-store caching and generic error responses with correlation ids.
