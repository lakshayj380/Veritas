"""Envelope encryption for every stored object (AES-256-GCM).

Each object gets its own random 256-bit DEK and a random 96-bit nonce. The DEK
is wrapped by the tenant KEK and stored in the database, *separately* from the
ciphertext on disk. Deleting the wrapped DEK makes every copy of the
ciphertext permanently unreadable (crypto-shredding), including backups.

The associated data binds the ciphertext to its tenant, object and purpose,
so a blob copied into another tenant or swapped for another object fails
authentication instead of decrypting.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .keys import KeyProvider, provider


@dataclass
class Sealed:
    ciphertext: bytes  # nonce || ciphertext || tag
    wrapped_dek: bytes
    key_version: int
    sha256: str  # digest of the plaintext (integrity + version binding)


def aad(tenant: str, object_id: str, area: str) -> bytes:
    return f"medshield|{tenant}|{area}|{object_id}".encode()


def seal(tenant: str, object_id: str, area: str, plaintext: bytes, kp: KeyProvider | None = None) -> Sealed:
    kp = kp or provider()
    dek = AESGCM.generate_key(bit_length=256)
    nonce = os.urandom(12)
    ct = AESGCM(dek).encrypt(nonce, plaintext, aad(tenant, object_id, area))
    wrapped, version = kp.wrap(tenant, dek)
    return Sealed(nonce + ct, wrapped, version, hashlib.sha256(plaintext).hexdigest())


def open_sealed(tenant: str, object_id: str, area: str, blob: bytes, wrapped_dek: bytes, key_version: int,
                kp: KeyProvider | None = None) -> bytes:
    kp = kp or provider()
    dek = kp.unwrap(tenant, wrapped_dek, key_version)
    return AESGCM(dek).decrypt(blob[:12], blob[12:], aad(tenant, object_id, area))
