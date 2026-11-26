"""Render the benchmark comparison as an SVG for the README, straight from results/latest.json.

    python -m benchmark.chart        # writes ../docs/assets/benchmark.svg
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE.parents[1] / "docs" / "assets" / "benchmark.svg"


def main() -> None:
    b = json.loads((HERE / "results" / "latest.json").read_text())
    systems = b["systems"]
    rows = [(s["name"].replace("MedSecure (all layers)", "MedSecure").replace("Microsoft Presidio (default)", "Presidio (default)"),
             s["blind"]["overall"]["recall"], s["blind"]["overall"]["f2"], s["key"]) for s in systems]
    W, row_h, top, left, bar_w = 1200, 46, 112, 300, 640
    H = top + row_h * len(rows) + 92
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
        f'aria-label="Blind-set recall: MedSecure versus Presidio and ablations">',
        "<style>.s{font-family:Inter,'Segoe UI',Helvetica,Arial,sans-serif}.m{font-family:'JetBrains Mono',SFMono-Regular,Menlo,Consolas,monospace}</style>",
        '<defs><linearGradient id="g" x1="0" x2="1"><stop offset="0" stop-color="#818CF8"/><stop offset="1" stop-color="#22D3EE"/></linearGradient></defs>',
        f'<rect width="{W}" height="{H}" rx="20" fill="#05070C"/><rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="20" fill="none" stroke="#1A2131"/>',
        f'<text x="48" y="52" class="m" font-size="12" letter-spacing="2.4" fill="#A5B4FC">BLIND SET · {b["blind_dataset"]["documents"]} DOCUMENTS · '
        f'{b["blind_dataset"]["spans"]} IDENTIFIERS · NEVER TUNED ON</text>',
        '<text x="48" y="82" class="s" font-size="20" fill="#E7EBF3">Recall on messy Indian medical records '
        '<tspan fill="#8791A5">(share of identifiers protected)</tspan></text>',
    ]
    for g in (0, 0.25, 0.5, 0.75, 1.0):
        x = left + bar_w * g
        parts.append(f'<line x1="{x}" y1="{top - 14}" x2="{x}" y2="{top + row_h * len(rows) - 10}" stroke="#1A2131"/>')
        parts.append(f'<text x="{x}" y="{top + row_h * len(rows) + 10}" text-anchor="middle" class="m" font-size="11" fill="#5D6779">{g:.2f}</text>')
    for i, (name, recall, f2, key) in enumerate(rows):
        y = top + i * row_h
        main = key == "medshield"
        fill = "url(#g)" if main else ("#3B4458" if key == "presidio" else "#4F46E5")
        opacity = "1" if main or key == "presidio" else "0.55"
        parts.append(f'<text x="48" y="{y + 15}" class="s" font-size="14" fill="{"#E7EBF3" if main else "#B3BCCC"}" '
                     f'font-weight="{"600" if main else "400"}">{name}</text>')
        parts.append(f'<rect x="{left}" y="{y}" width="{bar_w}" height="20" rx="5" fill="#0F1420"/>')
        parts.append(f'<rect x="{left}" y="{y}" width="{bar_w * recall:.1f}" height="20" rx="5" fill="{fill}" opacity="{opacity}"/>')
        parts.append(f'<text x="{left + bar_w + 18}" y="{y + 15}" class="m" font-size="14" fill="{"#E7EBF3" if main else "#B3BCCC"}">'
                     f'{recall:.3f}</text>')
        parts.append(f'<text x="{left + bar_w + 92}" y="{y + 15}" class="m" font-size="12" fill="#5D6779">F2 {f2:.3f}</text>')
    r = b["residual_blind"]
    parts.append(f'<text x="48" y="{H - 34}" class="s" font-size="13" fill="#8791A5">After the full pipeline '
                 f'(detect, protect, verify, remediate): an identifier survived in <tspan fill="#E7EBF3">'
                 f'{r["documents_with_residual_identifier"]} of {r["documents"]}</tspan> blind documents. '
                 f'Ablations remove one layer each.</text>')
    parts.append("</svg>")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(parts))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
