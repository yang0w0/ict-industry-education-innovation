"""Offline-only deterministic preparation; never launches binaries or probes endpoints."""
import copy
import difflib
import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile

from protocol import read, require, sha

HERE = Path(__file__).resolve().parent
TASK = HERE.parent
WORK = TASK.parent
LEAD = WORK / 'routecache-parallel-20261113/cache-lead'
E2E = WORK / 'routecache-parallel-20261113/e2e/versions/final-replay-guard-v12-891-04'
OLD = WORK / 'l3-retrieval-opt-20261111-01'
PRIOR = OLD / 'aiperf-full-c32-2round-20261113-03'


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def ref(path):
    return {'path': str(path), 'sha256': sha(path)}


def main():
    anchor = LEAD / 'ENGINEERING891-GATE-BINDING-01.json'
    require(sha(anchor) == '8ba1e6f819472353d8a2d22303c67c6ed94ed296a06120badb77219ba60118cd', 'leader binding drift')
    matrix = LEAD / 'CACHE-MEMO-MATRIX-02.json'
    require(sha(matrix) == 'bb3ef8d0c131b0c992f508d1753e03187ae2cac10796bda72697dfa9ded76214', 'matrix drift')
    a = read(anchor)
    source_dir = WORK / 'routecache-parallel-20261113/answer/replay-guard-v12-02/delivery'
    source, source_map = source_dir / 'source.zip', source_dir / 'FILES-SHA256.json'
    require(sha(source) == a['source_zip_sha256'] and sha(source_map) == a['source_map_sha256'], 'source drift')
    with zipfile.ZipFile(source) as archive:
        contents = {n: hashlib.sha256(archive.read(n)).hexdigest() for n in archive.namelist() if not n.endswith('/')}
    require(len(contents) == 891 and contents == read(source_map) == read(E2E / 'FILES-SHA256.json'), '891 full map mismatch')
    support = HERE / 'support'
    support.mkdir(exist_ok=True)
    provenance = {}
    for name in ('owned_job.py', 'process_instances.py', 'json_persistence.py'):
        original = E2E / name
        body = original.read_text(encoding='utf-8-sig')
        if name == 'owned_job.py':
            body = body.replace("limits['wall_seconds_including_build_start_all_suites_signals_cleanup']", "limits['wall_seconds']")
            body = body.replace('assert len(self.allowed)==2', "assert len(self.allowed)==limits['cores']")
        if name != 'owned_job.py' or not (support/name).exists():
            (support / name).write_text(body, encoding='utf-8')
        provenance[name] = {'original': ref(original), 'prepared': ref(support / name),
            'delta': 'Explicit monotonic+wall budget, post-Create retained-root cleanup and unconditional final teardown; see exact local diff' if name == 'owned_job.py' else 'text copy; no semantic edits'}
        if name=='owned_job.py':
            (support/'owned_job.py.DIFF.txt').write_text(''.join(difflib.unified_diff(
                original.read_text(encoding='utf-8-sig').splitlines(True),
                (support/name).read_text(encoding='utf-8-sig').splitlines(True),
                fromfile=str(original),tofile=str(support/name))),encoding='utf-8')
    judge = support / 'mock_judge.py'
    shutil.copyfile(PRIOR / 'mock_judge.py', judge)
    measurement = (TASK / 'summarize_service.py').read_text(encoding='utf-8-sig')
    measurement = measurement.replace('import benchlib as b', "sys.path.insert(0,str(Path(__file__).resolve().parent.parent))\nimport benchlib as b")
    measurement = measurement.replace("root=b.ROOT/'service'/args.batch", 'root=Path(args.batch).resolve()')
    measurement = measurement.replace("destination=b.ROOT/args.out if args.out else root", "destination=Path(args.out).resolve() if args.out else root")
    measurement = measurement.replace("before={r['pid']:r for r in left['processes']}", "before={(r['pid'],r.get('create_time')):r for r in left['processes']}")
    measurement = measurement.replace("if row['pid'] in before:", "if (row['pid'],row.get('create_time')) in before:")
    measurement = measurement.replace("before[row['pid']]['cpu_seconds']", "before[(row['pid'],row.get('create_time'))]['cpu_seconds']")
    # Absence of a role at a boundary is UNKNOWN, never zero measured CPU.
    measurement = measurement.replace("lower=delta(innerleft,innerright);upper=delta(outerleft,outerright)",
        "lower=delta(innerleft,innerright);upper=delta(outerleft,outerright)\n    missing_cpu_roles=[role for role in ['gateway','qdrant','embedding','reranker','judge'] if role not in lower or role not in upper]")
    measurement = measurement.replace("service_ms_per_success_lower=1000*sum(lower.get(role,0) for role in roles)/len(successful),", "missing_roles=missing_cpu_roles,\n        service_ms_per_success_lower=None if missing_cpu_roles else 1000*sum(lower.get(role,0) for role in roles)/len(successful),")
    measurement = measurement.replace("service_ms_per_success_upper=1000*sum(upper.get(role,0) for role in roles)/len(successful),", "service_ms_per_success_upper=None if missing_cpu_roles else 1000*sum(upper.get(role,0) for role in roles)/len(successful),")
    (HERE / 'measurement.py').write_text(measurement, encoding='utf-8')
    controls = TASK / 'control-profiles-v13-891-01'
    controls.mkdir(exist_ok=True)
    configs = {}
    frozen = read(TASK / 'control-profiles-v12/FROZEN.json')
    for name, record in frozen['profiles'].items():
        src = TASK / 'control-profiles-v12' / record['path']
        require(sha(src) == record['sha256'], 'old fullCFG drift')
        shutil.copyfile(src, controls / record['path'])
        configs[name] = ref(controls / record['path'])
    bank_manifest = TASK / frozen['initial_bank_manifest']
    bank = TASK / 'banks/tagged-template'
    bank_bytes = sum((bank / name).stat().st_size for name in read(bank_manifest))
    external = {}
    for key, path in {
        'leader_anchor': anchor, 'matrix': matrix, 'source': source, 'source_map': source_map,
        'tested_source_map': E2E / 'FILES-SHA256.json',
        'gateway': Path(a['gateway_path']), 'mock': Path(a['mock_path']),
        'public_inputs': PRIOR / 'r1/inputs.jsonl', 'public_labels': PRIOR / 'r1/labels.jsonl',
        'original_manifest': PRIOR / 'r1/manifest.json', 'original_profile': PRIOR / 'full-profile.json',
        'bank_manifest': bank_manifest, 'bank_tag': bank / 'TAG-RECEIPT.json',
        'benchlib': TASK / 'benchlib.py', 'console': OLD / 'console_control_v5.py',
        'legacy_compare': PRIOR / 'local_compare.py', 'legacy_harness': OLD / 'harness.py',
        'local_stack': WORK / 'routecache-final-engineering-20261106/deploy/final/local_stack.py',
        'dependency_commands': OLD / 'dependencies/processes.json', 'qdrant_cfg': OLD / 'dependencies/qdrant.yaml',
        'qdrant': WORK / 'tools/l3/qdrant/qdrant.exe',
        'llama': WORK / 'tools/l3/llamacpp-cuda/llama-server.exe',
        'embedding_model': WORK / 'tools/l3/models/bge-small-zh-v1.5-f16.gguf',
        'rerank_model': WORK / 'tools/l3/models/bge-reranker-base-q4_k_m.gguf',
        'aiperf': WORK / 'aiperf-mock-c200-60s-20261103-002925-0bb14c/venv/Scripts/aiperf.exe',
        'python': Path(sys.executable),
    }.items():
        external[key] = ref(path)
    for key in ('public_result', 'public_return', 'race_result', 'race_return'):
        require(sha(Path(a[key]['path'])) == a[key]['sha256'], 'gate hash changed')
        external[key] = {'path': a[key]['path'], 'sha256': a[key]['sha256']}
    binding = {**{key: external[key] for key in ('source_map', 'tested_source_map', 'gateway', 'mock',
        'public_inputs', 'public_labels', 'original_manifest', 'bank_manifest',
        'public_result', 'public_return', 'race_result', 'race_return')},
        'source_zip_sha256': a['source_zip_sha256'], 'source_map_sha256': a['source_map_sha256'],
        'binaries': {'gateway.exe': a['gateway_sha256'], 'mock-backend.exe': a['mock_sha256']},
        'external_files': external, 'legacy_root': str(TASK), 'bank_template': str(bank),
        'root_lease': str(TASK / 'performance-window.json'),
        'lease_paths': [str(TASK / 'performance-window.json'), str(TASK / 'delegated-window.json'),
            str(WORK / 'routecache-origin-routing-goal-20261113-01/performance-window.json')]
            + [str(WORK / 'routecache-parallel-20261113' / name / 'performance-window.json')
               for name in ('answer', 'holdout', 'replicas', 'memo', 'speculation', 'e2e', 'acceptance')],
        'prep_fields': 'Old nested NOT_RUN/null fields preserved. Only actual RESULT top-level outcomes/binaries and verified source hashes bind this study.',
        'SSE892': 'EXCLUDED', 'source_verified_files': 891}
    limits = {'wall_seconds': 2400, 'return_reserve_seconds': 120, 'cores': 4,
        'job_private_commit_mib': 12288, 'sampled_tree_rss_threshold_mib': 12288,
        'disk_increment_mib': 16384, 'log_mib': 128,
        'shared_free_reserve_mib': 4096, 'return_free_reserve_mib': 1024}
    dependencies = []
    for item in read(OLD / 'dependencies/processes.json'):
        if item['role'] not in ('embedding', 'reranker'):
            continue
        command = list(item['command'])
        if '-tb' not in command:
            command.extend(['-tb', '4'])
        port = 28181 if item['role'] == 'embedding' else 28182
        dependencies.append({'role': item['role'], 'command': command,
            'health': f'http://127.0.0.1:{port}/health', 'ports': [port]})
    dependencies.append({'role': 'judge', 'command': [sys.executable, '-B', '-u', str(judge),
        '--host', '127.0.0.1', '--port', '29115', '--output', '<RUN>/judge-audit'],
        'health': 'http://127.0.0.1:29115/health', 'ports': [29115]})
    plan = {'state': 'PREPARED_NOT_AUTHORIZED_NOT_RUN', 'run_id': 'cache-891-ref-abba-01',
        'arm_order': ['G0', 'Gref', 'Gref', 'G0'], 'configs': configs, 'limits': limits,
        'per_arm_seconds_max': 480, 'shared_dependency_seconds_max': 240,
        'budget': {'runtime_preflight_seconds': 120, 'shared_dependency_seconds': 240,
            'four_arm_caps_seconds': 1920, 'verification_return_seconds': 120,
            'overlap_rule': 'Nested hard caps; total2400 overrides local caps; abort before another load if insufficient remaining time. No budget extension.'},
        'ports': [28090, 28181, 28182, 28333, 28334, 29111, 29112, 29113, 29114, 29115],
        'dependencies': dependencies, 'nodes': read(PRIOR / 'r1/manifest.json')['nodes'],
        'bank_copy_logical_bytes': bank_bytes, 'retained_bank_copies': 4,
        'disk_accounting': 'Stat logical baseline *all4 retained banks + actual growth hard16GiB cap; free >=cap+4GiB shared reserve+1GiB return reserve. No deletion/compression of history in this ticket.',
        'purpose': 'One contemporaneous engineeringABBA: reference maintenance/publication-wait+guard versus G0, measured tail/CPU/RPC/actual eviction/health. Not pure weights, final confirmation or formal D/G.',
        'required_followups': {'three_representatives': [
            {'candidate': n, 'planned_order': ['Gref', n, n, 'Gref'], 'state': 'NOT_RUN_SEPARATE_TICKET'}
            for n in ('C-retention', 'C-middle', 'C-small')],
            'rule': 'All3 enter actual screening, unless actual safety rejection; no simulation-only pruning. Refinement/boundaries/twoactualplateaus/sensitivities/freshheldout/finalG0>=3ABBA remain required.'},
        'readiness': 'Runtime owner+expiry+group scroll, actual valid index and successful optionalwarm; warm timeout is failure evidence, not load admission. Cold heat is measured, never assumed informative for weights.',
        'reset25_isolation': 'No Reset API. Fresh process + byte-equal private storage/Qdrant per arm; drain and prove previous gateway exit and stop previous private Qdrant before port reuse/new independent physical collection. No shared data.',
        'B_correction': 'EXECUTION-READINESS-03 examined literal B config only. Actual original local_compare.run_arm adds -routing=round_robin for baseline, overriding weighted_cost. RR-B is separate from G0 and directD; no B/D arm in this ticket.',
        'selection': 'No confirmed correct-reuse/RPS/CPU regression accepted. Native raw request quantiles, ITL replay zeros, both TPOTs with fullrequest means, observationRPS, errors/cancel/heat/quota/L, and exact8s drain retained; remote laneCPU/tailRPC UNKNOWN if absent.',
        'final_protocol': 'Final chosen C vsG0 >=3 independently resetABBA blocks12arms; noise up to5blocks20arms. Formal40/30,stretch50/40 require contemporaneous samefinalD/G3pairs separately.'}
    save(HERE / 'BINDINGS.json', binding)
    save(HERE / 'PLAN.json', plan)
    save(HERE / 'SUPPORT-PROVENANCE.json', provenance)
    save(controls / 'FROZEN.json', {'source_zip_sha256': a['source_zip_sha256'],
        'binaries': binding['binaries'], 'profiles': configs, 'config_bytes_unchanged_from_v12': True,
        'actual_gates': {key: binding[key] for key in ('public_result', 'public_return', 'race_result', 'race_return')},
        'native': 'NOT_RUN', 'defaults': 'UNCHANGED'})
    seal_names = ['protocol.py', 'controller.py', 'study_driver.py', 'measurement.py', 'prepare.py','test_offline.py','attribution_161.py',
                  'BINDINGS.json', 'PLAN.json', 'SUPPORT-PROVENANCE.json']
    seal = {name: sha(HERE / name) for name in seal_names}
    seal.update({p.relative_to(HERE).as_posix(): sha(p) for p in support.rglob('*') if p.is_file() and p.suffix != '.pyc'})
    save(HERE / 'FILES-SHA256.json', seal)
    request = {'state': 'REQUESTED_NOT_AUTHORIZED', 'run_id': plan['run_id'],
        'scope': ['cache-891-ref-abba-01'], 'owner_thread': '01a1d1f8-f6c1-7b43-888b-d54d3aba4a66',
        'recipient_group_lead': '01a1d4a5-9e7a-7651-a8ba-7e789db65f89',
        'required_signer': '01a1d26f-bfb4-7330-a17d-5cbcddcda329',
        'single_use': True, 'no_concurrent_heavy_jobs': True, 'nonce': None,
        'not_before_unix': None, 'expires_unix': None,
        'source_zip_sha256': a['source_zip_sha256'], 'source_map_sha256': a['source_map_sha256'],
        'binaries': binding['binaries'], 'arm_order': plan['arm_order'], 'concurrency': 32,
        'dispatch_seconds_per_arm': 60, 'request_drain_seconds': 120, 'gateway_stop_seconds': 8,
        'limits': limits, 'ports': plan['ports'], 'full_cfg_sha256': {k: v['sha256'] for k, v in configs.items()},
        'plan_sha256': sha(HERE / 'PLAN.json'), 'bindings_sha256': sha(HERE / 'BINDINGS.json'),
        'package_manifest_sha256': sha(HERE / 'FILES-SHA256.json'),
        'entry': [sys.executable, '-B', str(HERE / 'controller.py'), 'run', '--grant', '<SIGNED_TICKET>', '--grant-sha256', '<ACTUAL_SHA>'],
        'return_after_actual_entry_exit': [sys.executable, '-B', str(HERE / 'controller.py'), 'finalize', '--grant-sha256', '<ACTUAL_SHA>'],
        'grant_must_add': ['granted_by_thread', 'nonce', 'not_before_unix', 'expires_unix', 'request_sha256'],
        'not_authorized': ['Go/build', 'SSE892', 'private792/GT', 'default/adoption', 'further arms', 'formal D/G', 'history deletion'],
        'coordinator_consumption': 'Executor records one-use nonce claim only; coordinator alone consumes actual returned grant.'}
    save(HERE / 'NATIVE-TICKET-REQUEST.json', request)
    print(json.dumps({'prepared': str(HERE), 'source_files': 891, 'configs': len(configs),
        'bank_logical_bytes': bank_bytes, 'request_sha256': sha(HERE / 'NATIVE-TICKET-REQUEST.json'), 'native': 'NOT_RUN'}))


if __name__ == '__main__':
    main()
