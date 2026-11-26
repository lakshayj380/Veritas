# API

Base path `/api`. Interactive OpenAPI docs are served at `/docs` when the API runs.

**Conventions**

- Authentication is a session cookie (`ms_session`, HttpOnly, SameSite=Strict). Every `POST` must send the `x-csrf-token` header equal to the `ms_csrf` cookie.
- Errors are `{"detail": "..."}` with 401 / 403 / 404 / 409 / 413 / 415 / 422 / 429. Unexpected errors return a correlation id, never internals.
- Responses carry `Cache-Control: no-store`, a strict CSP and `X-Request-ID`.
- Long work (analysis, protection) runs in the background; poll the document.

## Auth

| Method | Path | Notes |
|---|---|---|
| POST | `/auth/login` | `{email, password}`; throttled per account + IP |
| POST | `/auth/logout` | |
| GET | `/auth/me` | user, tenant, permissions |
| POST | `/auth/step-up` | `{password}`; elevates the session for 5 minutes |
| GET | `/auth/config` | whether self-service sign-up is enabled (`MEDSHIELD_ALLOW_SIGNUP`) |
| POST | `/auth/signup` | `{organisation, name, email, password, sample_data}`; creates an isolated workspace, makes the creator its privacy officer, signs in; `sample_data` defaults to false. New workspaces start empty with `dual_control=false` and `stepup_required=false`. Opted-in synthetic samples belong to an inactive service account; no decoy is added. Throttled per IP. |
| POST | `/auth/password` | `{current, new}`; change your own password |

Every authenticated request re-checks the account in the database: a removed member or a changed role takes effect on the very next request, not when the session expires.

Password policy: at least 10 characters, letters and numbers, must not contain the email name or the person's name, common passwords refused.

## Workspace

| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/workspace` | authenticated | name, controls, member/document/sample counts, `samples_loading`, `samples_error` |
| POST | `/workspace` | admin, privacy officer | `{name?, dual_control?, stepup_required?}`; names are normalized before validation; all changes audited |
| POST | `/workspace/samples` | same | **202** starts one reserved sample load; **409** if loaded or in progress |
| POST | `/workspace/samples/remove` | same | cancels the current sample job and deletes its sample records, preserving real uploads; `{removed}` |

Sample loading is a background job. Poll `/workspace` for completion. If a process stops mid-load, Settings lets an administrator cancel/clear that reservation and load the samples again. Removal invalidates the job token so a late worker cannot repopulate the workspace.

Two-person approval and password confirmation are independent workspace controls. Changing either applies to subsequent API requests; neither grants a role additional document permissions.

## Team

| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/users` | admin, privacy officer | members of your workspace |
| POST | `/users` | same | `{name, email, role, password?}`; without a password a strong temporary one is generated and returned once |
| POST | `/users/{id}` | same | `{role?, active?}`; you cannot change your own role or access |

## Analysis (stateless)

| Method | Path | Notes |
|---|---|---|
| GET | `/policies` | Research, Public / Safe Harbor, Internal share |
| POST | `/analyze` | `{text, policy}` returns findings (with evidence), protected output, replacements, verification report and timings. Nothing is stored; only counts are audited. |

## Documents

| Method | Path | Who | Notes |
|---|---|---|---|
| POST | `/documents` | clinician, privacy officer | multipart `file`, `policy`, `purpose`; returns **202** `{id}` |
| GET | `/documents` | clinicians: own · reviewers: assigned · others: tenant | metadata only |
| GET | `/documents/{id}` | | state, versions (SHA-256), verification, approvals, exports, audit timeline, allowed actions |
| GET | `/documents/{id}/findings` | owner, assigned reviewer, privacy officer | values shown for review context; audited; step-up when enabled |
| GET | `/documents/{id}/source` | same | original segments for review and the in-app original viewer; audited; step-up when enabled |
| GET | `/documents/{id}/preview?version=n` | same | protected text / CSV, or page count |
| GET | `/documents/{id}/versions/{n}/pages/{p}.png` | same; version 0 for assigned reviewers and privacy officers | rendered page; original pages require step-up when enabled |
| POST | `/documents/{id}/approve` | privacy officer; second person when `dual_control=true` | binds approval to the version SHA-256 |
| POST | `/documents/{id}/exports` | owner clinician, privacy officer | `{recipient, purpose}`; re-checks the hash; Research exports are recipient-fingerprinted |
| GET | `/documents/exports/{export_id}/download` | export creator, privacy officer | expires after 10 minutes |
| GET | `/documents/{id}/original` | privacy officer; step-up when enabled | audited, rate limited |
| POST | `/documents/{id}/shred` | privacy officer; step-up when enabled | optional `{reason}`; deletes live keys, blobs and document rows; keeps audit; returns `{deleted, keys_destroyed}` |
| POST | `/documents/{id}/reprocess` | reviewer, privacy officer | for `QUARANTINED` / `VERIFICATION_INCOMPLETE` |

## Review

| Method | Path | Notes |
|---|---|---|
| GET | `/reviews` | queue (reviewers see only assigned documents) |
| POST | `/reviews/{id}/decisions` | `{decisions: [{finding_id, decision: confirm or reject}], additions: [{entity_type, segment, start, end} or {entity_type, segment, bbox}], note}`; re-runs protection when nothing is pending |
| POST | `/reviews/{id}/resolve` | `{action: redact or dismiss, justification}` for verifier flags; leaks and incomplete checks cannot be dismissed |

## Security

| Method | Path | Who |
|---|---|---|
| GET | `/security/audit?limit&before&action` | auditor, privacy officer, admin |
| GET | `/security/audit/verify` | same; recomputes the hash chain |
| GET | `/security/alerts`, POST `/security/alerts/{id}/ack` | privacy officer, admin, auditor |
| POST | `/security/trace` `{text}` / `/security/trace/file` | privacy officer |
| POST | `/security/breach-drill` `{probe}` | privacy officer, admin |
| GET | `/security/roles` | role matrix |

## System

| Method | Path | Notes |
|---|---|---|
| GET | `/health` | liveness |
| GET | `/system` | detection layers, NER, OCR languages, key provider, database, sandbox status |
| GET | `/benchmark` | latest benchmark results |
