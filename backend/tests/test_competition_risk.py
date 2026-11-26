from medshield.core.privacy_risk import summarize_quasi_identifiers
from medshield.competition import _quasi_records


def test_risk_summary_reports_only_aggregate_counts():
    records = [
        {"age": "40-44", "location": "Area A", "date": "2024-01", "diagnosis": "condition a"},
        {"age": "40-44", "location": "Area A", "date": "2024-01", "diagnosis": "condition b"},
        {"age": "50-54", "location": "Area B", "date": "2024-02", "diagnosis": "condition c"},
        {"age": "60-64"},
    ]
    result = summarize_quasi_identifiers(records)
    assert result == {"eligible_records": 3, "groups": 2, "minimum_k": 1, "unique_records": 1,
                      "below_k_records": 1, "minimum_l": 1, "k_threshold": 2}
    assert "Area A" not in str(result) and "condition a" not in str(result)


def test_insufficient_evidence_is_not_presented_as_a_privacy_score():
    assert summarize_quasi_identifiers([{"age": "40-44"}])["minimum_k"] is None


def test_redacted_fields_do_not_count_as_available_quasi_identifiers():
    data = b"age,village,visit_date,diagnosis\n40-44,[ADDRESS],2024-01-01,asthma\n"
    rows = _quasi_records(data, ".csv")
    assert rows == [{"age": "40-44", "date": "2024-01-01", "diagnosis": "asthma"}]
    assert summarize_quasi_identifiers(rows)["unique_records"] == 1
