"""Offline R005 observations, adoption decision and source/runtime closure."""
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
ROOT = WORKSPACE / 'rc4030-perf/c64-r005-02'
ROUND = IMPL / 'handoff-c64/rounds/C64-R005'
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
    result = read(ROOT/'c64-result.json')
    manifest = read(ROOT/'manifest.json')
    backend = read(ROUND/'backend-evidence.json')
    assert read(ROOT/'runtime-ended.json')['complete'] is True
    assert read(ROUND/'source-validation.json')['status']=='PASS'
    assert all(w['effective_strategy']=='weighted_cost' for w in backend['campaigns'][0]['windows'])
    windows,process_records=[],[]
    for arm in manifest['arms']:
        folder=ROOT/'runs'/arm['name']
        samples=[json.loads(line) for line in (folder/'telemetry.jsonl').read_text('utf-8').splitlines()]
        cpu={}
        for role in sorted({p['name'] for s in samples for p in s['processes']}):
            values=[p['cpu_seconds'] for s in samples for p in s['processes'] if p['name']==role]
            cpu[role]=dict(samples=len(values),max_minus_min_seconds=max(values)-min(values),monotone=all(b>=a for a,b in zip(values,values[1:])))
        windows.append(dict(name=arm['name'],arm=arm['arm'],sampled_cpu=cpu,resources=read(folder/'analysis.json')['resources']))
        process_records += [dict(window=arm['name'],**p) for p in read(folder/'processes.json')]
    write(ROUND/'resource-observations.json',dict(schema='c64-r005-resource-observation-v1',windows=windows,scope='Sampled process-tree CPU/RSS; not full descendant lifecycles or dedicated host CPU; observer cost included identically.'))
    stable=all(result['paired'][k]['ci95_percent'][0]>0 for k in ['ttft_p99','tpot_all']) and all(result['pooled_gain_percent'][k]>0 for k in ['p99_ms','tpot_all'])
    no_regression=all(result['pooled_gain_percent'][k]>=0 for k in ['p95_ms','tpot_origin'])
    adopted=stable and no_regression
    adoption=dict(schema='c64-r005-routing-selection-v1',status='PROVISIONAL_ENGINEERING_CANDIDATE_REQUIRES_FIXED_DIRECT' if adopted else 'REJECT_WEIGHTED_TPOT_0_20',adopted=adopted,selected_strategy='weighted_cost',selected_ttft_normalize_ms=3000,selected_tpot_weight=.20 if adopted else 0,full_functional_regression='FAILED_UNRESOLVED',stable_joint_improvement=stable,no_secondary_regression=no_regression,pooled_gain_percent=result['pooled_gain_percent'],paired=result['paired'],flags=dict(coalesce_profiles=False,canonical_rerank_order=False),effective_strategies_verified=True,source_result_sha256=sha(ROOT/'c64-result.json'),backend_evidence_sha256=sha(ROUND/'backend-evidence.json'),cumulative_vs_fixed_direct='NOT_MEASURED_IN_ROUTING_BATCH',quality_status='FACTUAL_FAIL_AND_CACHE_MATCH_UNKNOWN; no final acceptance',task_complete=False)
    write(ROUND/'routing-adoption.json',adoption)
    seal = read(IMPL / 'source-seal-r005/receipt.json')
    drift = [n for n,v in seal['files'].items() if not (REPO/n).is_file() or sha(REPO/n) != v['sha256']]
    closures = []
    for row in process_records:
        try:
            process = psutil.Process(row['pid'])
            same = process.cmdline() == row['args']
            receipt = read(ROOT/'runs'/row['window']/'receipt.json')
            reused = process.create_time() > receipt['finished_unix']
            status = 'PID_REUSED_AFTER_WINDOW' if reused else ('STILL_MATCHING_COMMAND' if same else 'PID_REUSED_DIFFERENT_COMMAND')
        except psutil.NoSuchProcess:
            status = 'EXITED'
        except psutil.AccessDenied:
            status = 'UNKNOWN_ACCESS_DENIED'
        closures.append(dict(window=row['window'], name=row['name'], pid=row['pid'], status=status))
    listeners = [dict(port=c.laddr.port,pid=c.pid) for c in psutil.net_connections('tcp') if c.status=='LISTEN' and c.laddr.port in PORTS]
    names = {'gateway.exe','baseline.exe','mock-backend.exe','mock.exe','llama-server.exe','qdrant.exe','aiperf.exe','go.exe'}
    processes = [p.info for p in psutil.process_iter(['pid','name','exe']) if (p.info['name'] or '').lower() in names]
    patch = subprocess.check_output(['git','diff','--binary','HEAD'],cwd=REPO,stderr=subprocess.PIPE)
    closure = dict(schema='c64-r005-source-runtime-closeout-v1', checked_at=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
        source_files_verified=len(seal['files']), source_drift=drift, source_seal_sha256=sha(IMPL/'source-seal-r005/receipt.json'),
        candidate_sha256=sha(IMPL/'bin/gateway-c64-r005.exe'), retained_original_candidate_sha256=sha(IMPL/'bin/gateway.exe'), baseline_sha256=sha(WORKSPACE/'routecache-full-vs-baseline-20261115-01/bin/baseline.exe'),
        branch=subprocess.check_output(['git','branch','--show-current'],cwd=REPO,text=True).strip(),
        head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO,text=True).strip(),
        git_status_sha256=hashlib.sha256(subprocess.check_output(['git','status','--porcelain=v1','-uall'],cwd=REPO)).hexdigest(),
        current_tracked_patch_sha256=hashlib.sha256(patch).hexdigest(), sealed_tracked_patch_sha256=seal['tracked_patch_sha256'],
        port_conflicts=listeners, global_runtime_lock_absent=not (WORKSPACE/'routecache-performance-runtime.lock.json').exists(),
        related_service_processes=processes, observed_root_process_records=len(process_records), process_closure_current_observation=closures,
        unobserved_descendant_full_lifecycle='UNKNOWN', exclusive_host_cpu_claim=False, no_foreign_processes_changed=True,
        source_code_changed_in_R005=True, task_complete=False)
    assert not drift and not listeners and not processes and closure['global_runtime_lock_absent']
    assert closure['current_tracked_patch_sha256'] == closure['sealed_tracked_patch_sha256']
    assert all(c['status'] in ('EXITED','PID_REUSED_DIFFERENT_COMMAND','PID_REUSED_AFTER_WINDOW') for c in closures)
    write(ROUND / 'source-runtime-closeout.json', closure)
    print(json.dumps(dict(adopted=adopted,selected_strategy=adoption['selected_strategy'],source_drift=drift,observed_process_records=len(process_records)),ensure_ascii=False))


if __name__=='__main__':
    main()
