"""Development-only aggregate linkage diagnosis; never used by the CLI.

Accepts the organizer's synthetic truth and a completed output directory. The
result contains aggregate counts only; no identities or record values are emitted.
"""
import argparse
import collections
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--truth', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    truth = json.loads(args.truth.read_text(encoding='utf-8'))
    report = json.loads((args.output / 'report.json').read_text(encoding='utf-8'))
    paths = {entry['input_sha256']: entry.get('output') for entry in report['files']}
    records = [json.loads(line) for line in (args.output / 'records.jsonl').read_text(encoding='utf-8').splitlines() if line]
    mapping = collections.defaultdict(dict)
    for row in records:
        mapping[row['file']][row['loc']] = row.get('patient')
    units = []
    for file in truth['files'].values():
        path = paths.get(file['sha256'])
        recs = mapping.get(path, {})
        for loc, unit in file['units'].items():
            if unit.get('link') != 'required' or not unit.get('patient'):
                continue
            found = loc in recs
            pseudonym = recs.get(loc)
            if not found and loc.startswith('/'):
                parts = loc.split('/')
                for i in range(len(parts) - 1, 1, -1):
                    if '/'.join(parts[:i]) in recs:
                        pseudonym = recs['/'.join(parts[:i])]
                        found = True
                        break
            if not found:
                pseudonym = recs.get('doc')
            units.append((unit['patient'], pseudonym))
    true_groups = collections.Counter(t for t, _ in units)
    predicted_groups = collections.Counter(p for _, p in units if p)
    intersections = collections.Counter((t, p) for t, p in units if p)
    pairs = lambda counts: sum(n * (n - 1) // 2 for n in counts.values())
    tp = pairs(intersections)
    result = {'truth_linkable_records': len(units), 'output_records': len(records),
              'pseudonym_records': sum(bool(r.get('patient')) for r in records),
              'unique_pseudonyms': len({r['patient'] for r in records if r.get('patient')}),
              'correct_pairs': tp, 'false_pairs': pairs(predicted_groups) - tp,
              'missed_pairs': pairs(true_groups) - tp,
              'candidate_pairs': None, 'note': 'The restricted global Aadhaar stage does not emit candidate counts.'}
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
