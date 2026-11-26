"""Encrypted object store: ciphertext on disk, wrapped DEKs in the database.

Storage areas are logically separate (originals, analysis, candidates,
exports). Paths contain only opaque ids, never filenames or patient data.
"""

from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import settings
from ..security.crypto import open_sealed, seal
from .db import StoredObject, new_id

AREAS = ("originals", "analysis", "candidates", "exports", "meta")


def _path(tenant: str, area: str, object_id: str) -> Path:
    if area not in AREAS or not object_id.isalnum() or not tenant.replace("-", "").isalnum():
        raise ValueError("invalid object reference")
    return settings().data_dir / "blobs" / tenant / area / f"{object_id}.bin"


def put(s: Session, tenant: str, document_id: str, area: str, data: bytes) -> StoredObject:
    oid = new_id()
    sealed = seal(tenant, oid, area, data)
    p = _path(tenant, area, oid)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(sealed.ciphertext)
    row = StoredObject(id=oid, tenant_id=tenant, document_id=document_id, area=area, wrapped_dek=sealed.wrapped_dek,
                       key_version=sealed.key_version, sha256=sealed.sha256)
    s.add(row)
    s.flush()
    return row


def get(s: Session, tenant: str, object_id: str) -> bytes:
    row = s.get(StoredObject, object_id)
    if row is None or row.tenant_id != tenant:
        raise KeyError("object not found or crypto-shredded")
    blob = _path(tenant, row.area, row.id).read_bytes()
    return open_sealed(tenant, row.id, row.area, blob, row.wrapped_dek, row.key_version)


def raw(tenant: str, area: str, object_id: str) -> bytes:
    """Ciphertext as an attacker with disk access would see it (breach drill)."""
    return _path(tenant, area, object_id).read_bytes()


def shred_document(s: Session, tenant: str, document_id: str) -> int:
    """Destroy every DEK of a document, then remove the ciphertext files."""
    rows = s.query(StoredObject).filter_by(tenant_id=tenant, document_id=document_id).all()
    for r in rows:
        p = _path(tenant, r.area, r.id)
        s.delete(r)
        try:
            p.unlink()
        except FileNotFoundError:
            pass
    s.flush()
    return len(rows)
