"""Reconcile a completed single-use native batch and its actual cleanup."""
from pathlib import Path
import hashlib
import json
from native_run_yaml_v4 import verify_native

ROOT = Path(__file__).resolve().parent
RUN = ROOT / 'native/runs/native-v7-yaml-02'
OBSERVER = ROOT / 'native/observer-native-v7-yaml-02'

def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

def save_once(path, value):
    if path.exists():
        assert read(path) == value, str(path)
    else:
        path.write_text(json.dumps(value, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')

def main():
    support = verify_native()
    assert support == '7f5d9226c8bb691af9c53e9e9066772a5c6f70d75ecdc3d58e06793aa7c8a3ca'
    batch = read(RUN / 'BATCH.json')
    window = read(ROOT / 'performance-window.json')
    grant = read(RUN / 'WINDOW-GRANT.json')
    result = read(ROOT / 'public/NATIVE-native-v7-yaml-02.json')
    assert batch['status'] == 'COMPLETE' and batch['native_seal_sha256'] == support
    assert window['state'] == 'RELEASED' and window['all_subprocesses_terminal']
    assert result['native_seal_sha256'] == support and result['mode'] == 'NATIVE_HTTP_CLOSED_SYNTHETIC_ORIGIN'
    assert not batch['any_forced'] and all(c['terminal'] and not c['forced'] for c in batch['closures'])
    process = read(RUN / 'POST-PROCESS-AUDIT.json')
    ports = read(RUN / 'POST-PORT-AUDIT.json')
    assert not process['remaining_owned_processes'] and not process['listeners']
    assert all(v == 'BINDABLE' for v in ports['ports'].values())
    pins = read(RUN / 'DEPENDENCIES-RUNTIME.json')
    for name, pin in pins.items():
        assert sha(Path(name)) == pin['sha256'], name
    samples = [json.loads(line) for line in (OBSERVER / 'process-samples.jsonl').read_text(encoding='utf-8-sig').splitlines()]
    assert samples[0]['event'] == 'START' and samples[-1]['event'] == 'CLOSED'
    owned = {c['pid'] for c in batch['closures']}
    external = {}
    for sample in samples:
        for p in sample.get('processes', []):
            if p['pid'] in owned:
                continue
            item = external.setdefault(str(p['pid']), {'pid': p['pid'], 'name': p['name'], 'first_sample_unix_ms': sample['unix_ms'], 'last_sample_unix_ms': sample['unix_ms'], 'cpu_first': p.get('cpu_seconds'), 'cpu_last': p.get('cpu_seconds')})
            item.update(last_sample_unix_ms=sample['unix_ms'], cpu_last=p.get('cpu_seconds'))
    arms = {}
    for name in ['native-v7-G0-v1', 'native-v7-guard-v1']:
        folder = RUN / name
        receipt = read(folder / 'RUN.json')
        closed = read(folder / 'CLOSED.json')
        seed_stats = read(folder / 'seed-final-stats.json')
        query_stats = read(folder / 'query-final-stats.json')
        initial = read(folder / 'INITIAL-BANK.json')
        final = read(folder / 'FINAL-BANK.json')
        assert receipt['seed_records'] == 60 and receipt['query_records'] == 576
        assert closed['success'] and closed['all_terminal'] and not closed['any_forced']
        assert initial == final
        strict = {phase: read(folder / ('gateway-' + phase + '-closed.json')) for phase in ['seed', 'readonly']}
        assert all(v['strict_shutdown_pass'] for v in strict.values())
        assert query_stats.get('stores', 0) == query_stats['semantic_l3'].get('stores', 0) == 0
        assert not any(query_stats.get('layer_hits', {}).values())
        arms[name] = {'seed_denominator': 60, 'query_denominator': 576, 'seed_semantic_store_counter': seed_stats['semantic_l3'].get('stores'), 'persisted_points_before_query': len(initial), 'persisted_points_after_query': len(final), 'query_semantic_store_counter': query_stats['semantic_l3'].get('stores'), 'query_exact_store_counter': query_stats.get('stores'), 'bank_unchanged': True, 'initial_bank_sha256': sha(folder / 'INITIAL-BANK.json'), 'final_bank_sha256': sha(folder / 'FINAL-BANK.json'), 'gateway_closures': strict, 'per_seed_enqueue_Put_identity': 'NOT_EXPORTED_AS_A_COMPLETE_PER_SEED_EVENT_CHAIN', 'seed_and_query_receipt_sha256': sha(folder / 'RUN.json')}
    closure = {'status': 'ALL_OWNED_TERMINAL_PORTS_FREE_STRICT_GATEWAYS_PASSED', 'batch_sha256': sha(RUN / 'BATCH.json'), 'process_closures': batch['closures'], 'forced_termination': False, 'strict_gateway_drain_limit_ms': 8000, 'process_audit': process, 'port_audit': ports, 'note': 'Gateway seed/readonly strict shutdown is verified separately. Dependency console-interrupt exit codes are retained without calling them exit0.'}
    integrity = {'status': 'READONLY_BANKS_AND_FROZEN_INPUT_CANDIDATES_VERIFIED', 'native_support_seal_sha256': support, 'input_seal_sha256': sha(ROOT / 'public/SEAL.json'), 'evaluator_seal_sha256': sha(ROOT / 'public/EVALUATOR-SEAL.json'), 'runtime_dependencies_receipt_sha256': sha(RUN / 'DEPENDENCIES-RUNTIME.json'), 'runtime_dependencies_rehashed_after_cleanup': True, 'arms': arms, 'new_terminal_set_opened_by_this_run': False, 'scope': 'Only frozen v7/v3; no product writes, tuning, benchmark or new terminal candidate execution'}
    method = {'kind': 'ONE_C1_FROZEN_V7_V3_NATIVE_CORRECTNESS_DIAGNOSTIC', 'grant_sha256': sha(RUN / 'WINDOW-GRANT.json'), 'request_sha256': grant['request_sha256'], 'support_seal_sha256': support, 'source_zip_sha256': grant['source_zip_sha256'], 'binary_sha256': grant['binary_sha256'], 'actual_wall_seconds_including_cleanup': round(batch['ended_unix'] - window['started_unix'], 3), 'request_initiation_budget_seconds': 900, 'startup_included_in_budget': True, 'cleanup_may_extend_budget': True, 'actual_arms': {name: {'seeds': 60, 'readonly_queries': 576} for name in arms}, 'models': 'Real BGE embedding/reranker, 4 CPU threads each; actual executables and GGUFs bound before requests and rehashed', 'store': 'Separate new Qdrant database/collection per arm; drained seed gateway then readonly restart', 'reviewer': 'Original text-independent cyclic synthetic judge, no GT/IDs supplied to its decision', 'origin': '400ms closed exact oracle; delivery evidence reconciled by full request hash and received-sequence interval', 'safety_utility_health': {k: result[k] for k in ['status', 'safety_pass', 'utility_pass', 'health_pass', 'nonexact_rate_loss']}, 'formal_performance': 'NOT_TESTED', 'limitations': 'No real-model truth/hallucination guarantee, final v11/vNext validation, or formal paired D/G TTFT/TPOT acceptance', 'external_overlap': {'sampling_interval_seconds': 2, 'observed_external_matching_processes': list(external.values()), 'sample_scope': 'go/compile/link/gateway*/llama-server/qdrant/mock-backend*/aiperf*', 'samples_sha256': sha(OBSERVER / 'process-samples.jsonl'), 'impact': 'Assess against original HTTP/background evidence if overlap exists; no universal no-contention claim', 'limitation': 'Cannot exclude sub-interval processes or unmonitored applications'}}
    for suffix, value in [('CLOSURE', closure), ('INTEGRITY', integrity), ('METHOD', method)]:
        save_once(ROOT / f'public/NATIVE-native-v7-yaml-02-{suffix}.json', value)
    inventory = {p.relative_to(ROOT).as_posix(): sha(p) for base in [RUN, OBSERVER] for p in base.rglob('*') if p.is_file() and p.name not in ('RAW-FILES.json', 'STOP')}
    save_once(RUN / 'RAW-FILES.json', inventory)
    returned = {'state': 'RELEASED', 'request': 'holdout-native-v1', 'run': 'native-v7-yaml-02', 'grant_consumed': True, 'grant_sha256': sha(RUN / 'WINDOW-GRANT.json'), 'result': result['status'], 'safety_pass': result['safety_pass'], 'utility_pass': result['utility_pass'], 'health_pass': result['health_pass'], 'business_requests': 1272, 'arms': {name: {'seeds': 60, 'readonly_queries': 576} for name in arms}, 'all_owned_processes_terminal': True, 'forced_termination': False, 'strict_gateway_drain_pass': True, 'readonly_banks_unchanged': True, 'seven_private_ports_and_default_6333_6334_bindable': True, 'raw_inventory_sha256': sha(RUN / 'RAW-FILES.json'), 'public_receipts': {f'public/NATIVE-native-v7-yaml-02{s}': sha(ROOT / f'public/NATIVE-native-v7-yaml-02{s}') for s in ['.json', '.md', '-CLOSURE.json', '-INTEGRITY.json', '-METHOD.json']}, 'ended_unix': batch['ended_unix'], 'no_retry_authorized_by_this_return': True}
    save_once(ROOT / 'WINDOW-RETURN-native-v7-yaml-02.json', returned)
    print(json.dumps({'status': result['status'], 'safety_pass': result['safety_pass'], 'utility_pass': result['utility_pass'], 'health_pass': result['health_pass'], 'arms': {name: {'seed_stores': value['seed_semantic_store_counter'], 'points': value['persisted_points_before_query'], 'readonly_stores': value['query_semantic_store_counter']} for name, value in arms.items()}, 'external_processes_sampled': len(external), 'return_sha256': sha(ROOT / 'WINDOW-RETURN-native-v7-yaml-02.json')}))

if __name__ == '__main__':
    main()
