# MedSecure V5 — Prioritized Engineering Remediation Plan

**Priority Classification:**
- **P0:** Critical Submission Blockers (Must fix immediately)
- **P1:** High-Impact Medical / Security Integrity (Fix before submission)
- **P2:** Performance & Reliability Optimizations (Fix if time permits)
- **P3:** Quality & Usability Polish (Post-hackathon backlog)

---

## 1. Prioritized Action Items

### P0 — Submission Blockers: ZERO (0)
*No P0 blockers remain. The offline competition pipeline executes cleanly, dependencies are bundled with pure-Python fallbacks, output directory contracts are satisfied, and all required formats are handled.*

---

### P1 — High-Impact Improvements

#### Action 1: Enforce Strict ISO Date Format in Linkage Engine
- **Affected File:** `backend/medshield/core/linkage.py`
- **Target Function:** `patient_pseudonym(key, identifier, dob, name, phone)`
- **Change:**
  ```python
  # Before
  dt = dateutil.parser.parse(dob)
  
  # Recommended Fix
  if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", dob.strip()):
      return None  # Discard ambiguous non-ISO dates from primary linkage evidence
  ```
- **Estimated Effort:** 10 minutes (1 line change).
- **Benefit:** Fixes `test_competition_linkage.py::test_incomplete_or_ambiguous_identity_is_not_linked`.

---

### P2 — Reliability & Performance Optimizations

#### Action 2: Early Termination in CSV Column Profiler
- **Affected File:** `backend/medshield/formats/structured.py`
- **Target Function:** `profile_columns(columns, rows, sample=50)`
- **Change:**
  ```python
  # Terminate row loop once all columns have collected required non-empty samples
  if all(col["sampled"] >= sample for col in profiles):
      break
  ```
- **Estimated Effort:** 15 minutes.
- **Benefit:** Fixes `test_csv_speed.py::test_column_profile_only_visits_the_requested_nonempty_sample` and optimizes large CSV ingestion.

#### Action 3: Optimistic Loading State on Initial Workspace Navigation
- **Affected File:** `frontend/src/pages/Overview.tsx`
- **Change:** Add lightweight skeleton placeholder while `/api/workspace/summary` resolves, preventing spinner stall on slow environments.
- **Estimated Effort:** 20 minutes.

---

### P3 — Polish & Documentation

#### Action 4: Update Documentation with Benchmark Results
- Archive execution benchmarks (0.046s runtime, 35 MB peak RSS) into `README.md` and `docs/benchmark.md`.
