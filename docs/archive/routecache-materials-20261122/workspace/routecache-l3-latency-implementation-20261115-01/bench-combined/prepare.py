"""Freeze the coordinator-approved 18 one-minute, sequential comparison groups.

Preparation only: does not build binaries, contact HTTP, or launch services.
The candidate source_snapshot.json is supplied by the integration coordinator.
"""
import argparse, copy, hashlib, json, platform, time
from pathlib import Path

R = Path(__file__).resolve().parent
W = R.parent.parent
SOURCE = W / 'routecache-stage-delivery-20261106/ch15-main'
PRIOR = W / 'routecache-full-vs-baseline-20261115-01'
CLIENT = W / 'aiperf-mock-c200-60s-20261103-002925-0bb14c'
INPUT = PRIOR / 'inputs.jsonl'
LABELS = PRIOR / 'labels.jsonl'
PRIMES = PRIOR / 'primes.json'
BIN = PRIOR / 'bin'

def save(name, value):
    p = R / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def changed(a, b, prefix=''):
    if isinstance(a, dict) and isinstance(b, dict):
        return [p for k in sorted(set(a) | set(b))
                for p in changed(a.get(k), b.get(k), (prefix + '.' if prefix else '') + k)]
    return [] if a == b else [prefix]

def gateway_for(arm):
    return Path(arm['gateway_binary'])

def plan(budget_ms=100):
    assert budget_ms > 0
    parent = read(PRIOR / 'manifest.json')
    arms, configs, comparisons = [], {}, []
    for concurrency, prior_name in [(32, 'routecache-module-ablation-c32-20261115-01'),
                                    (128, 'routecache-module-ablation-c128-20261114-01')]:
        isolated = W / prior_name / 'configs'
        baseline = read(isolated / 'B0.json')
        l3only = read(isolated / 'M8_serial.json')
        full = read(PRIOR / 'configs' / f'C{concurrency}_FULL_STAGED.json')
        assert not baseline['cache']['enabled'] and l3only['cache']['l3']['enabled']
        assert l3only['cache']['l3']['stage1']['enabled'] is False
        assert full['cache']['l3']['stage1']['enabled'] is True
        specifications = [
            ('ISO_B0', 'A-isolated', '原版：可选模块全部关闭基线', baseline, False, False, None, None),
            ('ISO_ORIG_L3_ONLY', 'A-isolated', '原版：仅缓存/L3，legacy 串行', l3only, False, True, 'ISO_B0', 'ISO_B0'),
            ('ISO_CAND_L3_BOUNDED_OVERLAP', 'A-isolated', f'候选：仅缓存/L3，staged+overlap+总预算{budget_ms}ms', l3only, True, True, 'ISO_B0', 'ISO_ORIG_L3_ONLY'),
            ('FULL_NO_L3', 'B-full', '候选：主模块全开，仅关闭L3', full, True, False, None, None),
            ('ORIG_FULL_STAGED', 'B-full', '原版：主模块全开，staged，不重叠/无同步预算', full, False, True, 'FULL_NO_L3', None),
            ('CAND_FEEDBACK_ONLY', 'B-full', '候选代码：主模块全开，不重叠/无同步预算', full, True, True, 'FULL_NO_L3', 'ORIG_FULL_STAGED'),
            ('CAND_BUDGET_ONLY', 'B-full', f'候选代码：主模块全开，仅增加{budget_ms}ms总预算', full, True, True, 'FULL_NO_L3', 'CAND_FEEDBACK_ONLY'),
            ('CAND_BOUNDED_OVERLAP', 'B-full', f'候选代码：主模块全开，总预算{budget_ms}ms并重叠回源', full, True, True, 'FULL_NO_L3', 'CAND_BUDGET_ONLY'),
            ('FULL_NO_L3_END', 'B-full', '候选：结束控制，主模块全开仅关闭L3', full, True, False, 'FULL_NO_L3', 'FULL_NO_L3'),
        ]
        for suffix, phase, title, template, candidate, semantic, reference, predecessor in specifications:
            cfg = copy.deepcopy(template)
            if suffix.endswith('L3_BOUNDED_OVERLAP'):
                cfg['cache']['l3'].update(execution_core='staged', overlap_upstream=True, sync_budget_ms=budget_ms)
            elif suffix.startswith('FULL_NO_L3'):
                cfg['cache']['l3']['enabled'] = False
            elif suffix == 'CAND_BUDGET_ONLY':
                cfg['cache']['l3']['sync_budget_ms'] = budget_ms
            elif suffix == 'CAND_BOUNDED_OVERLAP':
                cfg['cache']['l3'].update(sync_budget_ms=budget_ms, overlap_upstream=True)
            name = f'C{concurrency}_{suffix}'
            config_key = name
            configs[config_key] = cfg
            arm = dict(name=name, title=title, phase=phase, mode='round_robin' if phase == 'A-isolated' else 'dynamic',
                       concurrency=concurrency, full=phase == 'B-full', semantic=semantic,
                       candidate=candidate, gateway_binary=None,
                       reference=f'C{concurrency}_{reference}' if reference else None,
                       change_reference=f'C{concurrency}_{predecessor}' if predecessor else None,
                       enabled=(['cache', 'cache.l3'] if semantic else []) if phase == 'A-isolated' else
                               [x for x in parent['arms'][2]['enabled'] if semantic or x != 'cache.l3'])
            arms.append(arm)
            if predecessor:
                changes = changed(configs[f'C{concurrency}_{predecessor}'], cfg)
                comparisons.append(dict(arm=name, reference=arm['change_reference'], config_changes=changes,
                                        binary_changes=candidate != next(a['candidate'] for a in arms if a['name'] == arm['change_reference'])))
        # The two full candidate knob comparisons must each change one field only.
        cmp = {x['arm']: x for x in comparisons}
        assert cmp[f'C{concurrency}_CAND_FEEDBACK_ONLY']['config_changes'] == []
        assert cmp[f'C{concurrency}_CAND_BUDGET_ONLY']['config_changes'] == ['cache.l3.sync_budget_ms']
        assert cmp[f'C{concurrency}_CAND_BOUNDED_OVERLAP']['config_changes'] == ['cache.l3.overlap_upstream']
        assert cmp[f'C{concurrency}_FULL_NO_L3_END']['config_changes'] == []
        # Preserve all other settings and safety thresholds byte-for-byte in each template.
        for arm in [a for a in arms if a['concurrency'] == concurrency and a['semantic']]:
            cfg = configs[arm['name']]
            assert cfg['cache']['l3']['max_concurrent_queries'] == 4
            assert cfg['cache']['l3']['query_budget_ms'] == 1000
            assert cfg['cache']['l3']['score'] == full['cache']['l3']['score']
    return arms, configs, comparisons

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--candidate', type=Path)
    parser.add_argument('--source-snapshot', type=Path, default=R.parent / 'source_snapshot.json')
    parser.add_argument('--budget-ms', type=int, default=100)
    parser.add_argument('--plan-only', action='store_true')
    args = parser.parse_args()
    begin = time.perf_counter()
    arms, configs, comparisons = plan(args.budget_ms)
    metadata = dict(groups=18, sequence=[a['name'] for a in arms], arms=arms, comparisons=comparisons,
                    phases=['A-isolated: original optional-off vs original/candidate L3-only',
                            'B-full: conditional L3-off vs full variants; distinct from optional-off baseline'],
                    runtime_owner='integration coordinator only; no concurrent groups',
                    budget_note=f'{args.budget_ms}ms is a preselected experimental candidate, not a validated optimum',
                    source_note='candidate code includes every integration change in supplied source_snapshot; binary comparison is not automatically a pure M11 effect')
    save('plan.json', metadata)
    if args.plan_only:
        print('PLAN_ONLY 18 groups; no manifest frozen, services or HTTP not used')
        return
    assert not (R / 'manifest.json').exists(), 'manifest already frozen; preserve it'
    assert args.candidate and args.candidate.is_absolute() and args.candidate.is_file(), '--candidate must name built candidate gateway.exe'
    assert args.source_snapshot.is_absolute() and args.source_snapshot.is_file(), 'coordinator source snapshot required'
    parent = read(PRIOR / 'manifest.json')
    for path, key in [(INPUT, 'inputs_sha256'), (LABELS, 'labels_sha256'), (PRIMES, 'prime_sha256')]:
        assert sha(path) == parent[key], f'changed prior input: {path}'
    for name, digest in parent['binaries'].items():
        assert sha(BIN / name) == digest, f'changed prior binary: {name}'
    for name in ['configs', 'runs', 'temp', 'mmap']:
        (R / name).mkdir(exist_ok=True)
    for arm in arms:
        arm['gateway_binary'] = str(args.candidate if arm['candidate'] else BIN / 'gateway.exe')
        save('configs/' + arm['name'] + '.json', configs[arm['name']])
    assets = [W / 'tools/l3/qdrant/qdrant.exe', W / 'tools/l3/llamacpp/llama-server.exe',
              W / 'tools/l3/models/bge-small-zh-v1.5-f16.gguf', W / 'tools/l3/models/bge-reranker-base-q4_k_m.gguf']
    artifacts = {str(BIN / name): digest for name, digest in parent['binaries'].items()}
    artifacts.update({str(args.candidate): sha(args.candidate)})
    artifacts.update({str(path): sha(path) for path in assets})
    manifest = dict(schema='l3-latency-implementation-sequential-v1', created_unix=time.time(),
                    source=str(SOURCE), original_source_commit=parent['source_commit'],
                    original_source_sha256=parent['source_sha256'], source_snapshot_path=str(args.source_snapshot),
                    source_snapshot_sha256=sha(args.source_snapshot), candidate_source_snapshot=read(args.source_snapshot),
                    candidate_binary=str(args.candidate), artifacts=artifacts,
                    inputs_path=str(INPUT), labels_path=str(LABELS), primes_path=str(PRIMES),
                    inputs_sha256=parent['inputs_sha256'], labels_sha256=parent['labels_sha256'], prime_sha256=parent['prime_sha256'],
                    config_sha256={a['name']: sha(R / 'configs' / (a['name'] + '.json')) for a in arms},
                    arms=arms, configuration_comparisons=comparisons, mock=parent['mock'],
                    aiperf_exe=parent['aiperf_exe'], aiperf_version=parent['aiperf_version'],
                    concurrency=[32, 128], dispatch_seconds=60, grace_seconds=120, seed=parent['seed'],
                    output_work_units=128, prime_per_arm=4, platform=platform.platform(),
                    parent_manifest_sha256=sha(PRIOR / 'manifest.json'),
                    harness_sha256={n: sha(R / n) for n in ['prepare.py', 'run.py', 'analyze.py', 'report.py', 'verify.py']},
                    timings=dict(preparation_seconds=time.perf_counter() - begin),
                    limitations=['single 60-second window per exact configuration; ending L3-off control detects limited order drift',
                                 'closed-loop replacement load; different numbers of frozen input prefix rows are consumed',
                                 '100ms budget is a preselected candidate; no tuned optimum claim',
                                 'candidate binary contains all code changes in source snapshot, not necessarily M11 alone',
                                 'Mock work units and replay TPOT are not real-model tokenizer/decode performance',
                                 'local cancellation does not prove remote work release; extra upstream starts and terminal statuses reported separately',
                                 'Mock echo checks and zero NEW reuse do not prove semantic answer correctness on real workloads'])
    save('manifest.json', manifest)
    print('FROZEN', len(arms), 'groups; candidate SHA256', sha(args.candidate))

if __name__ == '__main__':
    main()
