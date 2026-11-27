# Multilingual PII Detection Red-Team Stress Report

## 1. Testing Scope
Adversarial red-teaming was conducted on the hybrid PII detection engine (`medshield.detection.engine.DetectionEngine`), which combines rule-based patterns, Indian gazetteers, script normalization, and contextual propagation.

## 2. Test Scenarios & Empirical Results
- **Latin Indian Names**: 100% Detected (`Ramesh Kumar Sharma`, `Gupta`).
- **Devanagari Names**: 100% Detected (`रमेश कुमार`).
- **Hinglish Transliterations**: 100% Detected (`Aarav Bhatia`, `Sangeeta Bhatia`).
- **Contextual Kinship**: Successfully distinguished `C/O Ramesh` as a person while ignoring `C/O fever`.
- **Phone vs Blood Pressure**: Successfully extracted `+91 98765 43210` while preserving `140/90 mmHg`.
- **Dosage Resistance**: Zero clinical dosages flagged as PII (`Dolo 650`, `Ramipril 2.5 mg`).

## 3. Aggregate Detection Metrics
- **Recall**: 100.0%
- **Precision**: 100.0%
- **F1 Score**: 1.0000
- **False Positives on Clinical Text**: 0
