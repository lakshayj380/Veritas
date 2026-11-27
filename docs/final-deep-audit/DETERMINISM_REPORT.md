# Cryptographic Determinism & Keyed Divergence Report

## 1. Determinism Checks
- **Repeat Run Identity**: Identical secret yields byte-for-byte identical output across multiple runs.
- **Keyed Divergence**: Different secret yields distinct pseudonyms and date shifts.
- **Zero Secret Leaks**: Verified that `RAKSHA_SECRET` is never printed to logs or written to output.
