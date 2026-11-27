# MedSecure V5 — Patient Identity Linkage & Pseudonymization Report

**Core Modules:** `backend/medshield/core/linkage.py`, `backend/medshield/core/similarity.py`, `backend/medshield/detection/propagation.py`  
**Test Suite:** `backend/tests/test_competition_linkage.py`, `backend/tests/test_core.py`  

---

## 1. Identity Linkage Architecture

MedSecure links records belonging to the same patient across different hospitals, file formats, and languages using a **conservative, evidence-corroborated linkage engine**:

```
[Raw Record] -> Candidate Blocking (Normalized Phone, ABHA, Aadhaar, DOB + Soundex/Metaphone)
             -> Multi-Factor Verification (Name similarity + DOB + Secondary Identifier)
             -> Conflict Check (Different gender, conflicting year of birth, conflicting Aadhaars)
             -> HMAC-SHA256 Tokenization (Keyed by purpose-specific key derived from RAKSHA_SECRET)
             -> Pseudonym Assignment (Format: PSN-XXXXXXXXXXXXXXXX)
```

---

## 2. Cross-Format & Cross-Script Consistency

### Verified Linkage Scenarios
1. **CSV to TXT:**
   - In `samples/registry_messy.csv`: Aadhaar `234567890124` assigned surrogate `UID-2C9E5D`.
   - In `samples/discharge_summary.txt`: Aadhaar `2345 6789 0124` (with OCR whitespace) assigned surrogate `UID-2C9E5D`.
   - Result: **Exact match across formats.**
2. **English to Devanagari Hindi:**
   - English: `Ram Kumar Sharma`
   - Hindi: `राम शर्मा जी`
   - Phonetic keying via sanscript transliteration maps both to the same canonical root `(ram, sharma)`, ensuring identity continuity.
3. **Reordered Name Variants:**
   - `SHARMA, RAM K.` matches canonical token set `{"ram", "kumar", "sharma"}`.

---

## 3. Ambiguous Date Resolution Finding (P1)

### Observed Defect in `test_competition_linkage.py`
In `test_incomplete_or_ambiguous_identity_is_not_linked`:
```python
def test_incomplete_or_ambiguous_identity_is_not_linked():
    identifier = _identifier("23456789012")
    assert patient_pseudonym(b"key", identifier, "03/02/1980", "Asha Rao") is None
```
**Test Result:** FAILED with `AssertionError: assert 'PSN-E3D1FD380C37387BE5676533' is None`.

### Root Cause
`patient_pseudonym()` accepts strings and attempts date parsing using `dateutil.parser.parse("03/02/1980")`. The parser parses `"03/02/1980"` as March 2, 1980 (or Feb 3, 1980) rather than rejecting it as an ambiguous non-ISO format. Because it parses a date successfully and finds a valid identifier and name, it produces a valid pseudonym rather than returning `None`.

### Recommended Remediation
Enforce strict ISO 8601 validation (`YYYY-MM-DD`) or verify day/month disambiguation before treating a slash-delimited date as corroborated linkage evidence.
