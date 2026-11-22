"""One authorized10s logON mechanism capture. No Explain or optimization."""
import collections,concurrent.futures as cf,hashlib,json,socket,threading,time,traceback
from pathlib import Path
import base as c
R=c.R;P=R.parent/'int4-dg-diagnostic01';START=time.monotonic();c.START=START;c.END=START+360
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
result=dict(status='FAILED_RETAINED',error=None,scoring='PENDING_ACTUAL_LOGS',new_policy_changes=0,performance_or_observer_qualification=False)
phase=None;passed=False
try:
    assert not (R/'G').exists(),'single-use observation'
    decision=c.TEAM/'int4-score-probe02-decision.json';assert read(decision)['wall_budget_seconds']==360
    prep=read(P/'preparation.json')
    assert c.sha(c.AS/'bin/gateway.exe')==prep['gateway_sha256']
    assert c.sha(c.NATIVE/'bin/shared-gpu.exe')==prep['shared_gpu_sha256']
    assert c.sha(R/'profile/qwen38-27b-2xa100-int4.json')==prep['runtime_profile_sha256']
    cfg=read(P/'G0.json');before=read(P/'G0.json');cfg['routing']['log_decisions']=True
    delta=c.diff(before,cfg);assert delta==[dict(pointer='/routing/log_decisions',before=False,after=True)]
    assert cfg['cache']['read_only'] is False and cfg['routing']['ttft_normalize_ms']==3000 and cfg['cache']['l3']['sync_budget_ms']==1000
    assert cfg['cache']['l3']['query_memo']=={'enabled':False}
    c.save('G0.json',cfg)
    c.save('plan.json',dict(decision=str(decision),decision_sha256=c.sha(decision),source_parent_preparation_sha256=c.sha(P/'preparation.json'),only_CFG_diff=delta,
        actual_CFG_sha256=c.sha(R/'G0.json'),runtime_profile_sha256=prep['runtime_profile_sha256'],gateway_sha256=prep['gateway_sha256'],shared_gpu_sha256=prep['shared_gpu_sha256'],
        inputs_sha256=prep['inputs_sha256'],labels_sha256=prep['labels_sha256'],bank_receipt_sha256=prep['bank_receipt_sha256'],total_seconds=360,dispatch_seconds=10,concurrency=32,primes=4,
        no_Explain=True,no_new_build_or_functional_gate=True,old_receipts_and_bank_unchanged=True,pre_dispatch='4actual M13 GET status +1 registry/M5 GET; acquisition durations retained; not globally atomic',disk_note='Duplicate private immutable binaries/models deduplicated with byte-verified hardlinks; bank still full ordinary no-hardlink copy'))
    for p in c.PORTS:
        with socket.socket() as s:s.bind(('127.0.0.1',p))
    inputs=[json.loads(l) for l in (c.AS/'inputs/inputs.jsonl').read_text('utf-8').splitlines()];labels=[json.loads(l) for l in (c.AS/'inputs/labels.jsonl').read_text('utf-8').splitlines()]
    assert c.sha(c.AS/'inputs/inputs.jsonl')==prep['inputs_sha256'] and c.sha(c.AS/'inputs/labels.jsonl')==prep['labels_sha256']
    print('G score capture START',flush=True);phase=c.setup('G',cfg,True);a=phase['a'];primes=[]
    for i in range(4):
        payload=dict(model='test-retrieval-opt',messages=[dict(role='user',content=f'prime diagnostic neutral {i}')],stream=True,max_tokens=128,temperature=0)
        row=c.call(a,'G',payload,None,f'int4-G-prime-{i}',i);primes.append(row);c.h.save('raw/primes.json',primes)
        assert row['success'] and not row['reused']
    prime_end=primes[-1]['end_perf_ns'];snapshots=[]
    for p in c.PORTS[:4]:
        began=time.perf_counter_ns();v=c.h.get(p,'/admin/status');ended=time.perf_counter_ns()
        snapshots.append(dict(port=p,acquisition_start_perf_ns=began,acquisition_end_perf_ns=ended,status=v))
    c.h.save('pre-dispatch-M13.json',dict(last_prime_end_perf_ns=prime_end,snapshots=snapshots,globally_atomic=False))
    began=time.perf_counter_ns();registry=c.h.get(50590,'/debug/instances');ended=time.perf_counter_ns()
    c.h.save('pre-dispatch-M5-registry.json',dict(acquisition_start_perf_ns=began,acquisition_end_perf_ns=ended,value=registry,globally_atomic=False))
    c.h.save('clock-anchor.json',dict(unix_ns=time.time_ns(),perf_counter_ns=time.perf_counter_ns(),scope='diagnostic wall/monotonic anchor, sequential reads; not actualDo clock'))
    lock=threading.Lock();failed=threading.Event();count=0;deadline=time.monotonic()+10
    with (a/'raw/requests.jsonl').open('x',encoding='utf-8') as f:
        def worker(_):
            global count
            while time.monotonic()<deadline and not failed.is_set():
                with lock:i=count;count+=1
                row=c.call(a,'G',inputs[i]['payload'],labels[i],f'int4-probe-G-{i:06d}',i)
                with lock:f.write(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n');f.flush()
                if not row['success']:failed.set()
        with cf.ThreadPoolExecutor(max_workers=32) as pool:list(pool.map(worker,range(32)))
    final=c.settle(a,'final');assert all(x['failed']==x['dropped_stage_logs']==0 for x in final)
    c.h.save('cache-after.json',c.h.get(50590,'/debug/cache'))
    assert not failed.is_set(),'strict transport/GT/origin gate failure'
    passed=True
except BaseException:result['error']=traceback.format_exc()
finally:
    if phase is not None:
        try:c.close(phase,'PASS' if passed else 'FAIL')
        except BaseException:result['error']=(result['error'] or '')+traceback.format_exc();passed=False
    result['status']='CLOSED_CAPTURE_PENDING_SCORE_AUDIT' if passed else 'FAILED_RETAINED'
    result['elapsed_seconds']=time.monotonic()-START;result['calibration']='estimated';result['no_actual_GPU_or_formal_claim']=True
    c.save('probe-result.json',result)
    print(json.dumps(dict(status=result['status'],elapsed=result['elapsed_seconds'],error=result['error']),ensure_ascii=False),flush=True)
if not passed:raise SystemExit(1)
