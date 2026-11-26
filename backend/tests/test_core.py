from medshield.core.models import EntityType as E
from medshield.core.normalize import digit_view, normalize
from medshield.core.scripts import phonetic_key, script_of, to_latin
from medshield.core.validators import (
    indian_mobile,
    is_aadhaar,
    pan_holder_type,
    verhoeff_check_digit,
    verhoeff_valid,
)
from medshield.detection.engine import DetectionEngine
from medshield.detection.patterns import run_patterns

from .conftest import make_aadhaar


def types_of(text: str) -> dict[str, E]:
    return {f.text: f.entity_type for f in DetectionEngine().analyze_text(text)}


def test_lab_mrd_number_is_detected_without_flagging_measurements():
    findings = types_of("MRD No. : 123456\nHaemoglobin 12.5 g/dL")
    assert findings.get("123456") == E.MEDICAL_RECORD_NUMBER
    assert "12.5" not in findings


# ----------------------------------------------------------------- validators


def test_verhoeff_known_vectors():
    assert verhoeff_valid("2363")
    assert not verhoeff_valid("2364")
    assert verhoeff_check_digit("236") == "3"


def test_aadhaar_rules(aadhaar):
    assert is_aadhaar(aadhaar)
    assert not is_aadhaar("0" + aadhaar[1:])  # cannot start with 0
    bad = aadhaar[:-1] + str((int(aadhaar[-1]) + 1) % 10)
    assert not is_aadhaar(bad)


def test_pan_holder_type():
    assert pan_holder_type("ABCPS1234K") == "individual"
    assert pan_holder_type("ABCCS1234K") == "company"
    assert pan_holder_type("ABCXS1234K") is None


def test_indian_mobile_prefixes():
    assert indian_mobile("+91 98765 43210") == "9876543210"
    assert indian_mobile("09876543210") == "9876543210"
    assert indian_mobile("5876543210") is None


# -------------------------------------------------------------- normalisation


def test_normalize_keeps_offsets():
    src = "Mob: ９８७६५ 43210​"
    n = normalize(src)
    assert "98765" in n.text.replace("७", "7")
    i = n.text.index("43210")
    s, e = n.to_source(i, i + 5)
    assert src[s:e] == "43210"


def test_devanagari_digits_become_ascii():
    assert normalize("मोबाइल ९८७६५४३२१०").text.endswith("9876543210")


def test_digit_view_repairs_ocr_only_in_numbers():
    assert digit_view("Sharma 98765 4321O") == "Sharma 98765 43210"
    assert digit_view("Solo") == "Solo"


# ------------------------------------------------------------------- patterns


def test_aadhaar_split_across_lines(aadhaar):
    text = f"Aadhaar: {aadhaar[:4]} {aadhaar[4:8]}\n{aadhaar[8:]}"
    got = types_of(text)
    assert E.AADHAAR in got.values()


def test_random_12_digits_not_aadhaar(aadhaar):
    bad = aadhaar[:-1] + str((int(aadhaar[-1]) + 3) % 10)
    assert not any(c.entity_type is E.AADHAAR for c in run_patterns(f"Lab accession {bad}", f"Lab accession {bad}"))


def test_masked_aadhaar():
    assert E.AADHAAR_MASKED in types_of("UID XXXX XXXX 4321").values()


def test_phone_variants():
    for p in ["+91 98765 43210", "098765-43210", "98 7654 3210", "9876543210", "+91-98765-4321O"]:
        assert E.PHONE in types_of(f"Contact {p} today").values(), p


def test_abha_and_abha_address():
    got = types_of("ABHA 12-3456-7890-1234, ABHA address ramsharma54@abdm")
    assert E.ABHA_NUMBER in got.values()
    assert got["ramsharma54@abdm"] is E.ABHA_ADDRESS


def test_ids_catalogue():
    text = (
        "PAN ABCPS1234K. EPIC: ABC1234567. DL: MH12 2015 0012345. Passport No: K1234567. "
        "Car DL3CAB1234. IFSC SBIN0001234. UPI ram@okaxis. A/c No: 123456789012. IP 10.12.4.200."
    )
    got = set(types_of(text).values())
    for t in [E.PAN, E.VOTER_ID, E.DRIVING_LICENCE, E.PASSPORT, E.VEHICLE_REG, E.IFSC, E.UPI_ID, E.BANK_ACCOUNT, E.IP_ADDRESS]:
        assert t in got, t


def test_medical_identifiers():
    got = types_of("UHID: CCH/2024/00871  IPD No. 55231  TPA ID: MDI88231  Bed No 12  NMC Reg No 45821")
    vals = set(got.values())
    assert {E.MEDICAL_RECORD_NUMBER, E.INSURANCE_ID, E.BED_WARD, E.CLINICIAN_ID} <= vals


def test_dates_and_dob():
    got = types_of("DOB: 04/07/1969. Admitted 12-Mar-24, discharged March 18, 2024. दिनांक 5 जनवरी 2024")
    assert got["04/07/1969"] is E.DATE_OF_BIRTH
    assert sum(v is E.DATE for v in got.values()) >= 3


def test_age_formats():
    got = types_of("54/M, Age: 92 yrs, उम्र 45 वर्ष")
    assert list(got.values()).count(E.AGE) == 3


def test_pin_requires_context():
    assert E.PIN_CODE in types_of("Sector 15, Noida, PIN 201301").values() or E.ADDRESS in types_of("Sector 15, Noida, PIN 201301").values()
    assert E.PIN_CODE not in types_of("Platelets 201301 per microlitre").values()


# ------------------------------------------------------------------ scripts


def test_script_and_transliteration():
    assert script_of("शर्मा") == "Devanagari"
    assert script_of("শর্মা") == "Bengali"
    assert to_latin("राम") == "rama"


def test_phonetic_equivalence():
    for a, b in [("Laxmi", "Lakshmi"), ("Srinivas", "Shrinivas"), ("Mohammed", "Muhammad"), ("शर्मा", "Sharma")]:
        assert phonetic_key(a) == phonetic_key(b), (a, b)


def test_aadhaar_helper_is_valid():
    assert is_aadhaar(make_aadhaar("98765432101"))
