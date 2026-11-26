<div align="center">

<img src="docs/assets/hero.svg" alt="MedSecure: a medical record is scanned, identifiers detected, then replaced with protected values" width="100%" />

<br/>

[![CI](https://github.com/Sumit56576/SML/actions/workflows/ci.yml/badge.svg)](https://github.com/Sumit56576/SML/actions/workflows/ci.yml)
&nbsp;![Python 3.12](https://img.shields.io/badge/python-3.12-4F46E5?labelColor=0A0E16)
&nbsp;![React + TypeScript](https://img.shields.io/badge/react-typescript-22D3EE?labelColor=0A0E16)
&nbsp;![No generative LLM](https://img.shields.io/badge/generative%20LLM-none-E7EBF3?labelColor=0A0E16)
&nbsp;![Tests](https://img.shields.io/badge/tests-102-34D399?labelColor=0A0E16)

**[Why](#why-this-exists) · [What it does](#the-brief-answered-line-by-line) · [Results](#results-measured-not-claimed) · [Tour](#a-tour-of-the-console) · [Security](#security-assume-breach) · [Run it](#run-it-in-two-minutes) · [Docs](#documentation)**

</div>

<br/>

## Why this exists

Indian hospitals share records every day: with research groups, insurers, TPAs and other departments. Those records are messy. There are Hinglish discharge notes, Devanagari forms, registers written surname-first, scans with OCR noise and handwritten OPD slips. One missed phone number or Aadhaar is a breach under the **DPDP Act 2023**.

Generic tools are built for clean English text and stop at "we redacted something". MedSecure does three things:

1. **Finds** identifiers in messy, multilingual Indian data without a generative LLM. Nothing leaves the hospital, and every decision is explainable.
2. **Protects** them by purpose: consistent fake identities for research, full removal for publication, masking for internal hand-offs.
3. **Proves** it. An independent verifier re-reads the saved file, a human decides anything uncertain, and nothing is released without approval of that exact version.

All of it sits behind a security layer designed on the assumption that the database will one day be stolen.

<br/>

## The brief, answered line by line

| The brief asks for | How MedSecure answers |
|---|---|
| **Detect names, addresses, phone numbers…** | 11 deterministic layers: checksum-validated patterns (Verhoeff for Aadhaar, PAN holder type, 6–9 mobiles), multilingual label anchors, an Indian name gazetteer with phonetic keys, optional spaCy NER, clinical context and fusion. **30+ identifier types**, including ABHA, UHID, PM-JAY, relatives (`S/o`, `W/o`, `बेटा`), QR payloads and faces. |
| **…from messy data** | OCR repair (`4321O` → `43210`), numbers split across lines, CSV/Excel columns typed by their **values** (so `col_3` and `naam_pita` can't hide), JSON, **FHIR R4**, **HL7 v2**, PDFs, scans, and **handwritten forms**: the field next to a printed label is protected even when the ink is unreadable. |
| **Different languages** | Script detection across 9 Indic scripts and transliteration to a shared key, so `राम शर्मा` matches `Ram Sharma`. Hindi labels and months, native digits, Hinglish function words. |
| **Different order** (last name first) | **Entity propagation**: one confident mention seeds every variant across the record, in any order: `SHARMA, RAM K.` · `R.K.S.` · `Mr Sharma` · `राम शर्मा जी` · OCR typos. Fake replacements follow the same mapping, so all of them become one consistent fake person. |
| **Without an LLM** | No generative model anywhere. ~9 ms per record on a laptop CPU, fully offline. Every finding lists the layer that fired and why. |
| **Security against breaches and leaks** | Envelope AES-256-GCM, PostgreSQL row-level security, a hash-chained audit log, decoy patient records, leak tracing per recipient, crypto-shredding, step-up authentication, and a parser sandbox with no network. |

<br/>

## Results: measured, not claimed

<img src="docs/assets/benchmark.svg" alt="Blind-set recall: MedSecure 0.862 versus Presidio 0.598" width="100%" />

The **blind set** uses four document templates (lab report, prescription, PM-JAY claim, nursing note) written *after* the engine was tuned. It was run once and is reported as-is.

| Blind set · 200 docs · 909 identifiers | Recall | Precision | F2 |
|---|---:|---:|---:|
| **MedSecure** | **0.862** | **0.901** | **0.870** |
| Microsoft Presidio (default) | 0.598 | 0.593 | 0.597 |

- **Historical result:** 2 of 200 synthetic blind documents had a residual identifier under the original scoring method; that method omitted short numeric IDs and clinician names, so it is not a current verified leak rate. See [the benchmark limitations](docs/benchmark.md).
- **Names never seen** by the gazetteer (held out by construction): **93.2 %** recall.
- **Known gap:** lab reports (0.600). Labels like `Patient's name -`, `MRD No.` and `Age : 54 Yrs` were never seen during development. We publish it rather than hide it.
- The development set scores 1.000. It shaped the engine, so we don't headline it.

Method, ablations and per-noise tables: **[docs/benchmark.md](docs/benchmark.md)**. Reproduce with `make bench`.

<br/>

## A tour of the console

<table>
<tr>
<td width="50%"><img src="docs/screenshots/login.png" alt="Sign in with a live scan of a record" /><br/><sub><b>Sign in or create a workspace.</b> The hero is a live scan: detect, protect, verify.</sub></td>
<td width="50%"><img src="docs/screenshots/overview.png" alt="Overview with live pipeline" /><br/><sub><b>Overview.</b> Where every record is right now, and the system posture reported by the API.</sub></td>
</tr>
<tr>
<td><img src="docs/screenshots/live-analysis-protected.png" alt="Live analysis, protected output" /><br/><sub><b>Live analysis.</b> Paste any record: one consistent fake identity, shifted dates, verified output.</sub></td>
<td><img src="docs/screenshots/live-analysis.png" alt="Live analysis, findings" /><br/><sub><b>Explainable findings.</b> Every span shows its score, route and the layers that fired.</sub></td>
</tr>
<tr>
<td><img src="docs/screenshots/review-pdf.png" alt="Review workspace on a PDF" /><br/><sub><b>Human in the loop.</b> Boxes on the real page, including the QR code. Drag to add a region.</sub></td>
<td><img src="docs/screenshots/document-detail.png" alt="Document lifecycle" /><br/><sub><b>Lifecycle.</b> Seven stages. Approval is bound to a SHA-256, and the export is fingerprinted.</sub></td>
</tr>
<tr>
<td><img src="docs/screenshots/breach-drill.png" alt="Breach drill" /><br/><sub><b>Breach drill.</b> Searches every table, the raw DB file and every blob: 0 hits.</sub></td>
<td><img src="docs/screenshots/team.png" alt="Team management" /><br/><sub><b>Team.</b> Roles with separation of duties. Revocation applies on the next request.</sub></td>
</tr>
</table>

<br/>

## How it works

```mermaid
flowchart LR
  U([Upload]) --> V[Content-type check<br/>size · page · pixel caps]
  V --> E[(Encrypted original)]
  E --> P
  subgraph SB["Sandboxed worker · no network · memory cap · timeout"]
    P[Parse<br/>text · CSV · XLSX · JSON · FHIR · HL7 · PDF · OCR · QR] --> D[11-layer detection<br/>+ propagation]
  end
  D -- uncertain --> R{{Human review}}
  D -- confident --> T[Protect by policy]
  R --> T
  T --> X[Independent verification<br/>keyed canaries · alternate detector<br/>OCR re-read · QR re-scan · structure]
  X -- leak --> F[Auto-fix, max 2] --> X
  X -- flag --> R
  X -- pass --> A{{Approval of this exact version<br/>bound to SHA-256}}
  A --> O([Fingerprinted, expiring export])
```

> **Fail closed.** A download exists only when every required check completed with no blocking finding, a privacy officer who did not upload the record approved that exact version, and the stored bytes still hash to what was approved. A check that cannot run is never treated as a pass.

<table>
<tr><td width="50%" valign="top">

### Detection
- Aadhaar validated by **Verhoeff**, even when split across lines or damaged by OCR
- Last-name-first, initials, honorifics, `ji`, Devanagari: **one person, one identity**
- CSV columns typed by their values, in any order
- HL7 `FAMILY^GIVEN` and FHIR paths understood natively
- Handwriting: **protected by label region even when illegible**; stray ink goes to a human
- QR codes decoded **locally**, never fetched; undecodable ≠ clean

</td><td width="50%" valign="top">

### Protection and assurance
- HMAC surrogates that keep shape, case and script (`R.K.S.` → `A.S.C.`)
- Fake IDs **invalid by construction** (Aadhaar starts with 0, mobile with 5)
- Per-patient date shifting keeps intervals exact
- True PDF redaction plus a scrub of metadata, XMP, attachments, annotations and JavaScript
- The verifier re-reads the **saved bytes** with methods that don't share blind spots

</td></tr>
</table>

<br/>

## Security: assume breach

| If an attacker… | …they find |
|---|---|
| dumps the database | ciphertext and wrapped keys; filenames are encrypted too; findings hold types and offsets, never values |
| steals the disk | AES-256-GCM blobs whose per-object keys are wrapped by tenant keys that are not on the disk (local HKDF or **Vault Transit**) |
| queries another hospital's rows | PostgreSQL **row-level security**, forced, for a non-superuser app role, tested against a real server in CI |
| browses records as an insider | per-document access checks; admins never see content; workspace controls can require a second approver and **step-up** for originals, findings and deletion |
| opens a tempting record | a **honeytoken**: a decoy patient that raises a high-severity alert |
| leaks an export | **recipient-specific surrogates** trace the file back to who received it |
| edits the audit trail | the **hash chain** breaks at the first altered event, verifiable in one click |
| uploads a hostile file | a separate worker with a memory cap, timeout and **no network namespace** |

Details, including what is roadmap: **[docs/security.md](docs/security.md)**.

<br/>

## Run it in two minutes

**Local (SQLite, local key file):**

On Windows, after installing dependencies and building the frontend, run
`powershell -ExecutionPolicy Bypass -File .\run-local.ps1` from the repository
root. The launcher loads `backend/.env.local` when present, including Firebase
server settings. Open http://localhost:8000. See [Firebase setup](docs/firebase-setup.md)
for credentials; web configuration alone is not sufficient.

```bash
make setup           # Python 3.12 venv, spaCy model, npm ci (needs uv, node, tesseract)
make build && make api
# open http://localhost:8000
```

**Docker (PostgreSQL with row-level security, hardened containers):**

```bash
cp .env.example .env              # set POSTGRES_PASSWORD, MEDSHIELD_DB_PASSWORD, MEDSHIELD_MASTER_KEY
docker compose up --build         # http://localhost:8000
docker compose --profile vault up --build   # optional: data keys wrapped in HashiCorp Vault
```

**Create your own account.** Open the console and choose **Create workspace**. You become the privacy officer of a new, isolated workspace that starts with **zero records**. The welcome screen guides you through upload, review, approval and download. Synthetic records are an explicit opt-in from Overview or Settings, labelled by the “Sample data” uploader; removing them keeps your real uploads.

**Solo and team controls.** New workspaces allow you to approve your own verified upload and open originals without another password prompt. In **Settings**, enable two-person approval when your team has another privacy officer, and enable password confirmation for original text, findings, original page previews, downloads and deletion. Existing workspaces keep their controls; adding a member does not silently change them. Team members retain their role and document access restrictions regardless of either setting.

**Records and deletion.** Upload one or several files, choose who will receive them, review uncertain detections, then approve and download the protected file. The Original tab opens the unprotected record in the console, subject to workspace controls. Delete permanently removes the workspace's live keys, encrypted blobs, versions and exports, while keeping the audit trail. Previously downloaded copies and independent older backups are outside this deletion.

**Or use the demo hospital.** All demo accounts use the password `MedShield@2026`.

| Account | Role | Try |
|---|---|---|
| `privacy@citycare.demo` | Privacy officer | approve releases, breach drill, leak tracing, team |
| `reviewer@citycare.demo` | Privacy reviewer | review queue: decide detections, draw regions on pages |
| `dr.mehta@citycare.demo` | Clinician | upload records, export approved versions |
| `auditor@citycare.demo` | Auditor | audit trail and chain verification |
| `admin@citycare.demo` | Platform admin | team management; **cannot** read records |

A 5-minute demo script with judge Q&A: **[docs/demo-script.md](docs/demo-script.md)**.

<br/>

## Verification

```bash
cd backend && ../.venv/bin/python -m pytest -rs
cd ../frontend && npm run build
```

The backend suite has 102 tests: 98 run locally, and four additional PostgreSQL RLS checks run when `MEDSHIELD_TEST_PG_ADMIN_URL` is configured. CI supplies PostgreSQL and also runs the container smoke test.

For browser checks, install the optional backend `browser` extra, run `python -m playwright install chromium`, build the console, then run `python frontend/tests/console_e2e.py` from the repository root. This creates its own temporary server/database and exercises signup, empty onboarding, upload/review/approval, actual protected downloads, original access with and without password confirmation, sample removal, deletion, error recovery and multiple-file retry at desktop and mobile sizes. Set `MEDSHIELD_E2E_OUTPUT` to retain screenshots outside the repository. CI runs these journeys automatically.

## Built with

| | |
|---|---|
| **Engine** | Python 3.12 · own 11-layer detector · rapidfuzz · indic-transliteration · spaCy (optional, discriminative) |
| **Documents** | PyMuPDF (true redaction) · Tesseract `eng+hin` · OpenCV (QR, faces) · openpyxl |
| **API** | FastAPI · Pydantic v2 · SQLAlchemy 2 · PostgreSQL 16 RLS / SQLite |
| **Security** | AES-256-GCM envelope encryption · HKDF / Vault Transit · scrypt · signed sessions in HttpOnly cookies |
| **Console** | React 18 · TypeScript · Tailwind · Vite · strict CSP, self-hosted fonts |
| **Quality** | 102 backend tests (PostgreSQL RLS against a real server in CI) · desktop/mobile browser journeys · reproducible benchmark with a blind set · hardened container smoke test |

<br/>

## Repository

```
backend/medshield/
  core/        normalisation with offset maps · validators · scripts and phonetics
  detection/   patterns · label anchors · gazetteer · NER · propagation · fusion · engine
  protect/     policies · surrogates · transforms
  formats/     text / CSV / XLSX / JSON / FHIR / HL7 · PDF, OCR, handwriting, QR
  verify/      keyed canaries · independent verifier
  security/    envelope crypto · keys · auth · RBAC · audit chain · alerts · log scrubbing
  storage/     models with row-level security · encrypted blob store
  api/         FastAPI app and routers (auth, workspaces, team, documents, review, security)
  pipeline.py  detect → protect → verify → remediate
  services.py  fail-closed document state machine
  sandbox.py   isolated parser worker
backend/benchmark/   generator · scorer · chart · results
backend/tests/       102 backend tests
frontend/            React console
samples/             synthetic demo files and their generator
docs/                architecture · detection · security · API · benchmark · compliance · demo script
```

## Documentation

| | |
|---|---|
| [Architecture](docs/architecture.md) | components, trust boundaries, state machine, data model |
| [Detection engine](docs/detection.md) | the 11 layers, propagation, identifier catalogue, languages, handwriting |
| [Security](docs/security.md) | threat model with what is built and what is roadmap |
| [API](docs/api.md) | every endpoint, who may call it, and the contracts |
| [Benchmark](docs/benchmark.md) | dataset, scoring, results, ablations, known gaps |
| [Compliance](docs/compliance.md) | DPDP Act 2023, DPDP Rules 2025, ABDM, HIPAA Safe Harbor checklist |
| [Demo script](docs/demo-script.md) | a 5-minute walkthrough and judge Q&A |

## Honest limitations

- Rule-based detection has false negatives. Unfamiliar layouts (see lab reports above) are the main risk, which is why every output is independently verified and uncertain items go to a human.
- The verifier can only catch what at least one of its methods recognises. It narrows blind spots; it cannot remove them.
- Handwriting is **protected** by label regions, not reliably **read**.
- Checksums validate format, not identity. The benchmark is synthetic; it does not replace an evaluation on real, authorised data.
- MedSecure supports compliance work; it is not a certification. Real deployments need a legal, privacy and security review.

<div align="center"><sub>All demo data is synthetic. No real patient information is used anywhere in this repository.</sub></div>

## Secret Wards experimental offline adapter

The repository now contains an **experimental, not submission-ready** adapter for the [Secret Wards Team Kit](https://github.com/Reinforce-SST/Secret-Wards-ToolKit). The practice checker still reports residual identifiers. Do not use this adapter to release real medical records or as a completed competition submission.

Install the small CLI dependency set with `pip install -r requirements.txt`, then provide `RAKSHA_SECRET` through the environment and run `python main.py --input <input-directory> --output <empty-output-directory>`. Input and output must be separate. The runner does not require the web server or database; it reuses the existing deterministic MedSecure detector, structured handlers, protection and verifier with spaCy NER disabled. It does not invoke TrOCR or download a model. This offline behavior has not been verified in the organizer's Linux network-isolated sandbox, and the clean setup step has not been verified here.

The current adapter processes text, CSV/TSV and a restricted subset of JSON, checks certain clinical values and quarantines files that fail its checks. FHIR, images, PDFs, unsafe JSON and other formats are quarantined by this adapter; the existing web application retains its own support. The output contains `sanitized/`, `report.json`, and `records.jsonl`. A limited linkage path emits keyed pseudonyms only when a CSV row has a checksum-valid Aadhaar, an exactly normalized full name, and either an ISO birth date or a validated phone number; all other mappings use `null`. This conservative method does not meet the full cross-hospital linkage requirement. Existing filename, content and verification checks are insufficient for release: the practice checker reports remaining leaks, and this baseline does not implement the required re-identification analysis or complete clinical integrity validation. File quarantine is a status entry and does not copy raw files into output.

The organizer's format validator returned `CONTRACT OK` on the practice set. The rough practice self-check reported 38 of 3,230 identifier instances and no planted canaries still present; it reported 1,340 of 1,359 measured medical values retained and no correct linked pairs. These figures are not official scores and do not establish privacy. In this Windows development run 132 of 200 files were exported and 68 quarantined. The unmodified organizer `check_submission.py --run` failed under Windows shell quoting. With a Windows-only quoting shim, its three-run checks printed `READY TO SUBMIT`; that is not the official Linux sandbox run or a privacy-quality certification. A two-core Windows practice run took 6.258 seconds and reported 37.3 MB peak process RSS; a 4-GB cap was not enforced. The aggregate table-only k/l diagnostics had no eligible records, so they provide no measured privacy assurance. A two-page draft brief is available under `output/pdf/`; team information and submission readiness remain unresolved. Repository eligibility, independent attacker evaluation, 2-CPU/4-GB execution, and full frontend/database regression remain outstanding. See `MEDSHIELD_HACKATHON_UPGRADE_REPORT.md` for details.

## Docker setup

Install Docker Desktop with Compose on Windows, or Docker Engine with the Compose plugin on Linux. Copy `.env.example` to `.env`, supply distinct PostgreSQL administrator and application passwords and a persistent `MEDSHIELD_MASTER_KEY` (32 random bytes encoded as base64). Keep the key safe: losing or changing it can make encrypted documents unreadable. Local PostgreSQL restart and rebuild persistence were tested; a clean-clone test remains outstanding.

Run `docker compose up -d --build` and open `http://localhost:8000`, or use the `MEDSHIELD_HTTP_PORT` configured in `.env`. The existing Dockerfile builds the frontend into the API image, so browser requests use the same origin. PostgreSQL waits for its health check, then a one-shot Alembic service applies the existing SQL history before the API starts. A restricted application role is used for runtime queries. Inspect startup with `docker compose ps` and `docker compose logs migrate api postgres`. The model-enabled build normally downloads a spaCy model; if that download is unavailable, setting `MEDSHIELD_INSTALL_SPACY_MODEL=0` allows a local build with reduced optional NER coverage, and `1` restores the normal build attempt.

`docker compose down` stops services without deleting the named database and encrypted blob volumes. After pulling changes, run `docker compose up -d --build`; migrations are designed to apply once. **Do not use `docker compose down -v` or prune volumes** when data must be retained. Existing databases without the reviewed migration history intentionally stop for manual review; back up and assess ownership and schema before adopting them. The PostgreSQL first-start role script does not rerun for an existing volume, and changing passwords in `.env` does not rotate existing database passwords.

For synthetic demo accounts only, set a private `MEDSHIELD_DEMO_PASSWORD` in `.env` and run `docker compose exec api python -c "from medshield.seed import seed_accounts; seed_accounts()"`. With that password configured, the seeder returns without changes if any tenant exists. Automatic demo seeding is disabled by default. The standalone Secret Wards CLI above continues to run independently of PostgreSQL and Docker.



Git stores application code and schema migrations, not database records. To transfer data, first arrange an approved, encrypted backup in a private location: use PostgreSQL `pg_dump` in custom format, encrypt it with an approved tool, and keep encryption credentials out of commands and Git. Back up the encrypted blob volume and securely transfer the corresponding master key separately; a database dump alone cannot restore document content. Restore only to a separately approved empty database using `pg_restore --exit-on-error --no-owner --no-acl`, then verify migrations, roles, RLS and application records before switching over. The backup and restore process has not been tested here. Never overwrite a populated destination without explicit authorization.

For example, with `age` installed and an approved public recipient key, run the following from a Linux shell (including WSL), writing outside the repository. Do not use Windows PowerShell's text pipeline for binary dumps:

```sh
set -o pipefail
docker compose exec -T postgres pg_dump -U postgres -Fc medshield | age -r '<recipient-public-key>' -o /secure/location/medshield.dump.age
```

Protect the resulting file and recipient private key separately. A restore must target a separately provisioned empty database; decrypt and stream the archive to `pg_restore` only after verifying the destination and its access controls. The database archive does not contain the blob volume or master key.

## Original project brief

The [original project brief](docs/original-project-brief.md) preserves the planning documentation from the Veritas repository.

