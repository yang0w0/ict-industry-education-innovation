"""Close the resource-denied experiment without inventing native artifacts."""
import csv
import hashlib
import json
from pathlib import Path
import psutil

HERE = Path(__file__).resolve().parent
BASE = HERE.parent


def read(path):
    return json.loads(Path(path).read_text('utf-8'))


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    plan = read(HERE/'runner/plan.json')
    stop = read(HERE/'runner/plan-stop.json')
    admission = read(BASE/'dgc30/a01/admission.json')
    ledger = BASE/'load-ledger.jsonl'
    budget = read(HERE/'runner/budget-reservation.json')
    assert digest(ledger) == stop['ledger_sha256_unchanged'] == budget['ledger_sha256']
    assert digest(HERE/'runner/plan.json') == stop['plan_sha256']
    assert admission['admitted'] is False and admission['failures'] == ['aggregate_early_gate']
    assert stop['no_further_native_arms'] and stop['C30_pending_seconds'] == 0
    assert stop['unactivated_C30_reservation_released_seconds'] == 2000
    assert 86400-stop['charged_total_seconds']-stop['protected_seconds']-stop['C64_separately_pending_seconds'] == stop['unreserved_seconds'] == 19998
    arms = []
    for i, config in enumerate(plan['order'], 1):
        root = Path(plan['campaign_root'])/f'a{i:02d}'
        protocol = read(root/'protocol.json')
        assert protocol['plan_sha256'] == stop['plan_sha256']
        assert (protocol['concurrency'], protocol['workers'], protocol['record_processors']) == (30, 4, 2)
        assert not any((root/n).exists() for n in ('dispatch.json', 'result.json', 'c030'))
        arms.append({'arm': i, 'configuration': config, 'status': 'NOT_MEASURED_RESOURCE_DENIED',
            'issued': None, 'HIT': None, 'MISS': None, 'TTFT_avg_ms': None, 'TTFT_p50_ms': None,
            'TTFT_p95_ms': None, 'TTFT_p99_ms': None, 'TPOT_all_mean': None,
            'HIT_TPOT_mean': None, 'MISS_TPOT_mean': None, 'real_origin_Do': None,
            'actual_AIPerf_JSON': None, 'actual_AIPerf_CSV': None, 'actual_launch_CLI': None})
    for comparison in read(HERE/'results/verdict.json')['comparisons']:
        assert all(p['status'] == 'NOT_MEASURED' for p in comparison['pairs'])
    forbidden = {'gateway.exe', 'gateway-dg22.exe', 'gateway-b24-rebuilt.exe',
                 'mock-backend.exe', 'qdrant.exe', 'llama-server.exe', 'aiperf.exe'}
    alive = [p.info for p in psutil.process_iter(['pid', 'name', 'create_time']) if (p.info['name'] or '').lower() in forbidden]
    assert not alive
    with (HERE/'results/arm-status.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(arms[0]))
        writer.writeheader()
        writer.writerows(arms)
    value = {'passed': True, 'native_activated_arms': 0, 'new_business_requests': 0,
        'new_charge_seconds': 0, 'charged_total_seconds': 50762, 'ledger_unchanged': True,
        'no_benchmark_service_residuals': True, 'all_eight_protocols_match_plan': True,
        'resource_denial_and_reservation_release_verified': True,
        'all_three_primary_comparisons_unmeasured': True,
        'offline_review': str(HERE/'independent-runner-review-v3.json'),
        'audit': str(HERE/'independent-audit.json'), 'arms': arms}
    (HERE/'final-verification.json').write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', 'utf-8')
    paths = [HERE/n for n in ('RESULT.md', 'next-execution-prompt.txt', 'final-verification.json',
        'independent-audit.json', 'source-review.json', 'independent-runner-review-v3.json',
        'metadata-clarification.json', 'audit/AUDIT.md', 'audit/missing-slot-all.csv',
        'audit/missing-slot-fixed-input-deduplicated.csv', 'audit/prime-source-proof.json',
        'audit/evidence-sha256.json', 'runner/plan.json', 'runner/preregistration.json',
        'runner/plan-stop.json', 'runner/cost-adapter-regression.json', 'results/SUMMARY.json',
        'results/evidence-index.json', 'results/verdict.json', 'results/arm-status.csv')]
    paths += [BASE/'dgc30/a01'/n for n in ('admission.json', 'stable-headroom.json')]
    manifest = {'new_native_artifacts_generated': False, 'historical_raw_evidence_manifest': str(HERE/'audit/evidence-sha256.json'),
        'files': [{'path': str(p), 'bytes': p.stat().st_size, 'sha256': digest(p)} for p in paths]}
    (HERE/'evidence-index.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n', 'utf-8')
    print(json.dumps({k: value[k] for k in ('passed', 'native_activated_arms', 'new_business_requests', 'new_charge_seconds', 'charged_total_seconds', 'ledger_unchanged')}))


if __name__ == '__main__':
    main()
