# MedSecure V5 — Frontend UI/UX & Routing Test Report

**Target:** React 18, Vite 5, Tailwind CSS, React Router v6  
**Test Harness:** Headless Chromium, Playwright Python SDK, Node.js test runner  
**Host & Port:** `http://127.0.0.1:5173` (Vite dev server) & `http://127.0.0.1:8000` (FastAPI backend)  

---

## 1. Architecture & Routing Verification

### 1.1 Dual-Entry Dynamic Bootstrap (`frontend/src/entry.ts`)
The application implements an intelligent dual-entry architecture to decouple the public marketing landing page from the authenticated clinical workspace:
- **Guest at `/`:** Checks `/api/auth/me`. If unauthenticated (HTTP 401), dynamically imports `./landing/main` and mounts the landing page with 3D particle canvas (`ParticleFormationHero`), fluid wave sections, and call-to-actions.
- **Reloading `/`:** Remains on the landing page without redirecting to `/login`.
- **Authenticated User at `/`:** Detects active session from `/api/auth/me`, dynamically imports `./main`, and renders the authenticated `<Overview />` dashboard.
- **Direct Navigation (`/login`, `/documents`, `/playground`):** Imports `./main` directly. Protected routes are guarded by `<Protected />` and redirect unauthenticated sessions to `/login`.

---

## 2. Page-by-Page Test Results

| Page / Route | Component | Public / Protected | Verified Behaviors | Console Errors | Status |
| :--- | :--- | :---: | :--- | :---: | :---: |
| `/` (Guest) | `landing/main.tsx` | Public | Hero text ("Keep the knowledge. Protect the identity."), Particle animation canvas, theme switcher, "Get Started" and "Sign In" buttons. | None | **PASS** |
| `/login` | `pages/Login.tsx` | Public | Sign In / Sign Up tabs, email and password inputs, show/hide password toggle, password strength meter, demo credential autofill. | None | **PASS** |
| `/` (Auth) | `pages/Overview.tsx` | Protected | Metric cards (Total Documents, Needs Review, Approved, Exported), recent documents table, activity feed. | None | **PASS** |
| `/playground` | `pages/Playground.tsx` | Protected | Live Analysis workspace: raw input text area, detected entity badges, side-by-side protected preview, clinical preservation verification. | None | **PASS** |
| `/documents` | `pages/Documents.tsx` | Protected | Document table, status filters, bulk selection, folder upload button, bulk approve/review modals, pagination controls. | None | **PASS** |
| `/documents/:id`| `pages/DocumentDetail.tsx`| Protected | Multi-page PDF/image viewer, redaction bounding boxes, entity inspection list, version history, release approval button. | None | **PASS** |
| `/review` | `pages/Review.tsx` | Protected | HITL review queue: uncertain findings, accept/override suggestions, audit record persistence. | None | **PASS** |
| `/security` | `pages/Security.tsx` | Protected | Security posture score, audit log viewer, honeytoken alerts, session management, breach drill runner. | None | **PASS** |
| `/team` | `pages/Team.tsx` | Protected | Member listing, role assignment (Clinician, Reviewer, Privacy Officer, Admin), member revocation. | None | **PASS** |
| `/settings` | `pages/Settings.tsx` | Protected | Password update, 2-person approval policy toggle, workspace configuration. | None | **PASS** |

---

## 3. UI/UX & Interaction Quality

1. **Responsive Viewports:**
   - Desktop (`1440x900`): Full navigation sidebar, detailed tables, side-by-side document views.
   - Mobile (`390x844`): Hamburger menu drawer, collapsible tables, touch-friendly touch targets, horizontal scroll prevention verified.
2. **Form Validation & Accessibility:**
   - Password fields feature `aria-describedby` hints and enforce strength rules.
   - Screen-reader labels (`aria-label`) present on file inputs, menu buttons, and status badges.
3. **Folder Upload & Bulk Automation:**
   - Folder drag-and-drop handles nested directory structures safely.
   - Path traversal attempts in folder names (e.g., `../../etc`) are sanitized before processing.
