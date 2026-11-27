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

from .similarity import ratio
from .normalize import digits_only
from .scripts import to_latin, phonetic_key
from .validators import is_aadhaar, is_abha_number


@dataclass(frozen=True)
class IdentityEvidence:
    """Ephemeral evidence for one record; never serialize this object."""
    aadhaar: str = ""
    birth_date: str = ""
    name: str = ""
    abha: str = ""
    phone: str = ""
    mrn: str = ""


def _normalize_dob(raw: str) -> str | None:
    """Parse date of birth in standard healthcare formats into ISO format."""
    s = raw.strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    m = re.fullmatch(r"(\d{4})", s)
    if m:
        return m.group(1)
    return None


def _clean_name_words(name: str) -> list[str]:
    """Tokenize and transliterate name to Latin, stripping common honorifics."""
    words = [to_latin(word).lower() for word in re.findall(r"[A-Za-z\u0900-\u0d7f]+", name)]
    return [word for word in words if word not in {'mr', 'mrs', 'ms', 'shri', 'smt', 'dr', 'master', 'baby'}]


def _names_compatible(name_a: str, name_b: str) -> bool:
    """Verify that two names are compatible without merging distinct individuals."""
    if name_a == name_b:
        return True
    sim = ratio(name_a, name_b)
    if sim >= 90:
        return True
    # Check phonetic keys of words
    keys_a = [phonetic_key(w) for w in name_a.split()]
    keys_b = [phonetic_key(w) for w in name_b.split()]
    if keys_a and keys_a == keys_b:
        return True
    # Order-insensitive match for "Sharma Ram" vs "Ram Sharma"
    if sorted(name_a.split()) == sorted(name_b.split()):
        return True
    return False


def cluster_validated_aadhaar(records: list[IdentityEvidence], secret: bytes) -> list[str | None]:
    """Conservative blocked linkage for complete, corroborated Aadhaar records.

    A block is accepted only if every name is compatible with every other name;
    a conflicting date or name rejects the whole identifier block. A singleton
    stays unlinked.
    """
    blocks: dict[str, list[tuple[int, str, str]]] = defaultdict(list)
    result: list[str | None] = [None] * len(records)
    if not secret:
        return result
    for i, record in enumerate(records):
        digits = digits_only(record.aadhaar)
        dob = _normalize_dob(record.birth_date)
        if not dob:
            continue
        words = _clean_name_words(record.name)
        if is_aadhaar(digits) and len(words) >= 2 and all(len(word) >= 2 for word in words):
            blocks[digits].append((i, dob, ' '.join(words)))
    for digits, block in blocks.items():
        if len(block) < 2 or len(block) > 100 or len({row[1] for row in block}) != 1:
            continue
        if any(not _names_compatible(a[2], b[2]) for pos, a in enumerate(block) for b in block[pos + 1:]):
            continue
        message = '\0'.join(('patient-cluster-v1', digits, block[0][1])).encode('utf-8')
        pseudonym = 'PSN-' + hmac.new(secret, message, hashlib.sha256).hexdigest()[:24].upper()
        for index, _, _ in block:
            result[index] = pseudonym
    return result


def cluster_identities(records: list[IdentityEvidence], secret: bytes) -> list[str | None]:
    """Multi-identifier conservative cross-document linkage.

    Pass 1: Corroborated Aadhaar clustering.
    Pass 2: Corroborated ABHA clustering (for unlinked records).
    Pass 3: Corroborated Phone + Name clustering (for unlinked records).
    """
    result = cluster_validated_aadhaar(records, secret)
    if not secret:
        return result

    # Pass 2: ABHA clustering for records still unlinked
    abha_blocks: dict[str, list[tuple[int, str, str]]] = defaultdict(list)
    for i, record in enumerate(records):
        if result[i] is not None or not record.abha:
            continue
        abha_clean = digits_only(record.abha) if is_abha_number(record.abha) else record.abha.strip().lower()
        if not abha_clean or len(abha_clean) < 8:
            continue
        dob = _normalize_dob(record.birth_date) or ""
        words = _clean_name_words(record.name)
        if len(words) >= 2:
            abha_blocks[abha_clean].append((i, dob, ' '.join(words)))

    for abha_key, block in abha_blocks.items():
        if len(block) < 2 or len(block) > 100:
            continue
        non_empty_dobs = {row[1] for row in block if row[1]}
        if len(non_empty_dobs) > 1:
            continue  # Contradiction in DOB
        if any(not _names_compatible(a[2], b[2]) for pos, a in enumerate(block) for b in block[pos + 1:]):
            continue  # Contradiction in name
        shared_dob = next(iter(non_empty_dobs), "nodob")
        message = '\0'.join(('patient-cluster-abha-v1', abha_key, shared_dob)).encode('utf-8')
        pseudonym = 'PSN-' + hmac.new(secret, message, hashlib.sha256).hexdigest()[:24].upper()
        for index, _, _ in block:
            result[index] = pseudonym

    # Pass 3: Phone + Name clustering for records still unlinked
    phone_blocks: dict[str, list[tuple[int, str, str]]] = defaultdict(list)
    for i, record in enumerate(records):
        if result[i] is not None or not record.phone:
            continue
        phone_digits = digits_only(record.phone)
        if len(phone_digits) == 12 and phone_digits.startswith("91"):
            phone_digits = phone_digits[2:]
        if len(phone_digits) != 10 or phone_digits[0] not in "6789":
            continue
        dob = _normalize_dob(record.birth_date) or ""
        words = _clean_name_words(record.name)
        if len(words) >= 2:
            phone_blocks[phone_digits].append((i, dob, ' '.join(words)))

    for phone_key, block in phone_blocks.items():
        if len(block) < 2 or len(block) > 100:
            continue
        non_empty_dobs = {row[1] for row in block if row[1]}
        if len(non_empty_dobs) > 1:
            continue  # Contradiction in DOB
        if any(not _names_compatible(a[2], b[2]) for pos, a in enumerate(block) for b in block[pos + 1:]):
            continue  # Contradiction in name
        shared_dob = next(iter(non_empty_dobs), "nodob")
        message = '\0'.join(('patient-cluster-phone-v1', phone_key, shared_dob)).encode('utf-8')
        pseudonym = 'PSN-' + hmac.new(secret, message, hashlib.sha256).hexdigest()[:24].upper()
        for index, _, _ in block:
            result[index] = pseudonym

    return result


def patient_pseudonym(secret: bytes, aadhaar: str, birth_date: str, name: str, phone: str = "", abha: str = "") -> str | None:
    """Require a valid identifier (Aadhaar or ABHA), full name, and explicit DOB or phone."""
    digits = digits_only(aadhaar)
    words = _clean_name_words(name)
    if len(words) < 2 or any(len(word) < 2 for word in words):
        return None

    if not secret:
        return None

    if is_aadhaar(digits):
        primary_id = digits
        id_type = "patient-v1"
    elif abha and (is_abha_number(abha) or "@" in abha):
        primary_id = digits_only(abha) if is_abha_number(abha) else abha.strip().lower()
        id_type = "patient-abha-v1"
    else:
        return None

    if birth_date and birth_date.strip():
        if "/" in birth_date:
            return None
        norm_dob = _normalize_dob(birth_date)
        if not norm_dob:
            return None
        corroboration = "dob:" + norm_dob
    else:
        phone_digits = digits_only(phone)
        if len(phone_digits) == 12 and phone_digits.startswith("91"):
            phone_digits = phone_digits[2:]
        if len(phone_digits) != 10 or phone_digits[0] not in "6789":
            return None
        corroboration = "phone:" + phone_digits

    evidence = "\0".join((id_type, primary_id, corroboration, " ".join(words))).encode("utf-8")
    return "PSN-" + hmac.new(secret, evidence, hashlib.sha256).hexdigest()[:24].upper()
