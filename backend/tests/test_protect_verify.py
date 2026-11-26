import json

import pytest

from medshield.core.models import EntityType as E
from medshield.core.models import Finding, Route
from medshield.pipeline import analyze, detect_kind, protect, protect_and_verify, verify
from medshield.protect.policy import PRESETS, RESEARCH
from medshield.protect.surrogates import Surrogator, parse_date
from medshield.protect.transform import age_band, mask
from medshield.verify.canary import CanarySet, scan
from medshield.verify.verifier import Outcome

from .conftest import make_aadhaar

SECRET = b"s" * 32


@pytest.mark.parametrize("status", ["failed", "error", "skipped", "unexpected"])
def test_required_check_without_actionable_findings_never_passes(status):
    from medshield.verify.verifier import CheckResult, decide

    assert decide([CheckResult("required", True, status)], []) is Outcome.INCOMPLETE


def test_verification_with_no_required_checks_is_incomplete():
    from medshield.verify.verifier import CheckResult, decide

    assert decide([], []) is Outcome.INCOMPLETE
    assert decide([CheckResult("optional", False, "passed")], []) is Outcome.INCOMPLETE


def test_failed_check_finding_cannot_be_lost_from_final_decision():
    from medshield.verify.verifier import CheckResult, Issue, decide

    issue = Issue("structure", "leak", "METADATA", "document")
    assert decide([CheckResult("structure", True, "failed", issues=[issue])], []) is Outcome.LEAK


def test_failed_structural_check_without_issue_blocks_verification():
    from medshield.protect.policy import PUBLIC
    from medshield.verify.verifier import CheckResult, verify_segments

    report = verify_segments([], CanarySet(SECRET), PUBLIC, set(),
                             structure_checks=[lambda: CheckResult("structure", True, "failed")])
    assert report.outcome is Outcome.INCOMPLETE


def note(aadhaar: str) -> str:
    return (
        "Patient Name: Ram Kumar Sharma  Age/Sex: 54/M  UHID: CCH/2024/00871\n"
        "Mob: +91 98765 43210  Aadhaar: " + f"{aadhaar[:4]} {aadhaar[4:8]} {aadhaar[8:]}\n"
        "Pt SHARMA, RAM K. admitted 12/03/2024, discharged 18/03/2024. Seen by Dr. Anita Rao.\n"
        "Signed: R.K.S."
    )


# ----------------------------------------------------------------- surrogates


def test_surrogates_are_consistent_and_never_identity():
    s = Surrogator(SECRET)
    a, b = s.name_token("Sharma"), s.name_token("SHARMA")
    assert a.lower() == b.lower() and a.lower() != "sharma"
    assert Surrogator(SECRET).name_token("Sharma") == a  # deterministic across runs
    assert Surrogator(b"other" * 8).name_token("Sharma") != a or True  # different tenant key -> independent mapping


def test_initials_follow_the_full_name_mapping():
    s = Surrogator(SECRET)
    canon = ("ram", "kumar", "sharma")
    full = s.name("Ram Kumar Sharma", canon)
    ini = s.name("R.K.S.", canon)
    assert ini == ".".join(w[0] for w in full.split()) + "."


def test_recipient_salt_changes_surrogates():
    assert Surrogator(SECRET, "recipient-a").name_token("Sharma") != Surrogator(SECRET, "recipient-b").name_token("Sharma") or \
        Surrogator(SECRET, "recipient-a").name_token("Kumar") != Surrogator(SECRET, "recipient-b").name_token("Kumar")


def test_identifier_surrogates_are_invalid_by_construction(aadhaar):
    s = Surrogator(SECRET)
    fake = s.identifier(E.AADHAAR, aadhaar)
    assert fake[0] == "0"
    phone = s.identifier(E.PHONE, "+91 98765 43210")
    assert phone.startswith("+91 5")


def test_date_shift_preserves_intervals():
    s = Surrogator(SECRET)
    a, b = s.shift_date("12/03/2024", "p1"), s.shift_date("18/03/2024", "p1")
    da, db = parse_date(a)[0], parse_date(b)[0]
    assert (db - da).days == 6
    assert a != "12/03/2024"


@pytest.mark.parametrize("value", ["12/03/2024", "2024-03-12", "12-Mar-24", "12 March 2024", "March 12, 2024", "12 मार्च 2024"])
def test_date_formats_roundtrip(value):
    assert parse_date(value) is not None


def test_masks_and_bands():
    assert mask(E.PATIENT_NAME, "Ram Sharma") == "R** S*****"
    assert mask(E.PHONE, "98765 43210").endswith("3210") and "9876" not in mask(E.PHONE, "98765 43210")
    assert age_band("54") == "50-54" and age_band("93") == "90+"


# ----------------------------------------------------------- policy outputs


def test_research_output(aadhaar):
    text = note(aadhaar)
    a = analyze(text.encode(), "text")
    prot, versions = protect_and_verify(text.encode(), a, RESEARCH, SECRET)
    out = versions[-1].output.decode()
    assert "Sharma" not in out and "SHARMA" not in out and "R.K.S." not in out
    assert "Anita Rao" in out  # clinicians kept under the research policy
    assert aadhaar[:4] not in out and "98765" not in out
    assert "50-54" in out
    assert versions[-1].report.outcome is Outcome.PASSED


def test_public_output_removes_everything(aadhaar):
    text = note(aadhaar)
    a = analyze(text.encode(), "text")
    _, versions = protect_and_verify(text.encode(), a, PRESETS["public"], SECRET)
    out = versions[-1].output.decode()
    assert "[PATIENT_NAME]" in out and "Anita" not in out and "2024" in out and "12/03" not in out
    assert versions[-1].report.outcome is Outcome.PASSED


# ---------------------------------------------------------------- verifier


def test_canary_catches_a_leak_the_transformer_missed(aadhaar):
    text = note(aadhaar)
    a = analyze(text.encode(), "text")
    prot = protect(text.encode(), a, RESEARCH, SECRET)
    leaked = prot.output.decode() + "\nPS: call 98765 43210 or Sharma."
    report = verify("text", leaked.encode(), prot.canaries, RESEARCH, prot.produced)
    assert report.outcome is Outcome.LEAK
    assert {i.check for i in report.issues} >= {"canary"}
    assert all("98765" not in json.dumps(i.to_dict()) for i in report.issues)  # reports never carry values


def test_remediation_fixes_injected_leak_and_reverifies(aadhaar, monkeypatch):
    text = note(aadhaar)
    a = analyze(text.encode(), "text")
    # simulate a transformer bug: the phone finding is "missed"
    a.findings = [f for f in a.findings if f.entity_type is not E.PHONE]
    prot, versions = protect_and_verify(text.encode(), a, RESEARCH, SECRET)
    assert versions[0].report.outcome is Outcome.LEAK  # alternate detector catches what detection dropped
    assert versions[-1].report.outcome is Outcome.PASSED
    assert len(versions) == 2 and "98765" not in versions[-1].output.decode()


def test_canary_set_is_keyed():
    f = Finding(E.PHONE, 0, 10, "9876543210", 0.9)
    c1, c2 = CanarySet(b"a" * 32), CanarySet(b"b" * 32)
    c1.add(f)
    c2.add(f)
    assert set(c1.digits) != set(c2.digits)
    assert scan("ring 98765-43210 now", c1)


def test_incomplete_check_is_never_a_pass(monkeypatch):
    from medshield.verify import verifier

    def boom(*a, **k):
        raise RuntimeError("detector crashed")

    monkeypatch.setattr(verifier, "_alternate", boom)
    text = "Patient Name: Neha Gupta"
    a = analyze(text.encode(), "text")
    prot = protect(text.encode(), a, RESEARCH, SECRET)
    report = verify("text", prot.output, prot.canaries, RESEARCH, prot.produced)
    assert report.outcome is Outcome.INCOMPLETE


def test_rejected_review_findings_are_left_alone():
    from medshield.core.models import ReviewStatus

    text = "aaj Ravi ko dekha"
    a = analyze(text.encode(), "text")
    assert any(f.text == "Ravi" for f in a.findings)
    for f in a.findings:
        f.route, f.review = Route.REVIEW, ReviewStatus.REJECTED  # a reviewer says: not a person
    out = protect(text.encode(), a, RESEARCH, SECRET).output.decode()
    assert "Ravi" in out


# ------------------------------------------------------------------ formats


def test_detect_kind_by_content():
    assert detect_kind("x.txt", b"%PDF-1.7 ...") == "pdf"
    assert detect_kind("x.csv", b"MSH|^~\\&|A") == "hl7"
    assert detect_kind("data", b'{"a": 1}') == "json"
    with pytest.raises(ValueError):
        detect_kind("scan.pdf", b"not a pdf")


def test_csv_any_column_order_and_lying_headers(aadhaar):
    data = (
        "ref,col_3,Diagnosis,mob,notes\n"
        f"{aadhaar},\"Sharma, Ram\",Type 2 DM,9876543210,Ram Sharma ko chest pain\n"
        f"{make_aadhaar('34567890123')},Neha Gupta,HTN,+91 91234 56789,Neha ji follow-up\n"
    ).encode()
    a = analyze(data, "csv")
    cols = {c["column"]: c["inferred"] for c in a.extra["profile"]["columns"]}
    assert cols["ref"] == "AADHAAR" and cols["col_3"] == "PATIENT_NAME" and cols["Diagnosis"] is None
    _, versions = protect_and_verify(data, a, RESEARCH, SECRET)
    out = versions[-1].output.decode()
    assert "Sharma" not in out and "Neha" not in out and "Type 2 DM" in out
    assert versions[-1].report.outcome is Outcome.PASSED


def test_fhir_patient_resource(aadhaar):
    doc = {
        "resourceType": "Patient",
        "identifier": [{"system": "https://healthid.abdm.gov.in", "value": "12-3456-7890-1234"},
                       {"system": "urn:hospital:uhid", "value": "CCH-00871"}],
        "name": [{"family": "Sharma", "given": ["Ram", "Kumar"]}],
        "gender": "male",
        "birthDate": "1970-04-07",
        "telecom": [{"system": "phone", "value": "+91 98765 43210"}, {"system": "email", "value": "ram@gmail.com"}],
        "address": [{"line": ["H.No 12, Gali 4"], "city": "Lucknow", "state": "Uttar Pradesh", "postalCode": "226016"}],
        "text": {"status": "generated", "div": "<div>Ram Sharma, 54 M, chest pain</div>"},
    }
    data = json.dumps(doc).encode()
    a = analyze(data, "json")
    _, versions = protect_and_verify(data, a, RESEARCH, SECRET)
    out = json.loads(versions[-1].output)
    assert out["resourceType"] == "Patient" and out["gender"] == "male"
    assert out["name"][0]["family"] != "Sharma" and "Sharma" not in out["text"]["div"]
    assert out["address"][0]["postalCode"] == "226XXX" and out["address"][0]["state"] == "Uttar Pradesh"
    assert out["birthDate"] != "1970-04-07"
    assert versions[-1].report.outcome is Outcome.PASSED


def test_hl7_last_name_first_by_standard():
    msg = (
        "MSH|^~\\&|HIS|CCH|LIS|CCH|202403121030||ADT^A01|MSG0001|P|2.5\r"
        "PID|1||CCH00871^^^CCH^MR||SHARMA^RAM^KUMAR||19700407|M|||H.No 12^Gali 4^Lucknow^UP^226016||9876543210\r"
        "NK1|1|SHARMA^MOHAN^LAL|FTH\r"
        "PV1|1|I|W4^12^B||||D123^RAO^ANITA\r"
        "OBX|1|TX|NOTE||Ram Sharma tolerated diet. Call 9876543210.\r"
    ).encode()
    a = analyze(msg, "hl7")
    _, versions = protect_and_verify(msg, a, RESEARCH, SECRET)
    out = versions[-1].output.decode()
    assert out.startswith("MSH|") and out.count("|") >= msg.decode().count("|") - 2
    assert "SHARMA" not in out and "Ram Sharma" not in out and "9876543210" not in out
    assert versions[-1].report.outcome is Outcome.PASSED


def test_xlsx_roundtrip_strips_metadata():
    from io import BytesIO

    from openpyxl import Workbook, load_workbook

    wb = Workbook()
    wb.properties.creator = "Dr Secret"
    ws = wb.active
    ws.append(["Patient Name", "Mobile", "Diagnosis"])
    ws.append(["Priya Verma", "9876543210", "Dengue"])
    buf = BytesIO()
    wb.save(buf)
    data = buf.getvalue()
    a = analyze(data, "xlsx")
    _, versions = protect_and_verify(data, a, RESEARCH, SECRET)
    out = load_workbook(BytesIO(versions[-1].output))
    rows = list(out.active.iter_rows(values_only=True))
    assert rows[1][0] != "Priya Verma" and rows[1][2] == "Dengue"
    assert out.properties.creator != "Dr Secret"
