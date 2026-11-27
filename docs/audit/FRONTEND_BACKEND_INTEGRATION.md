# Frontend-Backend Integration Audit

**Date:** 2026-11-27  
**Scope:** Complete User Workflows, API Route Mapping, State Management, and Error Propagation  
**Evaluator:** Senior Full-Stack Architect & Senior Frontend Engineer  

---

## 1. System Integration Overview

The MedSecure web application provides a hospital privacy console consisting of:
- **Backend:** FastAPI endpoints located under `/api/` (`backend/medshield/api/routers/`).
- **Frontend:** React 18 SPA built with TypeScript, Tailwind CSS, and Vite (`frontend/src/`).
- **Client Networking:** `frontend/src/lib/api.ts` provides a typed fetch wrapper handling CSRF tokens, error parsing, and session cookies.

---

## 2. Complete Workflow Tracing

### Workflow 1: User Authentication & Session Establishment
- **Frontend Flow:** User inputs credentials in `frontend/src/pages/Login.tsx` -> calls `login()` in `lib/auth.tsx` -> invokes `POST /api/auth/login`.
- **Backend Flow:** `routers/auth.py:login()` verifies scrypt password hash -> generates JWT -> sets `ms_session` cookie (HttpOnly) and `ms_csrf` cookie -> returns user object + CSRF token.
- **Integration Status:** **PARTIALLY CONNECTED**.
  - Local authentication works.
  - However, Firebase Authentication integration (`lib/firebase.ts`, `lib/auth.tsx`) is incomplete: no live Firebase project config is populated in `firebase-config.ts`, and token exchange against `/api/auth/firebase-login` lacks emulator and production keys.

### Workflow 2: File Upload & Ingestion
- **Frontend Flow:** User drops files into `frontend/src/components/Upload.tsx` -> validates size (< 20 MB) -> invokes `POST /api/documents` with multipart form data (`file`, `policy`, `purpose`).
- **Backend Flow:** `routers/documents.py:upload_document()` receives file -> generates random document ID -> seals original file with AES-256-GCM envelope encryption -> stores ciphertext in blob storage -> enqueues background processing task via `services.process_document()`.
- **Integration Status:** **CONNECTED (for supported API formats)**.
  - Status transitions (`RECEIVED` -> `PROCESSING` -> `REVIEW_PENDING` / `PROTECTING` -> `VERIFYING` -> `APPROVED` / `REJECTED`) are tracked via polling in `frontend/src/pages/DocumentDetail.tsx`.

### Workflow 3: Live Analysis (Playground)
- **Frontend Flow:** User types or pastes medical notes into `frontend/src/pages/LiveAnalysis.tsx` -> calls `POST /api/analyze` -> receives findings array, protected text, and explainability metrics.
- **Backend Flow:** `routers/analyze.py:analyze_text()` invokes `DetectionEngine.analyze_text()` -> executes 11 detection layers -> runs `protect()` -> returns JSON with findings, scores, firing layers, and canonical names.
- **Integration Status:** **FULLY CONNECTED**.
  - Verified working with synthetic text snippets.

### Workflow 4: Human-in-the-Loop Review
- **Frontend Flow:** Reviewer navigates to `frontend/src/pages/Review.tsx` -> fetches pending review findings from `GET /api/documents/{id}/findings` -> accepts/rejects bounding boxes or text spans -> submits `POST /api/reviews/{id}/decide`.
- **Backend Flow:** Updates finding status to `CONFIRMED` or `REJECTED` -> updates document approval gate.
- **Integration Status:** **PARTIALLY CONNECTED**.
  - Review UI contains fallback handling that suppresses server errors silently when document is missing or in an unexpected state.

### Workflow 5: Verification & Download
- **Frontend Flow:** DocumentDetail page displays verification report -> user triggers download via `GET /api/documents/{id}/export`.
- **Backend Flow:** Validates dual-control approval and step-up authentication -> decrypts protected blob -> streams file.
- **Integration Status:** **CONNECTED (API level)**.
  - Requires fresh step-up password authentication (`POST /api/auth/step-up`).

---

## 3. Disconnected Components & Dead Endpoints

| Frontend Component | Target API Endpoint | Status | Root Cause & Evidence |
|---|---|---|---|
| `Benchmark.tsx` | `GET /api/benchmark` | **MOCK DISPLAY** | Displays static pre-baked benchmark metrics (`docs/benchmark.md`) rather than dynamically calculating real-time blind set runs. |
| `Settings.tsx` (Firebase config) | `/api/auth/firebase-config` | **DISCONNECTED** | Backend returns empty Firebase configuration when `FIREBASE_PROJECT_ID` is blank. |
| `Security.tsx` (Breach drill) | `POST /api/security/breach-drill` | **PARTIAL** | Runs in SQLite without scanning encrypted blob volumes completely. |
| Frontend NPM Environment | Local Dev Server (`vite`) | **BROKEN** | `node_modules` does not exist in `frontend/`. Running `npm run dev` or `npm run build` fails immediately. |
