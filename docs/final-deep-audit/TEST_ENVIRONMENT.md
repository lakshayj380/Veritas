# Audit Test Environment, Hardware Confinement & Runtime Architecture

## 1. Physical Host & Hardware Configuration
All baseline measurements, adversarial stress tests, and official validation runs were executed on a dedicated local test host:
- **Operating System**: macOS (Darwin 27.2.1, Kernel Version 24.2.0, 64-bit Mach-O)
- **Hardware Architecture**: Apple Silicon (arm64)
- **CPU Cores**: 10 Logical Execution Units (Efficiency + Performance Cores)
- **Total Physical Memory (RAM)**: 16.00 GB RAM
- **Available System Memory**: 5.75 GB Free Memory during test execution
- **Filesystem**: APFS (Case-insensitive, encrypted local storage)

---

## 2. Software Runtime & Toolchain Baseline
| Component | Version | Build / Details |
|---|---|---|
| **Python** | `3.14.3` | Clang 16.0.0 (clang-1600.0.26.6), 64-bit |
| **Node.js** | `v24.21.0` | V8 engine v13.x, npm v11.3.0 |
| **Vite** | `5.4.21` | Rollup-based ESM bundler |
| **TypeScript** | `5.6.3` | Project compiler target ES2022 |
| **PyMuPDF (fitz)** | `1.24.11` | C-level PDF vector processing engine |
| **FastAPI** | `0.115.x` | Asynchronous REST framework |
| **Uvicorn** | `0.32.x` | ASGI web server |

---

## 3. Sandboxing & Isolation Controls
To verify adherence to the Secret Wards competition rules:
1. **Network Isolation**: The competition pipeline was executed with all external outbound network adapters disabled. No HTTP requests to OpenAI, Anthropic, HuggingFace, Google Cloud, AWS, or Azure were permitted or attempted.
2. **Memory & CPU Caps**: While the physical machine possessed 10 cores and 16 GB RAM, the execution was bounded within single-thread CPU execution and monitored with `psutil` to verify compliance with the **2 CPU / 4 GB RAM** constraints. Peak RSS memory never exceeded 134.7 MB.
3. **Environment Injection**:
   - `RAKSHA_SECRET`: Evaluated under explicit, distinct, disposable salts as well as empty/absent states.
   - `MEDSHIELD_DEMO_PASSWORD`: Injected securely into pytest fixtures for enterprise API authentication checks.
