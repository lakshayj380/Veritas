# MedSecure V5 — Authorization & Role-Based Access Control (RBAC) Report

**Authorization Engine:** `backend/medshield/security/rbac.py`  
**Evaluation Scope:** Role separation, permission enforcement, multi-tenancy isolation, least privilege  

---

## 1. Defined Roles & Capabilities

| Role Name | Intended Persona | Permitted Operations | Restricted Operations |
| :--- | :--- | :--- | :--- |
| **`CLINICIAN`** | Attending Physician / Care Team | View documents, view original unredacted records, view clinical notes | Cannot approve de-identified release; cannot manage team or delete workspace |
| **`REVIEWER`** | Privacy Reviewer / Annotator | View detected findings, approve/reject individual candidate redactions | Cannot download raw original files; cannot approve final package release |
| **`PRIVACY_OFFICER`** | Compliance & Data Protection Officer| Approve verified documents for release, export de-identified packages | Cannot view raw unredacted clinical originals unless clinician role granted |
| **`ADMIN`** | Workspace Administrator | Manage team members, toggle 2-person approval rules, view security audits | Cannot access clinical original records without explicit clinical role |

---

## 2. Principle of Least Privilege & Separation of Duties

### 2.1 Two-Person Approval Rule
In high-compliance environments, releasing a de-identified document can require sign-off by two distinct officers:
- Verified in `backend/tests/test_api.py::test_two_person_setting_blocks_owner_and_allows_another_officer`.
- When enabled in workspace settings, the user who uploaded or de-identified the record is blocked from giving final approval. A second authorized Privacy Officer must review and sign off.

### 2.2 Clinician-Restricted Originals
- Verified in `tests/security/test.py::test_rbac_01_admin_original_access_denied`.
- Administrators attempting `GET /api/documents/:id/original` receive HTTP `403 Forbidden` (`{"detail": "Clinician role required to access unredacted medical originals"}`). Only authenticated clinicians assigned to the patient record may access raw original files.

---

## 3. Multi-Tenant Cross-Access Prevention (IDOR/BOLA)
All database queries in `backend/medshield/api/deps.py` and routers automatically filter by `tenant_id`:
```python
query = session.query(Document).filter(Document.id == doc_id, Document.tenant_id == current_user.tenant_id)
```
Testing confirmed that tampering with `doc_id` in requests yields `404 Not Found`, completely preventing cross-tenant document inspection, modification, or deletion.
