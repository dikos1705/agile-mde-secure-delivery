"""Run frozen original suites against separately defined synthetic mutants.
Copy this extension directory into the original repository root.
"""
import argparse, csv, hashlib, importlib, json, platform, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from run_experiment import load_model, load_oracle, generate_cases, budget_suite, request_key
from service import authorize, MUTANTS


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=['pilot', 'student'], required=True)
    args = parser.parse_args()
    module_path = Path(__file__).with_name(args.mode + '_defects.py')
    sys.path.insert(0, str(module_path.parent))
    defects = importlib.import_module(args.mode + '_defects').DEFECTS
    if not 2 <= len(defects) <= 3:
        raise SystemExit('Define 2 or 3 distinct defects before running.')
    if set(defects) & set(MUTANTS):
        raise SystemExit('Use new mutant identifiers.')
    full = generate_cases(load_model())
    suites = {'manual_24': load_oracle(), 'model_budget_24': budget_suite(full), 'model_full_120': full}
    assert [len(x) for x in suites.values()] == [24, 24, 120]
    assert len({request_key(c['request']) for c in full}) == 120
    baseline = {}
    for name, suite in suites.items():
        assert all(authorize(c['request']) == c['expected'] for c in suite), name
        baseline[name] = sum(any(authorize(c['request'], m) != c['expected'] for c in suite) for m in MUTANTS)
        assert baseline[name] == 9
    signatures = set()
    for m in MUTANTS:
        signatures.add(tuple(authorize(c['request'], m) for c in full))
    for m, (description, function) in defects.items():
        signature = tuple(function(dict(c['request'])) for c in full)
        if any(type(x) is not bool for x in signature):
            raise ValueError(f'{m}: expected boolean decisions')
        if signature == tuple(c['expected'] for c in full) or signature in signatures:
            raise ValueError(f'{m}: equivalent to correct service or another mutant within declared domain')
        signatures.add(signature)
    rows, matrix, stats = [], [], {}
    for m, (description, function) in defects.items():
        entry = {'mutant': m, 'description': description}
        for name, suite in suites.items():
            mismatches = 0
            for case in suite:
                actual = function(dict(case['request']))
                expected = case['expected']
                mismatches += actual != expected
                rows.append({'mutant': m, 'suite': name, 'case_id': case['id'], **case['request'], 'expected': expected, 'observed': actual, 'mismatch': actual != expected})
            entry[name] = mismatches
        matrix.append(entry)
    for name, suite in suites.items():
        detected = sum(row[name] > 0 for row in matrix)
        stats[name] = {'cases': len(suite), 'declared_domain_coverage_pct': round(100*len({request_key(c['request']) for c in suite})/120, 2), 'original_detected': baseline[name], 'new_detected': detected, 'new_total': len(defects), 'new_score_pct': round(100*detected/len(defects), 2), 'combined_detected': baseline[name]+detected, 'combined_total': 9+len(defects)}
    out = ROOT / 'results' / ('extension_' + args.mode)
    out.mkdir(parents=True, exist_ok=True)
    try:
        commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        commit = None
    files = [ROOT/'run_experiment.py', ROOT/'service.py', ROOT/'model.json', ROOT/'manual_oracle.csv', module_path, Path(__file__)]
    summary = {'mode': args.mode, 'provenance': ('AI-authored illustrative pilot, not independent student work' if args.mode == 'pilot' else 'Student-supplied module; authorship must be verified by student'), 'python': platform.python_version(), 'git_base_commit': commit, 'sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}, 'extension_execution_rows': len(rows), 'suites': stats, 'matrix_mismatch_counts': matrix}
    for filename, data in [('outcomes.csv', rows), ('matrix.csv', matrix)]:
        with (out/filename).open('w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=list(data[0])); writer.writeheader(); writer.writerows(data)
    (out/'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2))

if __name__ == '__main__': main()
