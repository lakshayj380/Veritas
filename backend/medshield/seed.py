"""Demo tenants, accounts, decoy records and sample documents (all synthetic)."""

from __future__ import annotations

import logging
import secrets
from threading import Thread
from pathlib import Path

from sqlalchemy import select

from . import services as svc
from .config import settings
from .security import audit
from .security.auth import Principal, hash_password
from .storage.db import Document, Tenant, User, new_id, session

log = logging.getLogger("medshield.seed")
SAMPLES = Path(__file__).resolve().parents[2] / "samples"

TENANTS = [("citycare", "City Care Hospital, Lucknow"), ("sunrise", "Sunrise Multispeciality, Pune")]
USERS = [
    ("citycare", "dr.mehta@citycare.demo", "Dr. Vikram Mehta", "clinician"),
    ("citycare", "reviewer@citycare.demo", "Asha Nair", "reviewer"),
    ("citycare", "privacy@citycare.demo", "Farah Khan", "privacy_officer"),
    ("citycare", "admin@citycare.demo", "Platform Admin", "admin"),
    ("citycare", "auditor@citycare.demo", "Internal Auditor", "auditor"),
    ("sunrise", "dr.kulkarni@sunrise.demo", "Dr. Meera Kulkarni", "clinician"),
]

DEMO_DOCS = [
    ("discharge_summary.txt", "research", "Cardiology outcomes cohort"),
    ("registry_messy.csv", "research", "Diabetes registry linkage"),
    ("discharge_summary.pdf", "public", "Case report for publication"),
    ("handwritten_form.png", "research", "OPD digitisation study"),
    ("adt_admission.hl7", "research", "Bed-occupancy analytics"),
    ("patient_bundle.fhir.json", "internal", "Billing hand-off to TPA desk"),
]

HONEYTOKEN = (
    "vip_admission_note.txt",
    "Patient Name: Rajendra Pratap Singhania   Age/Sex: 61/M   UHID: CCH/2024/09001\n"
    "Mob: +91 98100 77123   Ward: Private Suite 2\n"
    "VIP admission, chest discomfort. Family requests strict confidentiality.\n",
)


def seed_accounts() -> None:
    s_ = settings()
    if not s_.demo_password:
        raise ValueError("MEDSHIELD_DEMO_PASSWORD is required to create synthetic demo accounts")
    with session() as s:
        if s.execute(select(Tenant)).first():
            return
        for tid, name in TENANTS:
            s.add(Tenant(id=tid, name=name))
        s.flush()
        for tid, email, name, role in USERS:
            s.add(User(tenant_id=tid, email=email, name=name, role=role, password_hash=hash_password(s_.demo_password)))
    log.info("seeded demo tenants and accounts")


def seed_documents() -> None:
    """Demo tenant: samples uploaded by the demo clinician, decoy owned by the privacy officer."""
    with session() as s:
        clinician = s.execute(select(User).where(User.email == "dr.mehta@citycare.demo")).scalar_one()
        po = s.execute(select(User).where(User.email == "privacy@citycare.demo")).scalar_one()
        uploader = Principal(clinician.id, "citycare", "clinician", clinician.name, clinician.email, 0)
        decoy_owner = Principal(po.id, "citycare", "privacy_officer", po.name, po.email, 0)
    seed_samples("citycare", uploader, decoy_owner)


def seed_samples(tenant: str, uploader: Principal, decoy_owner: Principal | None = None) -> int:
    """Upload the synthetic sample set into a tenant and process it (used by demo and new workspaces)."""
    ids = []
    for fname, policy, purpose in DEMO_DOCS:
        path = SAMPLES / fname
        if not path.exists():
            continue
        with session(tenant) as s:
            ids.append(svc.create_document(s, uploader, fname, path.read_bytes(), policy, purpose).id)
    if decoy_owner is not None:
        with session(tenant) as s:
            ids.append(svc.create_document(s, decoy_owner, HONEYTOKEN[0], HONEYTOKEN[1].encode(), "research",
                                           "Executive health review", honeytoken=True).id)
    for doc_id in ids:
        try:
            svc.process(tenant, doc_id)
        except Exception:  # never block on a sample document
            log.exception("sample document failed")
    log.info("seeded %d sample documents into %s", len(ids), tenant)
    return len(ids)


def sample_users(s, tenant: str) -> list[User]:
    return list(s.execute(select(User).where(
        User.tenant_id == tenant, User.email.like("samples+%@medshield.invalid"), ~User.active)).scalars())


def start_workspace_samples(p: Principal) -> None:
    """Reserve one persisted job before spawning it; repeated requests cannot duplicate it."""
    with session(p.tenant_id, write_lock=True) as s:
        t = s.get(Tenant, p.tenant_id)
        users = sample_users(s, p.tenant_id)
        ids = [u.id for u in users]
        existing = s.execute(select(Document.id).where(
            Document.tenant_id == p.tenant_id, Document.owner_id.in_(ids))).first() if ids else None
        if t.samples_loading or existing:
            raise svc.Conflict("Sample records are already loaded or being added")
        u = users[0] if users else User(
            tenant_id=p.tenant_id, email=f"samples+{p.tenant_id}@medshield.invalid", name="Sample data",
            role="clinician", password_hash=hash_password(secrets.token_urlsafe(32)), active=False)
        s.add(u)
        s.flush()
        uploader = Principal(u.id, p.tenant_id, "clinician", u.name, u.email, 0)
        job = new_id()
        t.samples_job, t.samples_loading, t.samples_error = job, True, False
        audit.record(s, p.tenant_id, p.user_id, p.role, "workspace.samples_load", p.tenant_id)
    Thread(target=_workspace_samples, args=(p.tenant_id, uploader, job),
                     name=f"samples-{p.tenant_id}", daemon=True).start()


def _workspace_samples(tenant: str, uploader: Principal, job: str) -> None:
    failed = False
    try:
        # All six documents are created atomically. Removal either cancels this
        # reservation first or removes the whole set after this transaction.
        with session(tenant, write_lock=True) as s:
            t = s.get(Tenant, tenant)
            if t is None or t.samples_job != job or not t.samples_loading:
                return
            ids = []
            for fname, policy, purpose in DEMO_DOCS:
                ids.append(svc.create_document(s, uploader, fname, (SAMPLES / fname).read_bytes(), policy, purpose).id)
        for doc_id in ids:
            with session(tenant) as s:
                t = s.get(Tenant, tenant)
                if t is None or t.samples_job != job:
                    return
            svc.process(tenant, doc_id)
    except Exception:
        failed = True
        log.exception("workspace sample loading failed")
    finally:
        with session(tenant, write_lock=True) as s:
            t = s.get(Tenant, tenant)
            if t is not None and t.samples_job == job:
                t.samples_loading, t.samples_error = False, failed
                audit.record(s, tenant, "system", "system", "workspace.samples_complete", tenant,
                             outcome="failure" if failed else "success")


def has_documents() -> bool:
    # runs with the demo tenant's context so it also works under PostgreSQL row-level security
    with session("citycare") as s:
        return s.execute(select(Document.id)).first() is not None
