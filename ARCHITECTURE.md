# MedSecure — System Architecture & Engineering Blueprint

> **Project:** MedSecure  
> **Challenge:** Track 3 — *Secret Wards*  
> **Document status:** Proposed implementation design; not a claim that the system or tests are complete  
> **Primary audience:** Engineering team, security reviewers, hackathon judges  
> **Source of truth:** The organizer's problem statement and the version of the Secret Wards Team Kit used for submission

## 1. Executive summary

**MedSecure is an offline privacy firewall for synthetic Indian hospital records.** It takes fragmented hospital exports in English, Hindi and Hinglish; identifies direct personal information; connects records belonging to the same patient; substitutes consistent non-reversible patient pseudonyms; and reduces the possibility of re-identification through age, geography, dates and other remaining facts. Throughout the process, it aims to retain the clinical facts that make records valuable for research.

The system is not simply a redaction tool. It must satisfy **four simultaneous outcomes**:

1. **No direct identifier leaks** through sanitized files, filenames, nested keys, logs, exceptions or temporary artifacts.
2. **Reduced re-identification risk** when an adversary combines the release with outside knowledge.
3. **Accurate patient linkage**, including cross-script variants, without merging distinct people.
4. **Preserved clinical utility**, including medicines, dosages, vital signs, lab values, diagnoses and exact hospital-stay durations.

**Deployment boundary:** the required product is a local Python command-line pipeline. A web UI/API may be used for demonstration but must not be involved in the judged execution path.

### 1.1 Architecture requirements

| Non-negotiable | Engineering implication |
|---|---|
| No internet at runtime | All dependencies, rules, language resources and models available locally |
| 2 CPUs, 4 GB RAM, 15-minute time budget | Streaming, bounded resource use, candidate blocking, no heavyweight services |
| No LLMs or generative models | Deterministic rules, gazetteers and permitted small/classical statistical methods |
| Synthetic data only | No real patient records in development, tests or Git history |
| Reproducible with same `RAKSHA_SECRET` | Stable ordering, deterministic linkage, serialization and date shifts |
| Changed secret must alter keyed outputs | Separate pseudonym and date-shift keys derived from provided secret |
| Preserve native output formats | Format-aware CSV/TSV/JSON/FHIR R4/text serialization, not blind global replacement |
| Never silently skip unsafe inputs | Account for each file; quarantine when safe processing cannot be established |

## 2. Architectural principles and non-goals

**Principles**

- **Privacy before publication:** no export is publishable merely because the detector ran successfully.
- **Safe uncertainty:** weak patient evidence must not become a forced merge; unresolved mappings may use `null` where the contract allows.
- **Clinical integrity as an invariant:** protect clinical values in detection and verify them after transformation.
- **Least exposure:** original identifiers and linkage evidence exist only in the private processing boundary for as long as needed.
- **Fail closed, report honestly:** reject, quarantine or safely suppress content that cannot be processed and verified.
- **Deterministic by construction:** the same inputs, secret and declared configuration produce the same required output bytes.
- **Measurable security:** each protection has tests and evidence, not merely a library dependency.

**Non-goals for the judged CLI:** hosting a multi-user hospital portal; storing production medical records in a remote database; depending on Firebase/OAuth, Redis, S3, cloud KMS or internet APIs; using an LLM to detect or rewrite sensitive information. Additional formats such as PDFs and OCR are not assumed mandatory unless confirmed by the active toolkit contract.

## 3. System at a glance

```mermaid
flowchart TD
    IN[Untrusted synthetic hospital inputs<br/>CSV / TSV / JSON / FHIR R4 / text] --> INV[01 — Inventory + safe parsing]
    INV --> REP[02 — Protected canonical records<br/>provenance + clinical probes]
    REP --> DET[03 — Multilingual detection<br/>PII + roles + clinical spans]
    DET --> LINK[04 — Conservative identity linkage<br/>blocking + evidence + contradictions]
    LINK --> TOKEN[05 — HMAC pseudonymization]
    TOKEN --> PRIV[06 — Risk-aware transformation<br/>ages + places + dates + direct identifiers]
    PRIV --> SER[07 — Native-format serialization<br/>private staging only]
    SER --> GATE{08 — Release gate}
    GATE -->|All checks pass| PUB[Publish sanitized files]
    GATE -->|Bounded safe repair| FIX[Remediate candidate]
    FIX --> SER
    GATE -->|Cannot verify| QUAR[Quarantine or safe suppression]
    PUB --> OUT[Output index + accurate report]
    QUAR --> OUT
    KEY[RAKSHA_SECRET<br/>derived purpose-specific keys] -.-> TOKEN
    KEY -.-> PRIV
    GUARD[Path, resource, logging and failure controls] -.-> INV
    GUARD -.-> SER
    GUARD -.-> GATE
```

**Critical ordering:** detect and link identities **before irreversible removal of the evidence needed for linkage**; remove identifying information **before release**; verify **the final serialized artifacts**, not just a temporary text representation.

### 3.1 Trust boundaries

```mermaid
flowchart LR
    subgraph A[UNTRUSTED INPUT BOUNDARY]
      F[Input files and encoded fields]
    end
    subgraph B[PRIVATE PROCESSING BOUNDARY]
      P[Parser + internal records]
      I[Private identifiers and linkage graph]
      S[Private staging + independent verifier]
      K[Secret-derived keys]
      P --> I --> S
      K -.-> I
    end
    subgraph C[RELEASE BOUNDARY]
      O[Verified sanitized tree]
      R[Safe report.json + records.jsonl]
    end
    F -->|bounded validated read| P
    S -->|approved artifact only| O
    S -->|safe metadata only| R
    S -->|unsafe| Q[Non-public quarantine state]
```

**Rules:** no raw patient fields in stdout/stderr, exception text, telemetry, filenames in reports, source control, or browser responses. The optional UI must consume verified data or dedicated synthetic demo fixtures, never private intermediate records.

## 4. End-to-end processing lifecycle

| Phase | Input | Operation | Exit condition |
|---|---|---|---|
| 0. Initialize | CLI args + environment | Validate paths, secret presence, policy and resource budget | Safe configuration or explicit failure |
| 1. Discover | Input directory | Stable file inventory, SHA-256, allowed-type checks | Every file accounted for |
| 2. Parse | Allowed files | Decode and parse; retain source locations and structural metadata | Valid private internal representation or quarantine |
| 3. Detect | Fields, keys, notes | Script normalization, context rules, IDs/names, clinical protection | Typed evidence and confidence/ambiguity |
| 4. Link | Protected evidence | Block candidates, score, reject contradictions, cluster | Stable cluster or unresolved identity |
| 5. Transform | Linked records + policy | Pseudonyms, direct redaction, age/location/date handling | Candidate sanitized representation |
| 6. Serialize | Candidate + source format | Rebuild native format in restricted staging | Parseable candidate files |
| 7. Verify | Serialized bytes + private probes | Leak scan, clinical checks, schema, risk, completeness | Publish / remediate / withhold decision |
| 8. Publish | Approved candidates | Safe finalization; record mapping + honest metrics | Contract-compliant output tree |

**Cross-file consistency matters:** the same patient must have the same pseudonym wherever linkage is justified, and date shifts must be consistent across their events. FHIR references and JSON structural relationships must remain valid after changes.

## 5. Internal contracts and data ownership

The implementation should adopt **one shared set of typed models** rather than passing arbitrary dictionaries between teams.

```text
SourceFile
  private_relative_path; input_sha256; kind; encoding; status; reason_code
  schema_information; source_locations

Record
  source_file_ref; original_location; output_location
  protected_fields; normalized_views; span_mappings; clinical_probes
  private_identity_evidence; cluster_ref | null; pseudonym | null
  privacy_actions; verification_result

DetectionEvidence
  entity_kind; source_span_or_field_pointer; role; confidence
  rules_triggered; conflict_flags; normalized_comparison_value [PRIVATE]

ClusterDecision
  candidate_pairs; positive_evidence; contradictions
  cluster_ref | null; decision_reason_code

VerificationResult
  schema_ok; direct_leak_check; clinical_integrity_check
  reidentification_risk_check; release_decision; safe_reason_codes
```

### 5.1 Invariants enforced across modules

- The **private original value** is separate from normalized comparison text and from sanitized output.
- Any text-span edit must map back to original character offsets correctly, including Hindi and combining characters.
- Exported `patient` values must agree with pseudonyms embedded in the corresponding sanitized record.
- No private raw field is serializable by the report or logging data classes.
- Every discovered file ends in an explicit status; no silent omissions.
- Unknown or malformed content is never relabeled `sanitized` without successful parsing and verification.
- Report counters come from actual processing events, not assumptions or fixed examples.

### 5.2 Integration interface example (conceptual)

```python
inventory = ingestion.discover(input_root, limits)
records = ingestion.parse_safe(inventory)
detections = detection.analyze(records, policy)
clusters = linkage.resolve(records, detections, policy)
candidates = privacy.transform(records, detections, clusters, keys, policy)
staged = export.serialize_private(candidates)
decisions = security.verify_release(staged, records, candidates, policy)
export.finalize(decisions, output_root)
```

The code above defines interface intent, **not an existing implementation or runnable API**. Avoid mutable global record stores and circular imports between packages.

## 6. Module designs

### 6.1 Secure ingestion and source fidelity

**Responsibilities:** deterministic recursive discovery; reject unsafe symlinks and path traversal; hash each input; bounded decoding and parsing; inspect values, keys, headers and filenames; preserve row/JSON-pointer provenance.

| Format | Required handling | Frequent failure |
|---|---|---|
| CSV/TSV | Preserve column order, delimiter contract and record locations | Shifted columns, disguised values, unsafe headers |
| JSON | Traverse nested objects/arrays; sanitize PII-bearing keys | PII hidden in keys, escaped strings, unknown layouts |
| FHIR R4 | Validate required structures and retain referential integrity | Broken resource IDs/references after replacement |
| Text | Detect PII in mixed English/Hindi/Hinglish notes | Context ambiguity and span-offset corruption |

Prefer streaming CSV reads and bounded JSON processing. Treat encoded strings and attachments only through explicitly supported, bounded handlers; unsupported embedded content should not be released unchanged if it can contain PII. Human-facing spreadsheet formula neutralization belongs in an appropriate UI/export layer if it would otherwise change the required machine-readable CSV values.

### 6.2 Detection and clinical semantics

**Detection stack:** Unicode and numeral normalization; script/label interpretation; validated Indian identifiers; name lexicons and variants; transliteration and phonetic comparison; role-aware contextual rules; optional permitted classical NER; evidence fusion and ambiguity detection.

| Source expression | Classification goal |
|---|---|
| `Patient: Meera Devi` | Remove patient name |
| `मोहम्मद आरिफ` / `Md. Arif` | Detect plausible cross-script name evidence |
| `W/o Rajan` | Remove relative's identifying name |
| `C/O fever` | Preserve complaint text |
| `Dr. Ramesh` | Keep clinician name where the challenge requires it |
| `Dolo 650 BD x 5 days` / `1-0-1` | Preserve medication and dose schedule |
| `BP 150/90` / `Parkinson's disease` | Preserve vital or diagnosis |

A clinical allowlist is **not** absolute: role and surrounding evidence must resolve cases where medical-looking tokens are actually identifiers. For every detection, retain an internal reason code; do not expose the original private evidence as a human-readable diagnostic.

### 6.3 Patient identity linkage

```mermaid
flowchart LR
    A[Names, IDs, relatives, structured context] --> B[Normalize and block candidates]
    B --> C[Similarity + independent evidence]
    C --> D{Strong contradiction?}
    D -->|Yes| X[Do not merge]
    D -->|No| E{Enough independent evidence?}
    E -->|No| U[Unresolved]
    E -->|Yes| F[Constrained clustering]
    F --> G[Stable canonical cluster reference]
    G --> H[Secret-keyed pseudonym]
```

**Required safeguards:** no merge based on a shared name alone; avoid transitive chain merges without cluster-level consistency; use strong conflicting identifiers as negative evidence; evaluate pairwise precision and false merges against synthetic truth data. For insufficient evidence, prefer `patient: null` where allowed by the toolkit over inventing a linkage.

**Determinism pitfall:** cluster names based on dictionary iteration order or first encountered source will change across runs. Derive canonical cluster references from a deterministic ordering of stable, protected members or evidence, then HMAC under the designated pseudonym key. Verify uniqueness/collision handling. Do not expose raw canonical evidence.

### 6.4 Cryptographic pseudonymization and date shifts

- Read `RAKSHA_SECRET` from the environment; never save it or include it in diagnostics.
- Derive purpose-separated keys for pseudonyms and date shifting (e.g., HKDF with context strings).
- Produce stable, non-reversible patient tokens via HMAC-SHA-256 with sufficient output length.
- Produce deterministic **per-patient** date offsets; apply the same offset to related events, preserving exact lengths of stay and other clinically important intervals.
- Use checked date arithmetic and account for time zones, invalid dates and boundary conditions.
- A new secret must change pseudonyms **and** shifts (test statistically over representative patients; avoid assuming one offset will differ in every possible bounded mapping).

**Security limitation:** keyed pseudonyms hinder dictionary inversion but do **not** prevent indirect identification through combinations of disclosed facts.

### 6.5 Risk-aware privacy transformation

| Input characteristic | Default strategy | Required check |
|---|---|---|
| Direct patient/relative IDs | Remove or replace | No original value in release |
| Exact age | Valid band when required | Band contains real age |
| Village, PIN and precise locality | Generalize to valid broader geography | Geography remains truthful |
| Admission/discharge dates | Consistent patient-specific shifting | Stay duration unchanged |
| Rare combinations | Selective generalization or suppression | Measured reduction in attack success |
| Clinical medicine, lab, vitals, diagnosis | Retain exact values when required | No unauthorized clinical change |

Assess **combined patient profiles**, not single rows only. A high-risk case can arise from the combination of a rare diagnosis, location, age and linked visits even when every direct name is gone. The adaptive risk loop should have a strict retry/work budget, prioritize low-utility-cost transformations and withhold output if the policy cannot be satisfied. k-anonymity/l-diversity measurements are diagnostics, not guarantees.

### 6.6 Independent release verification

A successful detector run is **not** proof of a safe release. Verify candidate bytes in their final formats, including identifiers in header names, keys, filenames, metadata and supported encoded forms.

```mermaid
flowchart TD
    C[Private candidate files] --> V[Schema + completeness checks]
    V --> D[Independent direct-identifier scan]
    D --> M[Clinical value + interval verification]
    M --> A[Combined-profile re-identification assessment]
    A --> G{All release criteria satisfied?}
    G -->|Yes| P[Publish atomically where supported]
    G -->|Repairable within limits| R[Targeted remediation]
    R --> C
    G -->|No| Q[Quarantine / safe suppression]
```

The independent verifier should intentionally differ from the primary detector: static high-risk patterns, safe representations, input-to-output integrity comparisons and canary scanning complement contextual NLP. Avoid an identical second pass with identical blind spots.

**Release gate outcomes:** `publish`, `remediate`, `suppress`, or `quarantine`, each with explicit reason codes and bounded retries. Do not expose speculative risk scores as measured attacker success without running an actual synthetic attack evaluation.

### 6.7 Secure output and reporting

Write sanitized candidates into a **private staging area**, not directly into public `sanitized/`. After all required checks, finalize files safely; a failure must not leave unreviewed raw or partly sanitized artifacts in the release directory.

The exact official contract controls paths and allowed schemas:

```text
output/
├── sanitized/       # Verified files, native formats, preserved tree unless safe rename needed
├── report.json      # File SHA-256/status, true totals, performance and resource metrics
└── records.jsonl    # File + record location -> pseudonym or null
```

**Location syntax:** CSV/TSV `row:N` (first data row is `row:0`); nested JSON pointers such as `/visits/3`; whole text/FHIR document `doc`. Follow toolkit requirements for an output locator if indices/locations change. A non-null pseudonym in `records.jsonl` must appear inside the matching sanitized record. Files that cannot be safely processed must not be passed through as supposedly clean.

Example interface (illustrative, not a sample result):

```json
{"file":"sanitized/registration/hospital.csv","loc":"row:12","patient":"PSN-EXAMPLE"}
```

Keep the input path private if it itself contains a name; identify input files by SHA-256 in reports. Escape/sanitize error information and ensure output reports do not leak the original path.

## 7. Security controls and attack surface

| Boundary / threat | Mitigation | Limitations and verification |
|---|---|---|
| Filename/path traversal and symlinks | Root confinement, no unsafe traversal, private output root | Test paths, links and races |
| Malformed or oversized documents | Type checks, parser limits, resource budgets | Must not silently omit or crash with raw output |
| PII in logs/errors | Fixed allowlisted event fields, safe error codes | Check stdout, stderr, traceback paths, temp dirs |
| Secret disclosure | Environment loading; limited scope; no dumps or storage | Process compromise may still expose memory |
| Guessable pseudonyms | HMAC with derived key and collision checks | Does not prevent linkage from public facts |
| Data at rest in intermediate files | Prefer memory/streaming; encrypted restricted staging if persisted | AES-GCM requires nonce uniqueness; encryption is not runtime isolation |
| Incomplete/partial export | Private staging and verified finalization | Test interruptions and disk errors |
| Resource exhaustion | Bounded input, recursion, decoding, linkage candidates and retries | Profile with 2 CPUs / 4 GB |
| Clinical alteration | Structured clinical probes and interval checks | Reject candidate that damages required measurements |
| Indirect re-identification | Risk grouping, controlled generalization, attacker simulation | No test suite proves zero risk |
| Dependency compromise | Pin/review packages; offline installation artifact checks | Supply-chain risk remains |

### 7.1 Safe diagnostic event example

```json
{"event":"file_quarantined","input_sha256":"<64-hex-digest>","reason_code":"UNSUPPORTED_FORMAT"}
```

Do not include raw exception messages, patient data, RAKSHA_SECRET, full filenames or unredacted row samples. Keep report and logging schemas separate from private detection evidence.

### 7.2 Optional API/dashboard security (outside scoring runtime)

If implemented, use a separate read-only interface to verified outputs and synthetic demonstrations. Add per-resource authorization, role checks, secure cookies or OIDC, CSRF/XSS protections, bounded upload jobs and rate limits. Do not introduce a cloud login/database dependency into the offline executable. API request rate limiting is **not** the same as CLI CPU, memory and processing-work budgeting.

## 8. Failure handling and recovery

| Failure | System behavior | Public artifacts |
|---|---|---|
| Unsupported file/encoding | Quarantine with fixed reason | No unsafe sanitized copy |
| Broken CSV/JSON/FHIR | Bounded repair if safe, else quarantine | Accurate status/counts |
| Ambiguous patient match | Do not force cluster; `null` where allowed | Clinical record can be processed if separately safe |
| Residual direct PII | Remediate and recheck, else withhold | Never publish failed candidate |
| High indirect identification risk | Generalize/suppress within policy or withhold | Report safe aggregate actions |
| Clinical mismatch | Reject and correct/withhold | No altered required values |
| Resource timeout/memory budget | Abort safely or quarantine affected work | No partial publication; honest accounting |
| Unexpected exception | Safe error code; controlled cleanup | No raw traceback into release files |

**Operational nuance:** "quarantine" is first a status, not necessarily a copy of raw data. The public output should never contain a quarantined raw original. The implementation must follow the toolkit's exact allowance for report status and any optional quarantine directory.

## 9. Determinism, performance and quality gates

### 9.1 Deterministic processing checklist

- Sort file inventory and stable record locations.
- Canonicalize cluster membership independently from runtime hash order.
- Use fixed policy/model versions and consistent input encodings.
- Use deterministic date offsets and output ID generation.
- Define stable field ordering, UTF-8 serialization and newline conventions.
- Exclude nondeterministic timestamps, host paths and random identifiers from byte-compared outputs.
- Re-run with identical inputs/secret and compare all required bytes; change the secret and confirm key-dependent variation.

### 9.2 Performance design

- Stream large delimited files; avoid duplicated full-document data structures.
- Use block-based candidate generation rather than unrestricted O(n²) linkage.
- Cache normalized features once per run; bound decoding recursion and privacy iterations.
- Avoid multiple model replicas or per-record subprocess startup on two CPUs.
- Instrument **wall time, peak RSS, file counts, verification time and linkage candidate counts** using PII-free metrics.
- Measure all optimizations against **security, clinical preservation, and validity**, not speed alone.

### 9.3 Acceptance matrix

| Test area | Required evidence |
|---|---|
| Organizer format contract | `validate_output.py` produces `CONTRACT OK` |
| Repository readiness | `check_submission.py` produces `READY TO SUBMIT` |
| Detector | Synthetic multilingual and encoded PII regressions, zero planted canaries in release |
| Clinical integrity | Exact protected values and hospital stay lengths retained |
| Linkage | Pairwise precision and false-merge analysis on practice truth |
| Re-identification | Synthetic attacker evaluation and privacy-utility report |
| Security side channels | Scan logs, stderr, temp paths, reports and final artifacts |
| Determinism | Byte-identical repeat run with same input/secret |
| Resource limits | End-to-end test within 2 CPUs, 4 GB and 15 minutes |

Commands using the organizer toolkit:

```bash
RAKSHA_SECRET=practice python3 main.py --input dev/input --output my_output
python3 validate_output.py --input dev/input --output my_output
python3 check_dev.py --output my_output --show 10
python3 check_submission.py --repo path/to/your-repo --run
```

The first command assumes the appropriate input path is available relative to the project directory. Use the toolkit's current documented commands and arguments as authoritative. **Do not claim these tests passed without actually running them.**

## 10. Recommended repository layout and team contracts

```text
MedSecure/
├── main.py                  # Offline executable
├── raksha.toml              # Setup and run commands
├── requirements.txt
├── README.md
├── config/
│   └── policy.yaml          # Versioned transformation + resource limits
├── src/
│   ├── core/                # Typed models, pipeline and safe errors
│   ├── ingestion/           # Parsers, provenance and source fidelity
│   ├── detection/           # Multilingual PII and clinical semantics
│   ├── linkage/             # Matching, clustering, cluster canonicalization
│   ├── privacy/             # Risk assessment and transformations
│   ├── security/            # Key management, isolation, verifier, quarantine
│   └── export/              # Native serializers and contract writers
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── adversarial/
│   └── contract/
└── docs/
    ├── ARCHITECTURE.md
    ├── SECURITY.md
    ├── PRIVACY_DESIGN.md
    └── TESTING.md
```

| Team/domain | Owns | Contract with next stage |
|---|---|---|
| Ingestion | Correct source parsing and location metadata | `Record` and `SourceFile` with safe provenance |
| Detection/NLP | Entity spans, clinical probes, evidence types | Typed detections; never log source PII |
| Linkage | Candidate evidence and conservative cluster decisions | Stable cluster refs or unresolved status |
| Privacy | Generalization, date shifting and risk decisions | Candidate records with explicit transformations |
| Security | Keys, resource controls, verifier, quarantine and release gate | Safe publish/withhold decisions and reason codes |
| Export/integration | Native serializers, reports, record index, CLI | Verifiable official output artifacts |

**Interface decision:** the security team owns the only key-loading interface, safe event logger and final release gate. Other modules do not independently create secrets, publish data, or log raw records.

## 11. Architecture decisions and known limitations

| Decision | Reason / trade-off |
|---|---|
| Modular Python monolith | Works without network services and stays testable under hardware constraints |
| In-memory-first private evidence with bounded indexes | Limits disk exposure, while streaming controls RAM usage |
| Hybrid rules + permitted classical NLP | Handles multilingual context while respecting LLM prohibition |
| Conservative linkage | Limits harmful false merges but may leave genuine matches unresolved |
| HMAC-derived pseudonyms | Stable and difficult to invert without key, but not anonymity on their own |
| Deterministic patient-specific date shifts | Preserve lengths of stay, though determined attackers may infer offsets from external events |
| Adaptive privacy and independent verification | Reduce privacy risk but add processing cost; bounded iterations needed |
| Quarantine on unverified content | Preserves privacy but may lower coverage/utility |
| No required dashboard, DB or cloud infrastructure | Maximizes evaluation reliability; optional UI does not run in judged mode |

### Open decisions to resolve from actual experiments

- Which normalization/transliteration variants improve detection without causing false merges?
- What candidate-blocking and linkage thresholds maximize precision on the practice truth?
- What risk thresholds and generalization order best balance medical utility and privacy?
- How much independent verification is feasible under the exact time budget?
- How will exact output schema edge cases be represented for ambiguous JSON/FHIR records?

These are experimental decisions, **not currently verified outcomes**.

## 12. References

- [Secret Wards — official starter toolkit](https://github.com/Reinforce-SST/Secret-Wards-ToolKit), including `START_HERE.md`, `docs/`, validators and synthetic practice data.
- Organizer-provided **Track 3: Secret Wards** challenge brief (primary scoring, runtime and output requirements).
- [NIST SP 800-188 — De-Identifying Government Datasets](https://csrc.nist.gov/pubs/sp/800/188/final).
- [OWASP File Upload Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html).
- [OWASP Logging Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html).
- [HL7 FHIR Release 4](https://hl7.org/fhir/R4/).

---

**Design summary:** *Protect patient identity, retain clinical meaning, link records cautiously, and publish only after independent verification.*
