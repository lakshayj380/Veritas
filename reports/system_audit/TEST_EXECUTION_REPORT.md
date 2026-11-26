# Test execution

Firebase integration update: after the integration, a full pytest run collected 108 tests: 100 passed, 2 failed and 6 skipped. The same two PDF tests failed because OCR is unavailable. Firebase tests mock the Admin boundary; no real Firebase or emulator sign-in was tested. The frontend build and typecheck passed. A later targeted regression also checks unknown API routes do not fall through to the SPA.

Windows, Python 3.14.6 isolated `.venv`, Node 24.21.0. Backend test fixture uses a temporary SQLite database and synthetic samples. No live patient data was used.

| Command | Result |
|---|---|
| `npm.cmd ci --no-audit --no-fund` | Installed frontend dependencies. |
| `npm.cmd run typecheck` | Passed. |
| `npm.cmd run build` | Passed after changes. |
| `..\.venv\Scripts\python.exe -m pytest` from `backend` | 96 passed, 2 failed, 6 skipped, 1 warning; 104 collected, 17.26 seconds. Run before the final startup regression test was added. |
| `..\.venv\Scripts\python.exe -m pytest tests/test_security_regressions.py` | 3 passed, including the subsequently added startup regression. |

The failed tests are `test_digital_pdf_is_redacted_scrubbed_and_verified` and `test_verifier_blocks_metadata_and_attachments`: the required OCR rescan is unavailable because Tesseract is not on PATH, so the outcome is incomplete. The second test also shows incomplete outcome takes precedence over a detected metadata leak; inspect result details and review classification semantics. Six skips include OCR-dependent and PostgreSQL RLS cases; see pytest output for exact reasons. The first run had 95 passed, 3 failed, 6 skipped; one failure was fixed by explicitly reading synthetic text as UTF-8 on Windows.

The full-suite counts above are from the run before the final test was added; the full suite was not rerun afterwards. The targeted 3-test run overlaps that suite and must not be added to its counts. Browser, Firebase, actual historical login failure, network-disconnected processing, production database, coverage, performance and security penetration tests were not run. Existing benchmark JSON is not a new measurement.
