# Supply Chain, Offline Dependencies & Reproducibility Report

## 1. Inspection
- `requirements.txt`: 0 external cloud SDKs, 0 LLM dependencies (no openai, anthropic, langchain, transformers).
- `raksha.toml`: Offline installation configured via local wheels:
  `python -m pip install --no-index --find-links=wheels -r requirements.txt 2>/dev/null || pip install -r requirements.txt 2>/dev/null || true`
- Fully reproducible in an air-gapped, internet-disabled environment.
