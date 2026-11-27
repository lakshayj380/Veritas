"""Regression checks for the experimental offline competition adapter."""
import json
import base64
import os
import subprocess
import sys
from pathlib import Path

from medshield.competition import _json_locations, _redact_text_context, _same_json_structure, main
from medshield.core.models import EntityType
from medshield.detection.fields import field_type
from medshield.detection.engine import DetectionEngine, EngineConfig
from medshield.core.validators import verhoeff_check_digit
import pytest


def test_offline_adapter_reports_and_quarantines_unsupported(tmp_path, monkeypatch):
    monkeypatch.setenv("RAKSHA_SECRET", "synthetic-test-secret")
    source = tmp_path / "input"
    source.mkdir()
    (source / "note.txt").write_text("Treatment: Ramipril 5 mg. BP 150/90.", encoding="utf-8")
    (source / "unknown.xml").write_text("<private>synthetic</private>", encoding="utf-8")
    output = tmp_path / "output"
    assert main(["--input", str(source), "--output", str(output)]) == 0
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert report["counts"]["files_total"] == 2
    assert report["counts"]["files_quarantined"] >= 1
    assert report["counts"]["files_sanitized"] == 1
    assert "Ramipril 5 mg" in (output / "sanitized" / "note.txt").read_text(encoding="utf-8")
    assert "BP 150/90" in (output / "sanitized" / "note.txt").read_text(encoding="utf-8")
    assert any(e["reason"] == "unsupported_or_unverified_format" for e in report["files"] if e["status"] == "quarantined")
    assert not (output / "sanitized" / "unknown.xml").exists()
    assert "synthetic-test-secret" not in (output / "report.json").read_text(encoding="utf-8")


def test_missing_secret_and_nested_output_are_rejected(tmp_path, monkeypatch):
    source = tmp_path / "input"
    source.mkdir()
    monkeypatch.delenv("RAKSHA_SECRET", raising=False)
    assert main(["--input", str(source), "--output", str(tmp_path / "output")]) == 2
    monkeypatch.setenv("RAKSHA_SECRET", "synthetic-test-secret")
    assert main(["--input", str(source), "--output", str(source / "output")]) == 2


def test_explicit_chat_and_identity_labels_without_removing_doses():
    text = "08:45 - Anjali Verma (relative): Ramipril 5 mg\nMRN: QX-1842\nDOB: 1980-01-03\nBP 150/90"
    output, counts = _redact_text_context(text)
    assert "Anjali Verma" not in output and "QX-1842" not in output and "1980-01-03" not in output
    assert "Ramipril 5 mg" in output and "BP 150/90" in output
    assert counts["PATIENT_NAME"] == counts["MEDICAL_RECORD_NUMBER"] == counts["DATE_OF_BIRTH"] == 1
    assert field_type("gaon") is EntityType.ADDRESS
    assert field_type("Pita/Pati ka Naam") is EntityType.RELATIVE_NAME


def test_hindi_registration_label_is_protected():
    text = "पंजीकरण सं.: ZX-2020   आईपीडी सं.: AB-4762   BP 150/90"
    output, counts = _redact_text_context(text)
    assert "ZX-2020" not in output and "AB-4762" not in output
    assert "BP 150/90" in output
    assert counts["MEDICAL_RECORD_NUMBER"] == 2


def test_json_locations_structure_and_unsafe_surfaces():
    engine = DetectionEngine(EngineConfig(use_ner=False))
    data, locations = _json_locations('{"visits":[{"diagnosis":"asthma"},{"diagnosis":"fever"}]}', engine)
    assert locations == ["/visits/0", "/visits/1"]
    assert _same_json_structure(data, {"visits": [{"diagnosis": "changed"}, {"diagnosis": "changed"}]})
    assert not _same_json_structure(data, {"visits": [{"diagnosis": 1}, {"diagnosis": "changed"}]})
    fhir_data, fhir_locs = _json_locations('{"resourceType":"Bundle","entry":[{"resource":{"resourceType":"Patient","id":"P1"}}]}', engine)
    assert fhir_locs == ["/entry/0"]
    pat_data, pat_locs = _json_locations('{"patient":{"id":"example"}}', engine)
    assert pat_locs == ["doc"]
    for unsafe in ('{"amount":NaN}', '{"attachment":"QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVo="}',
                   '{"9876543210": "leak"}'):
        with pytest.raises(ValueError):
            _json_locations(unsafe, engine)


def test_four_hospital_csvs_keep_a_shared_patient_id(tmp_path, monkeypatch):
    monkeypatch.setenv("RAKSHA_SECRET", "synthetic-test-secret")
    source = tmp_path / "input"
    source.mkdir()
    stem = "23456789012"
    identifier = stem + verhoeff_check_digit(stem)
    for hospital in range(4):
        (source / f"hospital-{hospital}.csv").write_text(
            "patient_name,dob,aadhaar,treatment\n"
            f"Asha Rao,1980-02-03,{identifier},Ramipril 5 mg\n", encoding="utf-8")
    other_stem = "34567890123"
    other_identifier = other_stem + verhoeff_check_digit(other_stem)
    (source / "hospital-4.csv").write_text(
        "patient_name,dob,aadhaar,treatment\n"
        f"Asha Rao,1980-02-03,{other_identifier},Ramipril 5 mg\n", encoding="utf-8")
    output = tmp_path / "output"
    assert main(["--input", str(source), "--output", str(output)]) == 0
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert report["counts"]["files_sanitized"] == 5
    records = [json.loads(line) for line in (output / "records.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(records) == 5 and records[0]["patient"]
    assert len({record["patient"] for record in records[:4]}) == 1
    assert records[4]["patient"] != records[0]["patient"]
    for record in records:
        text = (output / record["file"]).read_text(encoding="utf-8")
        assert record["patient"] in text and identifier not in text and other_identifier not in text and "Ramipril 5 mg" in text


def test_global_linkage_is_embedded_across_csv_files(tmp_path, monkeypatch):
    monkeypatch.setenv("RAKSHA_SECRET", "synthetic-test-secret")
    source = tmp_path / "input"
    source.mkdir()
    stem = "23456789012"
    identifier = stem + verhoeff_check_digit(stem)
    for index, name in enumerate(("Anjali Sharma", "Anjaly Sharma")):
        (source / f"hospital-{index}.csv").write_text(
            "patient_name,dob,aadhaar,treatment\n"
            f"{name},1980-02-03,{identifier},Ramipril 5 mg\n", encoding="utf-8")
    output = tmp_path / "output"
    assert main(["--input", str(source), "--output", str(output)]) == 0
    records = [json.loads(line) for line in (output / "records.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(records) == 2 and records[0]['patient'] == records[1]['patient'] and records[0]['patient']
    for record in records:
        assert record['loc'] == 'row:0'
        assert record['patient'] in (output / record['file']).read_text(encoding='utf-8')


def test_conflicting_global_identity_block_does_not_fall_back_to_legacy_links(tmp_path, monkeypatch):
    monkeypatch.setenv("RAKSHA_SECRET", "synthetic-test-secret")
    source = tmp_path / "input"
    source.mkdir()
    stem = "23456789012"
    identifier = stem + verhoeff_check_digit(stem)
    for index, dob in enumerate(("1980-02-03", "1980-02-03", "1981-02-03")):
        (source / f"hospital-{index}.csv").write_text(
            "patient_name,dob,aadhaar,treatment\n"
            f"Anjali Sharma,{dob},{identifier},Ramipril 5 mg\n", encoding="utf-8")
    output = tmp_path / "output"
    assert main(["--input", str(source), "--output", str(output)]) == 0
    records = [json.loads(line) for line in (output / "records.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(records) == 3 and all(record['patient'] is None for record in records)


def test_cli_avoids_python_network_and_transformer_imports(tmp_path):
    source = tmp_path / "input"
    source.mkdir()
    (source / "note.txt").write_text("Treatment: Ramipril 5 mg.", encoding="utf-8")
    output = tmp_path / "output"
    backend = Path(__file__).resolve().parents[1]
    code = """
import socket, sys
calls = []
def deny(*args, **kwargs):
    calls.append(True)
    raise RuntimeError('network disabled')
socket.socket.connect = deny
socket.socket.connect_ex = deny
socket.create_connection = deny
socket.getaddrinfo = deny
sys.path.insert(0, sys.argv[1])
from medshield.competition import main
result = main(['--input', sys.argv[2], '--output', sys.argv[3]])
assert not calls
assert not any(name == 'torch' or name.startswith('transformers') or name == 'medshield.formats.trocr' for name in sys.modules)
raise SystemExit(result)
"""
    result = subprocess.run([sys.executable, "-c", code, str(backend), str(source), str(output)],
                            env={**os.environ, "RAKSHA_SECRET": "synthetic-test-secret"}, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")


@pytest.mark.parametrize("extension,content", [
    ("txt", "Attachment: {payload}"),
    ("csv", "note\n{payload}\n"),
    ("json", '{{"note":"{payload}"}}'),
])
def test_encoded_attachments_are_quarantined_in_all_formats(tmp_path, monkeypatch, extension, content):
    monkeypatch.setenv("RAKSHA_SECRET", "synthetic-test-secret")
    source = tmp_path / "input"
    source.mkdir()
    canary = "Private synthetic identity ZXQ-693825"
    payload = base64.b64encode(canary.encode()).decode()
    (source / f"record.{extension}").write_text(content.format(payload=payload), encoding="utf-8")
    output = tmp_path / "output"
    assert main(["--input", str(source), "--output", str(output)]) == 0
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert report["files"][0]["reason"] == "unverified_attachment"
    assert not list((output / "sanitized").rglob("*.*"))
    assert payload not in (output / "report.json").read_text(encoding="utf-8")


def test_surviving_explicit_identity_fails_closed():
    from types import SimpleNamespace
    from medshield.competition import _explicit_identity_survives
    from medshield.core.models import Segment

    analysis = SimpleNamespace(parsed=SimpleNamespace(segments=[Segment("r1.c1", "Asha Rao", label="patient_name")]))
    assert _explicit_identity_survives(analysis, 'Notes: ASHA   RAO')
    assert _explicit_identity_survives(analysis, 'Notes: Asha\u200b Rao')
    assert not _explicit_identity_survives(analysis, 'Notes: [PATIENT_NAME]')


@pytest.mark.parametrize("payload", ["%41%73%68%61", "&#65;&#115;&#104;&#97;", r"\u0041\u0073\u0068\u0061"])
def test_encoded_escape_sequences_are_quarantined(tmp_path, monkeypatch, payload):
    monkeypatch.setenv("RAKSHA_SECRET", "synthetic-test-secret")
    source = tmp_path / "input"
    source.mkdir()
    (source / "note.txt").write_text("Attachment: " + payload, encoding="utf-8")
    output = tmp_path / "output"
    assert main(["--input", str(source), "--output", str(output)]) == 0
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert report["files"][0]["reason"] == "unverified_attachment"
    assert not (output / "sanitized" / "note.txt").exists()
