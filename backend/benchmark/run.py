"""Benchmark MedSecure against plain Microsoft Presidio, with ablations.

    cd backend && python -m benchmark.run            # 300 documents, seed 2026
    python -m benchmark.run --docs 600 --seed 7

Scoring
-------
* A ground-truth span is *protected* when >= 80% of its non-space characters
  are covered by detected spans of any type (what matters for leakage).
* *Typed* recall additionally requires the right category.
* A detection is a true positive when >= 50% of it overlaps a ground-truth
  span; detections on hard negatives or filler are false positives.
* F2 weights recall twice as heavily as precision: a miss is a leak.
* Document leak rate: share of documents with at least one unprotected
  span after the *full pipeline* (detect -> protect -> verify -> remediate).
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("MEDSHIELD_DATA_DIR", str(Path(__file__).parent / ".bench-data"))

from medshield.core.models import EntityType as E  # noqa: E402
from medshield.core.normalize import compact, digit_view  # noqa: E402
from medshield.detection.engine import DetectionEngine, EngineConfig  # noqa: E402
from medshield.pipeline import analyze, protect_and_verify  # noqa: E402
from medshield.protect.policy import PUBLIC  # noqa: E402

from .generator import Doc, Gen  # noqa: E402

RESULTS = Path(__file__).parent / "results"

CATEGORY = {
    E.PATIENT_NAME: "NAME", E.RELATIVE_NAME: "NAME", E.PERSON: "NAME", E.CLINICIAN_NAME: "CLINICIAN",
    E.PHONE: "PHONE", E.EMAIL: "EMAIL", E.ADDRESS: "ADDRESS", E.PIN_CODE: "ADDRESS", E.DATE: "DATE",
    E.DATE_OF_BIRTH: "DATE", E.AGE: "AGE",
}
PRESIDIO_CATEGORY = {"PERSON": "NAME", "PHONE_NUMBER": "PHONE", "EMAIL_ADDRESS": "EMAIL", "LOCATION": "ADDRESS",
                     "DATE_TIME": "DATE", "NRP": "OTHER"}


def cat_of(etype: E) -> str:
    return CATEGORY.get(etype, "ID")


def medshield_system(cfg: EngineConfig):
    eng = DetectionEngine(cfg)

    def detect(text: str) -> list[tuple[int, int, str]]:
        return [(f.start, f.end, cat_of(f.entity_type)) for f in eng.analyze_text(text) if f.route.value != "suggest"]

    return detect


def presidio_system():
    from presidio_analyzer import AnalyzerEngine
    from presidio_analyzer.nlp_engine import NlpEngineProvider

    nlp = NlpEngineProvider(nlp_configuration={"nlp_engine_name": "spacy",
                                               "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}]}).create_engine()
    an = AnalyzerEngine(nlp_engine=nlp, supported_languages=["en"])

    def detect(text: str) -> list[tuple[int, int, str]]:
        return [(r.start, r.end, PRESIDIO_CATEGORY.get(r.entity_type, "ID")) for r in an.analyze(text, language="en")
                if r.score >= 0.35]

    return detect


def _chars(text: str, s: int, e: int) -> set[int]:
    return {i for i in range(s, e) if not text[i].isspace()}


def score(docs: list[Doc], detect) -> dict:
    tot = defaultdict(lambda: [0, 0])  # category -> [protected, support]
    typed = defaultdict(lambda: [0, 0])
    by_style = defaultdict(lambda: [0, 0])
    by_noise = defaultdict(lambda: [0, 0])
    names_held = [0, 0]
    names_common = [0, 0]
    tp = fp = 0
    leaky_docs = 0
    t0 = time.perf_counter()
    for d in docs:
        preds = detect(d.text)
        covered: set[int] = set()
        for s, e, _ in preds:
            covered |= _chars(d.text, s, e)
        gold_chars = [_chars(d.text, g.start, g.end) for g in d.spans]
        doc_leak = False
        for g, gc in zip(d.spans, gold_chars):
            ok = bool(gc) and len(gc & covered) / len(gc) >= 0.8
            typed_ok = ok and any(c == g.category and (_chars(d.text, s, e) & gc) for s, e, c in preds)
            for bucket, key in ((tot, g.category), (by_style, d.style), (by_noise, g.noise)):
                bucket[key][0] += ok
                bucket[key][1] += 1
            typed[g.category][0] += typed_ok
            typed[g.category][1] += 1
            if g.category == "NAME":
                (names_held if d.held_out_name else names_common)[0] += ok
                (names_held if d.held_out_name else names_common)[1] += 1
            if not ok and g.category not in ("CLINICIAN",):
                doc_leak = True
        leaky_docs += doc_leak
        all_gold = set().union(*gold_chars) if gold_chars else set()
        for s, e, _ in preds:
            pc = _chars(d.text, s, e)
            if pc and len(pc & all_gold) / len(pc) >= 0.5:
                tp += 1
            else:
                fp += 1
    elapsed = time.perf_counter() - t0
    pii = {k: v for k, v in tot.items() if k != "CLINICIAN"}
    rec = sum(v[0] for v in pii.values()) / max(1, sum(v[1] for v in pii.values()))
    prec = tp / max(1, tp + fp)
    f2 = 5 * prec * rec / max(1e-9, 4 * prec + rec)
    r = lambda v: round(v[0] / v[1], 4) if v[1] else None  # noqa: E731
    return {
        "overall": {"recall": round(rec, 4), "precision": round(prec, 4), "f2": round(f2, 4),
                    "detection_leak_rate": round(leaky_docs / len(docs), 4), "false_positives": fp},
        "by_category": {k: {"recall": r(v), "typed_recall": r(typed[k]), "support": v[1]} for k, v in sorted(tot.items())},
        "by_style": {k: {"recall": r(v), "support": v[1]} for k, v in sorted(by_style.items())},
        "by_noise": {k: {"recall": r(v), "support": v[1]} for k, v in sorted(by_noise.items())},
        "names": {"in_gazetteer": r(names_common), "held_out": r(names_held),
                  "support_in": names_common[1], "support_held_out": names_held[1]},
        "ms_per_doc": round(elapsed * 1000 / len(docs), 2),
    }


def residual_after_pipeline(docs: list[Doc]) -> dict:
    """Measure direct labelled values surviving the Public-policy text pipeline.

    DATE and AGE have partial transformations and require a separate policy-aware
    evaluation; this benchmark does not measure their residual disclosure.
    """
    leaky = 0
    evaluated_leaky = 0
    incomplete = 0
    survivors: dict[str, int] = defaultdict(int)
    outcomes: dict[str, int] = defaultdict(int)
    secret = b"benchmark-secret-not-for-production"
    t0 = time.perf_counter()
    for d in docs:
        data = d.text.encode()
        a = analyze(data, "text")
        _, versions = protect_and_verify(data, a, PUBLIC, secret)
        out = versions[-1].output.decode()
        outcome = versions[-1].report.outcome.value
        outcomes[outcome] += 1
        is_incomplete = outcome == "VERIFICATION_INCOMPLETE"
        incomplete += is_incomplete
        oc = compact(out)
        repaired_out = digit_view(out)
        leaked = False
        for g in d.spans:
            if g.category in ("AGE", "DATE"):
                continue  # partially retained under Public; not evaluated by exact matching
            gc = compact(g.text)
            repaired = digit_view(g.text)
            if g.category in ("PHONE", "ID") and re.fullmatch(r"[\d\s./+()-]+", repaired):
                digits = re.sub(r"\D", "", repaired)
                pattern = r"(?<!\d)" + r"[\s./+()-]*".join(map(re.escape, digits)) + r"(?!\d)"
                found = bool(digits) and bool(re.search(pattern, repaired_out))
            else:
                found = bool(gc) and gc in oc
            if found:
                leaked = True
                survivors[g.category] += 1
        leaky += leaked
        evaluated_leaky += leaked and not is_incomplete
    evaluated = len(docs) - incomplete
    return {"documents": len(docs), "documents_with_residual_identifier": leaky,
            "fully_evaluated_documents": evaluated, "incomplete_documents": incomplete,
            "evaluated_documents_with_residual_identifier": evaluated_leaky,
            "surviving_identifiers_by_category": dict(survivors),
            "residual_leak_rate": round(evaluated_leaky / evaluated, 4) if evaluated else None,
            "excluded_categories": ["AGE", "DATE"], "verifier_outcomes": dict(outcomes),
            "ms_per_doc": round((time.perf_counter() - t0) * 1000 / len(docs), 1) if docs else 0}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", type=int, default=300)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--no-presidio", action="store_true")
    args = ap.parse_args()

    docs = Gen(args.seed).dataset(args.docs)
    blind = Gen(args.seed + 7001).blind_dataset(max(100, args.docs * 2 // 3))
    spans = [g for d in docs for g in d.spans]
    systems = [
        ("medshield", "MedSecure (all layers)", "11 layers incl. propagation and spaCy NER", medshield_system(EngineConfig())),
        ("no_propagation", "MedSecure without propagation", "Ablation: no name propagation", medshield_system(EngineConfig(use_propagation=False))),
        ("no_gazetteer", "MedSecure without gazetteer", "Ablation: no Indian name gazetteer", medshield_system(EngineConfig(use_gazetteer=False))),
        ("no_ner", "MedSecure without NER", "Ablation: deterministic layers only", medshield_system(EngineConfig(use_ner=False))),
    ]
    if not args.no_presidio:
        try:
            systems.append(("presidio", "Microsoft Presidio (default)", "AnalyzerEngine defaults, spaCy en_core_web_sm",
                            presidio_system()))
        except Exception as exc:  # pragma: no cover
            print("Presidio unavailable:", exc)
    results = []
    for key, name, desc, fn in systems:
        print(f"scoring {name} ...", flush=True)
        results.append({"key": key, "name": name, "description": desc, **score(docs, fn),
                        "blind": score(blind, fn)})
    print("running full pipeline residual check ...", flush=True)
    residual = residual_after_pipeline(docs)
    residual_blind = residual_after_pipeline(blind)

    def count(attr):
        c: dict[str, int] = defaultdict(int)
        for d in docs:
            if attr == "style":
                c[d.style] += 1
        return dict(c)

    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": {
            "documents": len(docs), "spans": len(spans), "seed": args.seed,
            "by_category": {k: sum(1 for g in spans if g.category == k) for k in sorted({g.category for g in spans})},
            "by_style": count("style"),
            "held_out_name_share": round(sum(d.held_out_name for d in docs) / len(docs), 3),
        },
        "blind_dataset": {
            "documents": len(blind), "spans": sum(len(d.spans) for d in blind), "seed": args.seed + 7001,
            "templates": sorted({d.style for d in blind}),
            "description": "Four templates written after tuning and never tuned on: different labels, layouts, phrasing.",
        },
        "systems": results,
        "residual": residual,
        "residual_blind": residual_blind,
        "machine": {"python": platform.python_version(), "cpu": platform.processor() or platform.machine(),
                    "cores": os.cpu_count()},
        "notes": [
            "Synthetic data written by the same team that wrote the detector. The development set was used while "
            "tuning (its scores are optimistic); the blind set uses templates written afterwards and never tuned on.",
            "Held-out names (never in the gazetteer) guard against dictionary overlap; real hospital data will differ.",
            "Clinician names are scored separately and excluded from the PII recall: policies may keep them.",
            "Presidio is run with its default recognizers and the same small spaCy model, without Indian customisation; "
            "it is a baseline, not a criticism of Presidio, which MedSecure's design builds on.",
        ],
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "latest.json").write_text(json.dumps(out, indent=2))
    (RESULTS / "REPORT.md").write_text(markdown(out))
    print(markdown(out))


def markdown(o: dict) -> str:
    lines = ["# Benchmark report\n",
             f"Generated {o['generated_at']}. Development set: {o['dataset']['documents']} documents, "
             f"{o['dataset']['spans']} labelled spans (seed {o['dataset']['seed']}, used while tuning). "
             f"Blind set: {o['blind_dataset']['documents']} documents, {o['blind_dataset']['spans']} spans "
             f"(seed {o['blind_dataset']['seed']}, templates never tuned on).\n",
             "## Blind set (the honest number)\n",
             "| System | Recall | Precision | F2 | Docs with a missed identifier |", "|---|---:|---:|---:|---:|"]
    for s in o["systems"]:
        ov = s["blind"]["overall"]
        lines.append(f"| {s['name']} | {ov['recall']:.3f} | {ov['precision']:.3f} | {ov['f2']:.3f} | "
                     f"{ov['detection_leak_rate'] * 100:.1f}% |")
    lines += ["", "## Development set\n", "| System | Recall | Precision | F2 | Docs with a missed identifier | ms/doc |",
              "|---|---:|---:|---:|---:|---:|"]
    for s in o["systems"]:
        ov = s["overall"]
        lines.append(f"| {s['name']} | {ov['recall']:.3f} | {ov['precision']:.3f} | {ov['f2']:.3f} | "
                     f"{ov['detection_leak_rate'] * 100:.1f}% | {s['ms_per_doc']} |")
    bl = o["systems"][0]["blind"]
    lines += ["", "## MedSecure on the blind set, by template and noise", "", "| Template / noise | Recall | Support |", "|---|---:|---:|"]
    for k, v in {**bl["by_style"], **bl["by_noise"]}.items():
        lines.append(f"| {k} | {v['recall']:.3f} | {v['support']} |")
    ms = o["systems"][0]
    lines += ["", "## MedSecure recall by category", "", "| Category | Recall | Typed recall | Support |", "|---|---:|---:|---:|"]
    for k, v in ms["by_category"].items():
        lines.append(f"| {k} | {v['recall']:.3f} | {v['typed_recall']:.3f} | {v['support']} |")
    lines += ["", "## MedSecure recall by noise", "", "| Noise | Recall | Support |", "|---|---:|---:|"]
    for k, v in ms["by_noise"].items():
        lines.append(f"| {k} | {v['recall']:.3f} | {v['support']} |")
    lines += ["", "## MedSecure recall by writing style", "", "| Style | Recall | Support |", "|---|---:|---:|"]
    for k, v in ms["by_style"].items():
        lines.append(f"| {k} | {v['recall']:.3f} | {v['support']} |")
    n = ms["names"]
    lines += ["", f"Names in gazetteer: recall {n['in_gazetteer']} (n={n['support_in']}) · held-out names: "
                  f"recall {n['held_out']} (n={n['support_held_out']})", "",
              "## After the full pipeline (Public policy)", "",
              f"Development set: residual identifier in **{o['residual']['documents_with_residual_identifier']} of "
              f"{o['residual']['documents']} documents** (rate among fully evaluated: {o['residual']['residual_leak_rate']}; incomplete: {o['residual']['incomplete_documents']}). "
              f"Verifier outcomes: {o['residual']['verifier_outcomes']}.", "",
              f"Blind set: residual identifier in **{o['residual_blind']['documents_with_residual_identifier']} of "
              f"{o['residual_blind']['documents']} documents** (rate among fully evaluated: {o['residual_blind']['residual_leak_rate']}; incomplete: {o['residual_blind']['incomplete_documents']}). "
              f"Verifier outcomes: {o['residual_blind']['verifier_outcomes']}.", "", "## Notes", ""]
    lines += [f"- {x}" for x in o["notes"]]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
