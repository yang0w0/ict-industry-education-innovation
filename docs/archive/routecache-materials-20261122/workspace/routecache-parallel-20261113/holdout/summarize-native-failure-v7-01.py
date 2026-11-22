"""Read-only reconciliation of the single frozen v7 startup failure."""
from pathlib import Path
import hashlib
import json
import time
from native_run import verify_native

ROOT = Path(__file__).resolve().parent
RUN = ROOT / 'native/runs/native-v7-01'
OBSERVER = ROOT / 'native/observer-native-v7-01'

def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def save(p, value):
    payload = json.dumps(value, ensure_ascii=True, indent=2) + '\n'
    if p.exists():
        assert read(p) == value, str(p)
    else:
        p.write_text(payload, encoding='utf-8')

def main():
    seal = verify_native()
    batch = read(RUN / 'BATCH.json')
    failed = read(RUN / 'FAILED.json')
    window = read(ROOT / 'performance-window.json')
    processes = read(RUN / 'POST-PROCESS-AUDIT.json')
    ports = read(RUN / 'POST-PORT-AUDIT.json')
    assert batch['status'] == 'FAILED' and failed == {'error': 'qdrant readiness', 'error_type': 'TimeoutError'}
    assert batch['native_seal_sha256'] == seal and window['state'] == 'RELEASED'
    assert len(batch['closures']) == 3 and not batch['any_forced']
    assert all(c['terminal'] and not c['forced'] for c in batch['closures'])
    assert not processes['remaining_owned_processes'] and not processes['listeners']
    assert all(v == 'BINDABLE' for v in ports['ports'].values())
    assert not list(RUN.glob('*/seed/observations.jsonl'))
    assert not list(RUN.glob('*/query/observations.jsonl'))
    assert not list(RUN.glob('*/gateway-*-started.json'))
    log = (RUN / 'native-v7-G0-v1/qdrant.log').read_text(encoding='utf-8', errors='replace')
    assert 'Config file via --config-path is not found:' in log
    assert 'HTTP listening on 6333' in log and 'gRPC listening on 6334' in log
    samples = [json.loads(line) for line in (OBSERVER / 'process-samples.jsonl').read_text(encoding='utf-8-sig').splitlines()]
    assert samples[0]['event'] == 'START' and samples[-1]['event'] == 'CLOSED'
    owned = {c['pid'] for c in batch['closures']}
    external = {}
    for sample in samples:
        for p in sample.get('processes', []):
            if p['pid'] in owned:
                continue
            entry = external.setdefault(str(p['pid']), {'pid': p['pid'], 'name': p['name'], 'first_sample_unix_ms': sample['unix_ms'], 'last_sample_unix_ms': sample['unix_ms'], 'cpu_first': p.get('cpu_seconds'), 'cpu_last': p.get('cpu_seconds')})
            entry.update(last_sample_unix_ms=sample['unix_ms'], cpu_last=p.get('cpu_seconds'))
    closure = {'status': 'OWNED_PROCESSES_TERMINAL_PORTS_FREE', 'process_closures': batch['closures'], 'all_owned_terminal': True, 'forced_termination': False, 'exit_code_note': '3221225786 is the observed console-interrupt exit; no gateway was launched and strict 8-second gateway drain was NOT_RUN', 'port_audit': ports, 'process_audit': processes, 'gateway_strict_drain': 'NOT_RUN', 'batch_sha256': sha(RUN / 'BATCH.json')}
    integrity = {'status': 'SEALED_INPUT_CANDIDATE_SUPPORT_HASHES_UNCHANGED', 'native_seal_sha256': seal, 'input_seal_sha256': sha(ROOT / 'public/SEAL.json'), 'evaluator_seal_sha256': sha(ROOT / 'public/EVALUATOR-SEAL.json'), 'terminal_reserve_parent_sha256': sha(ROOT / 'terminal-blind-v1/public/SEAL.json'), 'terminal_reserve_final_sha256': sha(ROOT / 'terminal-blind-v1/public/FINAL-SEAL.json'), 'terminal_reserve_opened': (ROOT / 'terminal-blind-v1/OPEN.json').exists(), 'seed_or_query_requests': 0, 'readonly_database_invariance_gate': 'NOT_RUN', 'database_note': 'Qdrant created startup metadata under the new private run cwd/storage after ignoring its config. No seed/query or candidate cache write path ran. This is not a measured zero-write/read-only gate.'}
    assert integrity['terminal_reserve_parent_sha256'] == '3f830d37cdae3b1c6e393568db17f6dfc5f1f1d1f7a9c8ba6307b72840f8d685'
    assert integrity['terminal_reserve_final_sha256'] == '65a033bdffd18029ba314ff7805b5ceaa382841466f203663eb6f7ca694fe84f' and not integrity['terminal_reserve_opened']
    result = {'run': 'native-v7-01', 'status': 'STARTUP_FAILED_BEFORE_BUSINESS_REQUESTS', 'native_correctness': 'NOT_RUN', 'formal_performance': 'NOT_TESTED', 'failure': failed, 'native_seal_sha256': seal, 'business_requests': 0, 'arms': {n: {'planned_seeds': 60, 'planned_queries': 576, 'executed_seeds': 0, 'executed_queries': 0, 'correct_l3': None, 'wrong_reuse': None, 'safe_origin': None, 'candidate_rejection': None, 'phase': 'QDRANT_STARTUP_FAILED' if i == 0 else 'NOT_STARTED'} for i, n in enumerate(['native-v7-G0-v1', 'native-v7-guard-v1'])}, 'cause_observed': 'Existing qdrant.json was not recognized by Qdrant config loader; private-port readiness timed out after fallback to default 6333/6334. No candidate correctness conclusion.', 'external_overlap': {'sample_interval_seconds': 2, 'scope': 'go/compile/link/gateway*/llama-server/qdrant/mock-backend*/aiperf* processes', 'external_processes_observed': list(external.values()), 'http_impact': 'NOT_APPLICABLE_NO_BUSINESS_HTTP', 'background_impact': 'NOT_ESTABLISHED', 'limitation': 'Sampling cannot exclude sub-interval processes or unmonitored applications; no claim of universally contention-free execution', 'raw_samples_sha256': sha(OBSERVER / 'process-samples.jsonl')}, 'evaluation_exit_code': read(RUN / 'EVALUATE-EXIT.json')['exit_code'], 'evaluation_note': 'Original evaluator --publish refused the incomplete batch; no ordinary candidate result was published', 'closures': 'public/NATIVE-native-v7-01-CLOSURE.json', 'integrity': 'public/NATIVE-native-v7-01-INTEGRITY.json'}
    for suffix, value in [('FAILURE', result), ('CLOSURE', closure), ('INTEGRITY', integrity)]:
        save(ROOT / f'public/NATIVE-native-v7-01-{suffix}.json', value)
    inventory = {p.relative_to(ROOT).as_posix(): sha(p) for base in [RUN, OBSERVER] for p in base.rglob('*') if p.is_file() and p.name not in ('RAW-FILES.json', 'STOP')}
    save(RUN / 'RAW-FILES.json', inventory)
    returned = {'state': 'RELEASED', 'request': 'holdout-native-v1', 'run': 'native-v7-01', 'grant_consumed': True, 'grant_sha256': sha(RUN / 'WINDOW-GRANT.json'), 'result': result['status'], 'native_correctness': 'NOT_RUN', 'business_requests': 0, 'all_owned_processes_terminal': True, 'forced_termination': False, 'seven_private_ports_and_default_6333_6334_bindable': True, 'raw_inventory_sha256': sha(RUN / 'RAW-FILES.json'), 'public_receipts': {f'public/NATIVE-native-v7-01-{s}.json': sha(ROOT / f'public/NATIVE-native-v7-01-{s}.json') for s in ['FAILURE', 'CLOSURE', 'INTEGRITY']}, 'ended_unix': batch['ended_unix'], 'no_restart_authorized_by_this_return': True}
    save(ROOT / 'WINDOW-RETURN-native-v7-01.json', returned)
    print(json.dumps({'status': result['status'], 'business_requests': 0, 'external_processes_sampled': len(external), 'closure': closure['status'], 'original_seals': 'UNCHANGED', 'return_sha256': sha(ROOT / 'WINDOW-RETURN-native-v7-01.json')}))

if __name__ == '__main__':
    main()
