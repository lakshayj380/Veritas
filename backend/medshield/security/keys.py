"""Key hierarchy: master key -> per-tenant KEKs -> per-object DEKs.

Two providers implement the same interface:

* ``LocalKeyProvider``: KEKs derived with HKDF-SHA256 from a 256-bit master
  key held outside the database (file with 0600 permissions, or an env var).
* ``VaultTransitKeyProvider``: DEKs wrapped by HashiCorp Vault's Transit
  engine; the KEK never leaves Vault.

Both are versioned, so a tenant KEK can be rotated without re-encrypting data:
old wrapped DEKs keep their version and still unwrap.
"""

from __future__ import annotations

import base64
import os
from abc import ABC, abstractmethod
from functools import lru_cache

import httpx
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from ..config import settings


def hkdf(master: bytes, info: str, length: int = 32) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=b"medshield-v1", info=info.encode()).derive(master)


class KeyProvider(ABC):
    name: str = "abstract"

    @abstractmethod
    def wrap(self, tenant: str, dek: bytes) -> tuple[bytes, int]: ...

    @abstractmethod
    def unwrap(self, tenant: str, wrapped: bytes, version: int) -> bytes: ...

    @abstractmethod
    def derive(self, purpose: str) -> bytes:
        """Deterministic purpose-bound secret (surrogate HMAC key, canary key, JWT key)."""


class LocalKeyProvider(KeyProvider):
    name = "local-hkdf"

    def __init__(self, master: bytes, kek_version: int = 1) -> None:
        if len(master) != 32:
            raise ValueError("master key must be 32 bytes")
        self._master = master
        self.kek_version = kek_version

    def _kek(self, tenant: str, version: int) -> bytes:
        return hkdf(self._master, f"kek:{tenant}:v{version}")

    def wrap(self, tenant: str, dek: bytes) -> tuple[bytes, int]:
        nonce = os.urandom(12)
        ct = AESGCM(self._kek(tenant, self.kek_version)).encrypt(nonce, dek, f"dek:{tenant}".encode())
        return nonce + ct, self.kek_version

    def unwrap(self, tenant: str, wrapped: bytes, version: int) -> bytes:
        return AESGCM(self._kek(tenant, version)).decrypt(wrapped[:12], wrapped[12:], f"dek:{tenant}".encode())

    def derive(self, purpose: str) -> bytes:
        return hkdf(self._master, f"purpose:{purpose}")


class VaultTransitKeyProvider(LocalKeyProvider):
    """DEK wrapping in Vault Transit; purpose secrets still derived locally."""

    name = "vault-transit"

    def __init__(self, addr: str, token: str, master: bytes) -> None:
        super().__init__(master)
        self.client = httpx.Client(base_url=addr.rstrip("/"), headers={"X-Vault-Token": token}, timeout=5)

    def _key(self, tenant: str) -> str:
        name = f"medshield-{tenant}"
        r = self.client.get(f"/v1/transit/keys/{name}")
        if r.status_code == 404:
            self.client.post(f"/v1/transit/keys/{name}", json={"type": "aes256-gcm96"}).raise_for_status()
        return name

    def wrap(self, tenant: str, dek: bytes) -> tuple[bytes, int]:
        r = self.client.post(f"/v1/transit/encrypt/{self._key(tenant)}", json={"plaintext": base64.b64encode(dek).decode(),
                                                                                 "context": base64.b64encode(tenant.encode()).decode()})
        r.raise_for_status()
        ct = r.json()["data"]["ciphertext"]  # "vault:v1:..."
        return ct.encode(), int(ct.split(":")[1][1:])

    def unwrap(self, tenant: str, wrapped: bytes, version: int) -> bytes:
        r = self.client.post(f"/v1/transit/decrypt/{self._key(tenant)}", json={"ciphertext": wrapped.decode(),
                                                                                 "context": base64.b64encode(tenant.encode()).decode()})
        r.raise_for_status()
        return base64.b64decode(r.json()["data"]["plaintext"])


def load_master_key() -> bytes:
    s = settings()
    if s.master_key_b64:
        key = base64.b64decode(s.master_key_b64)
        if len(key) != 32:
            raise ValueError("MEDSHIELD_MASTER_KEY must be 32 random bytes, base64-encoded")
        return key
    path = s.data_dir / "keys" / "master.key"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(path.parent, 0o700)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(os.urandom(32))
    return path.read_bytes()


@lru_cache(maxsize=1)
def provider() -> KeyProvider:
    s = settings()
    master = load_master_key()
    if s.vault_addr and s.vault_token:
        return VaultTransitKeyProvider(s.vault_addr, s.vault_token, master)
    return LocalKeyProvider(master)
