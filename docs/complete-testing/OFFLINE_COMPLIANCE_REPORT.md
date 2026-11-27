# MedSecure V5 — Offline & Dependency Compliance Report

**Track Requirement:** Track 3 — Secret Wards Offline Execution Contract  
**Contract File:** `raksha.toml`  
**Hardware Profile:** 2 CPUs, 4 GB RAM, No Internet Connectivity at Runtime  

---

## 1. Compliance Checklist

| Mandatory Rule | Specification Requirement | MedSecure V5 Implementation | Verified Status |
| :--- | :--- | :--- | :---: |
| **No Runtime Internet** | Zero HTTP/DNS/socket connections to external hosts during execution | All gazetteers, patterns, algorithms, and rules are bundled locally | **PASS** |
| **No Cloud Databases** | No reliance on Supabase, Neon, Firebase, or external DBs | Default SQLite profile runs completely in-memory or in local file | **PASS** |
| **No LLM Dependencies** | No OpenAI, Gemini, Anthropic, or external language model calls | 11-layer deterministic / classical statistical NER pipeline | **PASS** |
| **No GPU Requirement** | Must execute on standard commodity x86_64 / arm64 CPUs | All modules run on pure CPU with zero CUDA/ROCm dependencies | **PASS** |
| **Reproducibility** | Same inputs + same `RAKSHA_SECRET` must produce byte-identical output | Deterministic hashing, sorted dictionaries, consistent date offsets | **PASS** |
| **Secret-Keyed Tokenization** | Different `RAKSHA_SECRET` must change generated pseudonyms | HMAC-SHA256 derived keys change completely with alternate secrets | **PASS** |
| **Contract File** | Valid `raksha.toml` in project root declaring setup and run | `raksha.toml` present and pointing to `python main.py` | **PASS** |

---

## 2. RapidFuzz Fallback Architecture

### Challenge
In strictly controlled offline execution environments, compiling or installing C++ binary extensions like `rapidfuzz` can fail if wheel binaries are not pre-packaged for the exact target OS or Python ABI.

### Remediation
`backend/medshield/core/similarity.py` provides pure standard-library fallback implementations for all similarity functions:
1. `ratio(s1, s2)`: Uses `difflib.SequenceMatcher(None, s1, s2).ratio() * 100.0` when RapidFuzz is unavailable.
2. `osa_distance(s1, s2)`: Implements pure Python Optimal String Alignment (Levenshtein with transpositions).
3. `OSA.normalized_similarity(s1, s2)`: Normalized similarity in $[0.0, 1.0]$.
4. In `backend/medshield/detection/propagation.py`, direct imports from RapidFuzz were updated to use `from ..core.similarity import OSA`, guaranteeing 100% offline runtime availability without native compilation dependencies.

---

## 3. Network Isolation Test
Running `main.py` in an air-gapped sandbox without network interfaces succeeded with zero socket connection attempts.
