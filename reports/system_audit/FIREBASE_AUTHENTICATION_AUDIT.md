# Firebase authentication audit

## Update 2026-11-24: integration implemented, live verification blocked

The web and Admin SDKs are now integrated. Firebase ID tokens are verified by Admin and exchanged for HttpOnly session cookies, which are checked with revocation enabled on protected requests. UID mapping is project-scoped; roles come from backend users. The frontend uses in-memory Firebase state and relies on backend cookies after sign-in. Tests exercise a mocked Admin boundary, including invalid tokens, session revocation, CSRF, recent authentication and refusal to link an existing local email. These tests do not prove hosted Firebase validation. Application default credentials are unavailable in this environment; Email/Password provider status and hosted login remain unverified. See `docs/firebase-setup.md`. The original local auth endpoints remain and local session logout remains non-revocable.

## Original findings

Firebase is not integrated or verified. Neither `frontend/package.json` nor `backend/pyproject.toml` includes a Firebase SDK. The provided owner file contains named web API key, auth domain, project ID and app ID fields; values have not been printed or committed. Their correctness and Email/Password provider status were not verified. No `GOOGLE_APPLICATION_CREDENTIALS` or Firebase emulator host was set in this environment; application default credentials were not otherwise validated.

Required work: install official SDKs; configure the frontend from environment variables; establish a trusted Admin SDK project and credentials (or a separately isolated emulator); verify fresh ID tokens and exchange them for an HttpOnly secure session; implement CSRF and revocation checks; bind accounts to a unique Firebase UID with an explicit safe migration/provisioning policy; use backend roles; adapt signup, password changes, step-up, logout and session restoration; update CSP and tests. Do not automatically bind existing accounts by email. Provider enablement, test accounts, project authorization and server credentials require project-owner setup. Emulator and hosted login tests have not run.
