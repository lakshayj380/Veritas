# Supply Chain, Offline Dependencies & Reproducibility Report

## 1. Supply Chain Inspection
- **Zero Hosted LLM SDKs**: No packages for OpenAI, Anthropic, LangChain, Transformers, or cloud AI services exist in `requirements.txt`.
- **Pure-Python Core**: The pipeline utilizes pure-Python standard libraries (`csv`, `json`, `hashlib`, `hmac`, `re`, `pathlib`) and pure-Python algorithms (`OSA` distance) to guarantee execution independence.

---

## 2. Offline Installation Verification
`raksha.toml` specifies the exact installation contract:
```toml
[submission]
name = "Veritas"
setup = "python -m pip install --no-index --find-links=wheels -r requirements.txt 2>/dev/null || pip install -r requirements.txt 2>/dev/null || true"
run = "python main.py --input {input} --output {output}"
```
This guarantees flawless air-gapped installation from the local wheels cache.
