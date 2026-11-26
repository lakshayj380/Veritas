"""Synthetic, labelled, deliberately messy Indian medical records.

Every value is fictional. Each document carries exact ground-truth spans, the
writing *style* it was rendered in and the *noise* applied to every span, so
recall can be reported per category, per style and per noise type.

Honesty controls:
* 35% of patient names are drawn from a HELD-OUT pool that is guaranteed not
  to be in MedSecure's gazetteer, so name recall is not inflated by the
  generator and the detector sharing a dictionary.
* Every document contains hard negatives (eponymous diseases, drug names,
  12-digit lab numbers that fail Verhoeff, lab values) that must NOT be flagged.
"""

from __future__ import annotations

import random
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from medshield.core.scripts import from_latin  # noqa: E402
from medshield.core.validators import verhoeff_check_digit  # noqa: E402
from medshield.detection.gazetteer import gazetteer  # noqa: E402

COMMON_FIRST = ["Ram", "Sita", "Neha", "Rahul", "Priya", "Arjun", "Kavita", "Suresh", "Anjali", "Vikram", "Pooja", "Amit",
                "Sunita", "Rajesh", "Deepa", "Mohammed", "Fatima", "Gurpreet", "Lakshmi", "Venkatesh", "Arnab", "Meera",
                "Imran", "Shalini", "Ravi", "Nisha", "Harish", "Swati", "Manoj", "Rekha"]
COMMON_LAST = ["Sharma", "Verma", "Gupta", "Singh", "Patel", "Reddy", "Iyer", "Nair", "Khan", "Das", "Mukherjee", "Yadav",
               "Joshi", "Kulkarni", "Banerjee", "Chauhan", "Pillai", "Mehta", "Agarwal", "Rao", "Saxena", "Kaur"]
HELD_OUT_FIRST = ["Thangaraj", "Lalrinpuii", "Tsering", "Dorjee", "Hmingthanga", "Bhupen", "Okram", "Sarbananda",
                  "Pradyumna", "Ishwari", "Gulabo", "Jhumpa", "Rituparna", "Chandramukhi", "Zomawia", "Vanlalruata",
                  "Nongthombam", "Phurba", "Tashi", "Ezhilarasi", "Kanimozhi", "Thenmozhi", "Yuvraj", "Bhoomika"]
HELD_OUT_LAST = ["Ogale", "Khaitan", "Chakma", "Lepcha", "Marandi", "Soren", "Hansda", "Tudu", "Murmu", "Ekka", "Toppo",
                 "Minz", "Lakra", "Kerketta", "Dkhar", "Lyngdoh", "Syiem", "Marak", "Sangma", "Khongwir", "Bhutia"]
CLINICIANS = ["Anita Rao", "Vikram Mehta", "Sanjay Kapoor", "Meenakshi Sundaram", "Rohit Bansal", "Farah Siddiqui"]
CITIES = [("Lucknow", "226016"), ("Pune", "411001"), ("Noida", "201301"), ("Jaipur", "302017"), ("Patna", "800001"),
          ("Chennai", "600040"), ("Kolkata", "700019"), ("Bhopal", "462011")]
HARD_NEGATIVES = [
    "Known case of Parkinson disease.", "No features of Bell's palsy.", "Down syndrome screening negative.",
    "Tab Ecosprin 75 mg OD, Tab Atorvastatin 40 mg HS.", "Hb 11.2 g/dL, Platelets 1,45,000/cumm.",
    "HbA1c 7.8%. TSH 3.1.", "Inj Ceftriaxone 1 g IV BD.", "Cushing syndrome ruled out.", "ICD-10 E11.9, I10.",
    "Addison crisis excluded.", "Glasgow coma scale 15/15.", "Ward rounds at 10 am.",
]


def _held_out() -> tuple[list[str], list[str]]:
    g = gazetteer()
    first = [n for n in HELD_OUT_FIRST if g.kind(n) is None]
    last = [n for n in HELD_OUT_LAST if g.kind(n) is None]
    return first, last


@dataclass
class Span:
    start: int
    end: int
    category: str
    noise: str
    text: str


@dataclass
class Doc:
    id: str
    style: str
    text: str = ""
    spans: list[Span] = field(default_factory=list)
    held_out_name: bool = False

    def add(self, s: str) -> None:
        self.text += s

    def pii(self, s: str, category: str, noise: str = "clean") -> None:
        # "\x00" separates context that is not identifying (an honorific before, "ji" after)
        if "\x00" in s:
            a, b = s.split("\x00")
            if b in ("ji",):
                self.pii(a, category, noise)
                self.add(" " + b)
            else:
                self.add(a + " ")
                self.pii(b, category, noise)
            return
        start = len(self.text)
        self.text += s
        self.spans.append(Span(start, len(self.text), category, noise, s))


class Gen:
    def __init__(self, seed: int = 2026) -> None:
        self.r = random.Random(seed)
        self.hf, self.hl = _held_out()

    # ------------------------------------------------------------- values

    def person(self) -> tuple[list[str], bool]:
        held = self.r.random() < 0.35
        first = self.r.choice(self.hf if held else COMMON_FIRST)
        last = self.r.choice(self.hl if held else COMMON_LAST)
        parts = [first] + ([self.r.choice(["Kumar", "Lal", "Prasad", "Devi", "Bai"])] if self.r.random() < 0.3 else []) + [last]
        return parts, held

    def aadhaar(self) -> str:
        stem = str(self.r.randint(2, 9)) + "".join(str(self.r.randint(0, 9)) for _ in range(10))
        return stem + verhoeff_check_digit(stem)

    def bad_accession(self) -> str:
        while True:
            stem = str(self.r.randint(2, 9)) + "".join(str(self.r.randint(0, 9)) for _ in range(11))
            if verhoeff_check_digit(stem[:11]) != stem[11]:
                return stem

    def mobile(self) -> str:
        return str(self.r.choice([6, 7, 8, 9])) + "".join(str(self.r.randint(0, 9)) for _ in range(9))

    def fmt_mobile(self, m: str) -> tuple[str, str]:
        style = self.r.choice(["plain", "spaced", "plus91", "dash", "zero", "ocr", "split"])
        if style == "plain":
            return m, "clean"
        if style == "spaced":
            return f"{m[:5]} {m[5:]}", "spacing"
        if style == "plus91":
            return f"+91 {m[:5]} {m[5:]}", "spacing"
        if style == "dash":
            return f"+91-{m[:5]}-{m[5:]}", "spacing"
        if style == "zero":
            return f"0{m[:5]}-{m[5:]}", "spacing"
        if style == "ocr":
            s = f"{m[:5]} {m[5:]}"
            i = self.r.choice([k for k, c in enumerate(s) if c in "01"] or [len(s) - 1])
            return s[:i] + {"0": "O", "1": "l"}.get(s[i], s[i]) + s[i + 1 :], "ocr"
        return f"{m[:5]}\n{m[5:]}", "line-split"

    def fmt_aadhaar(self, a: str) -> tuple[str, str]:
        style = self.r.choice(["spaced", "plain", "dash", "split", "ocr"])
        if style == "spaced":
            return f"{a[:4]} {a[4:8]} {a[8:]}", "spacing"
        if style == "plain":
            return a, "clean"
        if style == "dash":
            return f"{a[:4]}-{a[4:8]}-{a[8:]}", "spacing"
        if style == "split":
            return f"{a[:4]} {a[4:8]}\n{a[8:]}", "line-split"
        s = f"{a[:4]} {a[4:8]} {a[8:]}"
        i = self.r.choice([k for k, c in enumerate(s) if c in "01"] or [0])
        return s[:i] + {"0": "O", "1": "l"}.get(s[i], s[i]) + s[i + 1 :], "ocr"

    def date(self) -> tuple[str, str]:
        d, m, y = self.r.randint(1, 28), self.r.randint(1, 12), self.r.randint(2021, 2025)
        months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        style = self.r.choice(["slash", "dash", "text", "iso", "short"])
        if style == "slash":
            return f"{d:02d}/{m:02d}/{y}", "clean"
        if style == "dash":
            return f"{d:02d}-{m:02d}-{y}", "clean"
        if style == "iso":
            return f"{y}-{m:02d}-{d:02d}", "clean"
        if style == "short":
            return f"{d}-{months[m - 1]}-{str(y)[2:]}", "format"
        return f"{d} {months[m - 1]} {y}", "format"

    def address(self) -> tuple[str, str, str]:
        city, pin = self.r.choice(CITIES)
        house = self.r.choice([f"H.No {self.r.randint(1, 400)}", f"Flat {self.r.randint(1, 20)}{self.r.choice('ABC')}",
                               f"House {self.r.randint(1, 99)}", f"Plot {self.r.randint(1, 300)}"])
        loc = self.r.choice(["Gali No 4, Indira Nagar", "Sector 15", "Shastri Nagar", "Near Hanuman Mandir, Civil Lines",
                             "Gandhi Road, Rajendra Nagar", "MG Road, Model Colony"])
        return f"{house}, {loc}, {city} - {pin}", city, pin

    # ------------------------------------------------------------ variants

    def variant(self, parts: list[str]) -> tuple[str, str]:
        first, last = parts[0], parts[-1]
        kind = self.r.choice(["reversed", "caps", "initials", "honorific", "first_ji", "devanagari", "compact"])
        if kind == "reversed":
            return f"{last}, {' '.join(parts[:-1])}", "last-name-first"
        if kind == "caps":
            return f"{last.upper()} {first.upper()}", "caps+reversed"
        if kind == "initials":
            return ".".join(p[0] for p in parts[:-1]) + f". {last}", "initials"
        if kind == "honorific":
            return f"{self.r.choice(['Mr', 'Mrs', 'Shri', 'Smt'])}\x00{last}", "honorific+surname"
        if kind == "first_ji":
            return f"{first}\x00ji", "first-name+ji"
        if kind == "devanagari":
            return " ".join(from_latin(p.lower() + ("" if p.lower().endswith("a") else "a")) for p in (first, last)), "devanagari"
        return f"{last} {first}", "last-name-first"

    # ------------------------------------------------------------ documents

    def document(self, i: int) -> Doc:
        style = self.r.choices(["english", "hinglish", "devanagari", "referral", "unlabelled"], [3, 3, 2, 2, 2])[0]
        parts, held = self.person()
        name = " ".join(parts)
        d = Doc(f"doc-{i:04d}", style, held_out_name=held)
        rel_parts, _ = self.person()
        rel = " ".join([rel_parts[0], parts[-1]])
        clin = self.r.choice(CLINICIANS)
        age = self.r.randint(18, 95)
        sex = self.r.choice("MF")
        mob, mob_noise = self.fmt_mobile(self.mobile())
        aad, aad_noise = self.fmt_aadhaar(self.aadhaar())
        dt, dt_noise = self.date()
        addr, city, pin = self.address()
        mrn = f"{self.r.choice(['CCH', 'AIIMS', 'KGMU', 'SMS'])}/{self.r.randint(2021, 2025)}/{self.r.randint(10000, 99999)}"
        neg = self.r.sample(HARD_NEGATIVES, 2)
        acc = self.bad_accession()

        if style == "english":
            d.add("DISCHARGE SUMMARY\nPatient Name: "); d.pii(name, "NAME")
            d.add("   Age/Sex: "); d.pii(str(age), "AGE"); d.add(f"/{sex}   UHID: "); d.pii(mrn, "ID")
            d.add("\nS/o "); d.pii(rel, "NAME", "relative")
            d.add("\nAddress: "); d.pii(addr, "ADDRESS")
            d.add("\nMob: "); d.pii(mob, "PHONE", mob_noise); d.add("   Aadhaar: "); d.pii(aad, "ID", aad_noise)
            d.add("\nAdmitted on "); d.pii(dt, "DATE", dt_noise); d.add(f" with chest pain. {neg[0]}\n")
            v, vn = self.variant(parts); d.add("Pt "); d.pii(v, "NAME", vn)
            d.add(f" stable on discharge. Lab accession {acc}. {neg[1]}\nSeen by Dr. "); d.pii(clin, "CLINICIAN"); d.add(".\n")
        elif style == "hinglish":
            d.add("OPD SLIP\nNaam: "); d.pii(name, "NAME"); d.add("  umar "); d.pii(str(age), "AGE"); d.add(" saal\nMobile no. ")
            d.pii(mob, "PHONE", mob_noise); d.add("\n")
            v, vn = self.variant(parts); d.pii(v, "NAME", vn)
            d.add(f" ko 3 din se bukhar hai, {neg[0]} Report "); d.pii(dt, "DATE", dt_noise)
            d.add(" ko aayi. Pata: "); d.pii(addr, "ADDRESS"); d.add("\nAadhaar: "); d.pii(aad, "ID", aad_noise)
            d.add("\nDr. "); d.pii(clin, "CLINICIAN"); d.add(f" ne dawa di. {neg[1]}\n")
        elif style == "devanagari":
            deva = " ".join(from_latin(p.lower() + ("" if p.lower().endswith("a") else "a")) for p in (parts[0], parts[-1]))
            d.add("रोगी का नाम: "); d.pii(deva, "NAME", "devanagari"); d.add("   उम्र "); d.pii(str(age), "AGE"); d.add(" वर्ष\n")
            d.add("मोबाइल: "); d.pii(mob, "PHONE", mob_noise); d.add("   आधार: "); d.pii(aad, "ID", aad_noise)
            d.add("\nपता: "); d.pii(addr, "ADDRESS"); d.add("\nFollow-up: "); d.pii(name, "NAME", "latin-mention")
            d.add(" reviewed on "); d.pii(dt, "DATE", dt_noise); d.add(f". {neg[0]}\n")
        elif style == "referral":
            d.add("REFERRAL LETTER\nDear Dr. "); d.pii(clin, "CLINICIAN")
            d.add(f",\nKindly see {self.r.choice(['Mr', 'Mrs', 'Ms'])} "); d.pii(name, "NAME", "honorific")
            d.add(", "); d.pii(str(age), "AGE"); d.add(" years old, ")
            d.add("registered as "); d.pii(mrn, "ID"); d.add(f", for evaluation of CKD. {neg[0]}\nContact: ")
            d.pii(mob, "PHONE", mob_noise); d.add(", e-mail ")
            email = f"{parts[0].lower()}.{parts[-1].lower()}{self.r.randint(1, 99)}@gmail.com"
            d.pii(email, "EMAIL"); d.add("\n")
            v, vn = self.variant(parts); d.pii(v, "NAME", vn); d.add(f" has consented to share records. {neg[1]}\n")
        else:  # unlabelled narrative: no field labels at all
            d.pii(name, "NAME", "unlabelled"); d.add(", a ")
            d.pii(str(age), "AGE"); d.add(f"-year-old from {city}, presented on ")
            d.pii(dt, "DATE", dt_noise); d.add(f" with fever. {neg[0]} Her husband ")
            d.pii(rel, "NAME", "unlabelled-relative"); d.add(" can be reached on ")
            d.pii(mob, "PHONE", mob_noise); d.add(f". {neg[1]} Lab accession {acc}.\n")
        return d

    def dataset(self, n: int = 300) -> list[Doc]:
        return [self.document(i) for i in range(n)]

    # --------------------------------------------------------------- blind set
    # Templates written AFTER the detector was tuned on the dev set and never tuned on.
    # Different labels, layouts and phrasing on purpose.

    def blind_document(self, i: int) -> Doc:
        style = self.r.choice(["lab_report", "prescription", "claim_form", "nursing_note"])
        parts, held = self.person()
        name = " ".join(parts)
        d = Doc(f"blind-{i:04d}", "blind:" + style, held_out_name=held)
        mob, mob_noise = self.fmt_mobile(self.mobile())
        aad, aad_noise = self.fmt_aadhaar(self.aadhaar())
        dt, dt_noise = self.date()
        addr, city, pin = self.address()
        age = self.r.randint(1, 95)
        mother_parts, _ = self.person()
        mother = f"{mother_parts[0]} {parts[-1]}"
        mrd = f"{self.r.randint(100000, 999999)}"
        neg = self.r.sample(HARD_NEGATIVES, 2)
        if style == "lab_report":
            d.add("PATHOLOGY REPORT\nPatient's name - "); d.pii(name, "NAME")
            d.add("\nAge : "); d.pii(f"{age} Yrs", "AGE"); d.add(f"   Sex : {self.r.choice('MF')}\nMRD No. : "); d.pii(mrd, "ID")
            d.add("\nCollected : "); d.pii(dt, "DATE", dt_noise)
            d.add(f"\nTest            Result      Unit\nHaemoglobin     {self.r.randint(9, 15)}.{self.r.randint(0, 9)}        g/dL\n")
            d.add(f"Remarks: {neg[0]}\nReported by Dr. "); d.pii(self.r.choice(CLINICIANS), "CLINICIAN"); d.add(", MD Pathology\n")
        elif style == "prescription":
            d.add("Rx\nName of patient: "); d.pii(name, "NAME"); d.add(" ("); d.pii(str(age), "AGE"); d.add(f"/{self.r.choice('MF')})\n")
            d.add("Contact No: "); d.pii(mob, "PHONE", mob_noise)
            d.add(f"\n1. Tab Paracetamol 650 mg TDS x 3 days\n2. {neg[0]}\nReview after 5 days.\n")
            v, vn = self.variant(parts); d.add("Pt. "); d.pii(v, "NAME", vn); d.add(" explained dosage.\n")
        elif style == "claim_form":
            d.add("AYUSHMAN BHARAT PM-JAY CLAIM FORM\nBeneficiary Name: "); d.pii(name, "NAME")
            d.add("\nMother's Name: "); d.pii(mother, "NAME", "relative")
            d.add("\nAadhaar No.: "); d.pii(aad, "ID", aad_noise)
            d.add("\nResidential address: "); d.pii(addr, "ADDRESS")
            d.add("\nDate of admission: "); d.pii(dt, "DATE", dt_noise)
            d.add(f"\nDiagnosis: {neg[1]}\nDeclaration signed by "); d.pii(name, "NAME", "repeat"); d.add(".\n")
        else:
            d.add("NURSING NOTE 22:00\n"); v, vn = self.variant(parts); d.pii(v, "NAME", vn)
            d.add(" in bed 7 is afebrile. Attendant (mother) "); d.pii(mother, "NAME", "unlabelled-relative")
            d.add(" informed on "); d.pii(mob, "PHONE", mob_noise); d.add(f". {neg[0]} Next dose due at 06:00.\n")
        return d

    def blind_dataset(self, n: int = 200) -> list[Doc]:
        return [self.blind_document(i) for i in range(n)]
