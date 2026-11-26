from medshield.core.linkage import patient_pseudonym, IdentityEvidence, cluster_validated_aadhaar
from medshield.core.validators import verhoeff_check_digit
from medshield.core.models import EntityType, Finding, Segment
from medshield.competition import _link_csv
from medshield.formats.base import Parsed
from medshield.pipeline import Analysis, protect
from medshield.protect.policy import RESEARCH
from types import SimpleNamespace
from datetime import datetime
import csv
import io
import re


def _identifier(stem):
    return stem + verhoeff_check_digit(stem)


def test_global_aadhaar_block_requires_pairwise_compatible_evidence():
    identifier = _identifier("23456789012")
    records = [IdentityEvidence(identifier, "1980-02-03", name) for name in
               ("Anjali Sharma", "Anjaly Sharma", "Anjali Sharma", "Anjali Sharma")]
    ids = cluster_validated_aadhaar(records, b"key")
    assert ids[0] and len(set(ids)) == 1
    assert cluster_validated_aadhaar(list(reversed(records)), b"key") == list(reversed(ids))
    assert cluster_validated_aadhaar(records, b"different") != ids
    assert cluster_validated_aadhaar(records + [IdentityEvidence(identifier, "1981-02-03", "Anjali Sharma")], b"key") == [None] * 5
    assert cluster_validated_aadhaar(records + [IdentityEvidence(identifier, "1980-02-03", "Naveen Singh")], b"key") == [None] * 5
    assert cluster_validated_aadhaar(records[:1], b"key") == [None]


def test_corroborated_identity_is_deterministic_and_secret_scoped():
    identifier = _identifier("23456789012")
    values = [patient_pseudonym(b"key-a", identifier, "1980-02-03", "Asha Rao") for _ in range(4)]
    assert values[0] and len(set(values)) == 1
    assert patient_pseudonym(b"key-b", identifier, "1980-02-03", "Asha Rao") != values[0]
    assert patient_pseudonym(b"key-a", identifier, "1981-02-03", "Asha Rao") != values[0]
    assert patient_pseudonym(b"key-a", identifier, "1980-02-03", "Asha Sen") != values[0]


def test_incomplete_or_ambiguous_identity_is_not_linked():
    identifier = _identifier("23456789012")
    assert patient_pseudonym(b"key", identifier, "03/02/1980", "Asha Rao") is None
    assert patient_pseudonym(b"key", identifier, "1980-02-03", "Asha") is None
    assert patient_pseudonym(b"key", "123", "1980-02-03", "Asha Rao") is None
    assert patient_pseudonym(b"key", identifier, "", "Asha Rao", "+91 98765 43210")
    assert patient_pseudonym(b"key", identifier, "", "Asha Rao", "123") is None
    assert patient_pseudonym(b"key", identifier, "bad date", "Asha Rao", "+91 98765 43210") is None


def test_pseudonym_is_embedded_in_each_protected_record():
    identifier = _identifier("23456789012")
    record = [Segment("r1.c1", identifier, label="aadhaar"),
              Segment("r1.c2", "1980-02-03", label="dob"),
              Segment("r1.c3", "Asha Rao", label="patient_name")]
    analysis = SimpleNamespace(parsed=SimpleNamespace(records=[record]))
    ids = []
    for _ in range(4):
        output, linked = _link_csv(b"aadhaar,dob,patient_name\n[ID],[DOB],[NAME]\n", analysis, ".csv", b"key")
        ids.append(linked[0])
        assert list(csv.reader(io.StringIO(output.decode("utf-8"))))[1][0] == linked[0]
        assert identifier.encode() not in output
    assert ids[0] is not None and len(set(ids)) == 1


def test_explicit_identifier_columns_are_redacted_even_without_a_link():
    record = [Segment("r1.c1", "fictional-id-42", label="uhid"),
              Segment("r1.c2", "Asha Rao", label="patient_name"),
              Segment("r1.c3", "Ramipril 5 mg", label="treatment")]
    analysis = SimpleNamespace(parsed=SimpleNamespace(records=[record]))
    output, linked = _link_csv(b"uhid,patient_name,treatment\nfictional-id-42,Asha Rao,Ramipril 5 mg\n", analysis, ".csv", b"key")
    row = list(csv.reader(io.StringIO(output.decode("utf-8"))))[1]
    assert linked == [None]
    assert row == ["[MEDICAL_RECORD_NUMBER]", "[PATIENT_NAME]", "Ramipril 5 mg"]


def test_additional_explicit_identifiers_are_redacted():
    record = [Segment("r1.c1", "ABC1234567", label="voterid"),
              Segment("r1.c2", "K1234567", label="passport"),
              Segment("r1.c3", "543219876543", label="bankaccount"),
              Segment("r1.c4", "Ramipril 5 mg", label="treatment")]
    analysis = SimpleNamespace(parsed=SimpleNamespace(records=[record]))
    output, linked = _link_csv(b"voterid,passport,bankaccount,treatment\nABC1234567,K1234567,543219876543,Ramipril 5 mg\n", analysis, ".csv", b"key")
    row = list(csv.reader(io.StringIO(output.decode("utf-8"))))[1]
    assert linked == [None]
    assert row == ["[VOTER_ID]", "[PASSPORT]", "[BANK_ACCOUNT]", "Ramipril 5 mg"]


def test_linked_record_key_preserves_dates_across_hospitals():
    shifted = []
    for mrn in ("HOSP-A-417", "HOSP-B-982", "HOSP-C-731", "HOSP-D-643"):
        source = f"MRN: {mrn}; admitted 12/03/2024; discharged 18/03/2024"
        findings = []
        for kind, value in ((EntityType.MEDICAL_RECORD_NUMBER, mrn), (EntityType.DATE, "12/03/2024"), (EntityType.DATE, "18/03/2024")):
            start = source.index(value)
            findings.append(Finding(kind, start, start + len(value), value, 0.99, segment="body"))
        analysis = Analysis("text", Parsed([[Segment("body", source)]]), findings)
        output = protect(source.encode(), analysis, RESEARCH, b"key", patient_keys=["PSN-TEST"]).output.decode()
        dates = re.findall(r"\d{2}/\d{2}/\d{4}", output)
        assert len(dates) == 2
        assert (datetime.strptime(dates[1], "%d/%m/%Y") - datetime.strptime(dates[0], "%d/%m/%Y")).days == 6
        shifted.append(dates)
    assert all(dates == shifted[0] for dates in shifted)
