"""Validate local evidence, unchanged inputs, source copies and report claims."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text('utf-8-sig'))


def main():
    provenance = read(ROOT/'SOURCE-PROVENANCE.json')
    for rel, v in provenance['source_files'].items():
        assert sha(ROOT/'source-reference'/rel) == v['integration_sha256'], rel
    for rel, expected in provenance['measured_source_files'].items():
        assert sha(ROOT/'source-reference-v5'/rel) == expected, rel
    for rel, expected in provenance['receipts'].items():
        assert sha(ROOT/'evidence/receipts'/rel) == expected, rel
    inputs = read(ROOT/'evidence/audit-01/INPUTS-SHA256.json')
    for path, expected in inputs.items():
        p = Path(path)
        assert p.stat().st_size == expected['bytes'] and sha(p) == expected['sha256'], path
    result = read(ROOT/'evidence/audit-01/summary.json')
    assert len(result['arms']) == 10
    assert sum(a['n'] for a in result['arms'].values()) == 16805
    h = result['historical_hit']
    assert (h['n'], h['do_calls'], h['mock_arrivals'], h['output_work_units'], h['zero_unit_arrivals']) == (1150, 1150, 1150, 564, 1029)
    for arm in result['arms'].values():
        a = arm['groups']['ALL']
        assert a['do_missing'] == a['lookup_not_joined'] == a['negative_local_release_intervals'] == 0
        assert a['success'] == a['n'] and a['wrong_reuse'] == 0
    for family in ['independent', 'combination']:
        c = result['comparisons'][family]
        assert c['ttft_p99_reduction_pct'] < 0 and c['miss_ttft_p99_reduction_pct'] < 0
        assert all(pair['ttft_p99_reduction_pct'] < 0 for pair in c['pairs'])
    assert all(a['strict_zero_queue_stop'] for name, a in result['arms'].items() if name.startswith('independent/'))
    for name, pending in [('combination/01-R1',81),('combination/02-RP100',34),('combination/03-RP100',2)]:
        assert result['arms'][name]['shutdown']['pending_semantic_tasks'] == pending
        assert result['arms'][name]['strict_zero_queue_stop'] is False
    assert 'speculative_start_delay_ms: 0' in (ROOT/'config/recommended-overlay.yaml').read_text('utf-8')
    # This manifest excludes itself and its receipt to avoid a self hash cycle.
    ignored = {'FILES-SHA256.json', 'VALIDATION.json'}
    files = {p.relative_to(ROOT).as_posix():sha(p) for p in sorted(ROOT.rglob('*'))
             if p.is_file() and p.name not in ignored and '__pycache__' not in p.parts}
    (ROOT/'FILES-SHA256.json').write_text(json.dumps(files, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    receipt = dict(status='PASS', artifacts=len(files), input_files=len(inputs), arms=10, requests=16805,
        sources_verified=20, inherited_go_receipts_only=True, services_started=0, native_load_runs=0,
        production_patch='NONE; maintain existing default 0ms', formal_dg_acceptance='NOT_RUN')
    (ROOT/'VALIDATION.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(receipt))


if __name__ == '__main__':
    main()
