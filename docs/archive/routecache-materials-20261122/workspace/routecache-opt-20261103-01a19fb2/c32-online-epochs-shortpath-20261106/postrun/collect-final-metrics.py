"""Only record the pre-activation resource STOP and existing diagnostic proof."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import hashlib,json

HERE=Path(__file__).resolve().parent
RUN=HERE.parent
BASE=RUN.parent
INPUTS={}
def identity(path):
 with path.open('rb') as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
 return {'path':str(path),'bytes':path.stat().st_size,'sha256':sha}
def read(path):
 INPUTS[str(path)]=identity(path)
 return json.loads(path.read_text(encoding='utf-8-sig'))

def main():
 frozen={str(p):identity(p) for p in (RUN/'reporter').iterdir() if p.is_file()}
 readiness=read(RUN/'reporter/report-readiness.json')
 for item in readiness['tools']+readiness['retained_helpers']+[readiness['contract'],readiness['capacity_v2']]:assert identity(Path(item['path']))==item
 admission=read(RUN/'resource-admission.json');completion=read(RUN/'diagnostic-completion.json');diag=read(Path(completion['result']['path']));plan=read(RUN/'runner/plan.json')
 assert diag['passed'] is completion['passed'] is True
 assert diag['HTTP_nonhealth_calls']==20 and diag['HTTP_calls']==22 and diag['new_charge_seconds']==250
 assert admission['root_admitted'] is False and admission['verdict']['failures']==['aggregate_early_gate']
 assert admission['current_group_reserved_seconds']==admission['new_formal_charge_seconds']==0
 gate=admission['gate_bytes'];forecast=admission['full_group_forecast_bytes'];limit=admission['verdict']['limits']['aggregate_early_bytes'];shortfall=gate+forecast-limit
 assert (gate,forecast,limit,shortfall)==(22846447144,2924431086,25769803776,1074454)
 campaign=Path(plan['campaign']);assert campaign.is_absolute() and campaign.resolve()==(BASE/'ep32').resolve()
 metrics={key:None for key in ('ttft_mean_ms','ttft_p50_ms','ttft_p95_ms','ttft_p99_ms','tpot_mean_ms','tpot_p50_ms','tpot_p95_ms','tpot_p99_ms','success_rps','delivered_mock_work_units_per_second','fast_miss_ttft_p50_ms','fast_miss_tpot_p50_ms')}
 counters={key:None for key in ('issued','completed','success','errors','timeouts','cancelled')}
 arms={}
 for i,label in enumerate(('A1','B1','B2','A2'),1):
  root=campaign/f'a{i:02}';protocol=read(root/'protocol.json')
  assert protocol['arm_label']==label and protocol['arm_kind']=='G'
  absent={name:not (root/rel).exists() for name,rel in [('dispatch','dispatch.json'),('result','result.json'),('native_window','batches/c032-gateway/window.json'),('native_launch','batches/c032-gateway/launch.json'),('native_artifacts','batches/c032-gateway/artifacts')]}
  assert all(absent.values()),(label,absent)
  assert not (RUN/f'controller-processes/{label}.json').exists(),label
  arms[label]={'state':'NOT_RUN','configuration':label[0],'physical_root':str(root),'metric_status':'NOT_RUN','metrics':dict(metrics),'native_counters_status':'NOT_CREATED','native_counters':dict(counters),'native_issued_source_inferred':0,'initialization_generation_requests_source_inferred':0,'inferred_count_basis':'SOURCE_DERIVED: admission rejected before formal group reservation/activation; prepared protocol is not execution','observed_absent_activation_artifacts':absent,'guard_20s':{'state':'NOT_RUN','values':None},'guard_60s':{'state':'NOT_RUN','values':None},'P50_fast_MISS_improvement':'UNKNOWN_NOT_TESTED'}
 pairs={name:{'state':'NOT_EVALUATED','reason':'all constituent formal arms NOT_RUN; frozen seven protections and common3pct gain not applied'} for name in ('A1B1','A2B2')}
 output={'schema':'shortpath_formal_pre_activation_stop_metrics_v1','at_beijing':datetime.now(timezone(timedelta(hours=8))).isoformat(),'scope':admission['scope'],'state':'STOPPED_RESOURCE_NO_GO_BEFORE_FORMAL_RESERVATION','arms':arms,'pairs':pairs,'adjudication':'NOT_EVALUATED','candidate_REJECT':False,'B24_retained':True,'actual_ABBA_performance_data_created':False,
 'resource_gate':{'gate_bytes':gate,'full_group_forecast_bytes':forecast,'projected_total_bytes':gate+forecast,'unchanged_limit_bytes':limit,'shortfall_bytes':shortfall,'failure':'aggregate_early_gate','scan_is_atomic':admission['scan_is_atomic'],'stable_memory_gate':'NOT_RUN_AFTER_INDEPENDENT_STORAGE_FAILURE'},
 'diagnostic_only':{'state':'PASS_FUNCTIONAL_ONLY','business_RPC_count':diag['HTTP_nonhealth_calls'],'all_HTTP_calls':diag['HTTP_calls'],'one_fixed_restart':completion['restart_count'],'synthetic_points':completion['synthetic_points'],'whole_procedure_seconds_before_terminal_receipt':diag['whole_procedure_seconds_before_terminal_receipt'],'charge_seconds':diag['new_charge_seconds'],'charged_total_seconds':diag['charged_total_seconds'],'physical_owner':diag['physical_owner'],'formal_data_contamination':False,'performance':diag['performance'],'old_longpath_cause_evidence_level':completion['old_longpath_cause'],'note':'shortpath Qdrant functional success does not supply TTFT/TPOT/RPS or prove new guard performance'},
 'budget_as_resource_receipt':{'charged_total_seconds':admission['charged_before'],'protected_seconds':14640,'C64_reserved_seconds':1000,'unreserved_seconds':admission['unreserved_before_seconds'],'formal_group_reserved_seconds':0,'formal_charge_seconds':0},
 'prior_failed_group_is_separate':{'delivery_root':str(BASE/'c32-online-epochs-execution-20261106'),'scope':'native_C32_DG22P_frozen_vs_online_epochs_ABBA_600s_v1','old_A1_state':'FAILED_STARTUP_RETAINED','note':'not assigned to new ep32 A1; previous1300 charge/failure not refunded or reclassified'},
 'stop_rule':'NO further load, retries, archives, cache removal, cleanup-for-space, forecast discount, reservation or arm activation. Only final new postrun artifacts are written.',
 'frozen_reporter_and_readiness_unchanged':True,'frozen_reporter_artifacts':list(frozen.values()),'input_identities':list(INPUTS.values()),'no_full_reporter_or_adjudicator_invoked':True}
 assert output['budget_as_resource_receipt']['charged_total_seconds']==63112 and output['budget_as_resource_receipt']['unreserved_seconds']==7648
 assert all(arm['state']=='NOT_RUN' and all(v is None for v in arm['metrics'].values()) and all(v is None for v in arm['native_counters'].values()) for arm in arms.values())
 assert {str(p):identity(p) for p in (RUN/'reporter').iterdir() if p.is_file()}==frozen
 (HERE/'final-metrics.json').write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 text='''# 新shortpath ABBA：准入失败，四臂均未运行

**A1、B1、B2、A2全部NOT_RUN；两对和总体裁决均NOT_EVALUATED。** 新A1没有启动失败，不得套用旧execution组A1的FAILED_STARTUP。旧组失败证据和1300秒扣账仍单独保留。

资源门拒绝：库存gate22,846,447,144＋完整组预测2,924,431,086＝25,770,878,230字节，超过不变24GiB门25,769,803,776字节，缺1,074,454字节。遵守用户停止规则：不再补归档、清缓存、打折预测、重试、预约或启动任何正式臂。稳定内存等待在独立存储失败后未进行，不能写成已通过。

先前那一次Qdrant功能验收实际PASS：20次业务RPC、22次总HTTP、8个合成point、一次固定restart，整个程序至终态回执前约2.703秒。计费250秒，累计63112；它只是短路径功能证明，没有生成模型性能数据；对旧长路径根因的证据等级仍为STRONG_INFERENCE_UNCHANGED，不升级成精确OS失败复现。

| 臂 | 状态 | 原生计数器/错误 | TTFT/TPOT/RPS | 20s/60s guard | 快节点MISS P50改善 |
| --- | --- | --- | --- | --- | --- |
| A1 | NOT_RUN | null / NOT_CREATED | null / NOT_RUN | NOT_RUN | UNKNOWN_NOT_TESTED |
| B1 | NOT_RUN | null / NOT_CREATED | null / NOT_RUN | NOT_RUN | UNKNOWN_NOT_TESTED |
| B2 | NOT_RUN | null / NOT_CREATED | null / NOT_RUN | NOT_RUN | UNKNOWN_NOT_TESTED |
| A2 | NOT_RUN | null / NOT_CREATED | null / NOT_RUN | NOT_RUN | UNKNOWN_NOT_TESTED |

source-inferred发出数0仅表示资源拒绝前未激活正式程序；没有把不存在的独立native计数器、错误数或性能指标填0。四目录只有prepared protocol，不能视作已执行；所有缺失的dispatch/result/window/launch/native artifacts已逐一记录。

正式组预留0、正式新增扣账0；当前累计63112/86400，保护14640、C64预留1000、未预留7648。功能验收250已实扣且不退。B24保留，candidate没有被REJECT，也没有性能收益结论。

冻结reporter/readiness及其工具SHA保持不变。本目录只新增本报告、final-metrics.json、复现脚本和自身SHA索引；未调用完整原生分析器、判定器或任何HTTP/进程操作，所有原始证据保留。
'''
 (HERE/'final-metrics.md').write_text(text,encoding='utf8')
 index={'schema':'final_no_run_metric_artifact_index_v1','artifacts':[identity(HERE/n) for n in ('collect_final_metrics.py','final-metrics.json','final-metrics.md')],'frozen_reporter_unchanged':True,'new_formal_performance_observations':0}
 (HERE/'final-metrics-index.json').write_text(json.dumps(index,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps({'state':output['state'],'arms':{k:v['state'] for k,v in arms.items()},'pairs':'NOT_EVALUATED','shortfall':shortfall,'all_performance_and_native_counters_null':True,'reporter_unchanged':True},ensure_ascii=False))
if __name__=='__main__':main()
