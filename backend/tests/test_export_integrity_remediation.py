"""Phase 9 Export Integrity & Authorization Revalidation Tests.

Test matrix:
1. Unapproved document cannot be exported
2. Quarantined document cannot be exported
3. Document state changed after approval blocks download
4. Modified exported bytes on storage caught by SHA-256 integrity check
5. Expired export link rejected
6. Cross-tenant export download blocked
7. Unauthorized user export download blocked
8. Repeated downloads audited and download count incremented
9. Fingerprinted export bindings (doc, tenant, version, hash, tokens)
"""

import hashlib
import time
from datetime import datetime, timedelta, timezone
import pytest

import fitz
from medshield.storage.db import init_db, session, Document, Version, Approval, Export, StoredObject, User
from medshield.seed import seed_accounts
from medshield.storage import blobs
from medshield.services import create_export, download_export, Conflict, Denied, NotFound
from medshield.security.auth import Principal


@pytest.fixture(autouse=True)
def setup_db():
    init_db()
    seed_accounts()


def _make_approved_doc(tenant: str, owner_id: str, doc_id: str = "doc_test_export"):
    pdf_doc = fitz.open()
    page = pdf_doc.new_page(width=595, height=842)
    page.insert_text((50, 50), "Discharge Summary: Patient recovered well.", fontsize=12)
    raw_content = pdf_doc.tobytes()
    digest = hashlib.sha256(raw_content).hexdigest()

    with session(tenant, write_lock=True) as s:
        # 1. Document
        doc = Document(
            id=doc_id,
            tenant_id=tenant,
            owner_id=owner_id,
            filename_enc=b"enc",
            filename_key=b"k" * 32,
            extension=".pdf",
            kind="pdf",
            policy="research",
            purpose="Research cohort",
            state="APPROVED_FOR_EXPORT",
            size=len(raw_content),
            current_version=1,
            summary={"total": 0},
        )
        s.add(doc)
        s.flush()

        # 2. Objects and versions
        obj0 = blobs.put(s, tenant, doc_id, "originals", raw_content)
        obj1 = blobs.put(s, tenant, doc_id, "candidates", raw_content)
        
        # Version 0 (orig) & 1 (approved)
        v0 = Version(tenant_id=tenant, document_id=doc_id, number=0, role="original", object_id=obj0.id, sha256=obj0.sha256, outcome="ORIGINAL", created_by=owner_id)
        v1 = Version(tenant_id=tenant, document_id=doc_id, number=1, role="candidate", object_id=obj1.id, sha256=digest, outcome="PASSED_REQUIRED_CHECKS", created_by=owner_id)
        s.add(v0)
        s.add(v1)

        # Analysis
        from medshield.core.models import Finding
        from medshield.formats.base import Parsed
        from medshield.pipeline import Analysis
        from medshield.services import analysis_to_json
        analysis = Analysis(kind="pdf", parsed=Parsed(records=[], profile=None, meta={}), findings=[])
        blobs.put(s, tenant, doc_id, "analysis", analysis_to_json(analysis))

        # Approval
        appr = Approval(tenant_id=tenant, document_id=doc_id, version=1, sha256=digest, approver_id=owner_id, note="Approved for export")
        s.add(appr)

    return doc_id, raw_content, digest


def test_1_unapproved_doc_cannot_be_exported():
    doc_id, _, _ = _make_approved_doc("citycare", "edce5c34e33348f0ab5df2729a5d82e6", "doc_unapproved")
    # Change state to REVIEW_PENDING
    with session("citycare", write_lock=True) as s:
        doc = s.get(Document, doc_id)
        doc.state = "REVIEW_PENDING"

    p = Principal("edce5c34e33348f0ab5df2729a5d82e6", "citycare", "clinician", "Dr. Mehta", "dr.mehta@citycare.demo", int(time.time()))
    with pytest.raises(Conflict) as exc:
        create_export("citycare", p, doc_id, "Internal team", "Testing")
    assert "only approved versions can be exported" in str(exc.value)


def test_2_quarantined_doc_cannot_be_exported():
    doc_id, _, _ = _make_approved_doc("citycare", "edce5c34e33348f0ab5df2729a5d82e6", "doc_quarantine")
    with session("citycare", write_lock=True) as s:
        doc = s.get(Document, doc_id)
        doc.state = "QUARANTINED"

    p = Principal("edce5c34e33348f0ab5df2729a5d82e6", "citycare", "clinician", "Dr. Mehta", "dr.mehta@citycare.demo", int(time.time()))
    with pytest.raises(Conflict):
        create_export("citycare", p, doc_id, "Internal team", "Testing")


def test_3_modified_bytes_on_storage_caught():
    doc_id, raw, digest = _make_approved_doc("citycare", "edce5c34e33348f0ab5df2729a5d82e6", "doc_tamper")
    p = Principal("edce5c34e33348f0ab5df2729a5d82e6", "citycare", "clinician", "Dr. Mehta", "dr.mehta@citycare.demo", int(time.time()))

    # Create export
    exp = create_export("citycare", p, doc_id, "External Partner", "Research")

    # Tamper with stored export object directly on disk
    blobs._path("citycare", "exports", exp.object_id).write_bytes(b"%PDF-1.4 TAMPERED")

    # Attempt download -> must fail integrity verification
    with session("citycare") as s:
        with pytest.raises(Conflict) as exc:
            download_export(s, p, exp.id)
        assert "integrity verification failed" in str(exc.value)


def test_4_expired_export_link_blocked():
    doc_id, _, _ = _make_approved_doc("citycare", "edce5c34e33348f0ab5df2729a5d82e6", "doc_expired")
    p = Principal("edce5c34e33348f0ab5df2729a5d82e6", "citycare", "clinician", "Dr. Mehta", "dr.mehta@citycare.demo", int(time.time()))

    exp = create_export("citycare", p, doc_id, "External Partner", "Research")

    # Expire export
    with session("citycare", write_lock=True) as s:
        e = s.get(Export, exp.id)
        e.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)

    with session("citycare") as s:
        with pytest.raises(Conflict) as exc:
            download_export(s, p, exp.id)
        assert "export link expired" in str(exc.value)


def test_5_cross_tenant_export_download_blocked():
    doc_id, _, _ = _make_approved_doc("citycare", "edce5c34e33348f0ab5df2729a5d82e6", "doc_cross_tenant")
    p_citycare = Principal("edce5c34e33348f0ab5df2729a5d82e6", "citycare", "clinician", "Dr. Mehta", "dr.mehta@citycare.demo", int(time.time()))
    exp = create_export("citycare", p_citycare, doc_id, "External Partner", "Research")

    # Clinician from sunrise attempts to download citycare export
    p_sunrise = Principal("d25e2c3f43764575bea7fc0c4981dbf1", "sunrise", "clinician", "Dr. Kulkarni", "dr.kulkarni@sunrise.demo", int(time.time()))
    with session("sunrise") as s:
        with pytest.raises(NotFound):
            download_export(s, p_sunrise, exp.id)


def test_6_unauthorized_user_export_download_blocked():
    doc_id, _, _ = _make_approved_doc("citycare", "edce5c34e33348f0ab5df2729a5d82e6", "doc_unauth_user")
    p1 = Principal("edce5c34e33348f0ab5df2729a5d82e6", "citycare", "clinician", "Dr. Mehta", "dr.mehta@citycare.demo", int(time.time()))
    exp = create_export("citycare", p1, doc_id, "External Partner", "Research")

    # Reviewer in same hospital (not privacy officer and not creator) tries to download
    p_rev = Principal("4c22ff1360f14be6875dd0ef13abd6c9", "citycare", "reviewer", "Reviewer", "reviewer@citycare.demo", int(time.time()))
    with session("citycare") as s:
        with pytest.raises(Denied) as exc:
            download_export(s, p_rev, exp.id)
        assert "belongs to another user" in str(exc.value)


def test_7_repeated_download_increments_count():
    doc_id, _, _ = _make_approved_doc("citycare", "edce5c34e33348f0ab5df2729a5d82e6", "doc_repeat_dl")
    p = Principal("edce5c34e33348f0ab5df2729a5d82e6", "citycare", "clinician", "Dr. Mehta", "dr.mehta@citycare.demo", int(time.time()))
    exp = create_export("citycare", p, doc_id, "External Partner", "Research")

    with session("citycare", write_lock=True) as s:
        download_export(s, p, exp.id)

    with session("citycare", write_lock=True) as s:
        download_export(s, p, exp.id)

    with session("citycare") as s:
        e = s.get(Export, exp.id)
        assert e.downloads == 2
