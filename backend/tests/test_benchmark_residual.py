from types import SimpleNamespace

from benchmark.generator import Doc
from benchmark import run


def test_residual_counts_short_and_alphanumeric_identifiers(monkeypatch):
    doc = Doc("short-id", "test")
    doc.add("MRD: ")
    doc.pii("123456", "ID")
    doc.add(" Other ID: ")
    doc.pii("AB1234", "ID")
    monkeypatch.setattr(run, "analyze", lambda *_: object())
    report = SimpleNamespace(outcome=SimpleNamespace(value="PASSED_REQUIRED_CHECKS"))
    monkeypatch.setattr(run, "protect_and_verify", lambda *args: (None, [SimpleNamespace(output=b"MRD: 123456 Other ID: AB1234", report=report)]))
    result = run.residual_after_pipeline([doc])
    assert result["documents_with_residual_identifier"] == 1
    assert result["surviving_identifiers_by_category"]["ID"] == 2


def test_incomplete_verification_is_reported_separately(monkeypatch):
    doc = Doc("incomplete", "test")
    doc.pii("123456", "ID")
    monkeypatch.setattr(run, "analyze", lambda *_: object())
    report = SimpleNamespace(outcome=SimpleNamespace(value="VERIFICATION_INCOMPLETE"))
    monkeypatch.setattr(run, "protect_and_verify", lambda *args: (None, [SimpleNamespace(output=b"123456", report=report)]))
    result = run.residual_after_pipeline([doc])
    assert result["incomplete_documents"] == 1
    assert result["fully_evaluated_documents"] == 0
    assert result["residual_leak_rate"] is None
    assert result["documents_with_residual_identifier"] == 1
