"""Small CLOSED diagnostic report; no raw SSE parsing, workload or services."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
import hashlib,json,math
from pathlib import Path
import sys

BASE=Path(__file__).resolve().parent
ROOT=BASE/"diagnostic-miss-001"
sys.path.insert(0,str(BASE))
from evidence_io import open_text
from round_report import resource_summary,ROLES,ROLE_NAMES

def read(path):return json.loads(Path(path).read_text(encoding="utf-8-sig"))
def sha(path):
    with Path(path).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def bound(path):return {"path":str(path),"sha256":sha(path),"bytes":Path(path).stat().st_size}
def link(path,label):return f"[{label}](<{Path(path).resolve().as_posix()}>)"
def fmt(x,n=3):return "未测" if x is None else f"{x:.{n}f}"
def nearest(values,q):return sorted(values)[math.ceil(len(values)*q)-1] if values else None
def metric(n,key,field="avg"):return n.get(key,{}).get(field)

assert not (ROOT/"DETAILS.md").exists() and not (ROOT/"summary-linked.json").exists()
checkpoint=read(ROOT/"checkpoint.json");assert checkpoint["state"]=="incomplete"
review=read(ROOT/"offline-recovery-review-v2.json");assert review["accepted"] is True and review["corrected_offline_validator_version"]==3
protocol=read(ROOT/"protocol.json");build=read(ROOT/"diag-build-receipt.json")
phase=read(ROOT/"phase-gate-fact-coverage-summary.json")
decision=read(ROOT/"gate-opportunity-and-new-local-summary.json")
resource_post=read(ROOT/"independent-offline-recovery-resource.json")
assert resource_post["admitted"] is True
inputs={};arms={}
for arm in ("baseline","l3"):
    batch=ROOT/"batches"/("miss-"+arm)
    native_path=batch/"artifacts/profile_export_aiperf.json"
    n=read(native_path);i=read(batch/"independent-verification.json")
    w=read(batch/"window.json");assert i["passed"] is True and w["state"]=="complete" and w["exit_code"]==0
    assert metric(n,"request_count")==8192 and metric(n,"completed_request_count")==8192 and metric(n,"request_error_rate")==0
    per_request=defaultdict(list);client_ids=set()
    # Processed native metrics/metadata only; never opens profile_export_raw.
    trace_path=batch/"artifacts/profile_export.jsonl.gz"
    with open_text(trace_path) as f:
        for line in f:
            record=json.loads(line);meta=record["metadata"];client=meta["x_request_id"]
            assert client not in client_ids;client_ids.add(client)
            cohort=meta["conversation_id"].split("-",1)[0]
            value=record["metrics"].get("inter_token_latency",{}).get("value")
            if type(value) in (int,float) and math.isfinite(value):per_request[cohort].append(value)
    assert len(client_ids)==8192 and len(per_request["NEW"])==4096 and len(per_request["REPEAT"])==4096
    rs=resource_summary(batch/"resources.jsonl")
    compact_roles={name:{k:v for k,v in values.items() if k!="identity_intervals"} for name,values in rs["roles"].items()}
    provenance=i.get("l3_hit_response_source_intent")
    if provenance is not None:provenance={k:v for k,v in provenance.items() if k!="per_hit_records"}
    metric_objects={key:value for key,value in n.items() if isinstance(value,dict) and "unit" in value}
    a={"native_export":bound(native_path),"all_original_native_metric_objects":metric_objects,
       "native_nonmetric_field_names_retained_in_original_export":[key for key in n if key not in metric_objects],
       "integrity_review":bound(batch/"independent-verification.json"),"processed_trace":bound(trace_path),
       "window":bound(batch/"window.json"),"closed":bound(batch/"native/closed.json"),
       "counts":i["counts"],"request_error_classification":i["request_error_classification"],"http_status_counts":i["http_status_counts"],
       "integrity_issues":i["integrity_issues"],"groups":i["groups"],"path_counts":i["path_counts"],"cohort_counts":i["cohort_counts"],
       "repeat_real_l3_hit_rate":i["repeat_real_l3_hit_rate"],"provenance":provenance,
       "actual_http_concurrency":i["http_observed_concurrency_all_responses"],
       "new_window_tpot_p99_ms_nearest_rank":nearest(per_request["NEW"],.99),"new_window_tpot_observed":len(per_request["NEW"]),
       "resources":{**{k:v for k,v in rs.items() if k!="roles"},"roles":compact_roles},
       "native_status":{"is_complete":n.get("is_complete"),"was_cancelled":n.get("was_cancelled"),"error_summary":n.get("error_summary"),"error_request_count":n.get("error_request_count")}}
    arms[arm]=a
    for p in (native_path,batch/"independent-verification.json",batch/"resources.jsonl",batch/"window.json",batch/"native/closed.json",trace_path):inputs[str(p)]=sha(p)

out={"schema":"captured_v1_corrected_offline_v3_small_linked_summary","at_utc":datetime.now(timezone.utc).isoformat(),
 "scope":"Two8192 non-score diagnostic arms only, not65536 screen/formal; original checkpoint remains incomplete; corrected OfflineV3 accepted separately",
 "original_checkpoint":bound(ROOT/"checkpoint.json"),"corrected_offline_review":bound(ROOT/"offline-recovery-review-v2.json"),
 "capture_protocol":bound(ROOT/"protocol.json"),"build_receipt":bound(ROOT/"diag-build-receipt.json"),
 "arms":arms,"source_input_sha256":inputs,"phase_summary":bound(ROOT/"phase-gate-fact-coverage-summary.json"),
 "gate_and_new_summary":bound(ROOT/"gate-opportunity-and-new-local-summary.json"),"resource_post":bound(ROOT/"independent-offline-recovery-resource.json"),
 "units":"Native tokens are Mock output work units or cached delivery units, not real-model generated tokens. Native aggregate quantiles retained verbatim; cohort/group quantiles below are independent nearest-rank.",
 "error_scope":"Business failures0 in both arms; original collector final scalar-validation failure5106 is a separate historical failure. Missing native error_request_count is null, not manufactured0.",
 "limits":["No raw SSE or38MB observation result read/reanalysis; reuse accepted closed verification and processed native metrics only.","All original native metric objects copied with units/quantiles; nonmetric original fields and full native exports remain linked and unchanged. Secret-bearing configuration is not duplicated.","HTTP operation lifetimes include connection establishment; average/peak/duration are observed values, not sustained1024 proof or native effective_concurrency.","CPU is sampled PID+creation last-first counter delta; RSS is sampled role sum, not physical unique memory or continuous/lifetime peak.","Unknown admission5424 and all4096NEW worker fields remainnull; shared reports/RPC bools are not uniqueRPC totals. Same-window stage arrivals, slot/key/waiter occupancy and exact holding means remainnull.","Global resource snapshot remains an earlier accepted recovery check, not a fresh load admission;112+64MiB audit/finish reserves are retained. No new load, refund, performance threshold assertion or formal pair." ]}

N={arm:arms[arm]["all_original_native_metric_objects"] for arm in arms}
lines=["# 8192/臂 MISS 小诊断 DETAILS","",
 "**CapturedV1 原 checkpoint 仍为 incomplete；两原生窗口 complete/exit0、每臂8192/0。独立 corrected OfflineV3 已接受同一闭合证据的离线资格修正，未改原失败历史。** 这是非评分小诊断，不是65536 screen或600秒正式配对；formal=0，不混入R3分数或目标认证。","",
 "D为直连同一Mock，O为带L3的Gateway；固定原first8192行，NEW4096/REPEAT4096，C1024、16 workers，四prime、串行隔离。请求/标签原字节SHA见协议。两臂产出长度不同，吞吐与输出量均按实际报告。","",
 "## 原生主指标","","原生导出分位数原样保留，单位ms；TPOT为逐请求算术均值，样本8192/8192。", "",
 "| 指标 | D | O |","|---|---:|---:|"]
for field,label in (("avg","TTFT均值"),("p50","TTFT P50"),("p90","TTFT P90"),("p95","TTFT P95"),("p99","TTFT P99")):
    lines.append(f"| {label} | {fmt(metric(N['baseline'],'time_to_first_token',field))} | {fmt(metric(N['l3'],'time_to_first_token',field))} |")
for key,label in (("inter_token_latency","逐请求TPOT均值"),("request_throughput","请求吞吐 requests/s"),("output_token_throughput","输出交付吞吐 Mock单位/s"),("benchmark_duration","原生benchmark duration 秒")):
    lines.append(f"| {label} | {fmt(metric(N['baseline'],key))} | {fmt(metric(N['l3'],key))} |")
lines.append(f"| NEW-window TPOT P99（最近秩，4096/4096） | {fmt(arms['baseline']['new_window_tpot_p99_ms_nearest_rank'],6)} | {fmt(arms['l3']['new_window_tpot_p99_ms_nearest_rank'],6)} |")
lines += ["","Mock单位和缓存交付不等于真实模型新生成token；缓存命中TPOT的实测0予以保留，缺测不补0。", "",
 "## 长度、总量与后端新工作","","| 指标 | D | O |","|---|---:|---:|"]
for key,label in (("total_isl","原生输入单位总量"),("total_osl","原生交付输出单位总量"),("input_sequence_length","原生输入平均长度"),("output_sequence_length","原生输出平均长度")):
    lines.append(f"| {label} | {fmt(metric(N['baseline'],key))} | {fmt(metric(N['l3'],key))} |")
for key,label in (("output_bytes","内容UTF-8字节"),("output_characters","内容字符"),("content_events","内容事件"),("backend_generation_diagnostic_requests","已见证后端生成请求"),("backend_new_mock_work_units_observed","已见证后端新工作单位"),("cache_delivery_units","缓存交付单位")):
    vals=[arms[a]["counts"].get(key) for a in ("baseline","l3")]
    if key=="cache_delivery_units":vals=[0 if a=="baseline" and "DIRECT_MOCK" in arms[a]["path_counts"] else v for a,v in zip(("baseline","l3"),vals)]
    lines.append(f"| {label} | {fmt(vals[0],0)} | {fmt(vals[1],0)} |")
lines += ["","O交付420126单位=后端新工作358053+缓存交付62073。原生输出吞吐衡量交付，不能称为后端新生成吞吐；未用effective/active归一化指标替代。输入/输出min/max与全部原生指标见关联导出。","",
 "## Cohort、缓存层与独审分组","","本表TTFT为独审最近秩，和上方原生插值分位可有微差；TPOT仍逐请求均值。","",
 "| 臂/人群/路径 | n | TTFT均/P50/P90/P95/P99 ms | TPOT均 ms | 交付单位 |","|---|---:|---|---:|---:|"]
for arm in ("baseline","l3"):
    for g in arms[arm]["groups"]:
        if g["cohort"]=="ALL" or (g["path"]=="ALL" and g["cohort"] in ("NEW","REPEAT")) or (arm=="l3" and g["cohort"]=="REPEAT" and g["path"] in ("L3_HIT","MISS")):
            t=g["ttft_ms"];q=" / ".join(fmt(t.get(k)) for k in ("mean","p50","p90","p95","p99"))
            lines.append(f"| {'D' if arm=='baseline' else 'O'}/{g['cohort']}/{g['path']} | {g['requests']} | {q} | {fmt(g['request_mean_tpot_ms'])} | {g['completion_units']} |")
lines += ["","O：L3_HIT1014、MISS7178；REPEAT真实L3比例1014/4096=24.755859%，NEW4096全部MISS。L1/L2/MERGED命中0。1014/1014 L3内容已通过同臂prime或先完成MISS的same-intent来源校验；这不是唯一profile ID证明或Mock答案事实正确性证明。","",
 "## HTTP实际并发与持续","","按raw请求开始到最后响应的半开操作寿命（含建连），复用已完成独审结果；不重读raw。","",
 "| 指标 | D | O |","|---|---:|---:|"]
for key,label in (("average","实际HTTP操作平均并发"),("peak","峰值"),("span_seconds","完整操作跨度 秒")):
    lines.append(f"| {label} | {fmt(arms['baseline']['actual_http_concurrency'][key])} | {fmt(arms['l3']['actual_http_concurrency'][key])} |")
for threshold in ("1000","1024"):
    for key,label in (("duration_seconds","累计"),("longest_continuous_seconds","最长连续")):
        lines.append(f"| 并发≥{threshold} {label} 秒 | {fmt(arms['baseline']['actual_http_concurrency']['thresholds'][threshold][key],6)} | {fmt(arms['l3']['actual_http_concurrency']['thresholds'][threshold][key],6)} |")
lines += ["","1024只是配置上限及曾达到峰值，未持续整窗；实际均值低于1000。Native effective_concurrency及slot/profile上限均不替代这些值。","",
 "## 错误分类与历史状态","",
 "- 两臂HTTP200各8192；成功完整各8192，业务失败0，request_error_rate=0%，was_cancelled=false，error_summary=[]。独审request_error_classification={}、integrity_issues={}；未见HTTP错误、raw不完整、ID链或来源完整性错误。",
 "- 原生error_request_count字段未导出，关联JSON保留null，不补0。",
 "- 原driver最终exit1、checkpoint incomplete：唯一原scalar资格错误5106条，全部MISS/missing_slot+有效全空v1。原失败SHA及checkpoint保留。V2新例外曾错误放行HIT/L3交叉负例，原件保留；V3仅允许实际MISS，并已独立完整同数据重析。",
 "- corrected OfflineV3 accepted不等于原controller check通过，不是新增压测、正式正确性或性能认证。","",
 "## 资源","","RSS为按role样本求和后的均/峰MiB；CPU为每PID+创建时间在可见采样区间末−初累计CPU秒之和，非进程全生命周期CPU。采样含客户端准备/导出/drain；不是上方20–22秒业务操作跨度。","",
 "| 臂/角色 | RSS均 MiB | RSS峰 MiB | CPU增量 秒 | CPU覆盖身份 |","|---|---:|---:|---:|---:|"]
for arm in ("baseline","l3"):
    for role in ROLES:
        r=arms[arm]["resources"]["roles"][role]
        lines.append(f"| {'D' if arm=='baseline' else 'O'}/{ROLE_NAMES[role]} | {fmt(None if r['rss_sum_sample_mean_bytes'] is None else r['rss_sum_sample_mean_bytes']/1024**2)} | {fmt(None if r['rss_sum_sample_peak_bytes'] is None else r['rss_sum_sample_peak_bytes']/1024**2)} | {fmt(r['observed_cpu_delta_sum_seconds'],6)} | {r['cpu_delta_measured_identities']}/{r['identities']} |")
for arm in ("baseline","l3"):
    r=arms[arm]["resources"]
    lines.append(f"- {'D' if arm=='baseline' else 'O'}：{r['samples']}个资源样本、采样跨度{fmt(r['observed_span_seconds'])}秒；最低available RAM {fmt(r['minimum_available_memory_bytes']/1024**3)}GiB、最低盘空闲{fmt(r['minimum_volume_free_bytes']/1024**3)}GiB，inventory错误样本{r['inventory_error_samples']}。")
lines += ["","D未运行Gateway，相关RSS/CPU缺测不当作0。client角色含未单列的受控后代，不证明全是AIPerf worker；RSS不是物理唯一内存或连续峰值。GPU遥测未启用。闭合/离线资源门均通过；112+64MiB审计/收尾reserve保留，load累计30112（本轮500不退），formal hold14640、formal完成0。","",
 "## 已测phase与未知项","",
 "2768条有准入事实：workflow/acquired1404，workflow/capacity683，rerank/acquire_timeout653，embedding/pool_full28。其余5424（含全部NEW4096）准入及依赖资格未知，均值null；不直接宣称逐条已证明纯Stage1。模型池实际4、vector32、profile1024；workflow阈值依当时memo检查可选4/1024，683次拒绝当时选值未测。","",
 "| helper（2768子群） | caller均值 ms / observed/entered | gate wait均值 ms / observed/entered | work均值 ms / observed/entered |","|---|---|---|---|"]
for name in ("embedding","vector","rerank"):
    p=phase["groups"]["l3_admission_observed"]["phases"][name];n=p["helper_entered_reports"];cells=[]
    for key in ("caller_ns","gate_wait_ns","work_ns"):
        s=p["duration_ms"][key];cells.append(f"{fmt(s['mean'],6)} / {s['observed']}/{n}")
    lines.append(f"| {name} | "+" | ".join(cells)+" |")
lines += ["","Work是准入后服务helper历时，不是完整槽或唯一key持有时间；shared/gate/work可能嵌套重叠，不相加或作P99差，RPC bool不求和。speculative131、vector refresh_retry3等worker事实保留null。","",
 "NEW本地事件均值（各4096/4096）：handler→dispatch0.350240ms、dispatch→WroteFirst0.211794ms、dispatch→上游首可见1176.508950ms、上游首可见→Flush返回0.041812ms、Flush→terminal1362.153423ms、terminal→finalize0.321309ms。首可见是完整SSE内容，非原始首body；write/Flush返回不证明客户端收到。没有用opaque ID或epoch投影。","",
 "同窗真实阶段到达率、slot/key/waiter占用、完整持有均值、去重RPC总数均null。Mock采样counter包含性/重置/非原子语义不足以推arrival；不得用全窗完成数、duration均值或Little's law填充。三门1364条全为REPEAT；把其TPOT全降0而其他样本不变的本8192理想均值贡献合计4.472513ms，仅为机会边界，不是策略收益预测。","",
 "## 来源与关联导出","",
 f"- Gateway binary SHA `{build['binary']['sha256']}`，Go source `{build['source_commit']}`；candidate13、27文件冻结，fresh build receipt SHA `{sha(ROOT/'diag-build-receipt.json')}`。",
 f"- 实际配置只新增既有accept/latency观测；模型池4/vector32、query budget1000ms、effective acquire wait2ms。{link(ROOT/'batches/miss-l3/native/gateway-config-redacted.json','脱敏实际配置')}；{link(ROOT/'batches/miss-l3/native/gateway-config-binding.json','private配置哈希绑定')}。",
 f"- {link(ROOT/'protocol.json','CapturedV1协议')}；{link(ROOT/'checkpoint.json','原incomplete checkpoint')}；{link(ROOT/'offline-recovery-review-v2.json','corrected OfflineV3独审')}。",
 f"- {link(ROOT/'batches/miss-baseline/artifacts/profile_export_aiperf.json','D原生完整导出')}；{link(ROOT/'batches/miss-l3/artifacts/profile_export_aiperf.json','O原生完整导出')}。新增{link(ROOT/'summary-linked.json','summary-linked.json')}关联全部原生metric对象与原始SHA，包含未逐项排版的连接/HTTP/effective/active/长度等指标，未替换主口径或改写原导出。",
 f"- {link(ROOT/'batches/miss-baseline/independent-verification.json','D完整独审')}；{link(ROOT/'batches/miss-l3/independent-verification.json','O完整独审')}；{link(ROOT/'phase-gate-fact-coverage-summary.json','phase全覆盖/均值')}；{link(ROOT/'gate-opportunity-and-new-local-summary.json','门控与NEW时序')}。",
 f"- {link(ROOT/'independent-offline-recovery-resource.json','离线资源独审')}；生成脚本{link(Path(__file__),'diagnostic_miss_summary.py')}。没有重读raw SSE、重跑大分析、源代码或新压测。"]
md="\n".join(lines)+"\n"
payload=(json.dumps(out,ensure_ascii=False,separators=(",",":"))+"\n").encode("utf-8")
size_total=len(payload)+len(md.encode("utf-8"))+Path(__file__).stat().st_size
assert size_total<=100*1024,(len(payload),len(md.encode("utf-8")),Path(__file__).stat().st_size)
assert all(sha(path)==digest for path,digest in inputs.items())
(ROOT/"summary-linked.json").write_bytes(payload)
(ROOT/"DETAILS.md").write_text(md,encoding="utf-8")
print(json.dumps({"details_sha256":sha(ROOT/"DETAILS.md"),"details_bytes":(ROOT/"DETAILS.md").stat().st_size,"summary_sha256":sha(ROOT/"summary-linked.json"),"summary_bytes":len(payload),"script_bytes":Path(__file__).stat().st_size,"combined_bytes":size_total,"raw_read":False,"checkpoint_unchanged":sha(ROOT/"checkpoint.json")==review["original_failure_and_history"]["checkpoint.json"]["sha256"]}))
