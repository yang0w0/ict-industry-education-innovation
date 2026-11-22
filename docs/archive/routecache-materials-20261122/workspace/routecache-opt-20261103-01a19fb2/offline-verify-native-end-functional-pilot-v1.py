"""Narrow read-only recovery of the predeclared64 observer FUNCTIONAL pilot."""
from collections import Counter
import copy
import datetime as dt
import gzip
import hashlib
import io
import json
from pathlib import Path
import unittest

import psutil
import bench
import native_end_functional_pilot as pilot
import independent_verify as original_verifier
import record_end_observation_gate_v2 as marker_gate

BASE=Path(__file__).resolve().parent
ROOT=BASE/'native-end-pilot-001'
BATCH=ROOT/'batches/acquire-control-2ms'
STRICT=BATCH/'independent-verification.json'
KEY='successful_http_peak_differs_from_configured_concurrency'
PROTOCOL_SHA='ac49f57891e4b9676687b67c10d1fd7c17721f1d02726f46f5527c6385ebcd17'
PLAN_SHA='7ad9146feda7c38b5050f8e20d94aa6558aa7e7adf6d2ef6f40576987559101a'
AUDIT_SHA='6e64b539724be0f18025205dce72464394c132771f6519123630989c6c31b6c2'
OUTPUT=ROOT/'offline-functional-observer-verification-v1.json'
MARKDOWN=ROOT/'offline-functional-observer-verification-v1.md'


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def require(condition,message):
    if not condition:raise ValueError(message)


def validate_exception(protocol,strict,window,checkpoint):
    """Only eligibility; main additionally requires immutable real source/raw gates."""
    require(protocol.get('schema')=='native_end_functional_pilot_v1'
        and protocol.get('scope')=='nonscore_native_end_functional_pilot'
        and protocol.get('score_eligible') is False and protocol.get('formal_acceptance') is False
        and protocol.get('single_enabled_Gateway_window_only') is True
        and type(protocol.get('requests_per_arm')) is int and protocol['requests_per_arm']==64
        and type(protocol.get('expected_windows')) is int and protocol['expected_windows']==1
        and protocol.get('planned_cohorts')=={'NEW':32,'REPEAT':32}
        and protocol.get('concurrency')==1024 and protocol.get('capacity')==1024 and protocol.get('workers')==16
        and protocol.get('four_primes_excluded') is True and protocol.get('acquire_timeout_ms')==2
        and protocol.get('actual_HTTP_concurrency')=='Unmeasured;64 requests cannot establish continuous1024',
        'Not the predeclared finite64/C1024 functional scope')
    require(strict.get('schema')=='independent_full_raw_http_access_verification_v1'
        and strict.get('passed') is False and strict.get('batch')==str(BATCH)
        and strict.get('arm')=='l3' and type(strict.get('expected_count')) is int and strict['expected_count']==64,
        'Not the original exact failed64 strict verification')
    require(strict.get('integrity_issues')=={KEY:1} and type(strict['integrity_issues'][KEY]) is int,
        'Any additional/different original integrity issue forbids recovery')
    examples=strict.get('issue_examples')
    require(isinstance(examples,dict) and set(examples)=={KEY} and examples[KEY]==[64]
        and type(examples[KEY][0]) is int,'Only the exact original peak64 example qualifies')
    require(window.get('state')=='complete' and type(window.get('exit_code')) is int and window['exit_code']==0
        and window.get('scope')=='nonscore_native_end_functional_pilot' and window.get('case')=='acquire-control-2ms'
        and window.get('role')=='control-2ms' and window.get('arm')=='l3' and window.get('acquire_timeout_ms')==2
        and window.get('planned_requests')==64 and window.get('concurrency')==1024 and window.get('capacity')==1024
        and window.get('pilot') is True and window.get('failure') is None and window.get('snapshot_failure') is None
        and window.get('limitations')==[] and window.get('owned_children_still_alive')==[],
        'Native closed window prerequisite failed')
    require(strict.get('window')==window,'Strict copy is not the exact original closed window')
    for name in ('http_observed_concurrency_all_responses','http_observed_concurrency_successful_complete'):
        value=strict.get(name,{})
        require(type(value.get('count')) is int and value['count']==64 and type(value.get('peak')) is int
            and value['peak']==min(64,1024),'Actual finite successful HTTP peak must equal64')
    require(strict.get('counts',{}).get('raw_records')==64 and strict['counts'].get('successful_complete')==64
        and strict.get('cohort_counts')=={'NEW':32,'REPEAT':32} and strict.get('http_status_counts')=={'200':64}
        and strict.get('request_error_classification')=={} and strict.get('valid_tpot_requests')==64,
        'Original whole request/error/cohort/usage completeness failed')
    paths=strict.get('path_counts',{})
    require(set(paths).issubset({'MISS','L3_HIT'}) and sum(paths.values())==64
        and strict.get('l3_hit_response_source_intent',{}).get('passed') is True,'Reuse/layer/provenance prerequisite failed')
    new_paths=[g for g in strict.get('groups',[]) if g.get('cohort')=='NEW' and g.get('path')!='ALL']
    require(len(new_paths)==1 and new_paths[0].get('path')=='MISS' and new_paths[0].get('requests')==32
        and new_paths[0].get('successful')==32 and new_paths[0].get('failed')==0,'NEW reuse or incomplete NEW population')
    expected_failure=repr(RuntimeError('Independent closed-window integrity verification failed: '+str(STRICT)))
    require(checkpoint.get('scope')=='nonscore_native_end_functional_pilot' and checkpoint.get('state')=='incomplete'
        and checkpoint.get('completed_windows')==0 and checkpoint.get('expected_windows')==1
        and checkpoint.get('score_eligible') is False and checkpoint.get('failure')==expected_failure,
        'Original incomplete checkpoint/failure is not the unchanged sole strict-stop path')
    return {'authorized_scope':'Offline functional observer evidence only',
        'allowed_original_issue':{KEY:1},'original_issue_examples':{KEY:[64]},'finite_expected_peak':64,
        'score_eligible':False,'formal_acceptance':False,'original_strict_passed':False,'original_checkpoint_state':'incomplete'}


def expected_raw():
    labels=[json.loads(line)['session_id'] for line in (ROOT/'labels.jsonl').read_text(encoding='utf-8').splitlines()]
    require(len(labels)==64 and len(set(labels))==64,'Fixed64 labels incomplete/duplicate')
    expected={};details={}
    with gzip.open(BATCH/'artifacts/profile_export_raw.jsonl.gz','rt',encoding='utf-8') as source:
        for line in source:
            raw=json.loads(line);meta=raw['metadata'];uuid=meta.get('x_request_id');label=meta.get('conversation_id');start=raw.get('start_perf_ns');processor=meta.get('record_processor_id')
            require(isinstance(uuid,str) and uuid and uuid not in expected and label in labels and type(start) is int and start>0
                and isinstance(processor,str) and processor,'Original native UUID/start/processor population invalid')
            expected[uuid]=start;details[uuid]={'session_id':label,'start_perf_ns':start,'record_processor_id':processor}
    require(len(expected)==64 and {r['session_id'] for r in details.values()}==set(labels),'Original raw labels/UUID set differs from all frozen64')
    return expected,details


def verify_processor_link(directory,details):
    registry=read(directory/'registry.json');require(len(registry['writers'])==4,'Expected actual four registered record processors')
    seen=set();processor_counts=Counter(r['record_processor_id'] for r in details.values());summaries=[]
    for writer in registry['writers']:
        pid=writer['pid'];status=read(directory/f'native-end-{pid}.status.json');processor=status.get('service_id');count=0
        require(isinstance(processor,str) and processor in processor_counts,'Status writer is not an original native record processor')
        with (directory/f'native-end-{pid}.jsonl').open(encoding='ascii') as source:
            for line in source:
                row=json.loads(line);uuid=row['client_uuid'];reference=details.get(uuid)
                require(reference is not None and uuid not in seen and reference['record_processor_id']==processor
                    and row.get('session_id')==reference['session_id'] and row.get('start_perf_ns')==reference['start_perf_ns'],
                    'Sidecar UUID/session/start/record-processor ownership mismatch')
                seen.add(uuid);count+=1
        require(count==status['records_written']==processor_counts[processor],'Per-processor original population and sidecar counters differ')
        summaries.append({'pid':pid,'create_time':writer['create_time'],'record_processor_id':processor,'requests':count})
    require(seen==set(details) and len({r['record_processor_id'] for r in summaries})==4,'Incomplete/duplicate actual recordprocessor ownership')
    return summaries


def verify_original_manifest(audit):
    values={}
    for row in audit['all_original_files']:
        path=Path(row['path']);require(path.resolve(strict=True).is_relative_to(ROOT.resolve()),'Original source escaped exact pilot scope')
        require(path.stat().st_size==row['bytes'] and sha(path)==row['sha256'],'Original closed failure evidence changed: '+str(path))
        values[str(path)]=row['sha256']
    require(len(values)==250,'Original failure-audit population changed')
    return values


def check_resources():
    for name in ('final-resource-check.json','final-role-resource-check.json'):
        value=read(BATCH/name);require(value.get('passed') is True and value.get('failures')==[],'Original dependency-inclusive resource final gate failed')
    samples=[json.loads(line) for line in (BATCH/'resources.jsonl').read_text().splitlines()]
    require(samples,'No original resource samples')
    for sample in samples:
        require(sample.get('inventory_errors')==[]
            and type(sample.get('evidence_bytes')) is int and sample['evidence_bytes']<pilot.LIMITS['arm_early_bytes']
            and type(sample.get('aggregate_evidence_bytes')) is int and sample['aggregate_evidence_bytes']<pilot.LIMITS['aggregate_early_bytes']
            and sample['available_memory_bytes']>=pilot.LIMITS['memory_floor_bytes']+pilot.LIMITS['next_action_memory_reserve_bytes']
            and sample['volume_free_bytes']>=pilot.LIMITS['disk_floor_bytes'],'Original capture resource protection failed')
    return {'samples':len(samples),'inventory_errors':0,'dependency_inclusive_final_checks_passed':True,
        'minimum_memory_bytes':min(r['available_memory_bytes'] for r in samples),'minimum_disk_free_bytes':min(r['volume_free_bytes'] for r in samples)}


def backend_closed():
    receipt=read(ROOT/'nc/role-closed.json');require(receipt.get('closed') is True and receipt.get('error') is None
        and receipt.get('surviving_owned_pids')==[] and len(receipt.get('processes',[]))==5,'Original five-service closure failed')
    require({p['name'] for p in receipt['processes']}=={'qdrant','embedding','reranker','mock','gateway'},'Five-service identity set incomplete')
    states=[]
    for process in receipt['processes']:
        require(process.get('stopped') is True,'An original service is not stopped')
        try:
            created=psutil.Process(process['pid']).create_time();require(created!=process['create_time'],'An exact original service is still live')
            state='PID_reused_original_exited'
        except psutil.NoSuchProcess:state='PID_absent_original_exited'
        except psutil.AccessDenied as error:raise ValueError('Original service closure remains unknown') from error
        states.append({'name':process['name'],'pid':process['pid'],'create_time':process['create_time'],'state':state})
    return states


class MisuseTests(unittest.TestCase):
    def setUp(self):
        self.protocol=read(ROOT/'protocol.json');self.strict=read(STRICT);self.window=read(BATCH/'window.json');self.checkpoint=read(ROOT/'checkpoint.json')

    def test_exact_predeclared_functional_case_only(self):
        self.assertFalse(validate_exception(self.protocol,self.strict,self.window,self.checkpoint)['score_eligible'])

    def test_score_formal_other_scope_count_and_C_refused(self):
        for key,value in [('score_eligible',True),('formal_acceptance',True),('scope','screen'),('requests_per_arm',65536),('concurrency',64),('expected_windows',2),('actual_HTTP_concurrency','')]:
            with self.subTest(key=key):
                bad=copy.deepcopy(self.protocol);bad[key]=value
                with self.assertRaises(ValueError):validate_exception(bad,self.strict,self.window,self.checkpoint)

    def test_additional_issue_and_wrong_example_or_bool_count_refused(self):
        for issues,examples in [({KEY:1,'SSE_incomplete':1},{KEY:[64]}),({KEY:True},{KEY:[64]}),({KEY:1},{KEY:[63]}),({KEY:1},{KEY:[65]}),({KEY:1},{KEY:[64.0]})]:
            with self.subTest(issues=issues,examples=examples):
                bad=copy.deepcopy(self.strict);bad['integrity_issues']=issues;bad['issue_examples']=examples
                with self.assertRaises(ValueError):validate_exception(self.protocol,bad,self.window,self.checkpoint)

    def test_wrong_peak_errors_cohorts_or_NEW_reuse_refused(self):
        for field,value in [('peak',63),('peak',65),('count',63)]:
            bad=copy.deepcopy(self.strict);bad['http_observed_concurrency_successful_complete'][field]=value
            with self.assertRaises(ValueError):validate_exception(self.protocol,bad,self.window,self.checkpoint)
        for field,value in [('request_error_classification',{'timeout':1}),('cohort_counts',{'NEW':31,'REPEAT':33}),('path_counts',{'MISS':63,'MERGED':1})]:
            bad=copy.deepcopy(self.strict);bad[field]=value
            with self.assertRaises(ValueError):validate_exception(self.protocol,bad,self.window,self.checkpoint)

    def test_changed_original_failure_or_window_cannot_be_promoted(self):
        bad=copy.deepcopy(self.checkpoint);bad['state']='complete'
        with self.assertRaises(ValueError):validate_exception(self.protocol,self.strict,self.window,bad)
        bad=copy.deepcopy(self.window);bad['owned_children_still_alive']=[1]
        with self.assertRaises(ValueError):validate_exception(self.protocol,self.strict,bad,self.checkpoint)


def main():
    require(not OUTPUT.exists() and not MARKDOWN.exists(),'New offline recovery receipt exists; preserve instead of overwrite')
    require(sha(ROOT/'protocol.json')==PROTOCOL_SHA and sha(pilot.PLAN_PATH)==PLAN_SHA,'Actual predeclared pilot protocol/plan binding changed')
    require(sha(ROOT/'failure-audit.json')==AUDIT_SHA,'Original failure-audit receipt changed')
    audit=read(ROOT/'failure-audit.json');before=verify_original_manifest(audit)
    protocol=pilot.verify_frozen(ROOT);original=read(STRICT);window=read(BATCH/'window.json');checkpoint=read(ROOT/'checkpoint.json')
    eligibility=validate_exception(protocol,original,window,checkpoint)
    log=io.StringIO();test_result=unittest.TextTestRunner(stream=log,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(MisuseTests))
    require(test_result.wasSuccessful() and not test_result.skipped,'Recovery misuse tests failed')
    native=bench.native_complete(BATCH,64)
    # Re-run the ORIGINAL independent full raw/SSE/HTTP/header/access/provenance
    # logic without changing a single line or writing over its failed receipt.
    fresh=original_verifier.verify(BATCH,'l3',64)
    validate_exception(protocol,fresh,window,checkpoint)
    require(fresh['request_chain_sha256']==original['request_chain_sha256'] and fresh['counts']==original['counts']
        and fresh['cohort_counts']==original['cohort_counts'] and fresh['path_counts']==original['path_counts'],
        'Fresh original strict logic disagrees with preserved request population')
    resources=check_resources();services=backend_closed();closure=pilot.native_parent_closure(BATCH)
    expected,raw_details=expected_raw();directory=BATCH/'artifacts/native-record-end-v1'
    gate=marker_gate.verify(directory,expected,expected_count=64)
    pilot.bind_parent_closure_to_gate(closure,gate)
    require(gate.get('passed') is True,'Actual read-marker sidecar gate failed')
    processors=verify_processor_link(directory,raw_details)
    require(all(sha(path)==digest for path,digest in gate['source_artifact_sha256'].items()),'Closed marker artifacts changed during processor verification')
    pilot.verify_frozen(ROOT);after=verify_original_manifest(audit);require(before==after,'Original failure evidence changed during offline recovery')
    charged=bench.charged();require(charged>=32762,'Original250s precharge was refunded/regressed')
    receipt={'schema':'offline_finite64_functional_observer_recovery_v1','at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
        'offline_functional_recovery_passed':True,'scope':'Original native-end-pilot-001 finite64 functional observer evidence only',
        'script_sha256':sha(__file__),'original_checkpoint_state_unchanged':'incomplete','original_completed_windows_unchanged':0,
        'original_strict_passed_unchanged':False,'score_eligible':False,'performance_acceptance':False,'formal_pairs_added':0,
        'exception_eligibility':eligibility,'protocol_sha256':PROTOCOL_SHA,'functional_plan_sha256':PLAN_SHA,'failure_audit_sha256':AUDIT_SHA,
        'original_evidence_count':len(before),'original_evidence_logical_bytes':audit['original_total_logical_bytes'],'all_original250_SHA_before_after_unchanged':True,
        'original_strict_integrity_issues':original['integrity_issues'],'original_strict_issue_examples':original['issue_examples'],
        'fresh_original_full_verifier':{'source_sha256':sha(BASE/'independent_verify.py'),'all_original_logic_rerun_readonly':True,
            'passed_still_false':fresh['passed'] is False,'integrity_issues':fresh['integrity_issues'],'issue_examples':fresh['issue_examples'],
            'input_source_SHA':fresh['inputs'],'request_chain_sha256':fresh['request_chain_sha256'],'counts':fresh['counts'],
            'request_errors':fresh['request_error_classification'],'HTTP_status':fresh['http_status_counts'],'cohorts':fresh['cohort_counts'],
            'paths':fresh['path_counts'],'provenance_verified':fresh['l3_hit_response_source_intent']['passed'],
            'NEW_unexpected_reuse':0,'L1_L2_MERGED':0,'actual_successful_HTTP_peak':fresh['http_observed_concurrency_successful_complete']['peak'],
            'actual_final_SSE_interval_proxy':fresh['http_observed_concurrency_successful_complete']},
        'native_original_completion':native,'resource_checks':resources,'five_service_current_closure':services,
        'actual_native_PID_and_registry_closure':closure,'per_recordprocessor_original_metadata_ownership':processors,
        'exact_raw_UUID_start_and_labels_mapping':raw_details,'actual_marker_gate':gate,
        'Gamma_read_marker_total_ns':gate['Gamma_read_marker_total_ns'],'Gamma_read_marker_total_seconds':gate['Gamma_read_marker_total_ns']/1e9,
        'Gamma_read_marker_mean_ns':gate['Gamma_read_marker_mean_ns'],'observed_read_marker_concurrency':gate['observed_read_marker_concurrency'],
        'full_HTTP_call_return_Gamma':None,'credit_cycle_end_or_reissue_gap':None,
        'misuse_tests':{'tests':test_result.testsRun,'failures':0,'errors':0,'skips':0,'log':log.getvalue()},
        'budget':{'charged_seconds_observed':charged,'original_pilot250_retained':True,'refund':False,'formal_hold_seconds':14640,'load_limit_seconds':86400,'new_load_seconds':0},
        'limitations':['Only the predeclared functional first64/32:32/C1024 cap with exact singlepeak issue is excepted offline;65536,formal,other scopes or any other issue remain denied.',
            'Actual peak64 is min(finiteN64,configuredC1024),not continuous1024 performance. Thisscope cannot close a fullC1024 feasibility bound.',
            'Read-marker follows native successful consumer/parser completion but precedes HTTPcontext exit; not fullHTTPreturn/connectorrelease/creditreturn.',
            'Gamma is total onlyover64 complete requests; do not extrapolate to65536 or replace native TTFT/wholeTPOT acceptance.',
            'Original failedcheckpoint/strict/window/source/protocol/budget evidence stayimmutable; thisnew receipt doesnot turnoriginalrun into scoredorformalpass.',
            'Independent recovery review is separate/pending; no source or Mock/model/request changes and no rerun.']}
    with OUTPUT.open('x',encoding='utf-8') as output:json.dump(receipt,output,ensure_ascii=False,indent=2);output.write('\n')
    text='''# 64请求功能性观察器离线复核

仅恢复预先声明的functional观察范围，原checkpoint仍incomplete、0/1，原strict仍false，250秒预扣不退。无重跑、无修改原始证据、无成绩或正式配对。

原独立验证器已只读重跑全部原逻辑，唯一问题仍为`successful_http_peak_differs_from_configured_concurrency:[64]`。本scope预先固定仅64个请求且C1024为上限，真实peak64=min(64,1024)；该兼容性例外不适用于65536/其他scope，其他任一错误都拒绝。64/64完整成功、NEW/REPEAT32:32，HTTP全200、NEW误复用及L1/L2/MERGED0；SSE/usage/响应头-访问日志/真实L3内容来源原门全部保留。

实际四个观察器PID+create_time均匹配native资源记录并已退出；status.service_id逐请求对应原raw metadata.record_processor_id，UUID/session/start及各processor人群计数一致。所有五个后端服务已退出，资源原门、sourcefreeze及原250文件SHA前后全部不变。

覆盖64/64后的Γ_read-marker总计%.9f秒，均值%.3fns；同scope read-marker观测均并发%.9f、峰%d。完整HTTP调用返回Γ、connector释放及credit补发时刻仍null；不能将本64scope推成65536或持续1024并发结论。

窄误用测试%d项通过。完整原问题、源hash、PID/processor/UUID逐项证明及实际marker门结果见同名JSON；仍待独立复核。
'''%(receipt['Gamma_read_marker_total_seconds'],receipt['Gamma_read_marker_mean_ns'],gate['observed_read_marker_concurrency']['mean'],gate['observed_read_marker_concurrency']['peak'],test_result.testsRun)
    with MARKDOWN.open('x',encoding='utf-8') as output:output.write(text)
    print(json.dumps({'offline_functional_recovery_passed':True,'original_checkpoint_still_incomplete':True,
        'requests':64,'Gamma_read_marker_total_seconds':receipt['Gamma_read_marker_total_seconds'],'read_marker_concurrency':receipt['observed_read_marker_concurrency'],
        'report_sha256':sha(OUTPUT),'markdown_sha256':sha(MARKDOWN),'script_sha256':sha(__file__)},ensure_ascii=False))


if __name__=='__main__':main()
