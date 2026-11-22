"""Independent closed-only review; never execute a collector or alter old artifacts."""
from collections import Counter
from pathlib import Path
import datetime as dt
import gzip,hashlib,io,json,unittest
import psutil
import bench
import independent_verify as strict_verifier
import native_end_functional_pilot as pilot
import offline_verify_native_end_functional_pilot_v1 as owner
import record_end_observation_gate_v2 as gate_module
import test_native_end_functional_recovery_independent_v1 as cases

BASE=Path(__file__).resolve().parent
ROOT=BASE/'native-end-pilot-001'
BATCH=ROOT/'batches/acquire-control-2ms'
OUTPUT=ROOT/'offline-recovery-independent-review.json'
OWNER=ROOT/'offline-functional-observer-verification-v1.json'
KEY='successful_http_peak_differs_from_configured_concurrency'
def check(value,message):
    if not value:raise AssertionError(message)
def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def frozen_originals(audit):
    results={}
    for row in audit['all_original_files']:
        path=Path(row['path']).resolve(strict=True)
        check(path.is_relative_to(ROOT.resolve(strict=True)),'Original path outside exact pilot root')
        check(path.is_file() and path.stat().st_size==row['bytes'],'Original size/type changed')
        digest=sha(path);check(digest==row['sha256'],'Original hash changed: '+str(path))
        check(str(path) not in results,'Duplicate original manifest member')
        results[str(path)]=digest
    check(len(results)==250,'Original manifest must contain exactly250 distinct files')
    return results
def process_exited(pid,created):
    try:
        current=psutil.Process(pid).create_time()
        check(current!=created,'Actual original process is still live')
        state='PID_reused_original_exited'
    except psutil.NoSuchProcess:state='PID_absent_original_exited'
    return {'pid':pid,'create_time':created,'state':state}
def content_packet(packet):
    if packet.get('name')!='data' or packet.get('value')=='[DONE]':return False
    data=json.loads(packet['value'])
    return any(bool(c.get('delta',{}).get('content')) or bool(c.get('text')) for c in data.get('choices',[]))
def main():
    check(not OUTPUT.exists(),'Preserve existing independent receipt')
    check(sha(BASE/'offline_verify_native_end_functional_pilot_v1.py')=='73f41fa2a54c5717f7e8be1e96af608f1be6b583653d7fd14fe0793d06393c37','Owner helper identity changed')
    check(sha(OWNER)=='d45d7ba4a92abf2268a15fc166b74c76b7143f983646422bfd3f220fb9273712','Owner receipt identity changed')
    audit=read(ROOT/'failure-audit.json');before=frozen_originals(audit)
    protocol=pilot.verify_frozen(ROOT)
    plan=read(pilot.PLAN_PATH)
    check(plan['scope']=='nonscore_native_end_functional_pilot' and plan['requests']==64 and plan['NEW']==32 and plan['REPEAT']==32,'Predeclared scope/count changed')
    check('upperbound' in plan['actual_concurrency_claim'] and 'not proof of actual1024' in plan['actual_concurrency_claim'],'Predeclared finite concurrency limitation absent')
    check((ROOT/'requests.jsonl').read_bytes()==b''.join((BASE/'requests.jsonl').read_bytes().splitlines(keepends=True)[:64]),'Input is not exact unchanged frozen first64')
    check((ROOT/'labels.jsonl').read_bytes()==b''.join((BASE/'labels.jsonl').read_bytes().splitlines(keepends=True)[:64]),'Labels are not exact unchanged frozen first64')
    checkpoint=read(ROOT/'checkpoint.json');window=read(BATCH/'window.json');original=read(BATCH/'independent-verification.json')
    owner.validate_exception(protocol,original,window,checkpoint)
    testlog=io.StringIO();tests=unittest.TextTestRunner(stream=testlog,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(cases))
    check(tests.wasSuccessful() and tests.testsRun==7 and not tests.skipped,'Independent misuse fixtures failed')
    native=bench.native_complete(BATCH,64)
    fresh=strict_verifier.verify(BATCH,'l3',64)
    owner.validate_exception(protocol,fresh,window,checkpoint)
    check(fresh['integrity_issues']=={KEY:1} and fresh['issue_examples']=={KEY:[64]} and fresh['passed'] is False,'Fresh original verifier has another problem')
    for field in ('request_chain_sha256','counts','cohort_counts','path_counts','http_status_counts','request_error_classification','valid_tpot_requests'):
        check(fresh[field]==original[field],'Fresh strict result differs: '+field)
    labels={json.loads(line)['session_id'] for line in (ROOT/'labels.jsonl').read_text(encoding='utf-8').splitlines()}
    raw_by_id={}
    with gzip.open(BATCH/'artifacts/profile_export_raw.jsonl.gz','rt',encoding='utf-8') as f:
        for line in f:
            raw=json.loads(line);meta=raw['metadata'];uuid=meta['x_request_id']
            check(uuid not in raw_by_id and meta['conversation_id'] in labels,'Raw ID duplicate/unplanned')
            content=[r['perf_ns'] for r in raw['responses'] if any(content_packet(p) for p in r['packets'])]
            check(content,'Raw lacks body timestamp')
            raw_by_id[uuid]={'start':raw['start_perf_ns'],'session':meta['conversation_id'],'processor':meta['record_processor_id'],'last_message':raw['responses'][-1]['perf_ns'],'last_content':content[-1]}
    check(len(raw_by_id)==64 and {r['session'] for r in raw_by_id.values()}==labels,'Full raw/label set mismatch')
    expected={uuid:r['start'] for uuid,r in raw_by_id.items()}
    directory=BATCH/'artifacts/native-record-end-v1'
    registry=read(directory/'registry.json');check(registry['valid'] is True and len(registry['writers'])==4,'Actual observer registry invalid')
    resources=[json.loads(line) for line in (BATCH/'resources.jsonl').read_text().splitlines()]
    native_ids={(p['pid'],p['create_time']) for r in resources for p in r.get('processes',[]) if p.get('role')=='aiperf_client'}
    check(sum(pid==window['aiperf_pid'] for pid,ctime in native_ids)==1,'Actual native root lacks unique observed identity')
    for writer in registry['writers']:check((writer['pid'],writer['create_time']) in native_ids,'Writer not actual observed native process')
    native_closed=[process_exited(*r) for r in sorted(native_ids)]
    service_receipt=read(ROOT/'nc/role-closed.json')
    check(service_receipt['closed'] is True and service_receipt['error'] is None and service_receipt['surviving_owned_pids']==[],'Service closure receipt failed')
    check({r['name'] for r in service_receipt['processes']}=={'gateway','mock','embedding','reranker','qdrant'} and len(service_receipt['processes'])==5,'Service identity set differs')
    service_closed=[]
    for r in service_receipt['processes']:
        check(r['stopped'] is True,'Service stop receipt failed');service_closed.append({'name':r['name'],**process_exited(r['pid'],r['create_time'])})
    marker=gate_module.verify(directory,expected,expected_count=64)
    check(marker['passed'] is True and marker['rows']==64 and marker['unique_UUIDs']==64 and marker['failures']==[],'Marker external gate failed')
    actual_rows={};processor_counts=Counter(r['processor'] for r in raw_by_id.values());processor_rows=[]
    gamma=0;events=[];interval_integral=0
    for writer in registry['writers']:
        pid=writer['pid'];status=read(directory/f'native-end-{pid}.status.json');proc=status['service_id'];count=0
        check(proc in processor_counts,'Status identity not original record processor')
        for line in (directory/f'native-end-{pid}.jsonl').read_text(encoding='ascii').splitlines():
            row=json.loads(line);uuid=row['client_uuid'];raw=raw_by_id.get(uuid)
            check(raw is not None and uuid not in actual_rows,'Unplanned/duplicate sidecar ID')
            check(row['request_client_uuid']==uuid and row['session_id']==raw['session'] and row['start_perf_ns']==raw['start'] and proc==raw['processor'],'Sidecar UUID/start/session/processor differs from original raw')
            check(row['last_message_perf_ns']==raw['last_message'] and row['last_content_perf_ns']==raw['last_content'],'Sidecar lastSSE/lastbody differs from actual original packets')
            end=row['consumer_sse_loop_finished_perf_ns'];check(type(end) is int and end>=raw['last_message']>=raw['last_content'],'Invalid end scope/ordering')
            gamma+=end-raw['last_content'];interval_integral+=end-raw['start'];events.extend(((raw['start'],1),(end,-1)))
            actual_rows[uuid]=row;count+=1
        check(count==status['records_written']==processor_counts[proc],'Per-processor population mismatch')
        processor_rows.append({'pid':pid,'record_processor_id':proc,'requests':count})
    check(set(actual_rows)==set(raw_by_id) and len({p['record_processor_id'] for p in processor_rows})==4,'Incomplete processor ownership matrix')
    active=0;peak=0
    for timestamp,delta in sorted(events):active+=delta;peak=max(active,peak)
    check(active==0,'Read marker intervals did not close')
    span=max(t for t,d in events)-min(t for t,d in events);mean=interval_integral/span
    check(gamma==marker['Gamma_read_marker_total_ns'] and gamma==34015500,'Actual Gamma mismatch')
    check(interval_integral==marker['observed_read_marker_concurrency']['integral_ns'] and span==marker['observed_read_marker_concurrency']['observed_span_ns'] and peak==64 and mean==marker['observed_read_marker_concurrency']['mean'],'Independent half-open interval integral differs')
    check(marker['full_HTTP_call_return_Gamma'] is None,'Unobserved full HTTP return replaced')
    for r in resources:
        check(r['inventory_errors']==[] and r['evidence_bytes']<pilot.LIMITS['arm_early_bytes'] and r['aggregate_evidence_bytes']<pilot.LIMITS['aggregate_early_bytes'],'Original evidence resource guard failed')
        check(r['available_memory_bytes']>=pilot.LIMITS['memory_floor_bytes']+pilot.LIMITS['next_action_memory_reserve_bytes'] and r['volume_free_bytes']>=pilot.LIMITS['disk_floor_bytes'],'Original memory/disk guard failed')
    for name in ('final-resource-check.json','final-role-resource-check.json'):
        value=read(BATCH/name);check(value['passed'] is True and value['failures']==[],'Original final resource gate failed')
    check(all(sha(path)==digest for path,digest in marker['source_artifact_sha256'].items()),'Closed sidecar evidence changed during independent joins')
    pilot.verify_frozen(ROOT);after=frozen_originals(audit);check(after==before,'Original250 hashes changed during review')
    charged=bench.charged();check(charged>=32762,'Original charge regressed')
    source_paths=[Path(__file__),BASE/'test_native_end_functional_recovery_independent_v1.py',BASE/'offline_verify_native_end_functional_pilot_v1.py',OWNER,ROOT/'failure-audit.json',ROOT/'protocol.json',pilot.PLAN_PATH,ROOT/'controller-review.json',BATCH/'independent-verification.json',ROOT/'checkpoint.json',BATCH/'window.json',BASE/'independent_verify.py',BASE/'record_end_observation_gate_v2.py']
    receipt={'schema':'finite64_observer_offline_recovery_independent_review_v1','at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'accepted':True,'scope':'Only separate offline proof of predeclared native-end-pilot-001 functional observer64; original native run remains failed/incomplete','score_eligible':False,'formal_acceptance':False,'formal_pairs_added':0,'no_services_or_new_load_started':True,'original_files_count':250,'original250_SHA_before_after_unchanged':True,'native_successful_complete':64,'cohorts':fresh['cohort_counts'],'paths':fresh['path_counts'],'http_status_counts':fresh['http_status_counts'],'request_error_classification':fresh['request_error_classification'],'fresh_original_full_verifier_passed':False,'fresh_original_full_verifier_issues':fresh['integrity_issues'],'fresh_original_full_verifier_examples':fresh['issue_examples'],'request_chain_sha256':fresh['request_chain_sha256'],'original_checkpoint_state':checkpoint['state'],'original_completed_windows':checkpoint['completed_windows'],'independent_negative_tests':{'tests':tests.testsRun,'failures':0,'errors':0,'log':testlog.getvalue()},'actual_native_processes_closed':native_closed,'actual_services_closed':service_closed,'actual_registry_writers':registry['writers'],'raw_to_sidecar_complete_join':{'UUIDs':64,'unique_labels':64,'start_session_processor_lastSSE_lastbody_equal':True,'processor_rows':processor_rows},'marker_gate':marker,'independently_recomputed_Gamma_read_marker_total_ns':gamma,'independently_recomputed_read_marker_concurrency':{'mean':mean,'peak':peak,'integral_ns':interval_integral,'span_ns':span},'resource_samples_verified':len(resources),'source_frozen_v16_verified':True,'source_artifact_sha256':{str(p):sha(p) for p in source_paths},'budget':{'charged_seconds_observed':charged,'original250_charge_retained':True,'new_load_seconds':0,'formal_hold_seconds':14640},'limitations':['Exact finite64 functional scope only; does not establish sustainedC1024, performance acceptance or full65536 behavior.','The original strict false/checkpoint incomplete0of1 remains preserved and is not promoted by this new receipt.','Gamma/read concurrency end at native successful SSE consumer/parser loop marker before response/session context exit; full HTTP call return, connector release and credit reissue remain unmeasured/null.','Native process closure is actual sampledPID/create_time evidence, not a universal process creation trace; every registered observer writer must match.','The public eligibility function is not sufficient acceptance; original protocol/plan/source SHA, full original strict verification, real PID closure, raw ownership joins and resource gates are mandatory.']}
    with OUTPUT.open('x',encoding='utf-8') as f:json.dump(receipt,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps({'accepted':True,'original_remains_incomplete':True,'requests':64,'native_processes':len(native_closed),'services':len(service_closed),'Gamma_read_marker_total_ns':gamma,'read_marker_mean':mean,'read_marker_peak':peak,'source_script_sha256':sha(__file__),'receipt_sha256':sha(OUTPUT)},ensure_ascii=False))
if __name__=='__main__':main()
