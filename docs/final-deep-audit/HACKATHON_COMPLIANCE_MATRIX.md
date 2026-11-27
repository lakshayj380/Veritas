# Secret Wards Hackathon Compliance Matrix

## 1. Formal Submission Compliance Grid
| Hackathon Requirement | Mandated Contract | MedSecure Implementation | Compliance Status |
|---|---|---|:---:|
| **Metadata File** | `raksha.toml` at root | Present with valid TOML syntax | **COMPLIANT** |
| **Team Name** | Team Name match | `name = "Veritas"` | **COMPLIANT** |
| **Execution Command** | `python main.py --input {input} --output {output}` | Configured in `raksha.toml` | **COMPLIANT** |
| **Output Hierarchy** | `sanitized/`, `report.json`, `records.jsonl` | Strictly produced and validated | **COMPLIANT** |
| **Offline Operation** | No internet during run | Pure offline execution | **COMPLIANT** |
| **Compute Envelope** | $\le 2$ CPUs, $\le 4$ GB RAM, $\le 15$ min | 1 CPU, 134.7 MB RAM, 3.56s | **COMPLIANT** |
| **No Cloud LLMs** | Zero hosted AI services | Rule-based, gazetteer, and statistical NLP | **COMPLIANT** |
| **Project Brief** | 2-page PDF document | `Project_Brief_Updated.pdf` present | **COMPLIANT** |
