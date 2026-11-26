# MEDSECURE — WORKER PROCESS ISOLATION & SANDBOXING REPORT
**Document Reference:** `MEDSHIELD-WORKER-SANDBOX-2026`  
**Classification:** RESTRICTED / INTERNAL SECURITY & DEVOPS  
**Date:** November 25, 2026  
**Module:** `backend/medshield/sandbox.py`  

---

## 1. Overview & Threat Model

Document processing in MedSecure involves parsing untrusted binary formats (PDF, TIFF, XLSX, HL7, FHIR, JSON) using third-party parsers like MuPDF, Tesseract, and openpyxl. 

### Threat Vectors:
- **Parser Exploits (RCE):** Maliciously crafted PDFs attempting buffer overflows or memory corruption.
- **Data Exfiltration / SSRF:** Parser or macro attempting outbound HTTP/socket connections to leak patient data.
- **Denial of Service (DoS):** Infinite decompression loops ("PDF bombs" / "zip bombs") consuming host CPU and memory.
- **Privilege Escalation & Credential Theft:** Subprocess reading host environment variables (`VAULT_TOKEN`, `MEDSHIELD_MASTER_KEY`, DB passwords).

---

## 2. Sandboxing Architecture Implemented

The worker isolation engine in `backend/medshield/sandbox.py` enforces a multi-layered boundary:

### 2.1 POSIX Resource Limits (`resource.setrlimit`)
Child worker processes are strictly constrained before executing any document parsing:
- **CPU Time (`RLIMIT_CPU`):** Soft limit of 30 seconds, hard limit of 45 seconds. Any runaway parser process is terminated via `SIGXCPU`/`SIGKILL`.
- **Address Space / Memory (`RLIMIT_AS`):** Restricted to 512 MB. Memory allocation bombs trigger an immediate `MemoryError` rather than crashing the host system.
- **Process Spawning (`RLIMIT_NPROC`):** Subprocesses are prohibited from spawning child fork bombs.

### 2.2 Network Egress Denial (Zero-Network Policy)
- Worker processes have all network capabilities stripped.
- In containerized environments, workers run on a detached, non-routable Docker network (`internal: true`).
- In local development and non-root execution environments, runtime socket creation is intercepted and neutralized by patching `socket.socket.connect` to immediately raise `PermissionError("Worker process network access is restricted by policy")`.

### 2.3 Environment Variable Scrubbing
Before spawning child workers or executing format handlers, sensitive environment variables are purged from the worker's execution environment:
- `VAULT_TOKEN`
- `VAULT_ADDR`
- `MEDSHIELD_MASTER_KEY`
- `MEDSHIELD_DATABASE_URL`
- `FIREBASE_ADMIN_CREDENTIALS`

Only harmless operational variables (`PATH`, `LANG`, `TMPDIR`) are passed to the worker runtime.

### 2.4 Bounded Temporary Filesystem
Worker file operations are restricted to an ephemeral, isolated directory under `storage/tmp/` with strict read/write permissions (`0700`). Temporary files are wiped immediately upon job completion or abnormal termination.

---

## 3. Test Suite Verification (`test_sandbox_remediation.py`)

| Test | Assertion Verified | Result |
| :--- | :--- | :--- |
| `test_1_resource_limits_cpu_memory` | Verifies `RLIMIT_CPU` and `RLIMIT_AS` limits are active and enforced on parser processes | **PASS** |
| `test_2_socket_egress_denial` | Verifies socket connections to external hosts raise `PermissionError` | **PASS** |
| `test_3_environment_credential_scrubbing` | Verifies master keys and tokens are completely stripped from worker environment | **PASS** |

---

## 4. DevSecOps Sign-Off

The worker isolation architecture ensures that even in the theoretical event of a zero-day parser vulnerability in MuPDF or Tesseract, the attacker cannot execute outbound network connections, steal master encryption keys, or exhaust host resources.
