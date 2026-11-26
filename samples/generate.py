"""Generate MedSecure's synthetic demo files.

Every person, number and address here is fictional. Aadhaar-format values are
built with a valid Verhoeff check digit purely so that the validator can be
demonstrated; they are not real identities.

    python samples/generate.py
"""

from __future__ import annotations

import io
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "backend"))

import pymupdf  # noqa: E402
import segno  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402

from medshield.core.validators import verhoeff_check_digit  # noqa: E402

FONT = ROOT / "fonts" / "Kalam-Regular.ttf"
OUT = ROOT
random.seed(7)


def aadhaar(stem: str) -> str:
    return stem + verhoeff_check_digit(stem)


A1 = aadhaar("23456789012")
A2 = aadhaar("34567890123")
A3 = aadhaar("45678901234")

NOTE = f"""CITY CARE HOSPITAL, LUCKNOW                     Dept. of Cardiology
DISCHARGE SUMMARY

Patient Name: Ram Kumar Sharma        Age/Sex: 54/M        UHID: CCH/2024/00871
S/o Late Shri Mohan Lal Sharma
Address: H.No 12, Gali No 4, Indira Nagar, Lucknow - 226016
Mob: +91 98765 4321O     Aadhaar: {A1[:4]} {A1[4:8]}
{A1[8:]}
ABHA: 12-3456-7890-1234      ABHA address: ramsharma54@abdm
Insurance: PM-JAY ID PMJ88231904

DOA: 12/03/2024      DOD: 18-Mar-24      Bed No 14, Ward 4B

Pt SHARMA, RAM K. admitted with retrosternal chest pain x 2 hrs. Known case of
Type 2 DM and HTN. ECG: ST elevation V1-V4. Not a case of Parkinson disease.
राम शर्मा जी को ECG के लिए भेजा गया। बेटा: Rohit (9812345670) attendant hai.
Thrombolysed; LVEF 45%. Seen by Dr. Anita Rao (Cardiology), MCI Reg No 45821.

Mr Sharma advised Tab Ecosprin 75 mg OD, Tab Atorvastatin 40 mg HS.
Follow up in OPD after 1 week with Dr. Rao. Email reports to ram.sharma54@gmail.com
PAN (for TPA claim): ABCPS1234K

Signed: R.K.S. (patient)      Discharging resident: Dr. Vikram Mehta
"""

CSV = f"""col_3,ref,naam_pita,Diagnosis,mob,dt,remarks
"Sharma, Ram",{A1},Mohan Lal,Type 2 DM,9876543210,12/03/2024,Ram Sharma ko chest pain tha
Neha Gupta,{A2},Suresh Gupta,HTN,+91 91234 56789,2024-04-02,Neha ji follow-up after 2 weeks
"VERMA PRIYA",{A3},Late Shri Ashok Verma,Dengue,098765-12340,05-Apr-24,"Priya ko platelet 45,000; mother attendant"
Mohammed Irfan,XXXX XXXX 4321,Abdul Irfan,Asthma,9988776655,7 April 2024,Irfan bhai inhaler technique explained
"""

FHIR = {
    "resourceType": "Bundle",
    "type": "collection",
    "entry": [
        {"resource": {
            "resourceType": "Patient",
            "identifier": [
                {"system": "https://healthid.abdm.gov.in", "value": "91-2345-6789-0123"},
                {"system": "urn:cch:uhid", "value": "CCH-2024-00871"},
            ],
            "name": [{"use": "official", "family": "Sharma", "given": ["Ram", "Kumar"]}],
            "gender": "male",
            "birthDate": "1970-04-07",
            "telecom": [{"system": "phone", "value": "+91 98765 43210"},
                        {"system": "email", "value": "ram.sharma54@gmail.com"}],
            "address": [{"line": ["H.No 12, Gali No 4, Indira Nagar"], "city": "Lucknow", "district": "Lucknow",
                         "state": "Uttar Pradesh", "postalCode": "226016", "country": "IN"}],
            "contact": [{"relationship": [{"text": "son"}], "name": {"family": "Sharma", "given": ["Rohit"]},
                         "telecom": [{"system": "phone", "value": "9812345670"}]}],
        }},
        {"resource": {
            "resourceType": "Observation",
            "status": "final",
            "code": {"text": "Troponin I"},
            "valueString": "2.4 ng/mL (high). Informed Ram ji and son Rohit on 12/03/2024.",
            "effectiveDateTime": "2024-03-12T10:30:00+05:30",
        }},
    ],
}

HL7 = (
    "MSH|^~\\&|CCH-HIS|CITYCARE|LIS|CITYCARE|202403121030||ADT^A01|MSG000871|P|2.5\r"
    "EVN|A01|202403121030\r"
    f"PID|1||CCH00871^^^CCH^MR~{A1}^^^UIDAI^NI||SHARMA^RAM^KUMAR||19700407|M|||H.No 12^Gali No 4, Indira Nagar^Lucknow^UP^226016||9876543210|||||ACC-77812\r"
    "NK1|1|SHARMA^ROHIT|SON|Same as patient|9812345670\r"
    "PV1|1|I|W4B^14^B|||||D45821^RAO^ANITA^^^DR|||CAR\r"
    "OBX|1|TX|NOTE^Clinical note||Ram Sharma tolerated diet. Son Rohit informed on 9812345670.||||||F\r"
)


def write_text_samples() -> None:
    (OUT / "discharge_summary.txt").write_text(NOTE, encoding="utf-8")
    (OUT / "registry_messy.csv").write_text(CSV, encoding="utf-8")
    (OUT / "patient_bundle.fhir.json").write_text(json.dumps(FHIR, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT / "adt_admission.hl7").write_bytes(HL7.encode())


def qr_png(payload: str, scale: int = 4) -> bytes:
    buf = io.BytesIO()
    segno.make(payload, error="m").save(buf, kind="png", scale=scale, border=2)
    return buf.getvalue()


def write_pdf() -> None:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_font(fontname="kalam", fontfile=str(FONT))
    y = 60
    for line in NOTE.splitlines():
        if any("ऀ" <= c <= "ॿ" for c in line):
            page.insert_text((48, y), line, fontname="kalam", fontsize=9.5)
        else:
            page.insert_text((48, y), line, fontname="helv", fontsize=8.6)
        y += 15
    # wristband QR code carrying the patient's identity (never fetched, decoded locally)
    page.insert_image(pymupdf.Rect(470, 70, 545, 145), stream=qr_png("UHID:CCH/2024/00871;NAME:Ram Kumar Sharma;MOB:9876543210"))
    page.insert_text((470, 156), "Wristband", fontname="helv", fontsize=7)
    doc.set_metadata({"author": "Dr Anita Rao", "title": "Discharge - Ram Kumar Sharma", "subject": "UHID CCH/2024/00871",
                      "creator": "CityCare HIS"})
    doc.embfile_add("lab_report.txt", b"Patient Ram Kumar Sharma, Troponin I 2.4", filename="lab_report.txt")
    page.add_text_annot((540, 40), "Reviewed for Ram Kumar Sharma")
    doc.save(OUT / "discharge_summary.pdf", garbage=3, deflate=True)
    doc.close()


def write_fake_redaction_pdf() -> None:
    """The classic failure: a black box drawn *over* text that is still there."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=420)
    lines = [
        "CITY CARE HOSPITAL - REFERRAL LETTER (\"redacted\" by drawing black boxes)",
        "",
        "Patient Name: Neha Gupta      Age/Sex: 34/F      UHID: CCH/2024/01102",
        "Mobile: 9123456789      Address: Flat 3B, Sector 15, Noida - 201301",
        "Referred to: Dr. Arvind Menon, Nephrology, for evaluation of CKD stage 3.",
        "Neha ji has been informed. Ms Gupta consents to share records.",
    ]
    y = 60
    for line in lines:
        page.insert_text((40, y), line, fontname="helv", fontsize=10)
        y += 20
    shape = page.new_shape()
    for rect in [(112, 88, 182, 104), (360, 88, 450, 104), (80, 108, 150, 124), (238, 108, 470, 124)]:
        shape.draw_rect(pymupdf.Rect(*rect))
    shape.finish(color=(0, 0, 0), fill=(0, 0, 0))
    shape.commit()
    doc.save(OUT / "fake_redaction.pdf")
    doc.close()


def handwriting_form() -> Image.Image:
    W, H = 1240, 1100
    img = Image.new("RGB", (W, H), (250, 249, 244))
    d = ImageDraw.Draw(img)
    try:
        printed = ImageFont.truetype("LiberationSans-Bold.ttf", 30)
        small = ImageFont.truetype("LiberationSans-Regular.ttf", 24)
    except OSError:
        printed = small = ImageFont.load_default()
    hand = ImageFont.truetype(str(FONT), 38)
    d.text((60, 40), "CITY CARE HOSPITAL - OPD REGISTRATION FORM", font=printed, fill=(20, 20, 20))
    d.text((60, 85), "Please fill in capital letters", font=small, fill=(90, 90, 90))
    fields = [
        ("Name:", "Priya Verma"),
        ("Father:", "Ashok Verma"),
        ("Age:", "29   Sex: F"),
        ("Mobile:", "98111 22334"),
        ("Address:", "House 45, Shastri Nagar, Kanpur"),
        ("Complaint:", "fever 3 days, body ache"),
        ("Signature:", "P. Verma"),
    ]
    y = 170
    for label, value in fields:
        d.text((60, y), label, font=printed, fill=(20, 20, 20))
        d.line((250, y + 40, W - 80, y + 40), fill=(150, 150, 150), width=2)
        jitter = random.randint(-4, 4)
        d.text((265, y - 6 + jitter), value, font=hand, fill=(18, 42, 120))
        y += 95
    # an un-labelled scribble in the margin: must go to a reviewer, not pass silently
    d.text((820, 905), "ref by Dr. Sinha", font=ImageFont.truetype(str(FONT), 30), fill=(18, 42, 120))
    img = img.rotate(0.6, resample=Image.BICUBIC, fillcolor=(250, 249, 244))
    return img.filter(ImageFilter.GaussianBlur(0.4))


def write_handwriting() -> None:
    img = handwriting_form()
    img.save(OUT / "handwritten_form.png")
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=528)
    page.insert_image(page.rect, stream=buf.getvalue())
    doc.save(OUT / "handwritten_form_scan.pdf")
    doc.close()


if __name__ == "__main__":
    write_text_samples()
    write_pdf()
    write_fake_redaction_pdf()
    write_handwriting()
    for p in sorted(OUT.iterdir()):
        if p.is_file() and p.suffix not in (".py", ".md"):
            print(f"{p.name:32} {p.stat().st_size:>8} bytes")
