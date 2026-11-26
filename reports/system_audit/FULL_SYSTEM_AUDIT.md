# System audit (partial)

Evidence collected 2026-11-24 on branch `backend`. This is a partial audit, not a production-readiness assessment. The reported original HTTP 500 could not be reproduced: no server was listening on 127.0.0.1:5173 in this environment and its logs/database were unavailable. The isolated local-password API login tests passed; that does not identify the original failure.

| Area | Classification | Evidence and limits |
|---|---|---|
| React/Vite frontend | PARTIALLY WORKING | `frontend/src/main.tsx` defines login, dashboard, playground, documents, review, security, benchmark, team and settings routes. Build and typecheck pass; browser journeys not executed. |
| Local auth | PARTIALLY WORKING | `backend/medshield/api/routers/auth.py`, `security/auth.py`, `api/deps.py`; isolated login, wrong-password, CSRF and role tests pass. Logout does not revoke a copied token. |
| Firebase auth | NOT IMPLEMENTED | No Firebase SDK, identity mapping or token verification. |
| Database | PARTIALLY WORKING | SQLAlchemy SQLite in isolated tests; PostgreSQL RLS tests skipped without a test server. |
| Processing | PARTIALLY WORKING | `pipeline.py` calls `DetectionEngine`, format handlers, protection and verification. Synthetic text API workflow passes. PDF verification incomplete without Tesseract; browser and offline network isolation not tested. |
| Review, approval, export | PARTIALLY WORKING | Synthetic API end-to-end workflow in `tests/test_api.py` passes; browser workflow unverified. |
| OCR and scans | UNVERIFIED | Tesseract executable unavailable; image/PDF checks needing OCR skipped or fail. |

Eleven named detection layers are represented in `detection/engine.py` and its imported modules. spaCy NER is optional and unavailable unless installed and configured; a list of stages is not proof each executes for every input. Gazetteer implementation has not been verified as Aho-Corasick. Format dispatch is in `pipeline.py`: text, CSV/TSV, XLSX, JSON/FHIR, HL7, PDF and images; QR detection is in document handling. Do not infer accuracy or format completeness from dispatch alone.
