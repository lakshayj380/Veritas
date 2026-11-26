"""Multilingual field-label dictionary for structured inputs.

Maps a column header, JSON key or form label to the entity type its values
carry. Matching is done on a compact key so ``Pt_Name``, ``pt name``,
``PATIENT-NAME`` and ``नाम`` all resolve.
"""

from __future__ import annotations

import re

from ..core.models import EntityType as E

_FIELDS: list[tuple[E, tuple[str, ...]]] = [
    (E.RELATIVE_NAME, ("fathername", "fathersname", "father", "mothername", "mothersname", "mother", "husbandname",
                       "husband", "spouse", "spousename", "guardian", "guardianname", "nextofkin", "nok", "attendant",
                       "attendantname", "emergencycontactname", "relativename", "so", "do", "wo", "co", "pita", "pitakanaam",
                       "pitapatikanaam", "patikanaam", "pitanaam", "naampita",
                       "पिता", "पिताकानाम", "पति", "पतिकानाम", "माता", "अभिभावक")),
    (E.CLINICIAN_NAME, ("doctor", "doctorname", "consultant", "treatingdoctor", "physician", "refby", "referredby",
                        "attendingphysician", "surgeon", "डॉक्टर")),
    (E.PATIENT_NAME, ("name", "patientname", "ptname", "patient", "fullname", "firstname", "lastname", "surname",
                      "givenname", "familyname", "middlename", "naam", "patientnaam", "नाम", "मरीज़", "मरीज", "मरीजकानाम",
                      "रोगी", "रोगीकानाम", "beneficiaryname", "insuredname")),
    (E.PHONE, ("phone", "mobile", "mob", "mobileno", "phoneno", "contact", "contactno", "contactnumber", "telephone",
               "tel", "cell", "whatsapp", "emergencycontact", "मोबाइल", "फोन")),
    (E.EMAIL, ("email", "emailid", "mail", "emailaddress")),
    (E.ADDRESS, ("address", "addr", "residentialaddress", "permanentaddress", "homeaddress", "street", "locality",
                 "village", "villagename", "gaon", "gaav", "gram", "gramname", "pata", "पता", "निवास")),
    (E.PIN_CODE, ("pin", "pincode", "postalcode", "zip", "zipcode", "पिन", "पिनकोड")),
    (E.AADHAAR, ("aadhaar", "aadhar", "aadhaarno", "aadhaarnumber", "uid", "uidai", "आधार")),
    (E.PAN, ("pan", "panno", "pannumber", "pancard")),
    (E.ABHA_NUMBER, ("abha", "abhano", "abhanumber", "healthid", "abhaid")),
    (E.ABHA_ADDRESS, ("abhaaddress", "phraddress")),
    (E.DATE_OF_BIRTH, ("dob", "dateofbirth", "birthdate", "जन्मतिथि")),
    (E.AGE, ("age", "ageyears", "उम्र", "आयु")),
    (E.MEDICAL_RECORD_NUMBER, ("uhid", "mrn", "mrno", "patientid", "ipno", "ipdno", "opdno", "crno", "regno",
                               "registrationno", "hospitalno", "caseno", "labid", "sampleid", "admissionno")),
    (E.INSURANCE_ID, ("policyno", "policynumber", "claimno", "tpaid", "pmjayid", "memberid", "insuranceid", "cghsno")),
    (E.VOTER_ID, ("voterid", "epic", "epicno")),
    (E.PASSPORT, ("passport", "passportno")),
    (E.BANK_ACCOUNT, ("accountno", "bankaccount", "acno")),
]

_KEYS: dict[str, E] = {}
for etype, keys in _FIELDS:
    for k in keys:
        _KEYS.setdefault(k, etype)

#: Fields that are clinical, never identifying on their own.
CLINICAL_FIELDS = {"diagnosis", "dx", "complaint", "complaints", "medication", "medications", "drug", "dose",
                   "treatment", "procedure", "result", "value", "unit", "units", "test", "testname", "remarks",
                   "notes", "status", "gender", "sex", "bloodgroup", "ward", "department", "dept", "hospital"}


def compact_key(label: str) -> str:
    label = re.sub(r"\[\d+\]", "", label)
    tail = re.split(r"[./]", label)[-1]
    return re.sub(r"[^a-z0-9ऀ-ൿ]", "", tail.lower())


def field_type(label: str | None) -> E | None:
    if not label:
        return None
    key = compact_key(label)
    if key in _KEYS:
        return _KEYS[key]
    # partial: "patient_mobile_number" -> PHONE
    for k, etype in sorted(_KEYS.items(), key=lambda kv: -len(kv[0])):
        if len(k) >= 4 and k in key:
            return etype
    return None


def is_clinical_field(label: str | None) -> bool:
    return bool(label) and compact_key(label) in CLINICAL_FIELDS
