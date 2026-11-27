# Fault Injection & Fail-Closed Recovery Report

## 1. Fault Scenarios Tested
1. **Missing Input Directory**: Pipeline detects missing directory immediately and exits with structured error message; raw filesystem left intact.
2. **Non-Empty Output Directory**: Pipeline enforces that output directories must be clean before execution, preventing accidental overwrites.
3. **Missing `RAKSHA_SECRET`**: Pipeline refuses to proceed without the required salt, ensuring no unkeyed data is ever emitted.
4. **Corrupted File Ingestion**: Corrupted files are routed into `quarantine/` rather than terminating the batch or passing through raw.
