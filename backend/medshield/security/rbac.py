"""Role-based permissions plus per-resource (attribute) checks.

Roles follow separation of duties: the platform admin manages accounts but can
never read patient originals; the privacy officer approves releases but cannot
approve a document they uploaded themselves when dual control is enabled; auditors read the audit trail only.
"""

from __future__ import annotations

from enum import Enum


class Role(str, Enum):
    CLINICIAN = "clinician"
    REVIEWER = "reviewer"
    PRIVACY_OFFICER = "privacy_officer"
    ADMIN = "admin"
    AUDITOR = "auditor"


class Perm(str, Enum):
    UPLOAD = "upload"
    LIST_DOCUMENTS = "list_documents"
    VIEW_FINDINGS = "view_findings"
    REVIEW = "review"
    APPROVE = "approve"
    EXPORT = "export"
    VIEW_ORIGINAL = "view_original"
    SHRED = "shred"
    VIEW_AUDIT = "view_audit"
    VIEW_ALERTS = "view_alerts"
    TRACE_LEAK = "trace_leak"
    BREACH_DRILL = "breach_drill"
    PLAYGROUND = "playground"
    MANAGE_USERS = "manage_users"


MATRIX: dict[Role, set[Perm]] = {
    Role.CLINICIAN: {Perm.UPLOAD, Perm.LIST_DOCUMENTS, Perm.VIEW_FINDINGS, Perm.EXPORT, Perm.PLAYGROUND},
    Role.REVIEWER: {Perm.LIST_DOCUMENTS, Perm.VIEW_FINDINGS, Perm.REVIEW, Perm.PLAYGROUND},
    Role.PRIVACY_OFFICER: {Perm.UPLOAD, Perm.LIST_DOCUMENTS, Perm.VIEW_FINDINGS, Perm.REVIEW, Perm.APPROVE, Perm.EXPORT,
                           Perm.VIEW_ORIGINAL, Perm.SHRED, Perm.VIEW_AUDIT, Perm.VIEW_ALERTS, Perm.TRACE_LEAK,
                           Perm.BREACH_DRILL, Perm.PLAYGROUND, Perm.MANAGE_USERS},
    Role.ADMIN: {Perm.LIST_DOCUMENTS, Perm.MANAGE_USERS, Perm.VIEW_AUDIT, Perm.VIEW_ALERTS, Perm.BREACH_DRILL,
                 Perm.PLAYGROUND},
    Role.AUDITOR: {Perm.VIEW_AUDIT, Perm.VIEW_ALERTS, Perm.LIST_DOCUMENTS},
}

#: Actions that need a fresh re-authentication.
STEP_UP = {Perm.VIEW_ORIGINAL, Perm.SHRED}


def allowed(role: str, perm: Perm) -> bool:
    try:
        return perm in MATRIX[Role(role)]
    except ValueError:
        return False


def can_see_document_content(role: str, user_id: str, owner_id: str, reviewer_id: str | None) -> bool:
    """Object-level check for findings, previews and review context."""
    if role == Role.PRIVACY_OFFICER.value:
        return True
    if role == Role.CLINICIAN.value:
        return user_id == owner_id
    if role == Role.REVIEWER.value:
        return user_id == reviewer_id
    return False


def describe() -> dict:
    return {r.value: sorted(p.value for p in perms) for r, perms in MATRIX.items()} | {"step_up": sorted(p.value for p in STEP_UP)}
