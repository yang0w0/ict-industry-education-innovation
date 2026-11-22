"""Offline synthetic HTTP-gzip size boundary; never opens captured data."""
import base64, gzip, hashlib, json, sys, time
from pathlib import Path
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parent.parent
REPO=ROOT.parent/'ict-industry-education-innovation-develop'
sys.path.insert(0,str(REPO/'tests/l3-acceptance'))
import perf_day_sources as S
D=Path(__file__).resolve().parent
OUT=D/'native-decode-boundary-v1.json'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def entity(data,encoding=None):
    wire=gzip.compress(data,mtime=0) if encoding=='gzip' else data
    return dict(headers=[['Content-Encoding','gzip']] if encoding else [], body_base64=base64.b64encode(wire).decode('ascii'),body_bytes=len(wire),body_sha256=hashlib.sha256(wire).hexdigest())
def response_json(n):
    prefix=b'{"result":{"points":[]},"pad":"'; suffix=b'"}'
    if n<len(prefix)+len(suffix): raise ValueError('invalid test size')
    return prefix+b'x'*(n-len(prefix)-len(suffix))+suffix

def case(n, limits):
    payload=response_json(n); compressed=entity(payload,'gzip')
    if len(payload)!=n or compressed['body_bytes']>=limits.max_body_bytes:raise AssertionError('invalid fixture length')
    consumer=S.NativeCaptureConsumer(limits,collection='owned',code_edge_policy='unique_normal_store_enqueue_value_scope_plus_frozen_worker_path')
    request_data=json.dumps({'with_vector':True,'with_payload':{'include':['question']}}).encode()
    common=dict(schema='perf_day_native_capture_v1',clock_id='synthetic',operation_id='op1')
    request=dict(common,kind='native_request',sequence_id=1,event_id='synthetic:1',event_monotonic_ns=1,event_unix_ns=1,method='POST',target_path='/collections/owned/points/scroll',**entity(request_data))
    response=dict(common,kind='native_response',sequence_id=2,event_id='synthetic:2',event_monotonic_ns=2,event_unix_ns=2,request_event_id='synthetic:1',status=200,**compressed)
    consumer.observe(request)
    error=None
    try: consumer.observe(response)
    except S.SourceError as exc: error=str(exc)
    return {'synthetic_decoded_bytes':n,'synthetic_wire_gzip_bytes':compressed['body_bytes'],'consumer_accepted':error is None,
            'first_failure_recorded':consumer.first_failure is not None,'error':error,
            'read_count':len(consumer.reads)}

def main():
    if OUT.exists():raise ValueError('output exists')
    preview=json.loads((D/'cov-05-o-target-preview-v1.json').read_text(encoding='utf-8'))
    limits=S.SourceLimits(**preview['source_limits']); limit=limits.max_body_bytes
    if limit!=8388608:raise ValueError('unexpected frozen preview body cap')
    ledger=[ROOT/'main/execution-ledger.jsonl',ROOT/'main/load-time-ledger.jsonl']
    before={str(p):sha(p) for p in ledger}; source=REPO/'tests/l3-acceptance/perf_day_sources.py'; source_before=sha(source)
    if source_before!=preview['selected_source_hashes']['tests/l3-acceptance/perf_day_sources.py']:raise ValueError('source mismatch')
    started=time.time_ns(); rows=[case(limit-1,limits),case(limit,limits),case(limit+1,limits)]
    passed=(all(x['consumer_accepted'] and not x['first_failure_recorded'] and x['read_count']==1 for x in rows[:2])
            and not rows[2]['consumer_accepted'] and rows[2]['first_failure_recorded']
            and rows[2]['error']=='decoded native entity exceeds bound' and rows[2]['read_count']==0)
    result={'schema':'native_gzip_decode_boundary_fixture_v1','scope':'Synthetic gzip HTTP response, unmodified current source consumer; not a real Qdrant or performance observation.',
        'preview_sha256':sha(D/'cov-05-o-target-preview-v1.json'),'source_sha256_before':source_before,'source_sha256_after':sha(source),
        'owner_record_sha256':sha(D/'ownership-native-decode-v1.json'),'script_sha256':sha(Path(__file__)),
        'observed_ledger_analysis_sha256':sha(D/'ledger-scroll-v2.json'),'started_unix_ns':started,'ended_unix_ns':time.time_ns(),
        'limit_bytes':limit,'cases':rows,'fixture_passed':passed,'ledger_before':before,'ledger_after':{str(p):sha(p) for p in ledger},
        'services_started':0,'business_http':0,'load_seconds_charged':0,'raw_capture_files_opened':0}
    result['ledger_unchanged']=result['ledger_before']==result['ledger_after']
    with OUT.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps({'fixture_passed':passed,'cases':rows,'ledger_unchanged':result['ledger_unchanged'],'result_sha256':sha(OUT)}))
    if not passed or not result['ledger_unchanged'] or result['source_sha256_before']!=result['source_sha256_after']:sys.exit(1)
if __name__=='__main__':main()
