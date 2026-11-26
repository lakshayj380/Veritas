# Fixes and revalidation

| ID | Root cause and original behavior | Modified files | Verification and remaining risk |
|---|---|---|---|
| SEC-01 | Demo users with known password were always created on empty database. | `config.py`, `api/app.py`, `api/routers/auth.py`, `Login.tsx`, `.env.example`, `tests/test_api.py` | Regression suite passed relevant local login cases and default-setting test. Existing seeded accounts are not removed; explicit demo mode remains unsafe for production. |
| SEC-02 | Long log messages bypassed identifier filtering. | `security/logscrub.py`, `tests/test_security_regressions.py` | Long-message synthetic-name regression passed. Filter remains heuristic and is not a complete privacy guarantee. |
| UI-01 | Failed `/api/auth/me` was swallowed after login, leading to misleading navigation. | `frontend/src/lib/auth.tsx` | Typecheck and production build pass; browser error recovery not tested. |
| TEST-01 | Windows default text encoding could not read UTF-8 synthetic input. | `backend/tests/test_api.py` | API test passes on rerun. |

Commands and aggregate results are in `TEST_EXECUTION_REPORT.md`. Original reported login 500 was not reproduced; its cause remains unknown. Firebase integration, session revocation and OCR setup remain open.
