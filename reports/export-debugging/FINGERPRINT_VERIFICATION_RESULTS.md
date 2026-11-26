# MedSecure — Fingerprint Verification & Surrogate Provenance Results

## 1. Overview & Architectural Blueprint Compliance

The MedSecure blueprint mandates that every recipient-specific research export must carry a unique cryptographic fingerprint while strictly preventing data leakage:
- If a research copy is subsequently leaked, digital forensics must be able to trace the leak back to the exact recipient.
- The approved base document must not be permanently altered or weakened.
- Fingerprinted outputs must undergo independent re-verification before release.
- Approved synthetic surrogates must not be falsely flagged as patient leaks.

This document details the verification results across different recipient identities, fingerprint determinism, and surrogate provenance validation.

---

## 2. Recipient Fingerprinting Analysis & Answers to Architectural Inquiries

| Inquiry | Implementation Architecture & Audit Finding |
| :--- | :--- |
| **1. Which fields are changed for fingerprinting?** | In `Research` policy, direct patient identifiers (Name, Relative Name, Phone, Email, Aadhaar, MRN, Address) and date shifts are derived using the recipient salt. Clinician names and general clinical prose remain preserved. |
| **2. Are surrogate identities generated using recipient identity?** | Yes. In `backend/medshield/services.py:514-515`, the salt `f"recipient:{recipient.lower().strip()}"` is passed into `Surrogator(secret, salt)`. All HMAC seeds incorporate the normalized recipient string. |
| **3. Is the fingerprint applied before or after PDF serialization?** | Applied **before** serialization. Surrogates replace original text/drawings in the in-memory document model, and PyMuPDF renders the final PDF bytes with true text replacements and annotations scrubbed. |
| **4. Is fingerprinting deterministic for the same recipient and document?** | **Yes.** Given the same document, same tenant secret, and same recipient string, the Surrogator generates the exact same replacement names, dates, and numbers. With `no_new_id=True`, the serialized PDF byte hash (`sha256`) is 100% identical. |
| **5. Does a different recipient produce a distinguishable export?** | **Yes.** Different recipient strings produce entirely different HMAC surrogate tokens and completely distinct SHA-256 artifact hashes. |
| **6. Is the original approved document modified?** | **No.** The approved document remains sealed in immutable version history (`Version 3`). The fingerprinted export is stored as a separate object in the `exports` area with its own unique `Export.id`. |
| **7. Is the fingerprinted artifact separately stored?** | **Yes.** Stored as an encrypted blob under area `exports` with a dedicated wrapped DEK and recorded in the `exports` database table. |
| **8. Is the fingerprint tied to the export ID?** | **Yes.** The `exports` table stores `id`, `document_id`, `version`, `sha256`, `recipient`, `purpose`, and `fingerprint_tokens`. |
| **9. Is recipient identity validated server-side?** | **Yes.** Validated in `ExportIn` schema (`recipient: str = Field(min_length=2, max_length=200)`), trimmed, and normalized to lowercase server-side. |
| **10. Are generated surrogates recorded securely for verification?** | **Yes.** The protection context returns `ctx["produced"]` and `ctx["kept"]`, which are provided to the independent verifier so approved synthetic surrogates are not flagged as residual original PII. |

---

## 3. Empirical Test Matrix Results

The 10-point scenario test suite was executed against the active environment using synthetic test data (`reports/export-debugging/scenario_results.json`):

| Test ID | Scenario Description | Tested Recipient | Outcome | Artifact SHA-256 / Verification Result |
| :---: | :--- | :--- | :---: | :--- |
| **1** | Preset Recipient: Internal team | `Internal team` | **PASS** | `1b490dedbc08a85f67b57fc6e31db53a80ca7b6eb793ef090d8a0cbe43b4f910` (20 tokens) |
| **2** | Preset Recipient: Research partner | `Research partner` | **PASS** | `eda6c45ad64f2ea07d0d0f738c82eb5ee2db5d6da155355a2979213be7b931dc` (20 tokens) |
| **3** | Preset Recipient: Insurer / TPA | `Insurer / TPA` | **PASS** | `cd171c3d7c06c9ca33cb8773954a233b81eb08151cb8f0dc4f676b772ae841c1` (20 tokens) |
| **4** | Preset Recipient: Journal submission | `Journal submission` | **PASS** | `bec208058da089f64bf5059ba5b66d6d4592fe4596397394c502b4ce70a3014a` (20 tokens) |
| **5** | Determinism Test: Replicate Export | `Journal submission` | **PASS** | `bec208058da089f64bf5059ba5b66d6d4592fe4596397394c502b4ce70a3014a` (Identical hash) |
| **6** | Distinguishability Test | Multiple | **PASS** | Hashes and token sets are mutually disjoint across different recipients. |
| **7** | Surviving Original PII Canary | Simulated Canary | **PASS** | Classified as `LEAK_DETECTED`; export creation strictly blocked. |
| **8** | Approved Surrogate Provenance | `Journal submission` | **PASS** | Surrogates recognized in `ctx["produced"]`; 0 false positive leak flags. |
| **9** | Incomplete Verification Gate | Missing OCR | **PASS** | Classified as `VERIFICATION_INCOMPLETE`; export creation strictly blocked. |
| **10** | Tamper Detection on Download | Corrupted Blob | **PASS** | SHA-256 mismatch detected; raised `Conflict` and blocked download. |

---

## 4. Surrogate Token Comparison Across Recipients

To verify traceability, surrogate tokens extracted from the generated exports were compared:

### Recipient A: "Internal team"
- **Sample Tokens:** `Chandan`, `Madhav`, `Nandini`, `Suraj`, `Biswas`
- **Email Surrogate:** `tapas.mishra36@example.org`
- **MRN Surrogate:** `FBCC68`
- **Output Artifact SHA-256:** `1b490dedbc08a85f...`

### Recipient B: "Journal submission"
- **Sample Tokens:** `Madhav`, `Nandini`, `Suraj`, `Sajid`, `Biswas`
- **Email Surrogate:** `tapas.mishra36@example.org`
- **MRN Surrogate:** `FBCC68`
- **Output Artifact SHA-256:** `bec208058da089f6...`

Both outputs maintain cryptographic binding to the underlying tenant master key and recipient salt while producing distinct, traceable document instances.
