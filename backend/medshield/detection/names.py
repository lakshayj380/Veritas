"""Name and address detection: label anchors, honorifics, gazetteer runs.

Everything here is deterministic and explainable. A finding records the layer
that produced it (``anchor:patient``, ``honorific``, ``gazetteer``...) and a
human-readable reason that is shown to reviewers.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..core.models import EntityType as E
from ..core.scripts import INDIC_CHARS, is_indic
from .gazetteer import gazetteer
from .patterns import Candidate

TOKEN = re.compile(rf"(?:[A-Za-z][A-Za-z'’]*|[{INDIC_CHARS}]+)\.?")

HONORIFICS = {
    "mr", "mrs", "ms", "miss", "shri", "shree", "sri", "smt", "kumari", "kum", "km", "master", "mast", "late", "baby",
    "sh", "md", "mohd", "begum", "sushri", "selvi", "thiru", "tmt", "श्री", "श्रीमती", "कुमारी", "स्व", "सुश्री",
}
CLINICIAN_TITLES = {"dr", "doctor", "prof", "डॉ", "डा"}
SUFFIX_HONORIFICS = {"ji", "जी", "saheb", "sahab", "garu", "avargal", "babu"}

#: Hindi function words that must never be taken for names.
INDIC_STOP = {
    "को", "के", "का", "की", "में", "से", "लिए", "भेजा", "है", "था", "थी", "और", "पर", "ने", "हैं", "गया", "गई", "किया",
    "दिया", "नाम", "पता", "मरीज", "मरीज़", "रोगी", "उम्र", "आयु", "वर्ष", "साल", "पुरुष", "महिला", "दर्द", "बुखार", "जांच",
    "दवा", "डॉक्टर", "अस्पताल", "तारीख", "दिनांक", "मोबाइल", "फोन", "पिता", "पति", "माता", "पत्नी", "पुत्र", "पुत्री",
    "निवासी", "गांव", "जिला", "भर्ती", "छुट्टी", "सीने", "पेट", "सिर", "जी", "श्री", "श्रीमती", "कुमारी", "बजे", "दिन",
}

#: Words that end a name value (labels of the next field, verbs, etc.).
STOP_WORDS = {
    "age", "sex", "gender", "dob", "mob", "mobile", "phone", "ph", "tel", "uhid", "mrn", "ip", "opd", "ipd", "reg", "address",
    "addr", "aadhaar", "pan", "abha", "ward", "bed", "date", "doa", "dod", "admitted", "admission", "presented", "came",
    "complains", "complaining", "with", "was", "is", "has", "had", "aged", "years", "yrs", "y", "male", "female", "m", "f",
    "s/o", "d/o", "w/o", "c/o", "r/o", "son", "daughter", "wife", "husband", "of", "and", "or", "the", "a", "an", "at",
    "on", "in", "for", "to", "from", "by", "seen", "ref", "referred", "diagnosis", "dx", "c", "o", "h", "no", "blood",
    "group", "email", "e-mail", "contact", "occupation", "religion", "relation", "consultant", "unit", "dept",
    # Hinglish function words (romanised Hindi) that follow names in code-mixed notes
    "ko", "ka", "ki", "ke", "ne", "se", "mein", "me", "hai", "hain", "tha", "thi", "the", "aur", "par", "ya", "bhi",
    "liye", "wala", "wali", "sahab", "saab", "ji",
}

PATIENT_LABEL = (
    r"patient'?s?\s+name|name\s+of\s+(?:the\s+)?patient|pt\.?\s*name|patient|pt\.?|p/n|name|naam|"
    r"मरीज़?\s*का\s*नाम|रोगी\s*का\s*नाम|मरीज़?|रोगी|नाम"
)
RELATIVE_LABEL = (
    r"s/o|d/o|w/o|c/o|b/o|son\s+of|daughter\s+of|wife\s+of|baby\s+of|father'?s?\s*name|mother'?s?\s*name|"
    r"husband'?s?\s*name|guardian(?:'?s?\s*name)?|attendant(?:'?s?\s*name)?|next\s+of\s+kin|emergency\s+contact(?:\s+name)?|"
    r"informant|father|mother|husband|wife|son|daughter|बेटा|बेटी|पिता(?:\s*का\s*नाम)?|पति(?:\s*का\s*नाम)?|माता(?:\s*का\s*नाम)?|पुत्र|पुत्री|पत्नी|अभिभावक"
)
CLINICIAN_LABEL = (
    r"treating\s+doctor|consultant|ref(?:erred)?\.?\s*by|seen\s+by|signed\s+by|attending(?:\s+physician)?|surgeon|"
    r"physician|doctor'?s?\s*name|under\s+(?:the\s+care\s+of\s+)?"
)
ADDRESS_LABEL = r"(?:residential\s+|permanent\s+|present\s+|home\s+)?address|addr\.?|add\.|r/o|resident\s+of|पता|निवास|स्थायी\s+पता"

SEP = r"[ \t]*(?:[:：\-–=]|\.[ \t])?[ \t]*"  # a label and its value share a line

_LABEL_RX = re.compile(
    rf"(?<![A-Za-z{INDIC_CHARS}])(?:(?P<pat>{PATIENT_LABEL})|(?P<rel>{RELATIVE_LABEL})|(?P<cli>{CLINICIAN_LABEL}))"
    rf"(?P<sep>{SEP})",
    re.IGNORECASE,
)
_ADDR_RX = re.compile(rf"(?<![A-Za-z{INDIC_CHARS}])(?:{ADDRESS_LABEL})[ \t]*(?:[:：\-–=]|\.)?[ \t]*", re.IGNORECASE)
_NON_PERSON_NAME = re.compile(
    r"(?:hospital|drug|test|company|insurer|tpa|scheme|ward|unit|department|dept|lab|medicine|brand|file|user|father'?s|mother'?s|husband'?s|doctor'?s)'?s?\s*$",
    re.IGNORECASE,
)

ADDRESS_WORDS = {
    "house", "h.no", "h.no.", "hno", "flat", "floor", "plot", "street", "st", "road", "rd", "nagar", "colony", "sector",
    "gali", "mohalla", "village", "vill", "vpo", "post", "po", "dist", "district", "tehsil", "taluk", "taluka", "near",
    "opp", "opposite", "behind", "block", "lane", "marg", "chowk", "bazaar", "bazar", "apartment", "apts", "society",
    "phase", "extension", "extn", "layout", "cross", "main", "ward", "pin", "pincode", "town", "city", "mandal",
    "गांव", "जिला", "मोहल्ला", "नगर", "गली", "मकान", "तहसील", "पोस्ट", "कॉलोनी", "सेक्टर",
}


@dataclass
class Tok:
    text: str
    start: int
    end: int

    @property
    def bare(self) -> str:
        return self.text.rstrip(".")

    @property
    def low(self) -> str:
        return self.bare.lower()

    def is_initial(self) -> bool:
        b = self.bare
        return len(b) == 1 and b.isalpha() and b.isupper()

    def is_capitalised(self) -> bool:
        b = self.bare
        return b[:1].isupper() and (b[1:].islower() or b.isupper() or len(b) == 1)


def tokenize(text: str) -> list[Tok]:
    return [Tok(m.group(0), m.start(), m.end()) for m in TOKEN.finditer(text)]


def _gap(text: str, a: Tok, b: Tok) -> str:
    return text[a.end : b.start]


def _name_token_ok(tok: Tok, anchored: bool) -> bool:
    g = gazetteer()
    low = tok.low
    if low in STOP_WORDS or low in HONORIFICS or low in CLINICIAN_TITLES:
        return False
    if is_indic(tok.text):
        return tok.bare not in INDIC_STOP
    if g.is_clinical(low) and not g.kind(low):
        return False
    if tok.is_initial():
        return True
    if len(tok.bare) < 2:
        return False
    if anchored:
        return True  # lower-case values are fine after an explicit label
    return tok.is_capitalised()


def take_name(text: str, toks: list[Tok], i: int, anchored: bool, max_tokens: int = 5) -> tuple[int, int] | None:
    """Collect a name starting at token index ``i``. Returns (first, last) token index."""
    # skip leading honorifics ("Late Shri Mohan Lal")
    while i < len(toks) and (toks[i].low in HONORIFICS):
        i += 1
    if i >= len(toks) or not _name_token_ok(toks[i], anchored):
        return None
    first = last = i
    j = i + 1
    while j < len(toks) and j - first < max_tokens:
        gap = _gap(text, toks[j - 1], toks[j])
        if not re.fullmatch(r"[ \t]*,?[ \t]*|[ \t]*\.[ \t]*", gap) or "\n" in gap:
            break
        if not _name_token_ok(toks[j], anchored):
            break
        # an anchored lowercase value must not swallow ordinary words after a Title-case name
        if anchored and toks[first].is_capitalised() and not toks[j].is_capitalised() and not is_indic(toks[j].text):
            break
        last = j
        j += 1
    return first, last


def _span(toks: list[Tok], a: int, b: int) -> tuple[int, int]:
    return toks[a].start, toks[b].end


def _gaz_bonus(toks: list[Tok], a: int, b: int) -> tuple[int, int]:
    g = gazetteer()
    kinds = [g.kind(t.bare) for t in toks[a : b + 1]]
    firsts = sum(k in ("first", "both") for k in kinds)
    surs = sum(k in ("surname", "both") for k in kinds)
    return firsts, surs


def detect_anchored(text: str, toks: list[Tok]) -> list[Candidate]:
    out: list[Candidate] = []
    by_start = {t.start: idx for idx, t in enumerate(toks)}
    for m in _LABEL_RX.finditer(text):
        label = m.group(0).strip()
        kind = "pat" if m.group("pat") else "rel" if m.group("rel") else "cli"
        has_sep = bool(re.search(r"[:：\-–=]", m.group("sep") or ""))
        if kind == "pat" and _NON_PERSON_NAME.search(text[max(0, m.start() - 24) : m.start()]):
            continue
        if kind == "pat" and re.fullmatch(r"(?i)name|naam|नाम|patient|pt\.?|मरीज़?|रोगी", label.rstrip(":- ")) and not has_sep:
            # bare "patient"/"name" without a separator must be followed by a Title-case name
            nxt = text[m.end() : m.end() + 1]
            if not nxt.isupper():
                continue
        idx = by_start.get(m.end())
        if idx is None:
            # value may start after extra whitespace
            idx = next((k for k, t in enumerate(toks) if t.start >= m.end()), None)
            if idx is None or text[m.end() : toks[idx].start].strip():
                continue
        if not has_sep and "\n" in text[m.end() : toks[idx].start]:
            continue
        got = take_name(text, toks, idx, anchored=has_sep or kind == "rel")
        if not got:
            continue
        a, b = got
        s, e = _span(toks, a, b)
        firsts, surs = _gaz_bonus(toks, a, b)
        etype = {"pat": E.PATIENT_NAME, "rel": E.RELATIVE_NAME, "cli": E.CLINICIAN_NAME}[kind]
        score = 0.96 if has_sep else 0.9
        if not has_sep and not (firsts or surs):
            score = 0.8
        out.append(Candidate(etype, s, e, score, f"anchor:{kind}", f"Value of label '{label.rstrip(':- ')}'"))
    return out


def detect_honorific(text: str, toks: list[Tok]) -> list[Candidate]:
    out: list[Candidate] = []
    for i, t in enumerate(toks):
        low = t.low
        is_doc = low in CLINICIAN_TITLES
        if low not in HONORIFICS and not is_doc:
            continue
        if low in {"md", "baby", "master", "late", "sh"} and not t.text[0].isupper():
            continue
        if i + 1 >= len(toks) or "\n" in _gap(text, t, toks[i + 1]) or len(_gap(text, t, toks[i + 1])) > 3:
            continue
        got = take_name(text, toks, i + 1, anchored=False, max_tokens=4)
        if not got:
            continue
        a, b = got
        s, e = _span(toks, a, b)
        firsts, surs = _gaz_bonus(toks, a, b)
        if is_doc:
            out.append(Candidate(E.CLINICIAN_NAME, s, e, 0.9, "honorific:clinician", f"Follows title '{t.text}'"))
        else:
            if firsts or surs:
                score = 0.9
            elif b > a:
                score = 0.87  # honorific + two or more Title-case words: a name even if unseen
            else:
                score = 0.8
            out.append(Candidate(E.PERSON, s, e, score, "honorific", f"Follows honorific '{t.text}'"))
    # suffix honorific: "<Name> ji"
    for i, t in enumerate(toks):
        if t.low in SUFFIX_HONORIFICS and i > 0 and _gap(text, toks[i - 1], t) in (" ", "-"):
            j = i - 1
            if not _name_token_ok(toks[j], anchored=False) and not is_indic(toks[j].text):
                continue
            k = j
            while k - 1 >= 0 and j - k < 3 and _gap(text, toks[k - 1], toks[k]) == " " and _name_token_ok(toks[k - 1], False):
                k -= 1
            firsts, surs = _gaz_bonus(toks, k, j)
            score = 0.86 if (firsts or surs) else 0.7
            s, e = _span(toks, k, j)
            out.append(Candidate(E.PERSON, s, e, score, "honorific:suffix", f"Precedes respectful suffix '{t.text}'"))
    return out


def detect_gazetteer(text: str, toks: list[Tok], min_score: float = 0.0) -> list[Candidate]:
    """Unlabelled names: runs of Title-case / Indic tokens with gazetteer support."""
    g = gazetteer()
    out: list[Candidate] = []
    i = 0
    while i < len(toks):
        t = toks[i]
        if not (_name_token_ok(t, anchored=False) and (t.is_capitalised() or is_indic(t.text))):
            i += 1
            continue
        j = i
        while j + 1 < len(toks) and j - i < 3:
            gap = _gap(text, toks[j], toks[j + 1])
            nt = toks[j + 1]
            if gap not in (" ", ". ", " ") or not _name_token_ok(nt, False) or not (nt.is_capitalised() or is_indic(nt.text)):
                break
            j += 1
        kinds = [g.kind(x.bare) for x in toks[i : j + 1]]
        firsts = sum(k in ("first", "both") for k in kinds)
        surs = sum(k in ("surname", "both") for k in kinds)
        hits = sum(k is not None for k in kinds)
        n = j - i + 1
        score = 0.0
        if hits and n >= 2 and firsts and surs:
            score = 0.9
        elif hits and n >= 2:
            score = 0.78
        elif hits == 1 and n == 1 and kinds[0] in ("first", "both"):
            score = 0.58
        elif hits == 1 and n == 1:
            score = 0.42
        # sentence-initial single token right after a period is weak evidence
        if n == 1 and (i == 0 or re.search(r"[.!?]\s*$", text[max(0, t.start - 3) : t.start])):
            score -= 0.1
        if t.text.isupper() and n == 1 and len(t.bare) <= 4:
            score -= 0.2  # acronyms
        if score > min_score and hits:
            s, e = toks[i].start, toks[j].end
            out.append(Candidate(E.PERSON, s, e, round(score, 2), "gazetteer", f"{hits}/{n} tokens in Indian name gazetteer"))
        i = j + 1
    return out


_APPOSITION = re.compile(
    r"(?P<name>(?:[A-Z][a-z]+|[A-Z]\.)(?:[ \t]+(?:[A-Z][a-z]+|[A-Z]\.)){1,3})"
    r"(?:,[ \t]*(?:an?[ \t]+)?\d{1,3}[ \t]*[-\s]?(?:years?|yrs?|y)[ \t-]*(?:old|o)\b"
    r"|[ \t]*\([ \t]*\d{1,3}[ \t]*(?:y|yrs?)?[ \t]*/[ \t]*[MF][ \t]*\))"
)


def detect_apposition(text: str) -> list[Candidate]:
    """Clinical apposition: "Tsering Sangma, a 36-year-old ..." or "Ravi Das (54/M)"."""
    g = gazetteer()
    out = []
    for m in _APPOSITION.finditer(text):
        words = m.group("name").split()
        while words and (g.is_clinical(words[0]) or words[0].lower() in STOP_WORDS):
            words.pop(0)
        if len(words) < 2:
            continue
        value = " ".join(words)
        s = m.start("name") + m.group("name").index(words[0])
        out.append(Candidate(E.PERSON, s, s + len(value), 0.88, "context:age-apposition",
                             "Title-case name followed by an age apposition"))
    return out


def detect_addresses(text: str) -> list[Candidate]:
    g = gazetteer()
    out: list[Candidate] = []
    lines = []
    pos = 0
    for line in text.split("\n"):
        lines.append((pos, line))
        pos += len(line) + 1

    def addressy(line: str) -> int:
        words = re.findall(rf"[A-Za-z{INDIC_CHARS}./]+", line.lower())
        score = sum(w.strip(".") in ADDRESS_WORDS or w in ADDRESS_WORDS for w in words)
        if re.search(r"(?<!\d)[1-9]\d{2} ?\d{3}(?!\d)", line):
            score += 1
        if g.find_place(line):
            score += 1
        if re.search(r"\b\d{1,4}[-/]?[A-Z]?\b", line):
            score += 0.5
        return score

    covered: set[int] = set()
    for m in _ADDR_RX.finditer(text):
        start = m.end()
        line_end = text.find("\n", start)
        line_end = len(text) if line_end == -1 else line_end
        end = line_end
        # continue on following lines that still look like an address (max 2 more)
        nxt = line_end + 1
        for _ in range(2):
            if nxt >= len(text):
                break
            le = text.find("\n", nxt)
            le = len(text) if le == -1 else le
            line = text[nxt:le]
            if line.strip() and addressy(line) >= 1 and not re.match(r"\s*[A-Za-z ]{2,20}\s*[:：]", line):
                end = le
                nxt = le + 1
            else:
                break
        # stop the value at the next "Label:" on the same line
        nxt_label = re.search(r"\s{2,}[A-Z][A-Za-z ./]{1,18}\s*[:：]|\s+(?:Mob|Mobile|Ph|Phone|Tel|Contact)\b", text[start:end])
        if nxt_label:
            end = start + nxt_label.start()
        value = text[start:end].strip(" ,;")
        if len(value) < 4:
            continue
        s = start + (len(text[start:end]) - len(text[start:end].lstrip(" ,;")))
        e = s + len(value)
        out.append(Candidate(E.ADDRESS, s, e, 0.94, "anchor:address", f"Value of label '{m.group(0).strip(' :')}'"))
        covered.update(range(s, e))
    for start, line in lines:
        if not line.strip() or start in covered:
            continue
        sc = addressy(line)
        if sc >= 2.5 and re.search(r"\d", line):
            # begin at the first address-like token or house number
            m = re.search(r"(?i)\b(?:h\.?\s?no|house|flat|plot|\d{1,4}[-/]?[A-Z]?\b|vill|village|gali|mohalla|sector|near|opp|[A-Z][a-z]+\s+(?:nagar|colony|marg|road))", line)
            s = start + (m.start() if m else len(line) - len(line.lstrip()))
            e = start + len(line.rstrip(" ,;."))
            if any(i in covered for i in range(s, e)):
                continue
            out.append(Candidate(E.ADDRESS, s, e, 0.8, "address:structure", "Line with address structure (house/locality/place/PIN)"))
    return out
