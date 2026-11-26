# Integration matrix (partial)

Classification is limited to inspected connections and isolated API evidence; no browser end-to-end verification was performed. All listed protected endpoints currently use local sessions, not Firebase.

| Feature | Frontend file | API endpoint | Backend file | Firebase requirement | Database/service | Status | Evidence | Fix |
|---|---|---|---|---|---|---|---|---|
| Login | `lib/auth.tsx`, `pages/Login.tsx` | POST `/api/auth/login`; GET `/api/auth/me` | `routers/auth.py`, `deps.py` | Missing | User/tenant, local JWT | PARTIALLY CONNECTED | isolated login tests pass | Firebase exchange and revocable session needed |
| Workspace/signup | `pages/Login.tsx`, `Settings.tsx` | `/api/auth/signup`, `/api/workspace` | `auth.py`, `workspace.py` | Missing | Tenant/User | PARTIALLY CONNECTED | local API tests | Firebase signup and trusted UID mapping |
| Playground | `Playground.tsx` | POST `/api/analyze`, GET `/api/policies` | `analyze.py` | Missing | detection/protection | PARTIALLY CONNECTED | synthetic text API test passes | browser validation |
| Documents | `Upload.tsx`, `Documents.tsx`, `DocumentDetail.tsx` | `/api/documents` and ID subpaths | `documents.py` | Missing | storage and pipeline | PARTIALLY CONNECTED | API upload and workflow tests | browser and format checks |
| Review/approval/export | `Review.tsx`, `DocumentDetail.tsx` | `/api/reviews`, document approval and export | `reviews.py`, `documents.py` | Missing | services, encrypted blobs | PARTIALLY CONNECTED | synthetic API workflow passes | browser and Firebase tests |
| Security/team/settings | `Security.tsx`, `Team.tsx`, `Settings.tsx` | `/api/security/*`, `/api/users`, `/api/workspace` | corresponding routers | Missing | audit, User, Tenant | PARTIALLY CONNECTED | calls and routes inspected; some API tests | browser and permission audit |
| Benchmark | `Benchmark.tsx` | GET `/api/benchmark` | `api/app.py` | Missing | bundled JSON | PARTIALLY CONNECTED | static result file read in source; not a new benchmark | run a reproducible benchmark |

Routes and handlers were inventoried by searching `@router` and frontend `api` calls, but this is not a complete button-by-button or schema audit. Unused backend endpoints and subtle request/response mismatches remain unverified.
