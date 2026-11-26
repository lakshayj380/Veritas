# 5-minute demo

Setup: `docker compose up --build` (or `make build && make api`), open `http://localhost:8000`. Use two browser windows: privacy officer (`privacy@citycare.demo`) and reviewer (`reviewer@citycare.demo`). Password `MedShield@2026`.

| Time | Do | Say |
|---|---|---|
| (before) | Optionally: **Create workspace** on the sign-in page with your own email, with sample records ticked | Shows that any hospital can start in seconds, in its own isolated workspace. |
| 0:00 | Overview | "Hospitals share records for research and billing every day. One missed phone number is a DPDP breach. MedSecure finds identifiers in messy Indian records, protects them, and proves it, with no LLM." |
| 0:20 | **Live analysis**, *Messy discharge note* | Point at `SHARMA, RAM K.`, `राम शर्मा जी`, `R.K.S.`, `Mr Sharma`: "one anchor, every order, every script". Aadhaar split across two lines; phone with an OCR `O`. Click **Protected output**: one consistent fake identity, dates shifted, fake phone starts with 5 so it can never be real. |
| 1:10 | Ask a judge to **paste their own text** | Hinglish, last name first, anything. Point at the evidence column: every decision is explainable. |
| 1:40 | **Documents**, `registry_messy.csv`, **Column profile** | "Headers lie: `col_3`, `ref`, `naam_pita`. We type columns by their values, in any order." |
| 2:00 | Reviewer window, **Review queue**, `discharge_summary.pdf` | Real page with boxes, QR code included (decoded locally, never fetched). Drag a box to add a region. Decide the two bed/ward items, then **Submit**. |
| 2:40 | `handwritten_form.png` | "We don't pretend to read handwriting. Printed labels anchor the fields, so they're protected even when the ink is illegible. The margin scribble went to a human." |
| 3:05 | `fake_redaction.pdf` (optional) | "The classic failure: black boxes drawn over text that's still there. MedSecure removes the text for real, and the verifier re-reads the saved bytes." |
| 3:20 | Privacy officer: approve, then clinician: **Export** to "Research Team B" | "Approval binds to a SHA-256. The export is re-checked and fingerprinted for this recipient." |
| 3:50 | **Security centre → Breach drill**, probe `Sharma` | "This searches the real database, the raw DB file and every blob: **0 hits**. An attacker gets ciphertext." |
| 4:10 | **Leak tracing**: paste the exported text | "If it leaks, we know who it was sent to." Then open `vip_admission_note.txt` and show the **honeytoken alert**. |
| 4:30 | **Audit trail → Verify chain**, then **Benchmark** | "Tamper-evident trail. And we measure: on a blind set we never tuned on, recall is 0.86 against Presidio's 0.60, and the full pipeline left an identifier in 1 % of documents. Here is our weakest template, and here is what we'll fix next." |

## Judge Q&A

**Why not an LLM?** Patient data must not leave the hospital. LLM output is non-deterministic, hard to audit, can hallucinate spans, and needs GPUs. MedSecure is explainable, offline, CPU-only (~9 ms per document) and repeatable.

**How is this different from Presidio?** Presidio is a framework; on our blind set its defaults reach 0.60 recall. MedSecure adds Indian validators (Verhoeff, ABHA, PAN), multilingual anchors, transliteration, propagation, column profiling, FHIR/HL7, handwriting regions, independent verification and the whole security and review layer.

**What about false negatives?** Defence in depth: multiple detectors, propagation, a verifier using different methods, humans for uncertain items, and a measured residual rate. We never claim zero, and the benchmark shows our weakest case.

**The doctor has the same surname as the patient?** Role context (`Dr.`, `Consultant`) separates them. If it is truly ambiguous, the span goes to a reviewer with that reason.

**What if the database is stolen?** Ciphertext with per-object keys, wrapped by tenant keys that are not in the database. Encrypted filenames. Row-level security. Run the breach drill live.

**Doesn't redaction ruin research?** Consistent surrogates and per-patient date shifting keep cohorts and intervals intact; the researcher never sees a real identity.

**Is it compliant?** It is designed to support DPDP safeguards and ABDM de-identification. Compliance belongs to the deployment, not the software.

**Scale?** Stateless API, an isolated worker per instance, and PostgreSQL. Detection is about 9 ms per text document on a laptop CPU; scanned pages are dominated by OCR.
