"""Offline R002 observations, adoption decision and source/runtime closure."""
import datetime
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys

import psutil

sys.dont_write_bytecode = True
IMPL = Path(__file__).resolve().parent.parent
WORKSPACE = IMPL.parent
ROOT = WORKSPACE / 'rc4030-perf/c64-r002'
ROUND = IMPL / 'handoff-c64/rounds/C64-R002'
REPO = WORKSPACE / 'routecache-stage-delivery-20261106/ch15-main'
PORTS = [19401, 19402, 19403, 19404, 19490, 19491, 19433, 19434, 19481, 19482]


def read(path):
    return json.loads(Path(path).read_text('utf-8'))


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def main():
    result = read(ROOT / 'c64-result.json')
    manifest = read(ROOT / 'manifest.json')
    assert read(ROOT / 'runtime-ended.json')['complete'] is True
    assert read(ROUND / 'profile-coalesce-tests-receipt.json')['status'] == 'PASS'
    windows = []
    process_records = []
    for arm in manifest['arms']:
        folder = ROOT / 'runs' / arm['name']
        analysis = read(folder / 'analysis.json')
        samples = [json.loads(line) for line in (folder / 'telemetry.jsonl').read_text('utf-8').splitlines()]
        observations = [s['profile_observation'] for s in samples]
        delta = analysis['cache_delta']['semantic_l3']
        cpu = {}
        for role in sorted({p['name'] for s in samples for p in s['processes']}):
            values = [p['cpu_seconds'] for s in samples for p in s['processes'] if p['name'] == role]
            cpu[role] = dict(samples=len(values), max_minus_min_seconds=max(values)-min(values),
                             last_minus_first_seconds=values[-1]-values[0],
                             monotone=all(b >= a for a, b in zip(values, values[1:])))
        ages = [o['stage1_index']['age_ms'] for o in observations]
        windows.append(dict(name=arm['name'], arm=arm['arm'], requests=analysis['requests'],
            coalesced_profiles=delta['coalesced_profiles'], dropped_profiles=delta['dropped_profiles'],
            stores=delta['stores'], rpc=delta['rpc'], profile_embedding=delta['computation_memo']['profile_embedding'],
            telemetry_samples=len(samples), stage1_ready_samples=sum(o['stage1_index']['ready'] for o in observations),
            index_age_ms=dict(min=min(ages), max=max(ages), mean=statistics.mean(ages)),
            index_entries_first=observations[0]['stage1_index']['entries'],
            index_entries_last=observations[-1]['stage1_index']['entries'],
            sampled_cpu=cpu, original_resource_summary=analysis['resources'],
            observation_seconds=sum(s['profile_observation_seconds'] for s in samples),
            runtime_queue_depth='UNKNOWN_NOT_EXPOSED_BY_SEALED_BINARY',
            per_profile_visibility_ms='UNKNOWN_NO_ENQUEUE_TO_VISIBLE_BINDING',
            telemetry_sha256=sha(folder / 'telemetry.jsonl')))
        for process in read(folder / 'processes.json'):
            process_records.append(dict(window=arm['name'], **process))
    pools = {}
    for letter in ('A', 'B'):
        selected = [w for w in windows if w['arm'] == letter]
        count = sum(w['requests'] for w in selected)
        pools[letter] = dict(requests=count, windows=len(selected),
            **{k: sum(w[k] for w in selected) for k in ('coalesced_profiles', 'dropped_profiles', 'stores', 'telemetry_samples', 'stage1_ready_samples')},
            background_embedding=sum(w['rpc']['background']['embedding'] for w in selected),
            background_vector_put=sum(w['rpc']['background']['vector_put'] for w in selected),
            lookup_embedding=sum(w['rpc']['lookup']['embedding'] for w in selected),
            sampled_cpu_seconds={role:sum(w['sampled_cpu'][role]['max_minus_min_seconds'] for w in selected)
                                 for role in selected[0]['sampled_cpu']})
        pools[letter]['sampled_cpu_seconds_per_request'] = {k:v/count for k,v in pools[letter]['sampled_cpu_seconds'].items()}
    observation = dict(schema='c64-r002-profile-observation-v1', windows=windows, pooled=pools,
        limitations=['Sampled CPU does not cover complete descendant process lifetimes.',
                     'Index age/readiness is not per-profile visibility latency.',
                     'Runtime queue depth is not exposed; queue order/Reset/dequeue semantics only have separate unit evidence.',
                     'Observer HTTP cost is included identically in each arm; no subtraction.'], auditor_sha256=sha(__file__))
    write(ROUND / 'profile-observations.json', observation)
    ci = result['paired']
    stable = all(ci[k]['ci95_percent'][0] > 0 for k in ('ttft_p99', 'tpot_all'))
    no_regression = all(result['pooled_gain_percent'][k] >= 0 for k in ('p95_ms', 'tpot_origin'))
    activity = pools['B']['coalesced_profiles'] > 0
    adopted = stable and no_regression and activity
    adoption = dict(status='ADOPT_ENGINEERING_CANDIDATE' if adopted else 'REJECT_COALESCE_ON',
        adopted=adopted, feature='coalesce_profiles', retained_flags=dict(coalesce_profiles=adopted, canonical_rerank_order=False),
        stable_joint_improvement=stable, no_secondary_regression=no_regression, actual_coalescing_observed=activity,
        pooled_gain_percent=result['pooled_gain_percent'], paired=ci, diagnostics=pools,
        source_result=str(ROOT / 'c64-result.json'), source_result_sha256=sha(ROOT / 'c64-result.json'),
        cumulative_vs_fixed_direct='NOT_MEASURED_IN_R002', task_complete=False)
    write(ROUND / 'coalesce-adoption.json', adoption)
    seal = read(IMPL / 'source-seal/receipt.json')
    drift = [n for n,v in seal['files'].items() if not (REPO/n).is_file() or sha(REPO/n) != v['sha256']]
    closures = []
    for row in process_records:
        try:
            process = psutil.Process(row['pid'])
            same = process.cmdline() == row['args']
            status = 'STILL_MATCHING_COMMAND' if same else 'PID_REUSED_DIFFERENT_COMMAND'
        except psutil.NoSuchProcess:
            status = 'EXITED'
        except psutil.AccessDenied:
            status = 'UNKNOWN_ACCESS_DENIED'
        closures.append(dict(window=row['window'], name=row['name'], pid=row['pid'], status=status))
    listeners = [dict(port=c.laddr.port,pid=c.pid) for c in psutil.net_connections('tcp') if c.status=='LISTEN' and c.laddr.port in PORTS]
    names = {'gateway.exe','baseline.exe','mock-backend.exe','llama-server.exe','qdrant.exe','aiperf.exe','go.exe'}
    processes = [p.info for p in psutil.process_iter(['pid','name','exe']) if (p.info['name'] or '').lower() in names]
    patch = subprocess.check_output(['git','diff','--binary'],cwd=REPO,stderr=subprocess.PIPE)
    closure = dict(schema='c64-r002-source-runtime-closeout-v1', checked_at=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
        source_files_verified=len(seal['files']), source_drift=drift, source_seal_sha256=sha(IMPL/'source-seal/receipt.json'),
        candidate_sha256=sha(IMPL/'bin/gateway.exe'), baseline_sha256=sha(WORKSPACE/'routecache-full-vs-baseline-20261115-01/bin/baseline.exe'),
        branch=subprocess.check_output(['git','branch','--show-current'],cwd=REPO,text=True).strip(),
        head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO,text=True).strip(),
        git_status_sha256=hashlib.sha256(subprocess.check_output(['git','status','--porcelain=v1','-uall'],cwd=REPO)).hexdigest(),
        current_tracked_patch_sha256=hashlib.sha256(patch).hexdigest(), sealed_tracked_patch_sha256=seal['tracked_patch_sha256'],
        port_conflicts=listeners, global_runtime_lock_absent=not (WORKSPACE/'routecache-performance-runtime.lock.json').exists(),
        related_service_processes=processes, observed_root_process_records=len(process_records), process_closure_current_observation=closures,
        unobserved_descendant_full_lifecycle='UNKNOWN', exclusive_host_cpu_claim=False, no_foreign_processes_changed=True,
        source_code_changed_in_R002=False, task_complete=False)
    assert not drift and not listeners and not processes and closure['global_runtime_lock_absent']
    assert closure['current_tracked_patch_sha256'] == closure['sealed_tracked_patch_sha256']
    assert all(c['status'] in ('EXITED','PID_REUSED_DIFFERENT_COMMAND') for c in closures)
    write(ROUND / 'source-runtime-closeout.json', closure)
    print(json.dumps(dict(adopted=adopted, pooled=pools, source_drift=drift, observed_process_records=len(process_records)),ensure_ascii=False))


if __name__ == '__main__':
    main()
