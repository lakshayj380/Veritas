"""Conservative keyed linkage from corroborated, explicit identity fields.

This is intentionally not fuzzy clustering: a missing or conflicting field
returns no link. The caller must not persist or log the evidence.
"""
from __future__ import annotations

import hashlib
import hmac
import re
from datetime import datetime
from dataclasses import dataclass
from collections import defaultdict

from rapidfuzz.fuzz import ratio

from .normalize import digits_only
from .scripts import to_latin
from .validators import is_aadhaar


@dataclass(frozen=True)
class IdentityEvidence:
    """Ephemeral evidence for one record; never serialize this object."""
    aadhaar: str
    birth_date: str
    name: str


def cluster_validated_aadhaar(records: list[IdentityEvidence], secret: bytes) -> list[str | None]:
    """Conservative blocked linkage for complete, corroborated Aadhaar records.

    A block is accepted only if every name is compatible with every other name;
    a conflicting date or name rejects the whole identifier block. A singleton
    stays unlinked. This function does not yet extract or emit format records.
    """
    blocks: dict[str, list[tuple[int, str, str]]] = defaultdict(list)
    result: list[str | None] = [None] * len(records)
    if not secret:
        return result
    for i, record in enumerate(records):
        digits = digits_only(record.aadhaar)
        try:
            dob = datetime.strptime(record.birth_date.strip(), '%Y-%m-%d').date().isoformat()
        except ValueError:
            continue
        words = [to_latin(word).lower() for word in re.findall(r"[A-Za-z\u0900-\u0d7f]+", record.name)]
        words = [word for word in words if word not in {'mr', 'mrs', 'ms', 'shri', 'smt'}]
        if is_aadhaar(digits) and len(words) >= 2 and all(len(word) >= 2 for word in words):
            blocks[digits].append((i, dob, ' '.join(words)))
    for digits, block in blocks.items():
        if len(block) < 2 or len(block) > 100 or len({row[1] for row in block}) != 1:
            continue
        if any(ratio(a[2], b[2]) < 90 for pos, a in enumerate(block) for b in block[pos + 1:]):
            continue
        message = '\0'.join(('patient-cluster-v1', digits, block[0][1])).encode('utf-8')
        pseudonym = 'PSN-' + hmac.new(secret, message, hashlib.sha256).hexdigest()[:24].upper()
        for index, _, _ in block:
            result[index] = pseudonym
    return result


def patient_pseudonym(secret: bytes, aadhaar: str, birth_date: str, name: str, phone: str = "") -> str | None:
    """Require a valid Aadhaar, full name, and an explicit DOB or valid phone.

    Exact normalized name matching deliberately leaves variants unlinked rather
    than guessing. Date formats are limited to unambiguous year-first dates.
    """
    digits = digits_only(aadhaar)
    if not secret or not is_aadhaar(digits):
        return None
    if birth_date.strip():
        try:
            corroboration = "dob:" + datetime.strptime(birth_date.strip(), "%Y-%m-%d").date().isoformat()
        except ValueError:
            return None
    else:
        phone_digits = digits_only(phone)
        if len(phone_digits) == 12 and phone_digits.startswith("91"):
            phone_digits = phone_digits[2:]
        if len(phone_digits) != 10 or phone_digits[0] not in "6789":
            return None
        corroboration = "phone:" + phone_digits
    words = [to_latin(part).lower() for part in re.findall(r"[A-Za-z\u0900-\u0d7f]+", name)]
    words = [word for word in words if word not in {"mr", "mrs", "ms", "shri", "smt"}]
    if len(words) < 2 or any(len(word) < 2 for word in words):
        return None
    evidence = "\0".join(("patient-v1", digits, corroboration, " ".join(words))).encode("utf-8")
    return "PSN-" + hmac.new(secret, evidence, hashlib.sha256).hexdigest()[:24].upper()
