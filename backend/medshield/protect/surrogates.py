"""Consistent surrogates, tokens, masks and per-patient date shifting.

Every choice is ``HMAC-SHA256(tenant_secret, salt | value)``: the same real
person always gets the same fake name across every file of a tenant, but the
mapping cannot be recomputed or reversed without the secret. With a recipient
``salt`` each export becomes unique, which lets a leaked file be traced back
to the person it was sent to.

Identifier surrogates are *invalid by construction* where the format allows
it (an Aadhaar starting with 0, a mobile starting with 5), so a fake value can
never collide with a real person's identifier.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from datetime import date, timedelta

from ..core.models import EntityType as E
from ..core.normalize import digit_view, digits_only
from ..core.scripts import from_latin, is_indic, phonetic_key, script_of, to_latin
from ..detection.gazetteer import gazetteer

_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
           "november", "december"]
_HINDI_MONTHS = ["जनवरी", "फरवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]
_HINDI_ALIASES = {"फ़रवरी": 1, "सितम्बर": 8, "नवम्बर": 10, "दिसम्बर": 11}


class Surrogator:
    def __init__(self, secret: bytes, salt: str = "") -> None:
        self.secret = secret
        self.salt = salt
        self.produced: set[str] = set()  # every surrogate string emitted (for the verifier)

    # ----------------------------------------------------------------- core

    def _h(self, *parts: str) -> bytes:
        msg = "|".join((self.salt, *parts)).encode("utf-8")
        return hmac.new(self.secret, msg, hashlib.sha256).digest()

    def _int(self, *parts: str) -> int:
        return int.from_bytes(self._h(*parts)[:8], "big")

    def _emit(self, value: str) -> str:
        self.produced.add(value)
        for tok in re.findall(r"\w+", value):
            self.produced.add(tok)
        return value

    # ----------------------------------------------------------------- names

    def name_token(self, token: str) -> str:
        """Map one real name token to a fake one, preserving case and script."""
        g = gazetteer()
        latin = to_latin(token.strip(".")) or token.lower()
        key = phonetic_key(latin) or latin
        pool = g.surname_pool if g.kind(latin) == "surname" else g.first_pool
        n = self._int("name", key)
        fake = pool[n % len(pool)]
        i = 0
        while phonetic_key(fake) == key and i < 5:  # never map a name to itself
            i += 1
            fake = pool[(n + i * 7919) % len(pool)]
        if is_indic(token):
            itrans = fake[:-1] + "A" if fake.endswith("a") else fake + "a"
            return from_latin(itrans, script_of(token))
        if token.isupper() and len(token) > 1:
            return fake.upper()
        if token[:1].isupper():
            return fake.capitalize()
        return fake

    def name(self, text: str, canonical: tuple[str, ...] | None = None) -> str:
        """Render a name mention with surrogate tokens, keeping its shape.

        ``SHARMA, RAM K.`` -> ``VERMA, ARJUN M.`` and ``R.K.S.`` -> ``A.M.V.``,
        consistently with the full-name mapping.
        """
        canon = list(canonical or [])
        fakes = {c: self.name_token(c) for c in canon}
        used: set[int] = set()

        def fake_for_initial(letter: str) -> str:
            for idx, c in enumerate(canon):
                if idx not in used and c[0] == letter.lower():
                    used.add(idx)
                    return fakes[c][0]
            return self.name_token(letter * 3)[0]

        def repl(m: re.Match[str]) -> str:
            tok = m.group(0)
            bare = tok.rstrip(".")
            dot = tok[len(bare):]
            if len(bare) == 1 and bare.isalpha():
                out = fake_for_initial(bare)
                return (out.upper() if bare.isupper() else out) + dot
            if bare.isupper() and 3 <= len(bare) <= 4 and canon and all(ch.lower() in {c[0] for c in canon} for ch in bare):
                return "".join(fake_for_initial(ch).upper() for ch in bare) + dot
            latin = to_latin(bare)
            for idx, c in enumerate(canon):
                if phonetic_key(c) == phonetic_key(latin) or c == latin:
                    used.add(idx)
            return self.name_token(bare) + dot

        return self._emit(re.sub(r"[A-Za-zऀ-ൿ]+\.?", repl, text))

    # ------------------------------------------------------------ identifiers

    def digits(self, value: str, kind: str, first: str | None = None) -> str:
        """Format-preserving digit replacement (separators kept)."""
        h = self._h("digits", kind, digits_only(value))
        stream = "".join(str(b % 10) for b in h * 2)
        out, k = [], 0
        for ch in value:
            if ch.isdigit():
                out.append(stream[k])
                k += 1
            else:
                out.append(ch)
        s = "".join(out)
        if first is not None:
            idx = next((i for i, c in enumerate(s) if c.isdigit()), None)
            if idx is not None:
                s = s[:idx] + first + s[idx + 1 :]
        return s

    def identifier(self, etype: E, value: str) -> str:
        v = digit_view(value) if any(c.isdigit() for c in value) and etype is not E.EMAIL else value
        if etype in (E.AADHAAR, E.AADHAAR_VID):
            return self._emit(self.digits(v, etype.value, first="0"))  # Aadhaar never starts with 0
        if etype is E.PHONE:
            m = re.match(r"^(\+?91[\s\-.]*|0)?(.*)$", v, re.S)
            prefix, rest = (m.group(1) or ""), m.group(2)
            return self._emit(prefix + self.digits(rest, "phone", first="5"))  # Indian mobiles start 6-9
        if etype is E.EMAIL:
            n = self._int("email", v.lower())
            g = gazetteer()
            return self._emit(f"{g.first_pool[n % len(g.first_pool)]}.{g.surname_pool[(n >> 16) % len(g.surname_pool)]}{n % 97}@example.org")
        if etype is E.ABHA_ADDRESS:
            return self._emit(f"user{self._int('abha', v) % 10**6:06d}@sbx")
        if etype is E.PAN:
            letters = "".join(chr(65 + b % 26) for b in self._h("pan", v)[:4])
            return self._emit(f"{letters[:3]}P{letters[3]}{self.digits(v[5:9], 'pan')}{chr(65 + self._int('panz', v) % 26)}")
        return self.token(etype, value)

    def token(self, etype: E, value: str) -> str:
        prefix = {
            E.MEDICAL_RECORD_NUMBER: "MRN", E.INSURANCE_ID: "INS", E.ABHA_NUMBER: "ABHA", E.ABHA_ADDRESS: "ABHA",
            E.AADHAAR: "UID", E.AADHAAR_VID: "VID", E.AADHAAR_MASKED: "UID", E.PAN: "PAN", E.VOTER_ID: "EPIC",
            E.DRIVING_LICENCE: "DL", E.PASSPORT: "PP", E.VEHICLE_REG: "VEH", E.CLINICIAN_ID: "REG",
        }.get(etype, etype.value[:4])
        norm = re.sub(r"[^0-9a-z]", "", value.lower())
        return self._emit(f"{prefix}-{self._h('token', etype.value, norm).hex()[:6].upper()}")

    # ----------------------------------------------------------------- dates

    def date_offset(self, patient_key: str) -> int:
        n = self._int("date", patient_key) % 360
        return n - 180 if n != 180 else 37  # never zero

    def shift_date(self, value: str, patient_key: str) -> str | None:
        parsed = parse_date(value)
        if not parsed:
            return None
        d, fmt = parsed
        shifted = d + timedelta(days=self.date_offset(patient_key))
        return self._emit(fmt(shifted))


# ----------------------------------------------------------------- date I/O


def _year(y: str) -> int:
    n = int(y)
    return n + (2000 if n < 50 else 1900) if len(y) == 2 else n


def parse_date(value: str):
    """Parse the date formats our recognizers find, returning (date, formatter)."""
    v = value.strip()
    m = re.fullmatch(r"(\d{1,2})([/\-.])(\d{1,2})\2(\d{2,4})", v)
    if m:
        d, sep, mo, y = int(m.group(1)), m.group(2), int(m.group(3)), m.group(4)
        try:
            dt = date(_year(y), mo, d)
        except ValueError:
            return None
        width = len(y)
        return dt, lambda x: f"{x.day:02d}{sep}{x.month:02d}{sep}{str(x.year)[-width:] if width == 2 else x.year}"
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", v)
    if m:
        try:
            dt = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
        return dt, lambda x: x.isoformat()
    m = re.fullmatch(r"(?i)(\d{1,2})(?:st|nd|rd|th)?([\s\-/,]*)([a-z]+)\.?([\s\-/,]*)(\d{2,4})", v)
    if m:
        mon = _month(m.group(3))
        if mon:
            try:
                dt = date(_year(m.group(5)), mon, int(m.group(1)))
            except ValueError:
                return None
            short = len(m.group(3)) <= 4
            s1, s2, yw = m.group(2) or " ", m.group(4) or " ", len(m.group(5))
            cap = m.group(3)[0].isupper()
            upper = m.group(3).isupper()

            def fmt(x, s1=s1, s2=s2, yw=yw, short=short, cap=cap, upper=upper):
                name = _MONTHS[x.month - 1][:3] if short else _MONTHS[x.month - 1]
                name = name.upper() if upper else name.capitalize() if cap else name
                year = str(x.year)[-2:] if yw == 2 else str(x.year)
                return f"{x.day:02d}{s1}{name}{s2}{year}"

            return dt, fmt
    m = re.fullmatch(r"(?i)([a-z]+)\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", v)
    if m and _month(m.group(1)):
        try:
            dt = date(int(m.group(3)), _month(m.group(1)), int(m.group(2)))
        except ValueError:
            return None
        return dt, lambda x: f"{_MONTHS[x.month - 1].capitalize()} {x.day}, {x.year}"
    m = re.fullmatch(r"(\d{1,2})\s*(\S+)\s*(\d{4})", v)
    if m and (m.group(2) in _HINDI_MONTHS or m.group(2) in _HINDI_ALIASES):
        mon = _HINDI_MONTHS.index(m.group(2)) + 1 if m.group(2) in _HINDI_MONTHS else _HINDI_ALIASES[m.group(2)] + 1
        try:
            dt = date(int(m.group(3)), mon, int(m.group(1)))
        except ValueError:
            return None
        return dt, lambda x: f"{x.day} {_HINDI_MONTHS[x.month - 1]} {x.year}"
    return None


def _month(name: str) -> int | None:
    n = name.lower()
    for i, full in enumerate(_MONTHS):
        if n == full or (len(n) >= 3 and full.startswith(n)):
            return i + 1
    return None


def year_of(value: str) -> str | None:
    parsed = parse_date(value)
    if parsed:
        return str(parsed[0].year)
    m = re.search(r"(19|20)\d{2}", value)
    return m.group(0) if m else None
