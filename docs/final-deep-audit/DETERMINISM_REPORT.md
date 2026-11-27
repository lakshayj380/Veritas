# Cryptographic Determinism & Keyed Divergence Report

## 1. Metamorphic Invariants Tested
1. **Same-Secret Determinism**: Running the pipeline three times with the exact same `RAKSHA_SECRET` produced byte-for-byte identical output across `sanitized/` and `records.jsonl`.
2. **Different-Secret Divergence**: Altering `RAKSHA_SECRET` produced completely different pseudonyms and date shift values.
3. **Secret Protection**: Verified that `RAKSHA_SECRET` is never printed to stdout/stderr and never written to `report.json`.
