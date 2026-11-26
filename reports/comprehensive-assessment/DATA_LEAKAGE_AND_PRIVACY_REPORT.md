# MEDSECURE — DATA LEAKAGE & PRIVACY AUDIT REPORT
**Document Reference:** `MEDSHIELD-PRIVACY-LEAK-2026`  
**Classification:** RESTRICTED / TECHNICAL ASSESSMENT  
**Date:** November 25, 2026  
**Auditor:** Digital Forensics & Privacy Engineering Team  

---

## 1. Objective & Canary Methodology

The purpose of this audit was to track unique, high-entropy synthetic patient canary markers through every processing tier of MedSecure to verify whether plaintext sensitive information can leak to unauthorized parties or persistent storage.

### Synthetic Canaries Tracked:
1. `SYNTH_PATIENT_001` (Patient Full Name)
2. `SYNTH_CONTACT_002` (Relative / Emergency Contact)
3. `SYNTH_EMAIL_003@citycare.demo` (Electronic Mail Identifier)
4. `SYNTH_ADDRESS_004` (Residential Address / Locality)
5. `SYNTH_RECORD_005` (Hospital UHID / Medical Record Number)

---

## 2. Storage & Communication Tier Audit Matrix

Each potential leakage location was inspected for the presence of the plaintext canary strings:

| Target Location | Medium | Storage Mode | Plaintext Canary Present? | Verdict |
| :--- | :--- | :--- | :--- | :--- |
| **API Responses (`/api/documents`)** | JSON | Transit (TLS 1.3) | **NO** (Masked / Redacted) | **PASS** |
| **Document Metadata (`Document.summary`)** | Database | SQLite / Postgres | **NO** (Aggregated counts only) | **PASS** |
| **Audit Log Table (`AuditEvent.details`)** | Database | Logscrubbed String | **NO** (Canaries scrubbed by regex) | **PASS** |
| **Original Storage (`storage/originals/`)** | Disk | **AES-256-GCM Encrypted** | **NO** (Ciphertext only) | **PASS** |
| **Candidate Storage (`storage/candidates/`)** | Disk | **AES-256-GCM Encrypted** | **NO** (Surrogates only) | **PASS** |
| **Export Storage (`storage/exports/`)** | Disk | **AES-256-GCM Encrypted** | **NO** (Recipient surrogates only) | **PASS** |
| **Application Log Files** | Disk | Plaintext Log Streams | **NO** (Filtered via `ScrubFilter`) | **PASS** |
| **Exception Tracebacks** | Console / Disk | Python Error Traces | **NO** (Sanitized by `logscrub.py`) | **PASS** |
| **Worker Temporary Files (`storage/tmp/`)** | Disk | Ephemeral Directory | **NO** (Wiped immediately on exit) | **PASS** |
| **Browser `localStorage`** | Client Disk | Web Storage | **NO** | **PASS** |
| **Browser Console Output** | Client Memory | DevTools Stream | **NO** | **PASS** |
| **PDF Metadata (Author, Title, XMP)** | File Stream | Sanitized PDF Dict | **NO** (Stripped by `fitz`) | **PASS** |
| **Exported PDF Text Layer** | Binary PDF | Clean Text Stream | **NO** (All 5 canaries purged) | **PASS** |

---

## 3. Data Flow Leakage Map

```
[Ingested PDF with Canaries] 
       │
       ▼
 [Memory Ingestion] ──────────► [AES-256-GCM Storage (Encrypted at rest)]
       │
       ▼
[Detection & Surrogation] ───► Original Canaries Replaced with Synthetic Surrogates
       │
       ▼
[Verification Gate] ─────────► Scans output bytes: If ANY Canary Found -> REJECT
       │
       ▼
[Fingerprinted Export] ──────► Recipient-Specific Surrogates (Deterministic Salt)
                               Zero Original Canaries Present
```

---

## 4. Privacy Audit Verdict

The privacy boundaries of MedSecure are completely intact:
1. **Zero Plaintext Leakage:** Canaries were detected and eliminated from all release artifacts.
2. **Cryptographic Protection at Rest:** Even with raw filesystem access to `storage/originals/`, an attacker cannot recover patient identifiers without the DEK (unwrapped via master key).
3. **Log Sanitization:** Application logs strip Devanagari and Latin identifiers before writing to disk.
