"""Closed002 read-only failure classification; write outside original002."""
import hashlib
import json
from pathlib import Path
import sys
import psutil

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
ROOT=BASE/'diagnostic-acquire-002'
sys.path.insert(0,str(BASE))
from evidence_io import open_text
from independent_verify import require_closed
from helpers import utc
import bench

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))

def main():
    # Only owned, already-closed evidence is read. The original tree is not edited.
    batch=ROOT/'batches/acquire-control-2ms'
    window,arm_closed=require_closed(batch)
    closure=read(ROOT/'native-stack-control2/role-closed.json')
    assert closure['closed'] is True and closure['surviving_owned_pids']==[]
    assert all(row['stopped'] is True for row in closure['processes'])
    original={str(path.relative_to(ROOT)):{'sha256':sha(path),'bytes':path.stat().st_size}
              for path in ROOT.rglob('*') if path.is_file()}
    controller_sha=sha(ROOT/'controller-review.json')
    assert controller_sha=='1fa9fbe3767b81ad9fa8622d18447c3d1060d00430242e3809ffcb73e0c81992'
    checkpoint=read(ROOT/'checkpoint.json')
    assert checkpoint['state']=='incomplete' and checkpoint['completed_windows']==0 and checkpoint['expected_windows']==2
    assert window['state']=='failed' and window['exit_code'] is None and window['owned_children_still_alive']==[]
    assert 'native_stack.py' in window['traceback'] and 'line 367' in window['traceback'] and 'self._json(self._collection_url()' in window['traceback']
    assert 'HTTP 500' in window['traceback']
    present={name:(batch/name).exists() for name in ('launch.json','aiperf.stdout.log','aiperf.stderr.log',
            'artifacts/profile_export_aiperf.json','artifacts/profile_export.jsonl.gz','artifacts/profile_export_raw.jsonl.gz')}
    assert not any(present.values())
    assert not (ROOT/'batches/acquire-treatment-8ms').exists() and not (ROOT/'native-stack-treatment8').exists()
    process_checks=[]
    for row in closure['processes']:
        try:
            process=psutil.Process(row['pid'])
            same_live=process.create_time()==row['create_time'] and process.is_running()
            current={'pid_exists':True,'same_creation_identity_alive':same_live}
        except psutil.NoSuchProcess:
            current={'pid_exists':False,'same_creation_identity_alive':False}
        assert not current['same_creation_identity_alive']
        process_checks.append({**row,**current})
    qlog=ROOT/'native-stack-control2/dependencies/qdrant.stdout.log.gz'
    with open_text(qlog) as stream:
        errors=[{'line':number,'text':line.rstrip()} for number,line in enumerate(stream,1)
                if 'ERROR' in line or 'os error 3' in line]
    assert errors and any('os error 3' in row['text'] for row in errors)
    life=ROOT/'native-stack-control2/lifecycle.jsonl'
    with open_text(life) as stream:events=[json.loads(line) for line in stream if line.strip()]
    assert any(row.get('event')=='STACK_CLOSED' for row in events)
    charged=bench.charged();assert charged==31112
    ledger=[]
    with (BASE/'load-ledger.jsonl').open(encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line)
            if row.get('event')=='LOAD_CHARGED_BEFORE_ACTIVATION' and row.get('path')==str(ROOT):ledger.append(row)
    assert len(ledger)==1 and ledger[0]['charged_seconds']==500
    assert all(sha(ROOT/name)==item['sha256'] for name,item in original.items())
    review={'schema':'independent_acquire002_closed_failure_review','at_utc':utc(),
       'capture_outcome':'failed_setup_no_AIPerf_start','original_checkpoint_state':'incomplete',
       'completed_native_windows':0,'planned_native_windows':2,'original_accepted_controller_sha256':controller_sha,
       'classification':{'phase':'NativeStack.start_arm before prime/snapshot/launch/Popen',
          'failed_operation':'Qdrant PUT collection create through NativeStack._json -> bounded auxiliary _request',
          'exception_http_status':500,'qdrant_native_error':'os error3/path not found',
          'snapshot_failure':'Secondary after-snapshot failure because start_arm already stopped/cleared the active arm',
          'not_cache_stats_auth_failure':True,'native_client_Popen':0,'gateway_process_started':False,
          'gateway_business_primes_reached':False,'second_role_started':False},
       'evidence':{'checkpoint':{'path':str(ROOT/'checkpoint.json'),'sha256':sha(ROOT/'checkpoint.json')},
          'window':{'path':str(batch/'window.json'),'sha256':sha(batch/'window.json'),'traceback':window['traceback']},
          'qdrant_log':{'path':str(qlog),'sha256':sha(qlog),'errors':errors},
          'native_artifact_presence':present,'role_closure':closure,'actual_owned_identity_recheck':process_checks,
          'arm_closure':arm_closed,'stack_closed_lifecycle_sha256':sha(life)},
       'metrics':{'native_request_count':None,'TTFT':None,'TPOT':None,'throughput':None,
          'note':'No native metrics exist; zero completed windows is not a measured zero latency/error/throughput sample'},
       'raw_auxiliary_error_body':{'persisted_file_observed':False,
          'scope':'V2 BoundedHTTPFailure held raw in memory, but only _capture_json persisted it. Collection-create uses NativeStack._json and never entered that persistence path. Its traceback message is not an original response-body file.',
          'reconstructed_or_fabricated':False},
       'controller_v2_coverage_limit':{'old_receipt_unchanged':True,
          'independent_actual_coverage':'29 synthetic fixtures plus independent hard cases, actual local HTTP cache/timing collector requests and M11 real Router auth evidence',
          'not_validated':'No candidate executable startup, real Qdrant collection-create/storage roundtrip or original long Windows dependency path was functionally exercised by the v2 independent review',
          'meaning':'The historical accepted controller receipt remains unchanged and cannot be treated as evidence that real dependency setup or this capture passed'},
       'causality':{'Windows_path_length_hypothesis':'unresolved',
          'observed':'Qdrant logged path-not-found and collection-create returned500',
          'not_proven':'Path length as cause, exact boundary, or short-name fix effectiveness; do not infer causality from exception name or elapsed time'},
       'original_files_before_after_unchanged':True,'original_files':original,
       'ledger':{'charged_before_this_attempt':30612,'retained_charge':500,'charged_now':charged,
          'events_for_this_root':ledger,'refund':False,'formal_hold':14640,'formal_completed':0},
       'next_probe_review_boundary':['Only frozen Qdrant executable and management APIs; no ML/Gateway/Mock/AIPerf or new500 load charge',
          'Compare fresh owned same-length original structure with BASE-contained short nc/nt paths under identical Qdrant config/create payload and collection-name length',
          'Use shared dispatch guard, complete process ownership/close barrier and bounded original HTTP response/log persistence; do not edit original002',
          'Require actual functional create/readiness roundtrip and new generic non-cache500 HTTP fixture before another8192 launch; preserve both successes and failures'],
       'review_actions':'Read/hash closed owned artifacts and inspect recorded PID identities only; no HTTP/service/test/build/load execution'}
    path=HERE/'diagnostic-acquire-002-independent-failure-review.json'
    with path.open('x',encoding='utf-8') as stream:json.dump(review,stream,ensure_ascii=False,indent=2);stream.write('\n')
    print(json.dumps({'path':str(path),'sha256':sha(path),'files_hashed':len(original),'bytes':sum(item['bytes'] for item in original.values()),
                      'AIPerf_Popen':0,'windows_completed':0,'charged':charged,'native_errors':errors},ensure_ascii=False))

if __name__=='__main__':main()
