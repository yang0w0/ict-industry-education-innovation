"""Summarize a fully closed standalone probe without cross-run scoring."""
import datetime as dt
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RUN = ROOT/'probe-001'
BATCH = RUN/'batches/c064-gateway'

def read(path):
    return json.loads(path.read_text('utf-8'))

def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def save(path, data):
    with path.open('x', encoding='utf-8') as out:
        json.dump(data, out, indent=2, ensure_ascii=True)
        out.write('\n')

closed = read(RUN/'checkpoint-c064-standalone-v18.json')
integrity = read(BATCH/'matrix-integrity-verification.json')
strict = integrity['strict_result']
phase = integrity['native_phase_log_capture']['native_counters']
marker = read(BATCH/'record-end-observation-verification.json')
owner = read(BATCH/'native-processor-ownership-verification.json')
resources = read(BATCH/'final-role-resource-check.json')
processes = read(RUN/'c064/nt/role-closed.json')
assert closed['state']=='complete' and closed['capture_integrity'] is True
assert all(obj['passed'] is True for obj in (integrity, strict, marker, owner, resources))
assert processes['closed'] is True and processes['surviving_owned_pids']==[]
assert phase['issued']==phase['completed_including_errors']==strict['counts']['successful_complete']
assert phase['cancelled']==phase['errors']==0
assert integrity['mechanism_coverage']['foreground_veto_count']==0
source_names = ['checkpoint-c064-standalone-v18.json', 'controller-review-c064-standalone-v18.json',
    'protocol-c064-standalone-v18.json', 'c064/nt/role-closed.json',
    *['batches/c064-gateway/'+name for name in (
        'matrix-integrity-verification.json','record-end-observation-verification.json',
        'native-processor-ownership-verification.json','final-role-resource-check.json')]]
value = {'schema':'standalone_v18_closed_probe_summary_v1',
    'at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
    'classification':'progress: actual native60 coverage falsification; mechanism stopped',
    'scope':'C64 single Gateway arm, same frozen v16 input rules/topology; not a D/O pair',
    'candidate':'../candidate-v18.json','capture_integrity_passed':True,
    'native_counters':phase,'cohorts':strict['cohort_counts'], 'paths':strict['path_counts'],
    'semantic_reasons':strict['semantic_reasons'],'repeat_real_L3_hit_rate':strict['repeat_real_l3_hit_rate'],
    'mechanism_coverage':integrity['mechanism_coverage'],
    'decision':'STOP this early-rejection performance route: zero observed new mixed/shortlist vetoes',
    'single_arm_metrics_not_a_reduction':{
        'native_TTFT_P99_ms':strict['native_export_original']['time_to_first_token']['p99'],
        'all_request_TPOT_arithmetic_mean_ms_per_Mock_unit':strict['independent_request_arithmetic_mean_tpot_ms'],
        'native_throughput_requests_per_second':strict['native_export_original']['request_throughput']['avg'],
        'observed_HTTP_peak':strict['http_observed_concurrency_successful_complete']['peak']},
    'comparison_reduction':None,'causal_benefit_proven':False,'formal_pairs_added':0,
    'goal_complete':False,'real_PPU_official600s_qualification':False,
    'scalar_schema_extension':{'allowed_rerank_only_modes':['mixed_veto','shortlist_veto'],
        'source':'veto_scalar_gate.py runtime MODES; inherited static SCALAR_SCHEMA metadata remains historical',
        'status_and_gate':'empty strings','all_duration_and_RPC_fields':'null','rerank_pool':'null',
        'does_not_prove_zero_background_work':True},
    'resource':{'final_window_with_dependencies_bytes':resources['window_with_dependencies']['gate_bytes'],
        'aggregate_inventory_bytes':resources['aggregate']['gate_bytes'],
        'aggregate_early_bytes':24*1024**3, 'unchanged_D_O_pair_forecast_bytes':900*1024**2,
        'pair_forecast_shortage_bytes':resources['aggregate']['gate_bytes']+900*1024**2-24*1024**3,
        'paired_load_admitted':False,'source':'closed final-role-resource-check; later report bytes add occupancy'},
    'budget':{'charged_seconds':37762,'total_seconds':86400,'formal_hold_seconds':14640,
        'arithmetic_unreserved_seconds':33998,'not_admission':True},
    'limitations':['No direct D in this probe; no historical control splicing or claimed improvement.',
        'Read marker is post SSE-reader loop, not full HTTP resource release.',
        'Started/reused/discarded are branch counters; worker RPC details remain unknown.',
        'The tested mechanism has zero workload coverage; this does not prove every Gateway optimization impossible.'],
    'source_sha256':{name:sha(RUN/name) for name in source_names}}
save(RUN/'SUMMARY.json',value)
text = '''# v18 C64 单臂机制探针

完整性通过，机制收益未证明。1940 条请求全部完成，NEW/REPEAT 各 970；客户端错误和取消均为 0，真实 L3 命中 415 条，MISS 1525 条，观测 HTTP 峰值为 64。原生 60 秒发压，完整关闭后端与依赖进程，资源、读流 marker 和处理器归属检查通过。

新增 mixed_veto / shortlist_veto 各触发 0 次，按预设判据停止此早拒机制的性能投入。工程修复仍是可审查的 v18 候选，不能据单测或本次零覆盖宣称消除了真实尾部退化。167 条 low_margin 仍存在；本次未扩展候选/文档采集。

单臂原生 TTFT P99 为 1223.890465ms，全请求 TPOT 算术均值为 21.181569882ms/Mock 工作单位。这些只是 O 的观测值，本次没有 D，不能计算改善率，也不能与历史控制臂拼接。正式独立配对仍为 0。

计费新增 250 秒，累计 37762/86400 秒；正式保护预留 14640 秒保持。关闭时库存为 25146051536 字节，按原 900MiB 两臂预测仍缺 319966160 字节的早线空间，后续报告会继续占用少量空间；尚未获准新 D/O。

后台 speculation started/reused 均为 599、discarded 为 0；所观测的 599 个模型槽均已结束、active=0。这不证明未观测工作或完整 HTTP 资源释放；新 veto 标记也不表示零后台 RPC。继承的静态 schema 元数据保留旧枚举，本轮严格运行时扩展及 null 约束见 SUMMARY.json。

候选、输入、原生采集、完整性、资源和关闭收据的 SHA256 绑定见 SUMMARY.json。真实 PPU、官方 600 秒测试与全部本地性能目标均未完成。
'''
with (RUN/'SUMMARY.md').open('x',encoding='utf-8') as out:
    out.write(text)
save(ROOT/'CURRENT.json',{'goal_status':'active','candidate':'candidate-v18.json',
    'latest_closed_probe':'probe-001/SUMMARY.json','early_veto_route':'stopped_zero_coverage',
    'formal_pairs_completed':0,'goal_complete':False,'budget_charged_seconds':37762,
    'formal_hold_seconds':14640,'historical_sources_modified':False,
    'next':'Assess one-upstream/cache overlap lifecycle and full-cost correctness; paired storage admission remains denied.'})
with (ROOT.parent/'load-ledger.jsonl').open('a',encoding='utf-8') as out:
    out.write(json.dumps({'at_utc':value['at_utc'],'event':'STANDALONE_MECHANISM_DECISION',
        'path':str(RUN),'decision':'STOP_ZERO_NEW_VETO_COVERAGE','requests':1940,
        'charged_total_seconds':37762,'new_charge_seconds':0,'formal_pairs_added':0,
        'summary_sha256':sha(RUN/'SUMMARY.json')})+'\n')
print(json.dumps({'capture_passed':True,'new_vetoes':0,'charged_seconds':37762,
    'formal_pairs_added':0,'pair_shortage_bytes':value['resource']['pair_forecast_shortage_bytes']}))
