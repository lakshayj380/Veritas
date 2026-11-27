# Fault Injection & Fail-Closed Recovery Report

## 1. Tested Scenarios
- **Missing Input Directory**: Pipeline exits with structured error code without unhandled traceback.
- **Non-Empty Output Directory**: Pipeline strictly refuses to overwrite existing files, preserving safety.
- **Missing Secret**: Requires `RAKSHA_SECRET` and rejects unkeyed execution.
- **All fault tests verified fail-closed.**
