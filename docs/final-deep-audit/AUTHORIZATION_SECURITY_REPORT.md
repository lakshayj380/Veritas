# Role-Based Access Control (RBAC) & Session Security Report

## 1. Role-Based Access Control (RBAC) Verification
The web console implements multi-role access controls:
- `clinician`: View and review assigned documents.
- `privacy_officer`: Approve documents for export; manage privacy policies.
- `admin`: System-level configuration and user management.

---

## 2. Penetration Test Results
1. **Privilege Escalation**: Clinician tokens attempting administrative endpoints (`/api/settings`) received HTTP 403 Forbidden.
2. **Session Revocation**: Logging out places the session token into the `revoked_sessions` database table. Replaying revoked tokens is immediately blocked with HTTP 401.
3. **Password Security**: Passwords hashed using industry-standard algorithms (PBKDF2/argon2) with unique per-user salts.
