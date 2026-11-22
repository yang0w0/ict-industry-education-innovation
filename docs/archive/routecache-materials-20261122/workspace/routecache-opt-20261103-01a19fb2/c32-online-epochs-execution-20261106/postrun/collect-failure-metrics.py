"""Postprocess the observed startup failure only. No native reporter or load."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
from collections import Counter
import gzip,hashlib,json

HERE=Path(__file__).resolve().parent
RUN=HERE.parent
INPUTS={}
def identity(path):
 with path.open('rb') as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
 return {'path':str(path),'bytes':path.stat().st_size,'sha256':sha}
def read(path):
 INPUTS[str(path)]=identity(path)
 return json.loads(path.read_text(encoding='utf-8-sig'))

def main():
 readiness=RUN/'reporter/report-readiness.json';frozen_before=identity(readiness);ready=read(readiness)
 for item in ready['tools']+ready['retained_helpers']:
  assert identity(Path(item['path']))==item,('frozen reporter/helper changed',item['path'])
 root=RUN/'campaign/a01';batch=root/'batches/c032-gateway'
 result=read(root/'result.json');window=read(batch/'window.json');control=read(RUN/'controller-processes/A1.json');INPUTS[str(RUN/'controller-processes/A1.log')]=identity(RUN/'controller-processes/A1.log')
 assert result['state']==window['state']=='failed' and control['exit_code']==1
 assert 'start_arm' in window.get('traceback','') and 'HTTP 500' in window['failure']
 role=read(root/'c032/nt/role-closed.json')
 setup=[]
 for path in sorted((root/'c032/nt/aux-http-errors').glob('*.json')):
  event=read(path);request=event.get('request') or {}
  body=Path(event['body_path']);body_id=identity(body);INPUTS[str(body)]=body_id
  assert body_id['sha256']==event['body_sha256']
  setup.append({'metadata':str(path),'http_status':event['http_status'],'method':request.get('method'),'url':request.get('url'),'body_identity':body_id,'classification':'dependency_setup_http_response; not initialization generation or native benchmark'})
 stages=0;mock_logs=[]
 for path in sorted((batch/'native').glob('mock*.log.gz')):
  INPUTS[str(path)]=identity(path)
  with gzip.open(path,'rt',encoding='utf-8-sig') as f:
   count=sum('mock_request_stages' in line for line in f)
  stages+=count;mock_logs.append({'path':str(path),'observed_generation_stage_records':count})
 absent={'native_launch_record':not (batch/'launch.json').exists(),'native_export_directory':not (batch/'artifacts').exists(),'initialization_prime_directory':not (batch/'native/prime').exists(),'gateway_request_log':not any((batch/'native').glob('gateway.std*'))}
 assert all(absent.values()),absent
 assert stages==0
 metrics_template={k:None for k in ('ttft_mean_ms','ttft_p50_ms','ttft_p95_ms','ttft_p99_ms','tpot_mean_ms','tpot_p50_ms','tpot_p95_ms','tpot_p99_ms','success_rps','delivered_mock_work_units_per_second')}
 arms={}
 for i,label in enumerate(('A1','B1','B2','A2'),1):
  ar=RUN/f'campaign/a{i:02}'
  if i>1:
   assert not (ar/'result.json').exists() and not (ar/'batches/c032-gateway/window.json').exists(),label
   assert not (RUN/f'controller-processes/{label}.json').exists(),label
  arms[label]={'state':'FAILED_STARTUP' if i==1 else 'NOT_RUN','configuration':'A' if label.startswith('A') else 'B','native_performance_status':'NOT_RUN','metrics':dict(metrics_template),'native_counter_observed':None,'native_counter_status':'NOT_CREATED','native_issued_source_inferred':0,'initialization_generation_requests_source_inferred':0,'count_evidence_level':'SOURCE_DERIVED_NOT_RUN','guard_20s_statistics':{'status':'NOT_RUN','values':None},'guard_60s_statistics':{'status':'NOT_RUN','values':None}}
 arms['A1'].update({'controller_state_raw':result['state'],'window_state_raw':window['state'],'terminal_dependency_failure':'HTTP500 during Qdrant collection PUT, before gateway spawn/prime/native client','source_derived_zero_basis':{'control_flow':'Observed failure traceback is inside NativeStack.start_arm. Audited setup creates Qdrant collection before gateway spawn; supervisor calls stack.prime and launches AIPerf only after start_arm returns.','source_pointer':'heterogeneous-c64-20261105/run.py::same-launcher-fast-slow NativeStack.start_arm; c32-toolchain-fixed-20261106/runner-src/run.py::long_native_supervisor.run_arm','audit_owner':'guard_source startup root-cause audit','independent_observations':absent,'role_names_observed':[p.get('name') for p in role.get('processes',[])],'mock_generation_stage_records_observed':stages},'observed_setup_http_responses':dict(Counter(str(x['http_status']) for x in setup))})
 assert identity(readiness)==frozen_before
 output={'schema':'ABBA_startup_failure_metrics_v1','at_beijing':datetime.now(timezone(timedelta(hours=8))).isoformat(),'overall_state':'STOPPED_A1_FAILED_STARTUP','arms':arms,'adjudication':'NOT_EVALUATED','adjudication_reason':'No native A1 measurement and no B1/B2/A2 execution; seven-metric pair rules were not applied. This is not candidate REJECT.','candidate_B_exercised':False,'actual_ABBA_performance_data_created':False,'original_failure_state_retained':True,'standalone_native_counter_zero_observed':False,'zero_count_note':'0 appears only in explicitly SOURCE_DERIVED_NOT_RUN request-count fields; absence of native counters is preserved as null/NOT_CREATED. All performance metrics remain null, never zero.','dependency_setup_http_evidence':setup,'generation_stage_log_observations':mock_logs,'frozen_reporter_readiness_identity':frozen_before,'frozen_reporter_and_tools_unchanged':True,'input_identities':list(INPUTS.values()),'scope':'failure-only offline postprocessing; no service, retry, HTTP or full-native-report invocation; budget/archive/stock and process cleanup audited separately by root/guard_source'}
 assert output['adjudication']=='NOT_EVALUATED' and all(all(v is None for v in a['metrics'].values()) for a in arms.values())
 (HERE/'failure-metrics.json').write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 markdown=['# ABBA启动失败：没有性能测量','',
  'A1在依赖初始化期间HTTP500后停止，分类为**FAILED_STARTUP**；B1、B2、A2均**NOT_RUN**，没有重试。终态window/result的原failed状态完整保留。','',
  '原始有界HTTP证据包含4次依赖health HTTP503及1次Qdrant collection PUT HTTP500；这些是依赖setup响应，不是初始化生成请求，更不是AIPerf测量请求。HTTP500的根因与进程清理由guard_source另行审计，本报告不扩大归因。','',
  '| arm | 状态 | 原生发出数 | 初始化生成数 | TTFT/TPOT/RPS | 20s/60s guard统计 |','| --- | --- | --- | --- | --- | --- |',
  '| A1 | FAILED_STARTUP | 0（SOURCE_DERIVED_NOT_RUN） | 0（SOURCE_DERIVED_NOT_RUN） | null / NOT_RUN | NOT_RUN |',
  '| B1 | NOT_RUN | 0（SOURCE_DERIVED_NOT_RUN） | 0（SOURCE_DERIVED_NOT_RUN） | null / NOT_RUN | NOT_RUN |',
  '| B2 | NOT_RUN | 0（SOURCE_DERIVED_NOT_RUN） | 0（SOURCE_DERIVED_NOT_RUN） | null / NOT_RUN | NOT_RUN |',
  '| A2 | NOT_RUN | 0（SOURCE_DERIVED_NOT_RUN） | 0（SOURCE_DERIVED_NOT_RUN） | null / NOT_RUN | NOT_RUN |','',
  '0请求数来自已审计控制流：集合创建位于gateway启动、prime和原生客户端启动之前，start_arm未成功返回。独立原生计数器未创建，直接观测值保留null/NOT_CREATED；没有将“缺导出”单独解释成计数器观测0。直接文件证据为无launch、无artifacts、无prime、无gateway日志；现存两Mock日志没有生成stage记录。','',
  '**裁决为NOT_EVALUATED，不能写成候选REJECT、性能退化或性能成功。** B候选没有被执行；不存在可比较的两对七项保护与3%收益数据。B24保留，本报告不生成虚假的四臂指标，也不重新调用需要原生导出的完整reporter。','',
  '冻结reporter/readiness及其工具SHA已核对未变。所有源日志、错误响应原body、失败window/result继续原样保留；本目录只新增失败指标JSON、本文及可复现的只读收集脚本。预算、存储处理及进程退出身份见root/guard_source独立回执。','']
 (HERE/'failure-metrics.md').write_text('\n'.join(markdown),encoding='utf8')
 print(json.dumps({'state':output['overall_state'],'adjudication':output['adjudication'],'all_performance_metrics_null':True,'reporter_unchanged':True,'observed_setup_http_statuses':arms['A1']['observed_setup_http_responses']},ensure_ascii=False))

if __name__=='__main__':main()
