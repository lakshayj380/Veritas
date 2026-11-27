"""Offline competition adapter; unverified formats are quarantined, not copied.

This deliberately uses the application's existing text/table pipeline. It is an
initial adapter, not a claim that its verifier catches every possible identifier.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import csv
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import re
import sys
import time
from collections import Counter

from .core.models import EntityType, ReviewStatus, Route
from .core.normalize import normalize
from .core.linkage import patient_pseudonym, IdentityEvidence, cluster_validated_aadhaar, cluster_identities
from .core.normalize import digits_only
from .core.validators import is_aadhaar
from .core.privacy_risk import summarize_quasi_identifiers
from .detection.engine import DetectionEngine, EngineConfig
from .detection.fields import compact_key, field_type, is_clinical_field
from .pipeline import analyze, protect_and_verify, verify
from .protect.policy import Action, Policy, RESEARCH
from .verify.verifier import Outcome

_SUPPORTED = {".txt": "text", ".csv": "csv", ".tsv": "csv", ".json": "json", ".fhir": "json"}
_PATH_RISK = re.compile(r"\d{5,}|@|[\u0900-\u0d7f]")
_DIRECT_FIELDS = {EntityType.PATIENT_NAME, EntityType.RELATIVE_NAME, EntityType.PERSON,
                  EntityType.AADHAAR, EntityType.ABHA_NUMBER, EntityType.ABHA_ADDRESS,
                  EntityType.MEDICAL_RECORD_NUMBER, EntityType.INSURANCE_ID, EntityType.PAN,
                  EntityType.VOTER_ID, EntityType.PASSPORT, EntityType.BANK_ACCOUNT,
                  EntityType.PHONE, EntityType.EMAIL, EntityType.ADDRESS, EntityType.PIN_CODE,
                  EntityType.DATE_OF_BIRTH}
_CLINICAL = re.compile(
    r"(?i)\b\d+(?:\.\d+)?\s*(?:mg|mcg|ml|mmhg|mmol/l|g/dl|bpm|days?|weeks?)\b"
    r"|\b\d\s*-\s*\d\s*-\s*\d\b|\bBP\s*\d{2,3}\s*/\s*\d{2,3}\b"
)
_CHAT_SENDER = re.compile(
    r"(?m)^(\s*\d{1,2}:\d{2}\s*[-–]\s*)"
    r"([A-Za-z\u0900-\u0d7f]{2,}(?:[ .]+[A-Za-z\u0900-\u0d7f]{2,}){1,4})(?=\s*\()"
)
_LABELED_MRN = re.compile(
    r"(?i)\b((?:mrn|uhid|ipd\s*(?:id|no|number)|opd\s*(?:id|no|number)|"
    r"patient\s*(?:id|no|number)|registration\s*(?:id|no|number)|"
    r"(?:पंजीकरण|रजिस्ट्रेशन|आईपीडी|ओपीडी)\s*(?:सं\.?|नं\.?|नंबर))"
    r"\s*(?:no\.?|number|id)?\s*[:#=]\s*)([A-Za-z0-9][A-Za-z0-9/._-]{2,})"
)
_LABELED_DOB = re.compile(
    r"(?i)\b((?:dob|d\.o\.b\.?|date\s+of\s+birth|birth\s*date)\s*[:=]\s*)"
    r"(\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4})"
)
_ENCODED_ATTACHMENT = re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{32,}={0,2}(?![A-Za-z0-9+/])")
_BASE64_TOKEN = re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{24,}={0,2}(?![A-Za-z0-9+/])")
_ESCAPED_PAYLOAD = re.compile(r"(?i)(?:%[0-9a-f]{2}){4,}|(?:&#(?:x[0-9a-f]+|[0-9]+);){4,}|(?:\\u[0-9a-f]{4}){4,}")


def _rss_mb() -> float:
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD),
                        ("peak_working_set", ctypes.c_size_t), ("working_set", ctypes.c_size_t),
                        ("peak_paged", ctypes.c_size_t), ("paged", ctypes.c_size_t),
                        ("peak_nonpaged", ctypes.c_size_t), ("nonpaged", ctypes.c_size_t),
                        ("pagefile", ctypes.c_size_t), ("peak_pagefile", ctypes.c_size_t)]
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        if psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            return round(counters.peak_working_set / 1048576, 1)
        raise RuntimeError("memory_measurement_unavailable")
    import resource
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(value / (1048576 if sys.platform == "darwin" else 1024), 1)


def _cpu_affinity_count() -> int | None:
    if hasattr(os, "sched_getaffinity"):
        return len(os.sched_getaffinity(0))
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.GetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_size_t)]
        kernel.GetProcessAffinityMask.restype = wintypes.BOOL
        process_mask, system_mask = ctypes.c_size_t(), ctypes.c_size_t()
        if kernel.GetProcessAffinityMask(kernel.GetCurrentProcess(), ctypes.byref(process_mask), ctypes.byref(system_mask)):
            return process_mask.value.bit_count()
    return None


def _decode(raw: bytes) -> str:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="strict")
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding, errors="strict")
        except UnicodeError:
            pass
    raise ValueError("undecodable_text")


def _safe_path(relative: Path, secret: bytes, engine: DetectionEngine) -> Path:
    parts = []
    for index, part in enumerate(relative.parts):
        suffix = Path(part).suffix if index == len(relative.parts) - 1 else ""
        stem = part[:-len(suffix)] if suffix else part
        if _PATH_RISK.search(stem) or engine.analyze_text(stem.replace("_", " ").replace("-", " ")):
            digest = hmac.new(secret, relative.as_posix().encode(), hashlib.sha256).hexdigest()[:20]
            parts.append(f"item-{digest}-{index}{suffix.lower()}")
        else:
            parts.append(part)
    return Path(*parts)


def _policy() -> Policy:
    actions = dict(RESEARCH.actions)
    for entity in (EntityType.PATIENT_NAME, EntityType.RELATIVE_NAME, EntityType.PERSON,
                   EntityType.ADDRESS, EntityType.PIN_CODE, EntityType.DATE_OF_BIRTH):
        actions[entity] = Action.REDACT
    return Policy("competition", "Competition", "Offline research release", actions, fingerprint=False)


def _csv_info(text: str, suffix: str, engine: DetectionEngine) -> int:
    delimiter = "\t" if suffix == ".tsv" else ","
    rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True))
    if not rows or not rows[0] or any(len(row) != len(rows[0]) for row in rows[1:]):
        raise ValueError("invalid_table")
    if any(engine.analyze_text(cell) or _PATH_RISK.search(cell) for cell in rows[0]):
        raise ValueError("unsafe_header")
    return len(rows) - 1


def _redact_text_context(text: str) -> tuple[str, Counter]:
    """Conservative additional checks for chat senders and explicit labels."""
    counts: Counter = Counter()
    for kind, pattern in (("PATIENT_NAME", _CHAT_SENDER), ("MEDICAL_RECORD_NUMBER", _LABELED_MRN),
                          ("DATE_OF_BIRTH", _LABELED_DOB)):
        text, n = pattern.subn(lambda m: m.group(1) + f"[{kind}]", text)
        counts[kind] += n
    return text, counts


def _has_encoded_payload(text: str) -> bool:
    """Quarantine possible opaque attachments in every supported text format.

    Decoding an attachment for inspection is not sufficient to sanitize its
    contents, so even valid binary payloads are treated as unverified.
    """
    if _ESCAPED_PAYLOAD.search(text):
        return True
    for match in _BASE64_TOKEN.finditer(text):
        token = match.group()
        try:
            base64.b64decode(token + "=" * (-len(token) % 4), validate=True)
        except (binascii.Error, ValueError):
            continue
        return True
    return False


def _explicit_identity_survives(analysis, output_text: str) -> bool:
    """Fail closed when an explicitly labelled identity value survives export."""
    normalized_output = " ".join(normalize(output_text).text.casefold().split())
    for segment in analysis.parsed.segments:
        if field_type(segment.label) not in _DIRECT_FIELDS:
            continue
        value = " ".join(normalize(segment.text).text.casefold().split())
        # Very short values are too ambiguous for a substring check and are
        # already handled by the field-specific redaction stage.
        if len(value) >= 4 and value in normalized_output:
            return True
    return False


def _json_locations(text: str, engine: DetectionEngine) -> tuple[object, list[str]]:
    """Reject unsafe JSON surfaces that the shared handler does not transform."""
    def reject_nonfinite(_value: str):
        raise ValueError("invalid_json")
    data = json.loads(text, parse_constant=reject_nonfinite)

    stack = [(data, "")]
    while stack:
        value, key = stack.pop()
        if isinstance(value, dict):
            for name, child in value.items():
                if _PATH_RISK.search(name) or (
                    not field_type(name)
                    and not is_clinical_field(name)
                    and name.casefold() not in {
                        "resourcetype", "id", "reference", "identifier", "url", "system",
                        "entry", "resource", "type", "use", "code", "coding", "value",
                        "status", "meta", "text", "div", "display", "family", "given",
                        "telecom", "address", "line", "city", "district", "state", "postalcode",
                        "country", "gender", "birthdate", "relationship", "period", "start", "end",
                        "deceaseddatetime", "effectivedatetime", "issued", "authoredon", "recordeddate",
                        "patient", "visits", "diagnosis", "dosage", "medication", "treatment"
                    }
                    and engine.analyze_text(name)
                ):
                    raise ValueError("unsafe_json_key")
                stack.append((child, name))
        elif isinstance(value, list):
            for child in value:
                stack.append((child, key))
        elif isinstance(value, str) and _ENCODED_ATTACHMENT.search(value):
            raise ValueError("unverified_attachment")
    if isinstance(data, list) and data and all(isinstance(row, dict) for row in data):
        locations = [f"/{i}" for i in range(len(data))]
    elif isinstance(data, dict):
        if "entry" in data and isinstance(data["entry"], list):
            locations = [f"/entry/{i}" for i in range(len(data["entry"]))] or ["doc"]
        else:
            locations = [f"/{key.replace('~', '~0').replace('/', '~1')}/{i}"
                         for key, value in data.items() if isinstance(value, list) and value and all(isinstance(row, dict) for row in value)
                         for i in range(len(value))] or ["doc"]
    else:
        locations = ["doc"]
    return data, locations


def _same_json_structure(before: object, after: object) -> bool:
    stack = [(before, after)]
    while stack:
        b, a = stack.pop()
        if type(b) is not type(a):
            return False
        if isinstance(b, dict):
            if b.keys() != a.keys():
                return False
            for k in b:
                stack.append((b[k], a[k]))
        elif isinstance(b, list):
            if len(b) != len(a):
                return False
            for bi, ai in zip(b, a):
                stack.append((bi, ai))
    return True


def _patient_keys(analysis, secret: bytes) -> list[str | None]:
    linked = []
    for segments in analysis.parsed.records:
        grouped: dict[EntityType, list] = {}
        for segment in segments:
            kind = field_type(segment.label)
            if kind in (EntityType.AADHAAR, EntityType.DATE_OF_BIRTH, EntityType.PATIENT_NAME, EntityType.PHONE):
                grouped.setdefault(kind, []).append(segment)
        keys = (EntityType.AADHAAR, EntityType.PATIENT_NAME)
        if any(len(grouped.get(key, [])) != 1 for key in keys):
            linked.append(None)
            continue
        births, phones = grouped.get(EntityType.DATE_OF_BIRTH, []), grouped.get(EntityType.PHONE, [])
        if len(births) > 1 or (not births and len(phones) != 1):
            linked.append(None)
            continue
        if not re.fullmatch(r"r\d+\.c\d+", grouped[EntityType.AADHAAR][0].id):
            linked.append(None)
            continue
        linked.append(patient_pseudonym(secret, grouped[EntityType.AADHAAR][0].text,
                                        births[0].text if births else "", grouped[EntityType.PATIENT_NAME][0].text,
                                        phones[0].text if len(phones) == 1 else ""))
    return linked


def _sanitize_formula(val: str) -> str:
    """Neutralize spreadsheet formula triggers while preserving clinical measurements."""
    if not isinstance(val, str) or not val:
        return val
    if re.match(r"^\s*[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?:\s*[a-zA-Z/%].*)?$", val):
        return val
    if val[0] in ("=", "@", "\t", "\r") or (val[0] in ("+", "-") and (len(val) == 1 or not val[1].isdigit())):
        return "'" + val
    return val


def _link_csv(output: bytes, analysis, suffix: str, secret: bytes, linked: list[str | None] | None = None) -> tuple[bytes, list[str | None]]:
    """Redact explicit identifying fields and insert conservative patient IDs."""
    delimiter = "\t" if suffix == ".tsv" else ","
    rows = list(csv.reader(io.StringIO(output.decode("utf-8"), newline=""), delimiter=delimiter, strict=True))
    if len(rows) != len(analysis.parsed.records) + 1:
        raise ValueError("invalid_table")
    if linked is None:
        linked = _patient_keys(analysis, secret)
    for index, segments in enumerate(analysis.parsed.records):
        for segment in segments:
            kind = field_type(segment.label)
            match = re.fullmatch(r"r\d+\.c(\d+)", segment.id)
            if kind in _DIRECT_FIELDS and match and int(match.group(1)) <= len(rows[index + 1]):
                rows[index + 1][int(match.group(1)) - 1] = linked[index] if kind is EntityType.AADHAAR and linked[index] else f"[{kind.value}]"
    for r in range(1, len(rows)):
        for c in range(len(rows[r])):
            rows[r][c] = _sanitize_formula(rows[r][c])
    buf = io.StringIO(newline="")
    csv.writer(buf, delimiter=delimiter, lineterminator="\n").writerows(rows)
    return buf.getvalue().encode("utf-8"), linked


def _collect_global_links(inp: Path, secret: bytes, engine: DetectionEngine) -> dict[tuple[Path, int], str | None]:
    """Build an in-memory index of complete explicit identity evidence across all formats.

    Supports CSV, TSV, JSON, FHIR R4, and plain-text clinical notes.
    """
    evidence: list[IdentityEvidence] = []
    locations: list[tuple[Path, int]] = []
    for path in sorted(inp.rglob('*')):
        if not path.is_file() or path.is_symlink():
            continue
        suffix = path.suffix.lower()
        if suffix not in _SUPPORTED:
            continue
        try:
            raw = path.read_bytes()
            if not raw.strip():
                continue
            text = _decode(raw)
            if _has_encoded_payload(text):
                continue
            rel = path.relative_to(inp)
            if suffix in ('.csv', '.tsv'):
                _csv_info(text, suffix, engine)
                delimiter = '\t' if suffix == '.tsv' else ','
                rows = list(csv.reader(io.StringIO(text, newline=''), delimiter=delimiter, strict=True))
                header = rows[0]
                kinds = [field_type(label) for label in header]
                col_aadhaar = kinds.index(EntityType.AADHAAR) if EntityType.AADHAAR in kinds else -1
                col_abha = kinds.index(EntityType.ABHA_NUMBER) if EntityType.ABHA_NUMBER in kinds else -1
                col_phone = kinds.index(EntityType.PHONE) if EntityType.PHONE in kinds else -1
                col_mrn = kinds.index(EntityType.MEDICAL_RECORD_NUMBER) if EntityType.MEDICAL_RECORD_NUMBER in kinds else -1
                col_name = kinds.index(EntityType.PATIENT_NAME) if EntityType.PATIENT_NAME in kinds else -1
                col_dob = kinds.index(EntityType.DATE_OF_BIRTH) if EntityType.DATE_OF_BIRTH in kinds else -1

                if col_name != -1 and (col_aadhaar != -1 or col_abha != -1 or col_phone != -1 or col_mrn != -1):
                    for index, row in enumerate(rows[1:]):
                        aadhaar = row[col_aadhaar] if col_aadhaar != -1 and col_aadhaar < len(row) else ""
                        abha = row[col_abha] if col_abha != -1 and col_abha < len(row) else ""
                        phone = row[col_phone] if col_phone != -1 and col_phone < len(row) else ""
                        mrn = row[col_mrn] if col_mrn != -1 and col_mrn < len(row) else ""
                        name = row[col_name] if col_name < len(row) else ""
                        dob = row[col_dob] if col_dob != -1 and col_dob < len(row) else ""
                        evidence.append(IdentityEvidence(aadhaar=aadhaar, birth_date=dob, name=name, abha=abha, phone=phone, mrn=mrn))
                        locations.append((rel, index))
            elif suffix in ('.json', '.fhir'):
                data, _ = _json_locations(text, engine)
                if isinstance(data, dict) and "entry" in data and isinstance(data["entry"], list):
                    for index, entry in enumerate(data["entry"]):
                        res = entry.get("resource", {}) if isinstance(entry, dict) else {}
                        if res.get("resourceType") == "Patient":
                            identifiers = res.get("identifier", [])
                            aadhaar = abha = mrn = ""
                            for ident in identifiers:
                                if isinstance(ident, dict):
                                    sys_url = ident.get("system", "").lower()
                                    val = str(ident.get("value", ""))
                                    if "aadhaar" in sys_url or "uidai" in sys_url:
                                        aadhaar = val
                                    elif "abha" in sys_url or "healthid" in sys_url or "abdm" in sys_url:
                                        abha = val
                                    else:
                                        mrn = val
                            name_val = ""
                            names = res.get("name", [])
                            if names and isinstance(names, list) and isinstance(names[0], dict):
                                fam = names[0].get("family", "")
                                given = " ".join(names[0].get("given", [])) if isinstance(names[0].get("given"), list) else str(names[0].get("given", ""))
                                name_val = f"{given} {fam}".strip()
                            dob = str(res.get("birthDate", ""))
                            telecoms = res.get("telecom", [])
                            phone = ""
                            for tel in telecoms:
                                if isinstance(tel, dict) and tel.get("system") == "phone":
                                    phone = str(tel.get("value", ""))
                            if name_val:
                                evidence.append(IdentityEvidence(aadhaar=aadhaar, birth_date=dob, name=name_val, abha=abha, phone=phone, mrn=mrn))
                                locations.append((rel, index))
            elif suffix == '.txt':
                analysis = analyze(text.encode("utf-8"), "text", engine)
                aadhaar = abha = phone = mrn = name = dob = ""
                for f in analysis.findings:
                    if f.entity_type is EntityType.AADHAAR and not aadhaar:
                        aadhaar = f.text
                    elif f.entity_type is EntityType.ABHA_NUMBER and not abha:
                        abha = f.text
                    elif f.entity_type is EntityType.PHONE and not phone:
                        phone = f.text
                    elif f.entity_type is EntityType.MEDICAL_RECORD_NUMBER and not mrn:
                        mrn = f.text
                    elif f.entity_type is EntityType.PATIENT_NAME and not name:
                        name = f.text
                    elif f.entity_type is EntityType.DATE_OF_BIRTH and not dob:
                        dob = f.text
                if name and (aadhaar or abha or phone or mrn):
                    evidence.append(IdentityEvidence(aadhaar=aadhaar, birth_date=dob, name=name, abha=abha, phone=phone, mrn=mrn))
                    locations.append((rel, 0))
        except (ValueError, UnicodeError, csv.Error, StopIteration, OSError, json.JSONDecodeError):
            continue

    linked = cluster_identities(evidence, secret)
    occurrences = Counter(digits_only(item.aadhaar) for item in evidence if is_aadhaar(digits_only(item.aadhaar)))
    # A rejected multi-record block must not fall back to independently generated
    # IDs, which could otherwise silently bypass conflict checks.
    return {loc: key for loc, key, item in zip(locations, linked, evidence)
            if key or (item.aadhaar and occurrences[digits_only(item.aadhaar)] > 1)}


def _quasi_records(output: bytes, suffix: str) -> list[dict[str, str]]:
    """Extract only explicit quasi-identifier fields from protected tables."""
    delimiter = "\t" if suffix == ".tsv" else ","
    rows = list(csv.reader(io.StringIO(output.decode("utf-8"), newline=""), delimiter=delimiter, strict=True))
    if not rows:
        return []
    fields = []
    for header in rows[0]:
        compact = compact_key(header)
        kind = field_type(header)
        if kind is EntityType.AGE:
            fields.append("age")
        elif kind in (EntityType.ADDRESS, EntityType.PIN_CODE) or compact in {"district", "state", "city"}:
            fields.append("location")
        elif compact in {"date", "visitdate", "admissiondate", "dischargedate"}:
            fields.append("date")
        elif compact in {"diagnosis", "dx"}:
            fields.append("diagnosis")
        else:
            fields.append("")
    result = []
    for row in rows[1:]:
        record: dict[str, str] = {}
        for key, value in zip(fields, row):
            value = value.strip()
            if key and value and not re.fullmatch(r"\[[A-Z_]+\]", value):
                record.setdefault(key, value)
        result.append(record)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MedSecure offline competition adapter")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    print("Experimental adapter: not validated for medical data or submission.", file=sys.stderr)
    secret = os.environ.get("RAKSHA_SECRET", "").encode("utf-8")
    if not secret:
        print("RAKSHA_SECRET is required", file=sys.stderr)
        return 2
    inp, out = Path(args.input).resolve(), Path(args.output).resolve()
    if not inp.is_dir() or inp == out or inp in out.parents or out in inp.parents:
        print("Input and output must be separate directories", file=sys.stderr)
        return 2
    if out.exists() and any(out.iterdir()):
        print("Output directory must be empty", file=sys.stderr)
        return 2
    if any(path.is_symlink() for path in inp.rglob("*")):
        print("Input tree contains a symbolic link", file=sys.stderr)
        return 2
    started = time.monotonic()
    out.mkdir(parents=True, exist_ok=True)
    (out / "sanitized").mkdir()
    engine = DetectionEngine(EngineConfig(use_ner=False))
    policy = _policy()
    global_links = _collect_global_links(inp, secret, engine)
    entries, records, entities, risk_records = [], [], Counter(), []
    detected = generalized = quarantined_records_known = 0
    for path in sorted(inp.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        raw = path.read_bytes()
        entry = {"input_sha256": hashlib.sha256(raw).hexdigest()}
        count = None
        try:
            suffix = path.suffix.lower()
            if suffix not in _SUPPORTED:
                raise ValueError("unsupported_or_unverified_format")
            if not raw.strip():
                raise ValueError("empty_file")
            text = _decode(raw)
            if _has_encoded_payload(text):
                raise ValueError("unverified_attachment")
            original_json = None
            locations = ["doc"]
            if suffix in (".csv", ".tsv"):
                locations = [f"row:{i}" for i in range(_csv_info(text, suffix, engine))]
            elif suffix in (".json", ".fhir"):
                original_json, locations = _json_locations(text, engine)
            count = len(locations)
            normalized = text.encode("utf-8")
            analysis = analyze(normalized, _SUPPORTED[suffix], engine)
            # Confirm low-confidence suggestions only through manual review; a CLI
            # cannot safely make that decision on the user's behalf.
            if any(f.route is Route.SUGGEST and f.review is not ReviewStatus.REJECTED for f in analysis.findings):
                raise ValueError("manual_review_required")
            patient_keys = [global_links.get((path.relative_to(inp), i)) for i in range(count)]
            if suffix in (".csv", ".tsv"):
                local_keys = _patient_keys(analysis, secret)
                for i in range(len(patient_keys)):
                    if (path.relative_to(inp), i) not in global_links:
                        patient_keys[i] = local_keys[i]
            protect_keys = None
            if patient_keys is not None:
                if len(patient_keys) == len(analysis.parsed.records):
                    protect_keys = patient_keys
                elif len(analysis.parsed.records) == 1:
                    primary = next((k for k in patient_keys if k is not None), None)
                    protect_keys = [primary]
            protection, versions = protect_and_verify(normalized, analysis, policy, secret, patient_keys=protect_keys)
            final = versions[-1]
            result = final.output
            linked = list(patient_keys)
            extra_entities: Counter = Counter()
            if suffix == ".txt":
                cleaned, extra_entities = _redact_text_context(result.decode("utf-8", errors="strict"))
                result = cleaned.encode("utf-8")
            if suffix in (".csv", ".tsv"):
                result, linked = _link_csv(result, analysis, suffix, secret, patient_keys)
            if verify(analysis.kind, result, protection.canaries, policy,
                      protection.produced | {pid for pid in linked if pid}, protection.kept).outcome is not Outcome.PASSED:
                raise ValueError("verification_not_passed")
            output_text = result.decode("utf-8", errors="strict")
            if _explicit_identity_survives(analysis, output_text):
                raise ValueError("explicit_identity_survives")
            if suffix in (".json", ".fhir") and not _same_json_structure(original_json, json.loads(output_text)):
                raise ValueError("json_structure_changed")
            before = Counter(m.group().casefold() for m in _CLINICAL.finditer(text))
            after = Counter(m.group().casefold() for m in _CLINICAL.finditer(output_text))
            if before - after:
                raise ValueError("clinical_integrity_failed")
            relative = _safe_path(path.relative_to(inp), secret, engine)
            target = out / "sanitized" / relative
            if target.exists():
                raise ValueError("output_path_collision")
            output = "sanitized/" + relative.as_posix()
            file_risk = _quasi_records(result, suffix) if suffix in (".csv", ".tsv") else []
            file_detected = len(analysis.findings) + sum(extra_entities.values())
            file_entities = Counter(finding.entity_type.value for finding in analysis.findings)
            file_entities.update(extra_entities)
            # Count extra structured-field detections only if the detector did
            # not already report the same type in that cell.
            if suffix in (".csv", ".tsv"):
                seen = {(finding.segment, finding.entity_type) for finding in analysis.findings}
                for segment in analysis.parsed.segments:
                    kind = field_type(segment.label)
                    if kind in _DIRECT_FIELDS and (segment.id, kind) not in seen:
                        file_detected += 1
                        file_entities[kind.value] += 1
            by_id = {finding.id: finding for finding in analysis.findings}
            generalized_locations = set()
            for replacement in protection.replacements:
                if replacement.action not in ("generalize", "shift", "year"):
                    continue
                finding = by_id.get(replacement.finding_id)
                if not finding:
                    continue
                if suffix in (".csv", ".tsv"):
                    match = re.fullmatch(r"r(\d+)\.c\d+", finding.segment)
                    if match and field_type(next((seg.label for seg in analysis.parsed.segments if seg.id == finding.segment), None)) not in _DIRECT_FIELDS:
                        generalized_locations.add(f"row:{int(match.group(1)) - 1}")
                elif suffix == ".json":
                    path_parts = json.loads(finding.segment)
                    pointer = "/" + "/".join(str(part).replace("~", "~0").replace("/", "~1") for part in path_parts)
                    generalized_locations.update(loc for loc in locations if loc == "doc" or pointer == loc or pointer.startswith(loc + "/"))
                else:
                    generalized_locations.add("doc")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(result)
            entry.update(output=output, status="sanitized")
            records.extend({"file": output, "loc": loc, "patient": linked[i]} for i, loc in enumerate(locations))
            detected += file_detected
            entities.update(file_entities)
            generalized += len(generalized_locations)
            risk_records.extend(file_risk)
        except OSError:
            print("Unable to write competition output", file=sys.stderr)
            return 1
        except Exception as exc:
            # Never write filenames, values or exception messages to release artifacts.
            safe_reasons = {"unsupported_or_unverified_format", "empty_file", "undecodable_text", "invalid_table",
                            "unsafe_header", "manual_review_required", "verification_not_passed",
                            "clinical_integrity_failed", "output_path_collision", "fhir_not_verified", "json_identity_surface",
                            "unsafe_json_key", "unverified_attachment", "explicit_identity_survives", "numeric_identifier_surface", "json_structure_changed", "invalid_json"}
            reason = str(exc) if type(exc) is ValueError and str(exc) in safe_reasons else "processing_or_verification_failed"
            entry.update(output=None, status="quarantined", reason=reason)
            if count is not None:
                quarantined_records_known += count
        entries.append(entry)
    (out / "records.jsonl").write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in records), encoding="utf-8")
    sanitized = sum(entry["status"] == "sanitized" for entry in entries)
    report = {"schema": "raksha-report/1", "files": entries,
              "counts": {"files_total": len(entries), "files_sanitized": sanitized,
                         "files_quarantined": len(entries) - sanitized, "records_processed": len(records),
                         "identifiers_detected": detected, "records_linked": sum(row["patient"] is not None for row in records), "records_generalized": generalized,
                         "records_suppressed": 0, "records_quarantined": quarantined_records_known},
              "entities": dict(sorted(entities.items())),
              "privacy_diagnostics": {"scope": "exported_csv_tsv_explicit_fields", **summarize_quasi_identifiers(risk_records)},
              "timing": {"seconds": round(time.monotonic() - started, 3)},
              "resources": {"peak_rss_mb": _rss_mb(), "cpu_affinity_count": _cpu_affinity_count()}}
    (out / "report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0
