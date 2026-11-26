"""Sessions, password hashing, CSRF and step-up authentication.

* Passwords: scrypt, with verification for existing Argon2id hashes.
* Sessions: short-lived signed JWT in an HttpOnly, SameSite=Strict cookie
  (never in browser storage), plus a double-submit CSRF token.
* Step-up: high-risk actions (original download, crypto-shred) need a fresh
  re-authentication within the last few minutes, recorded in the token.

The identity layer is deliberately behind one interface so an OIDC provider
(Keycloak) can replace local accounts without touching authorisation code.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
import time
from dataclasses import dataclass

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from ..config import settings
from .keys import provider

SESSION_COOKIE = "ms_session"
CSRF_COOKIE = "ms_csrf"
CSRF_HEADER = "x-csrf-token"
FIREBASE_COOKIE = "ms_firebase"

_PASSWORD_HASHER = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(dk).decode()


def check_password(password: str, stored: str) -> bool:
    if stored.startswith("$argon2id$"):
        try:
            return _PASSWORD_HASHER.verify(stored, password)
        except (InvalidHashError, VerifyMismatchError, VerificationError):
            return False
    try:
        algorithm, salt_b64, dk_b64 = stored.split("$")
        if algorithm != "scrypt":
            return False
        salt, dk = base64.b64decode(salt_b64, validate=True), base64.b64decode(dk_b64, validate=True)
        if len(salt) != 16 or len(dk) != 32:
            return False
    except (ValueError, TypeError):
        return False
    test = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return hmac.compare_digest(test, dk)


@dataclass
class Principal:
    user_id: str
    tenant_id: str
    role: str
    name: str
    email: str
    issued_at: int
    stepup_until: int = 0
    session_id: str = ""
    firebase_uid: str = ""
    token_version: int = 1

    @property
    def stepped_up(self) -> bool:
        return self.stepup_until > time.time()


def _key() -> bytes:
    return provider().derive("jwt-signing")


def issue(p: Principal, stepup: bool = False) -> str:
    t = int(time.time())
    payload = {
        "sub": p.user_id, "tid": p.tenant_id, "role": p.role, "name": p.name, "email": p.email,
        "iat": t, "exp": t + settings().session_minutes * 60, "sid": p.session_id or secrets.token_hex(16),
        "stepup_until": t + settings().stepup_minutes * 60 if stepup else p.stepup_until,
        "firebase_uid": p.firebase_uid,
        "ver": getattr(p, "token_version", 1) or 1,
    }
    return jwt.encode(payload, _key(), algorithm="HS256")


def decode(token: str) -> Principal | None:
    try:
        d = jwt.decode(token, _key(), algorithms=["HS256"], options={"require": ["exp", "iat", "sub", "sid"]})
    except jwt.PyJWTError:
        return None
    if not isinstance(d.get("sid"), str) or not d["sid"]:
        return None
    return Principal(d["sub"], d["tid"], d["role"], d.get("name", ""), d.get("email", ""), d["iat"],
                     d.get("stepup_until", 0), d.get("sid", ""), d.get("firebase_uid", ""), d.get("ver", 1))


_EMAIL = re.compile(r"^[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,180}\.[A-Za-z]{2,24}$")


def valid_email(email: str) -> bool:
    return bool(_EMAIL.match(email))


def password_problem(password: str, email: str = "", name: str = "") -> str | None:
    """Return why a password is unacceptable, or None. Length beats complexity rules."""
    if len(password) < 10:
        return "Use at least 10 characters"
    if len(password) > 200:
        return "Use at most 200 characters"
    if not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        return "Use both letters and numbers"
    low = password.lower()
    local = email.split("@")[0].lower()
    if len(local) >= 4 and local in low:
        return "Do not include your email address"
    for part in name.lower().split():
        if len(part) >= 4 and part in low:
            return "Do not include your name"
    if low in {"password123", "medshield123", "qwerty12345", "1234567890a"}:
        return "This password is too common"
    return None


def new_csrf() -> str:
    return secrets.token_urlsafe(24)
