"""Text, CSV/TSV, Excel, JSON, FHIR R4 and HL7 v2 handlers."""

from __future__ import annotations

import csv
import io
import json
import re
from collections import Counter
from typing import Any

from ..core.models import EntityType as E, Segment
from ..detection.engine import DetectionEngine, EngineConfig
from ..detection.fields import field_type, is_clinical_field
from .base import Parsed, TextFamilyHandler, UnsupportedFormat, decode_text

# ---------------------------------------------------------------------- text


class TextHandler(TextFamilyHandler):
    kind = "text"
    media_type = "text/plain"
    extension = ".txt"

    def parse(self, data: bytes) -> Parsed:
        return Parsed([[Segment("body", decode_text(data))]])

    def rebuild(self, data: bytes, parsed: Parsed, texts: dict[str, str]) -> bytes:
        return texts.get("body", parsed.records[0][0].text).encode("utf-8")


# ----------------------------------------------------------- column profiling

_profiler: DetectionEngine | None = None


def _profile_engine() -> DetectionEngine:
    global _profiler
    if _profiler is None:
        _profiler = DetectionEngine(EngineConfig(use_ner=False, use_propagation=False))
    return _profiler


def profile_columns(header: list[str], rows: list[list[str]], sample: int = 50) -> list[dict]:
    """Infer what each column holds from its *values*, not only its header.

    Headers lie (``col_3``, ``ref``, ``naam_pita``) and columns arrive in any
    order. Each column is sampled, every value analysed on its own, and the
    entity type that covers most of most values wins the vote.
    """
    eng = _profile_engine()
    out = []
    for j, h in enumerate(header):
        values = []
        for r in rows:
            if j < len(r) and str(r[j]).strip():
                values.append(r[j])
                if len(values) >= sample:
                    break
        votes: Counter[E] = Counter()
        for v in values:
            v = str(v)
            fs = eng.analyze_text(v)
            body = len(re.sub(r"\s", "", v)) or 1
            best = None
            for f in fs:
                cover = len(re.sub(r"\s", "", f.text)) / body
                if cover >= 0.6 and f.score >= 0.5:
                    best = f.entity_type
                    break
            if best is not None:
                votes[best] += 1
        header_type = field_type(h)
        vote_type, vote_n = (votes.most_common(1)[0] if votes else (None, 0))
        ratio = vote_n / len(values) if values else 0.0
        if vote_type in (E.PERSON,):
            vote_type = header_type if header_type in (E.PATIENT_NAME, E.RELATIVE_NAME, E.CLINICIAN_NAME) else E.PATIENT_NAME
        inferred, basis = None, "none"
        if is_clinical_field(h) and ratio < 0.8:
            inferred, basis = None, "clinical header"
        elif header_type and (vote_type in (None, header_type) or ratio < 0.5):
            inferred, basis = header_type, "header" + (" + values" if vote_type == header_type else "")
        elif vote_type and ratio >= 0.5:
            inferred, basis = vote_type, "values" + (f" (header '{h}' disagreed)" if header_type else "")
        out.append({
            "column": h, "index": j, "inferred": inferred.value if inferred else None, "basis": basis,
            "votes": {k.value: n for k, n in votes.most_common(3)}, "sampled": len(values),
            "agreement": round(ratio, 2),
        })
    return out


def _table_records(header: list[str], rows: list[list[Any]], prefix: str, profile: list[dict]) -> list[list[Segment]]:
    hints = {p["index"]: (E(p["inferred"]) if p["inferred"] else None) for p in profile}
    records = []
    for i, row in enumerate(rows):
        segs = []
        for j, val in enumerate(row):
            if val is None or str(val).strip() == "":
                continue
            label = header[j] if j < len(header) else f"col_{j + 1}"
            segs.append(Segment(f"{prefix}r{i + 1}.c{j + 1}", str(val), label=label, type_hint=hints.get(j)))
        records.append(segs)
    return records


# ----------------------------------------------------------------------- csv


def _sanitize_formula(val: Any) -> Any:
    """Neutralize spreadsheet formula triggers (=, +, -, @, \\t, \\r) for CWE-1236.
    Preserves negative numbers and clinical dosage/measurement values.
    """
    if not isinstance(val, str) or not val:
        return val
    if re.match(r"^\s*[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?:\s*[a-zA-Z/%].*)?$", val):
        return val
    if val[0] in ("=", "@", "\t", "\r") or (val[0] in ("+", "-") and (len(val) == 1 or not val[1].isdigit())):
        return "'" + val
    return val


class CsvHandler(TextFamilyHandler):
    kind = "csv"
    media_type = "text/csv"
    extension = ".csv"

    def _read(self, data: bytes) -> tuple[list[list[str]], csv.Dialect, str]:
        text = decode_text(data)
        newline = "\r\n" if "\r\n" in text[:2000] else "\n"
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        rows = list(csv.reader(io.StringIO(text), dialect))
        return rows, dialect, newline

    def parse(self, data: bytes) -> Parsed:
        rows, dialect, _ = self._read(data)
        if not rows:
            raise UnsupportedFormat("empty CSV")
        header, body = rows[0], rows[1:]
        profile = profile_columns(header, body)
        return Parsed(_table_records(header, body, "", profile), {"columns": profile},
                      {"delimiter": dialect.delimiter, "rows": len(body), "columns": len(header)})

    def rebuild(self, data: bytes, parsed: Parsed, texts: dict[str, str]) -> bytes:
        rows, dialect, newline = self._read(data)
        for i, row in enumerate(rows[1:], start=1):
            for j in range(len(row)):
                key = f"r{i}.c{j + 1}"
                if key in texts:
                    row[j] = texts[key]
        sanitized_rows = [[_sanitize_formula(c) for c in r] for r in rows]
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=dialect.delimiter, lineterminator=newline, quoting=csv.QUOTE_MINIMAL)
        w.writerows(sanitized_rows)
        return buf.getvalue().encode("utf-8")


# ---------------------------------------------------------------------- xlsx


class XlsxHandler(TextFamilyHandler):
    kind = "xlsx"
    media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    extension = ".xlsx"

    def _sheets(self, data: bytes):
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=False)
        sheets = []
        for ws in wb.worksheets[:10]:
            rows = [list(r) for r in ws.iter_rows(values_only=True, max_row=20000)]
            rows = [r for r in rows if any(c is not None and str(c).strip() for c in r)]
            sheets.append((ws.title, rows))
        wb.close()
        return sheets

    def parse(self, data: bytes) -> Parsed:
        records, profiles = [], {}
        for k, (title, rows) in enumerate(self._sheets(data)):
            if not rows:
                continue
            header = [str(c) if c is not None else f"col_{j + 1}" for j, c in enumerate(rows[0])]
            body = [[("" if c is None else c) for c in r] for r in rows[1:]]
            prof = profile_columns(header, [[str(c) for c in r] for r in body])
            profiles[title] = prof
            records += _table_records(header, body, f"s{k + 1}.", prof)
        return Parsed(records, {"columns": next(iter(profiles.values()), []), "sheets": profiles})

    def rebuild(self, data: bytes, parsed: Parsed, texts: dict[str, str]) -> bytes:
        from openpyxl import Workbook

        out = Workbook()
        out.remove(out.active)
        for k, (title, rows) in enumerate(self._sheets(data)):
            ws = out.create_sheet(title=title[:31] or f"Sheet{k + 1}")
            for i, row in enumerate(rows):
                vals = []
                for j, c in enumerate(row):
                    key = f"s{k + 1}.r{i}.c{j + 1}"
                    vals.append(_sanitize_formula(texts.get(key, c)))
                ws.append(vals)
        # a fresh workbook carries no author / company / revision metadata
        buf = io.BytesIO()
        out.save(buf)
        return buf.getvalue()


# ---------------------------------------------------------------------- json

_FHIR_NAME_OWNER = {"Patient": E.PATIENT_NAME, "RelatedPerson": E.RELATIVE_NAME, "Practitioner": E.CLINICIAN_NAME,
                    "PractitionerRole": E.CLINICIAN_NAME, "Person": E.PATIENT_NAME}


def fhir_hint(path: list[str | int], resource: str | None, node_parent: dict | None) -> E | None:
    keys = [p for p in path if isinstance(p, str)]
    if not keys:
        return None
    last = keys[-1]
    if "name" in keys and last in ("family", "given", "text"):
        if "contact" in keys:
            return E.RELATIVE_NAME
        return _FHIR_NAME_OWNER.get(resource or "", E.PERSON)
    if "name" in keys and last in ("prefix", "suffix", "use"):
        return None
    if "telecom" in keys and last == "value":
        return E.EMAIL if node_parent and node_parent.get("system") == "email" else E.PHONE
    if "address" in keys:
        if last in ("line", "text", "district"):
            return E.ADDRESS
        if last == "postalCode":
            return E.PIN_CODE
        return None
    if last == "birthDate":
        return E.DATE_OF_BIRTH
    if last in ("deceasedDateTime", "effectiveDateTime", "issued", "authoredOn", "recordedDate"):
        return E.DATE
    if "identifier" in keys and last == "value":
        system = (node_parent or {}).get("system", "").lower()
        if "aadhaar" in system or "uidai" in system:
            return E.AADHAAR
        if "abha" in system or "healthid" in system or "ndhm" in system or "abdm" in system:
            return E.ABHA_NUMBER
        return E.MEDICAL_RECORD_NUMBER
    if last == "reference" or last in ("system", "code", "status", "resourceType", "id", "unit", "use", "gender"):
        return None
    return None


_NEVER = {"resourceType", "system", "code", "status", "id", "unit", "use", "gender", "url", "version", "div_status",
          "display_type", "type"}


class JsonHandler(TextFamilyHandler):
    kind = "json"
    media_type = "application/json"
    extension = ".json"

    def _load(self, data: bytes) -> Any:
        try:
            return json.loads(decode_text(data))
        except json.JSONDecodeError as exc:
            raise UnsupportedFormat(f"invalid JSON: {exc.msg}") from exc

    def parse(self, data: bytes) -> Parsed:
        doc = self._load(data)
        is_fhir = isinstance(doc, dict) and "resourceType" in doc
        roots = doc if isinstance(doc, list) else [doc]
        records = []
        for r_i, root in enumerate(roots):
            segs: list[Segment] = []
            self._walk(root, [r_i] if isinstance(doc, list) else [], segs, None, None, is_fhir)
            records.append(segs)
        return Parsed(records, None, {"fhir": is_fhir, "records": len(records)})

    def _walk(self, node, path, segs, resource, parent, is_fhir):
        if isinstance(node, dict):
            if "resourceType" in node:
                resource = node["resourceType"]
                is_fhir = True
            for k, v in node.items():
                if k in _NEVER:
                    continue
                self._walk(v, path + [k], segs, resource, node, is_fhir)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                self._walk(v, path + [i], segs, resource, parent, is_fhir)
        elif isinstance(node, (str, int, float)) and not isinstance(node, bool):
            text = str(node)
            if isinstance(node, (int, float)) and len(re.sub(r"\D", "", text)) < 6:
                return
            if not text.strip():
                return
            label = ".".join(str(p) for p in path)
            hint = fhir_hint(path, resource, parent) if is_fhir else field_type(str(path[-1]) if path else None)
            segs.append(Segment(json.dumps(path), text, label=label, type_hint=hint))

    def rebuild(self, data: bytes, parsed: Parsed, texts: dict[str, str]) -> bytes:
        doc = self._load(data)
        for key, value in texts.items():
            path = json.loads(key)
            node = doc
            for p in path[:-1]:
                node = node[p]
            node[path[-1]] = value
        return json.dumps(doc, ensure_ascii=False, indent=2).encode("utf-8")


# ----------------------------------------------------------------------- hl7

HL7_HINTS: dict[str, E] = {
    "PID-2": E.MEDICAL_RECORD_NUMBER, "PID-3": E.MEDICAL_RECORD_NUMBER, "PID-4": E.MEDICAL_RECORD_NUMBER,
    "PID-5": E.PATIENT_NAME, "PID-6": E.RELATIVE_NAME, "PID-7": E.DATE_OF_BIRTH, "PID-9": E.PATIENT_NAME,
    "PID-11": E.ADDRESS, "PID-13": E.PHONE, "PID-14": E.PHONE, "PID-18": E.MEDICAL_RECORD_NUMBER,
    "PID-20": E.DRIVING_LICENCE, "PID-21": E.MEDICAL_RECORD_NUMBER,
    "NK1-2": E.RELATIVE_NAME, "NK1-4": E.ADDRESS, "NK1-5": E.PHONE, "NK1-6": E.PHONE,
    "PV1-7": E.CLINICIAN_NAME, "PV1-8": E.CLINICIAN_NAME, "PV1-9": E.CLINICIAN_NAME, "PV1-17": E.CLINICIAN_NAME,
    "PV1-19": E.MEDICAL_RECORD_NUMBER, "PV1-44": E.DATE, "PV1-45": E.DATE,
    "IN1-16": E.RELATIVE_NAME, "IN1-36": E.INSURANCE_ID, "IN1-49": E.INSURANCE_ID,
    "GT1-3": E.RELATIVE_NAME, "GT1-5": E.ADDRESS, "GT1-6": E.PHONE,
}
HL7_FREE_TEXT = {"OBX-5", "NTE-3", "PID-11", "AL1-3", "DG1-4"}


class Hl7Handler(TextFamilyHandler):
    kind = "hl7"
    media_type = "application/hl7-v2"
    extension = ".hl7"

    def _lines(self, data: bytes) -> tuple[list[str], str]:
        text = decode_text(data)
        sep = "\r" if "\r" in text and "\n" not in text.replace("\r\n", "") else "\n"
        lines = [l for l in re.split(r"\r\n|\r|\n", text) if l.strip()]
        if not lines or not lines[0].startswith("MSH"):
            raise UnsupportedFormat("HL7 v2 message must start with an MSH segment")
        return lines, sep

    def parse(self, data: bytes) -> Parsed:
        lines, _ = self._lines(data)
        records: list[list[Segment]] = []
        current: list[Segment] = []
        counts: Counter[str] = Counter()
        for li, line in enumerate(lines):
            fields = line.split("|")
            name = fields[0]
            if name == "MSH" and current:
                records.append(current)
                current = []
            counts[name] += 1
            for fi, value in enumerate(fields[1:], start=1):
                num = fi + 1 if name == "MSH" else fi
                if name == "MSH" or not value.strip():
                    continue
                label = f"{name}-{num}"
                current.append(Segment(f"{li}:{fi}", value, label=label, type_hint=HL7_HINTS.get(label)))
        if current:
            records.append(current)
        return Parsed(records, None, {"messages": len(records), "segments": dict(counts)})

    def rebuild(self, data: bytes, parsed: Parsed, texts: dict[str, str]) -> bytes:
        lines, sep = self._lines(data)
        out = []
        for li, line in enumerate(lines):
            fields = line.split("|")
            for fi in range(1, len(fields)):
                key = f"{li}:{fi}"
                if key in texts:
                    fields[fi] = texts[key].replace("|", "/")
            out.append("|".join(fields))
        return sep.join(out).encode("utf-8") + sep.encode()


HANDLERS: dict[str, TextFamilyHandler] = {h.kind: h for h in (TextHandler(), CsvHandler(), XlsxHandler(), JsonHandler(), Hl7Handler())}
