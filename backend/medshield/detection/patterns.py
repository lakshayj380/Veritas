"""Validated pattern recognizers for Indian and medical identifiers.

Each recognizer is a regex plus a *validator* that turns a raw match into a
scored candidate (or rejects it). Numeric recognizers run on the OCR-repaired
``digit_view`` so that ``98765 4321O`` and digits split across lines are still
caught. Context words (looked up in a window before the match) raise or are
required for ambiguous patterns such as PIN codes and passports.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from ..core import validators as v
from ..core.models import EntityType as E
from ..core.normalize import digits_only


@dataclass
class Candidate:
    entity_type: E
    start: int
    end: int
    score: float
    source: str
    reason: str
    canonical: tuple[str, ...] | None = None


SEP = r"[ \t\-.]?\n?[ \t]?"  # separators allowed inside numbers, incl. one line break

CONTEXT = {
    "aadhaar": ("aadhaar", "aadhar", "adhaar", "uid", "uidai", "आधार"),
    "vid": ("vid", "virtual id"),
    "abha": ("abha", "health id", "healthid", "आभा", "pmjay health"),
    "phone": ("mob", "mobile", "ph", "phone", "tel", "contact", "cell", "whatsapp", "मोबाइल", "फोन", "संपर्क"),
    "pin": ("pin", "pincode", "pin code", "postal", "पिन"),
    "address": ("address", "addr", "add.", "r/o", "resident", "house", "h.no", "h no", "flat", "street", "road", "nagar",
                 "colony", "sector", "gali", "mohalla", "village", "vill", "dist", "district", "tehsil", "post", "near",
                 "opp", "block", "lane", "marg", "chowk", "पता", "गांव", "जिला", "मोहल्ला", "नगर"),
    "passport": ("passport", "पासपोर्ट"),
    "voter": ("epic", "voter", "election", "मतदाता"),
    "account": ("a/c", "acct", "account", "bank", "खाता"),
    "dob": ("dob", "d.o.b", "date of birth", "born", "birth", "जन्म"),
    "licence": ("dl", "licence", "license", "driving"),
}


def has_context(text: str, start: int, key: str, window: int = 48) -> bool:
    lo = max(0, start - window)
    before = text[lo:start].lower()
    if key == "dob":
        # a DOB label only applies to the first date after it, within the same clause
        before = re.split(r"\.\s|;|\n|\d{2,4}\b", before)[-1]
    return any(w in before for w in CONTEXT[key])


def line_of(text: str, pos: int) -> str:
    s = text.rfind("\n", 0, pos) + 1
    e = text.find("\n", pos)
    return text[s : e if e != -1 else len(text)]


Validator = Callable[[re.Match[str], str], "tuple[float, str, E] | None"]


@dataclass
class PatternRecognizer:
    name: str
    entity_type: E
    pattern: re.Pattern[str]
    validate: Validator
    numeric: bool = False
    group: int | str = 0


def _rx(p: str, flags: int = 0) -> re.Pattern[str]:
    return re.compile(p, flags)


# ---------------------------------------------------------------- validators


def _aadhaar(m: re.Match[str], text: str):
    raw = m.group(0)
    if v.is_aadhaar(raw):
        return 0.97, "12 digits, first digit 2-9, Verhoeff checksum valid", E.AADHAAR
    if has_context(text, m.start(), "aadhaar"):
        return 0.7, "Aadhaar context but checksum failed (possible typo or OCR error)", E.AADHAAR
    return None


def _vid(m: re.Match[str], text: str):
    if v.is_vid(m.group(0)):
        return 0.93, "16 digits with valid Verhoeff checksum (Aadhaar Virtual ID)", E.AADHAAR_VID
    return None


def _aadhaar_masked(m, text):
    return 0.9, "Masked Aadhaar (last four digits still identify)", E.AADHAAR_MASKED


def _abha_number(m, text):
    return 0.95, "ABHA number format XX-XXXX-XXXX-XXXX", E.ABHA_NUMBER


def _abha_plain(m, text):
    if has_context(text, m.start(), "abha"):
        return 0.92, "14 digits with ABHA / Health ID context", E.ABHA_NUMBER
    return None


def _abha_address(m, text):
    return 0.98, "ABHA address (username@abdm)", E.ABHA_ADDRESS


def _phone(m: re.Match[str], text: str):
    sub = v.indian_mobile(m.group(0))
    if not sub:
        return None
    ctx = has_context(text, m.start(), "phone")
    if not ctx and len(digits_only(m.group(0))) == 10 and has_context(text, m.start(), "account"):
        return None
    return (0.97 if ctx else 0.88), "Indian mobile: 10 digits starting 6-9" + (" with phone context" if ctx else ""), E.PHONE


def _landline(m, text):
    if has_context(text, m.start(), "phone"):
        return 0.85, "STD-code landline with phone context", E.PHONE
    return None


def _pan(m, text):
    holder = v.pan_holder_type(m.group(0))
    if holder:
        return 0.95, f"PAN structure valid; 4th character = {holder}", E.PAN
    return None


def _voter(m, text):
    if has_context(text, m.start(), "voter"):
        return 0.95, "EPIC (Voter ID) with context", E.VOTER_ID
    return 0.72, "EPIC (Voter ID) shape: 3 letters + 7 digits", E.VOTER_ID


def _dl(m, text):
    st, year = m.group("st"), m.group("yr")
    if v.valid_state_code(st) and v.plausible_licence_year(year):
        return 0.92, f"Driving licence: state {st.upper()}, issue year {year}", E.DRIVING_LICENCE
    return None


def _passport(m, text):
    if has_context(text, m.start(), "passport"):
        return 0.9, "Passport number with context", E.PASSPORT
    return None


def _vehicle(m, text):
    if v.valid_state_code(m.group("st")):
        return 0.82, "Vehicle registration with valid state prefix", E.VEHICLE_REG
    return None


def _email(m, text):
    return 0.97, "E-mail address", E.EMAIL


def _url(m, text):
    return 0.85, "URL (never fetched)", E.URL


def _ip(m, text):
    parts = m.group(0).split(".")
    if all(0 <= int(p) <= 255 for p in parts):
        return 0.8, "IPv4 address", E.IP_ADDRESS
    return None


def _ifsc(m, text):
    return 0.9, "IFSC bank branch code", E.IFSC


def _upi(m, text):
    return 0.95, "UPI virtual payment address", E.UPI_ID


def _account(m, text):
    return 0.88, "Bank account number with account context", E.BANK_ACCOUNT


def _pin(m: re.Match[str], text: str):
    line = line_of(text, m.start()).lower()
    if has_context(text, m.start(), "pin", 24):
        return 0.92, "6-digit PIN code with PIN context", E.PIN_CODE
    if any(w in line for w in CONTEXT["address"]) or re.search(r"[a-z]+\s*[-,]\s*$", text[max(0, m.start() - 30) : m.start()].lower()):
        return 0.85, "6-digit PIN code at the end of an address", E.PIN_CODE
    return None


def _mrn(m, text):
    return 0.95, f"Medical record number labelled '{m.group('label').strip()}'", E.MEDICAL_RECORD_NUMBER


def _insurance(m, text):
    return 0.9, f"Insurance / scheme identifier labelled '{m.group('label').strip()}'", E.INSURANCE_ID


def _clinician_id(m, text):
    return 0.88, "Medical council registration number", E.CLINICIAN_ID


def _bed(m, text):
    return 0.7, "Bed / ward number (quasi-identifier when combined with dates)", E.BED_WARD


MONTHS = (
    "jan|january|feb|february|mar|march|apr|april|may|jun|june|jul|july|aug|august|sep|sept|september|"
    "oct|october|nov|november|dec|december"
)
HINDI_MONTHS = "जनवरी|फरवरी|फ़रवरी|मार्च|अप्रैल|मई|जून|जुलाई|अगस्त|सितंबर|सितम्बर|अक्टूबर|नवंबर|नवम्बर|दिसंबर|दिसम्बर"


def _date(m: re.Match[str], text: str):
    if has_context(text, m.start(), "dob", 28):
        return 0.95, "Date of birth", E.DATE_OF_BIRTH
    return 0.88, "Calendar date", E.DATE


def _age(m: re.Match[str], text: str):
    age = int(m.group("age"))
    if age > 120:
        return None
    note = " (over 89: identifying on its own)" if age > 89 else ""
    return 0.86, f"Age {age}{note}", E.AGE


RECOGNIZERS: list[PatternRecognizer] = [
    PatternRecognizer("aadhaar", E.AADHAAR, _rx(rf"(?<![\d])[2-9]\d{{3}}{SEP}\d{{4}}{SEP}\d{{4}}(?![\d])"), _aadhaar, numeric=True),
    PatternRecognizer("aadhaar_vid", E.AADHAAR_VID, _rx(rf"(?<![\d])\d{{4}}{SEP}\d{{4}}{SEP}\d{{4}}{SEP}\d{{4}}(?![\d])"), _vid, numeric=True),
    PatternRecognizer("aadhaar_masked", E.AADHAAR_MASKED, _rx(r"(?<![\w])[Xx*•]{4}[ \-]?[Xx*•]{4}[ \-]?\d{4}(?![\d])"), _aadhaar_masked),
    PatternRecognizer("abha_number", E.ABHA_NUMBER, _rx(r"(?<![\d])\d{2}-\d{4}-\d{4}-\d{4}(?![\d])"), _abha_number, numeric=True),
    PatternRecognizer("abha_plain", E.ABHA_NUMBER, _rx(r"(?<![\d])\d{14}(?![\d])"), _abha_plain, numeric=True),
    PatternRecognizer("abha_address", E.ABHA_ADDRESS, _rx(r"(?<![\w.])[A-Za-z0-9._]{3,}@(?:abdm|sbx|ndhm)\b", re.I), _abha_address),
    PatternRecognizer("email", E.EMAIL, _rx(r"(?<![\w.+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), _email),
    PatternRecognizer("upi", E.UPI_ID, _rx(r"(?<![\w.])[A-Za-z0-9._-]{2,}@(?:okaxis|oksbi|okhdfcbank|okicici|ybl|paytm|upi|apl|ibl|axl|ptyes|ptsbi)\b", re.I), _upi),
    PatternRecognizer("phone", E.PHONE, _rx(r"(?<![\d+])(?:\+?91[ \t\-.]*|0)?(?:\d[ \t\-.]?\n?[ \t]?){9}\d(?![\d])"), _phone, numeric=True),
    PatternRecognizer("landline", E.PHONE, _rx(r"(?<![\d])0\d{2,4}[ \-]\d{6,8}(?![\d])"), _landline, numeric=True),
    PatternRecognizer("pan", E.PAN, _rx(r"(?<![A-Za-z0-9])[A-Z]{3}[ABCFGHJLPT][A-Z]\d{4}[A-Z](?![A-Za-z0-9])"), _pan),
    PatternRecognizer("voter_id", E.VOTER_ID, _rx(r"(?<![A-Za-z0-9])[A-Z]{3}\d{7}(?![A-Za-z0-9])"), _voter),
    PatternRecognizer("driving_licence", E.DRIVING_LICENCE, _rx(r"(?<![A-Za-z0-9])(?P<st>[A-Z]{2})[ \-]?\d{2}[ \-]?(?P<yr>(?:19|20)\d{2})[ \-]?\d{7}(?![A-Za-z0-9])"), _dl),
    PatternRecognizer("passport", E.PASSPORT, _rx(r"(?<![A-Za-z0-9])[A-Z][0-9]{7}(?![A-Za-z0-9])"), _passport),
    PatternRecognizer("vehicle", E.VEHICLE_REG, _rx(r"(?<![A-Za-z0-9])(?P<st>[A-Z]{2})[ \-]?\d{1,2}[ \-]?[A-Z]{1,3}[ \-]?\d{4}(?![A-Za-z0-9])"), _vehicle),
    PatternRecognizer("url", E.URL, _rx(r"\b(?:https?://|www\.)[^\s<>\"']+", re.I), _url),
    PatternRecognizer("ipv4", E.IP_ADDRESS, _rx(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?!\d|\.\d)"), _ip),
    PatternRecognizer("ifsc", E.IFSC, _rx(r"(?<![A-Za-z0-9])[A-Z]{4}0[A-Z0-9]{6}(?![A-Za-z0-9])"), _ifsc),
    PatternRecognizer("bank_account", E.BANK_ACCOUNT, _rx(r"(?i)(?:a/c|acct|account)[ \t]*(?:no\.?|number|#)?[ \t]*[:.\-]?[ \t]*(\d{9,18})"), _account, numeric=True, group=1),
    PatternRecognizer("pin_code", E.PIN_CODE, _rx(r"(?<![\d])[1-9]\d{2} ?\d{3}(?![\d])"), _pin, numeric=True),
    PatternRecognizer(
        "mrn", E.MEDICAL_RECORD_NUMBER,
        _rx(r"(?i)\b(?P<label>UHID|MRN|MRD\.?\s?No|MR\.?\s?No|IP\.?\s?No|IPD\.?\s?No|OPD\.?\s?No|CR\.?\s?No|Reg(?:istration)?\.?\s?No|Patient\s?ID|Hosp(?:ital)?\.?\s?No|Lab\s?ID|Sample\s?ID|Case\s?No)\.?[ \t]*[:#.\-]?[ \t]*(?P<v>(?=[A-Z0-9/\-]*\d)[A-Z0-9][A-Z0-9/\-]{3,})"),
        _mrn, group=2,
    ),
    PatternRecognizer(
        "insurance", E.INSURANCE_ID,
        _rx(r"(?i)\b(?P<label>Policy|Claim|TPA|PM-?JAY|Ayushman|CGHS|ESIC|Insurance|Member)[ \t]*(?:Card[ \t]*)?(?:No\.?|Number|ID)?[ \t]*[:#.\-]?[ \t]*(?P<v>(?=[A-Z0-9/\-]*\d)[A-Z0-9][A-Z0-9/\-]{4,})"),
        _insurance, group=2,
    ),
    PatternRecognizer(
        "mrn_structured", E.MEDICAL_RECORD_NUMBER,
        _rx(r"(?<![A-Za-z0-9/])[A-Z]{2,6}[/\-](?:19|20)\d{2}[/\-]\d{3,8}(?![A-Za-z0-9/])"),
        lambda m, t: (0.86, "Institution/year/serial record number structure", E.MEDICAL_RECORD_NUMBER),
    ),
    PatternRecognizer("clinician_id", E.CLINICIAN_ID, _rx(r"(?i)\b(?:MCI|NMC|DMC|MMC|KMC|TNMC|[A-Z]{2,3}MC)\s*(?:Reg\.?)?\s*(?:No\.?)?\s*[:#.\-]?\s*(\d{3,7})"), _clinician_id, group=1),
    PatternRecognizer("bed_ward", E.BED_WARD, _rx(r"(?i)\b(?:Bed|Ward|Room)[ \t]*(?:No\.?)?[ \t]*[:#.\-]?[ \t]*[A-Z]?\d{1,4}[A-Z]?\b"), _bed),
    PatternRecognizer("date_numeric", E.DATE, _rx(r"(?<![\d])(?:0?[1-9]|[12]\d|3[01])[/\-.](?:0?[1-9]|1[0-2])[/\-.](?:19|20)?\d{2}(?![\d])"), _date, numeric=True),
    PatternRecognizer("date_iso", E.DATE, _rx(r"(?<![\d])(?:19|20)\d{2}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])(?![\d])"), _date, numeric=True),
    PatternRecognizer("date_text", E.DATE, _rx(rf"(?i)\b(?:0?[1-9]|[12]\d|3[01])(?:st|nd|rd|th)?[\s\-/,]*(?:{MONTHS})\.?[\s\-/,]*(?:19|20)?\d{{2}}\b"), _date),
    PatternRecognizer("date_text_us", E.DATE, _rx(rf"(?i)\b(?:{MONTHS})\.?\s+(?:0?[1-9]|[12]\d|3[01])(?:st|nd|rd|th)?,?\s+(?:19|20)\d{{2}}\b"), _date),
    PatternRecognizer("date_hindi", E.DATE, _rx(rf"(?<![\d])(?:0?[1-9]|[12]\d|3[01])\s*(?:{HINDI_MONTHS})\s*(?:19|20)\d{{2}}"), _date),
    PatternRecognizer("age_sex", E.AGE, _rx(r"(?i)(?<![\d/])(?P<age>\d{1,3})\s*(?:y|yr|yrs|years|yo)?\s*/\s*(?:M|F|Male|Female|O)\b"), _age, group="age"),
    PatternRecognizer("age_label", E.AGE, _rx(r"(?i)(?:\bage|\bumar|\bumr|\baayu|उम्र|आयु)\s*[:\-]?\s*(?P<age>\d{1,3})\s*(?:y|yr|yrs|years|saal|sal|वर्ष|साल)?\b"), _age, group="age"),
    PatternRecognizer("age_years_old", E.AGE, _rx(r"(?i)\b(?P<age>\d{1,3})[\s\-]*(?:years?|yrs?)[\s\-]*old\b"), _age, group="age"),
]


def run_patterns(text: str, digit_text: str) -> list[Candidate]:
    out: list[Candidate] = []
    for rec in RECOGNIZERS:
        hay = digit_text if rec.numeric else text
        for m in rec.pattern.finditer(hay):
            res = rec.validate(m, hay)
            if res is None:
                continue
            score, reason, etype = res
            s, e = m.span(rec.group)
            # strip trailing separators captured by the separator-tolerant regexes
            while e > s and hay[e - 1] in " \t\n-.":
                e -= 1
            out.append(Candidate(etype, s, e, score, f"pattern:{rec.name}", reason))
    return out
