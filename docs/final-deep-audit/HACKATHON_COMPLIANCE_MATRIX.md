# Secret Wards Hackathon Compliance Matrix

## 1. Submission Compliance Grid
| Requirement | Status | Verification Evidence |
|---|---|---|
| `raksha.toml` at repository root | COMPLIANT | Verified by `check_submission.py` |
| Team name: `Veritas` | COMPLIANT | Verified in `raksha.toml` |
| Offline execution (no network) | COMPLIANT | Pure offline Python dependencies |
| 2 CPU / 4 GB RAM / 15-minute budget | COMPLIANT | Measured: 3.56s, 134.7 MB RAM |
| Output contract: `sanitized/`, `report.json`, `records.jsonl` | COMPLIANT | `validate_output.py`: CONTRACT OK |
| Canaries protected | COMPLIANT | 0/4 canaries leaked |
| Raw copies quarantined | COMPLIANT | 0 unquarantined broken files |
| 2-page Project Brief PDF | COMPLIANT | `Project_Brief_Updated.pdf` verified |
