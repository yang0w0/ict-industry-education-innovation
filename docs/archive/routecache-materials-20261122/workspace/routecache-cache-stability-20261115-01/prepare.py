"""Freeze the 32-window cache-only stability campaign. Preparation is offline."""
import argparse
import copy
import hashlib
import json
import time
from pathlib import Path

R = Path(__file__).resolve().parent
W = R.parent
PRIOR = W / 'routecache-l3-latency-implementation-20261115-01'
SOURCE = W / 'routecache-stage-delivery-20261106/ch15-main'
CLIENT = W / 'aiperf-mock-c200-60s-20261103-002925-0bb14c'
PARENT_MANIFEST = PRIOR / 'bench/manifest.json'
PARENT = json.loads(PARENT_MANIFEST.read_text('utf-8-sig'))
INPUT, LABELS, PRIMES = [Path(PARENT[k]) for k in ['inputs_path', 'labels_path', 'primes_path']]
BIN = W / 'routecache-full-vs-baseline-20261115-01/bin'
EXPECTED_CANDIDATE = 'f1b33051abfc803544414f19569c7169795e216a9184540adf4949006f4aaaf2'

def read(path):
    return json.loads(Path(path).read_text('utf-8-sig'))

def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def save(name, value):
    path = R / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

def gateway_for(arm):
    return Path(arm['gateway_binary'])

def changed(a, b, prefix=''):
    if isinstance(a, dict) and isinstance(b, dict):
        return [path for key in sorted(set(a) | set(b)) for path in
                changed(a.get(key), b.get(key), (prefix + '.' if prefix else '') + key)]
    return [] if a == b else [prefix]

def plan():
    arms, configs, proofs = [], {}, []
    for concurrency in [32, 128]:
        full_cache_path = PRIOR / 'bench/configs' / (f'C{concurrency}_CAND_BOUNDED_OVERLAP.json')
        fixed_cache = read(full_cache_path)['cache']
        for scenario in ['ISO', 'FULL']:
            template_name = (f'C{concurrency}_ISO_CAND_L3_BOUNDED_OVERLAP' if scenario == 'ISO'
                             else f'C{concurrency}_CAND_BOUNDED_OVERLAP')
            template_path = PRIOR / 'bench/configs' / (template_name + '.json')
            template = read(template_path)
            # M0's current freeze uses one complete cache candidate in both
            # scenarios. ISO changes only the surrounding optional modules/RR.
            template['cache'] = copy.deepcopy(fixed_cache)
            l3 = template['cache']['l3']
            assert template['cache']['enabled'] is True and l3['enabled'] is True
            assert l3['execution_core'] == 'staged' and l3['overlap_upstream'] is True
            assert l3['sync_budget_ms'] == 100 and l3['max_concurrent_queries'] == 4 and l3['query_budget_ms'] == 1000
            assert l3['score']['threshold'] == .92 and l3['score']['margin'] == .08
            assert template['routing']['strategy'] == 'weighted_cost'
            if scenario == 'ISO':
                assert not any(template[k]['enabled'] for k in ['prefix', 'rate_limit', 'retry', 'metrics'])
                assert template['logging']['access_log'] is False and l3['stage1']['enabled'] is True
            else:
                assert all(template[k]['enabled'] for k in ['prefix', 'rate_limit', 'retry', 'metrics'])
                assert template['logging']['access_log'] is True and l3['stage1']['enabled'] is True
            a, b = copy.deepcopy(template), copy.deepcopy(template)
            a['cache']['enabled'] = a['cache']['l3']['enabled'] = False
            assert changed(a, b) == ['cache.enabled', 'cache.l3.enabled']
            for block_index, block in enumerate(['ABBA', 'BAAB'], 1):
                block_names = [f'C{concurrency}_{scenario}_{block}_W{i}_{letter}' for i, letter in enumerate(block, 1)]
                for order, (letter, name) in enumerate(zip(block, block_names), 1):
                    cfg = copy.deepcopy(a if letter == 'A' else b)
                    configs[name] = cfg
                    pair_order = (order - 1) // 2 + 1
                    adjacent_indices = [0, 1] if pair_order == 1 else [2, 3]
                    a_name = next(block_names[i] for i in adjacent_indices if block[i] == 'A')
                    pair_id = f'C{concurrency}_{scenario}_{block}_P{pair_order}'
                    arms.append(dict(name=name, title=f'{concurrency} / {scenario} / {block} / W{order} / cache {letter}',
                                     concurrency=concurrency, scenario=scenario, block=block, block_index=block_index,
                                     order=order, arm=letter, pair_id=pair_id, pair_order=pair_order,
                                     scene_pair_index=(block_index - 1) * 2 + pair_order, sequence_global=len(arms) + 1,
                                     phase='cache-stability', mode='round_robin' if scenario == 'ISO' else 'dynamic',
                                     full=scenario == 'FULL', semantic=letter == 'B', candidate=True,
                                     gateway_binary=PARENT['candidate_binary'], reference=a_name if letter == 'B' else None,
                                     bootstrap_environment_override={'AIPERF_SERVICE_REGISTRATION_TIMEOUT': '120'},
                                     enabled=['cache', 'cache.l3'] if letter == 'B' else []))
            proofs.append(dict(concurrency=concurrency, scenario=scenario, template=str(template_path), template_sha256=sha(template_path),
                               A_B_json_changes=changed(a, b), A_cache_flags=[False, False], B_cache_flags=[True, True],
                               routing='round_robin' if scenario == 'ISO' else 'weighted_cost',
                               fixed_nested_cache_config=True, stage1=l3['stage1']['enabled'],
                               complete_cache_template=str(full_cache_path), complete_cache_template_sha256=sha(full_cache_path)))
        iso_b = next(configs[a['name']]['cache'] for a in arms if a['concurrency'] == concurrency and a['scenario'] == 'ISO' and a['arm'] == 'B')
        full_b = next(configs[a['name']]['cache'] for a in arms if a['concurrency'] == concurrency and a['scenario'] == 'FULL' and a['arm'] == 'B')
        assert iso_b == full_b == fixed_cache
    assert len(arms) == 32
    assert [a['concurrency'] for a in arms] == [32] * 16 + [128] * 16
    for concurrency in [32, 128]:
        for scenario in ['ISO', 'FULL']:
            selected = [a for a in arms if a['concurrency'] == concurrency and a['scenario'] == scenario]
            assert [a['arm'] for a in selected] == list('ABBABAAB')
            assert sum(a['arm'] == 'A' for a in selected) == sum(a['arm'] == 'B' for a in selected) == 4
            assert len({a['pair_id'] for a in selected}) == 4
    return arms, configs, proofs

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan-only', action='store_true')
    args = parser.parse_args()
    assert not (R / 'manifest.json').exists(), 'campaign already frozen; never replace manifest or plan'
    started = time.perf_counter()
    arms, configs, proofs = plan()
    save('plan.json', dict(scope='cache gain stability only; no source or routing/prefill optimization', groups=32,
                           sequence=[a['name'] for a in arms], arms=arms, config_proofs=proofs,
                           pair_definition='adjacent W1/W2 and W3/W4; ABBA then BAAB, four paired A/B windows per scenario/concurrency',
                           A='cache.enabled=false and cache.l3.enabled=false',
                           B='cache.enabled=true and cache.l3.enabled=true',
                           owner='root only; sequential groups, all C32 before any C128'))
    if args.plan_only:
        print('PLAN_ONLY_PASS 32 groups; strict two-switch JSON difference; no HTTP/services/load')
        return
    admission = read(R / 'admission.json')
    assert admission['status'] == 'READ_ONLY_GATE_PASS' and admission['candidate_sha256'] == EXPECTED_CANDIDATE
    assert sha(PARENT['candidate_binary']) == EXPECTED_CANDIDATE
    assert sha(PARENT['source_snapshot_path']) == PARENT['source_snapshot_sha256']
    for path, key in [(INPUT, 'inputs_sha256'), (LABELS, 'labels_sha256'), (PRIMES, 'prime_sha256')]:
        assert sha(path) == PARENT[key]
    artifacts = dict(PARENT['artifacts'])
    # The current source tree is not a build input. The frozen candidate and
    # snapshot are reused; only this Python ownership helper is read at runtime.
    artifacts[str(SOURCE / 'deploy/final/local_stack.py')] = sha(SOURCE / 'deploy/final/local_stack.py')
    artifacts[PARENT['aiperf_exe']] = sha(PARENT['aiperf_exe'])
    client_code = CLIENT / 'venv/Lib/site-packages/aiperf'
    for name in ['common/environment.py', 'controller/multiprocess_service_manager.py',
                 'controller/system_controller.py', 'common/base_component_service.py']:
        artifacts[str(client_code / name)] = sha(client_code / name)
    if (R / 'scope-freeze.json').exists():
        artifacts[str(R / 'scope-freeze.json')] = sha(R / 'scope-freeze.json')
    for path, digest in artifacts.items():
        assert sha(path) == digest
    for name in ['configs', 'runs', 'temp', 'mmap']:
        (R / name).mkdir(exist_ok=True)
    for arm in arms:
        save('configs/' + arm['name'] + '.json', configs[arm['name']])
    manifest = dict(schema='cache-stability-abba-baab-v1', created_unix=time.time(), scope='cache stability only',
                    source=PARENT['source'], source_snapshot_path=PARENT['source_snapshot_path'],
                    source_snapshot_sha256=PARENT['source_snapshot_sha256'], candidate_source_snapshot=PARENT['candidate_source_snapshot'],
                    candidate_binary=PARENT['candidate_binary'], candidate_binary_sha256=EXPECTED_CANDIDATE, artifacts=artifacts,
                    inputs_path=str(INPUT), labels_path=str(LABELS), primes_path=str(PRIMES),
                    inputs_sha256=PARENT['inputs_sha256'], labels_sha256=PARENT['labels_sha256'], prime_sha256=PARENT['prime_sha256'],
                    arms=arms, config_sha256={a['name']: sha(R / 'configs' / (a['name'] + '.json')) for a in arms},
                    configuration_proofs=proofs, mock=PARENT['mock'], aiperf_exe=PARENT['aiperf_exe'], aiperf_version=PARENT['aiperf_version'],
                    dispatch_seconds=60, grace_seconds=120, concurrency=[32,128], seed=PARENT['seed'], prime_per_arm=4, output_work_units=128,
                    client_environment_override={'AIPERF_SERVICE_REGISTRATION_TIMEOUT': '120'},
                    primary_comparison='whole cache module A versus B, conditional on fixed ISO/FULL scenario; not L3-only marginal attribution',
                    admission_sha256=sha(R / 'admission.json'), parent_manifest_sha256=sha(PARENT_MANIFEST),
                    harness_sha256={name: sha(R / name) for name in ['prepare.py', 'run.py', 'analyze.py']},
                    timings=dict(preparation_seconds=time.perf_counter() - started),
                    limitations=['closed-loop fixed concurrency; windows consume different-length prefixes of the same frozen input',
                                 'four A/B pairs per scenario/concurrency are the independent comparison units, not individual requests',
                                 'HIT may start real upstream work under staged/overlap; all actual Mock receipt and cancellation cost retained',
                                 'no lower thresholds, different budget, input tuning or concurrency tuning to increase HITs',
                                 'Mock work units, cache replay TPOT and zero NEW reuse do not prove real-model decode performance or semantic answer correctness',
                                 'local cancellation does not prove remote compute release; missing measurements remain UNKNOWN'])
    save('manifest.json', manifest)
    print('FROZEN_CACHE_STABILITY', len(arms), 'groups; candidate', EXPECTED_CANDIDATE)

if __name__ == '__main__':
    main()
