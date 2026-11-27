# Audit Test Environment & Hardware Specifications

## 1. Host Infrastructure
- **Operating System**: macOS (Darwin 27.2.1 arm64)
- **Architecture**: Apple Silicon (arm64, 10 logical cores)
- **Total Physical Memory**: 16.00 GB RAM (Available: 5.75 GB)
- **Local Runtime Environment**: Sandboxed terminal execution with zero external network connectivity.

## 2. Software Versions & Runtimes
- **Python**: 3.14.3 (Clang 16.0.0, 64-bit)
- **Node.js**: v24.21.0
- **npm**: 11.3.0
- **Vite**: 5.4.21
- **TypeScript**: 5.9.3

## 3. Sandboxing & Isolation Guarantees
- **Offline Strictness**: All competition pipeline execution occurred with no network calls, no cloud APIs, and no hosted LLM endpoints.
- **CPU & Memory Confinement**: Execution benchmarks confirmed that processing 2,000 records requires only ~134.7 MB RSS memory and finishes in 3.567 seconds, well under the 2 CPU / 4 GB RAM / 15-minute hackathon constraint.
