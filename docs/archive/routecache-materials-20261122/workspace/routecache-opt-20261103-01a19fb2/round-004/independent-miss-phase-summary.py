"""Decision statistics from existing CapturedV1 facts, with explicit nulls."""
from collections import Counter
from datetime import datetime,timezone
import hashlib,json,math
from pathlib import Path
import sys
import yaml

B=Path(__file__).resolve().parent.parent;R=B/"diagnostic-miss-001"
sys.path.insert(0,str(B))
from evidence_io import open_text
def read(p):return json.loads(Path(p).read_text(encoding="utf-8-sig"))
def sha(p):
    with Path(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def stats(vals,total):
    v=[x for x in vals if type(x) in (int,float) and math.isfinite(x)]
    return {"observed":len(v),"total":total,"missing":total-len(v),"mean":math.fsum(v)/len(v) if v else None,"min":min(v) if v else None,"max":max(v) if v else None}
old=read(R/"miss-observation-verification.json")
assert old["passed"] is False and sha(R/"miss-observation-verification.json")=="6e982165363344b9ab6bc2f7bc3de9b7e6d403828a6ef9b47d26fbbb5e6ea7f6"
rows=old["arms"]["l3"]["rows"]
metrics={}
for arm in ("baseline","l3"):
    m={}
    with open_text(R/"batches"/("miss-"+arm)/"artifacts/profile_export.jsonl.gz") as f:
        for line in f:
            r=json.loads(line);client=r["metadata"]["x_request_id"];assert client not in m
            m[client]={k:r["metrics"].get(k,{}).get("value") for k in ("time_to_first_token","inter_token_latency","request_latency")}
    assert len(m)==8192;metrics[arm]=m
def durations(items,section):
    dep=[r["semantic_observation"][section] for r in items]
    entered=[x for x in dep if (x.get("site") if section=="admission" else x.get("mode") or x.get("status") or x.get("caller_ns") is not None)]
    keys=("wait_ns","remaining_ns") if section=="admission" else ("caller_ns","gate_wait_ns","shared_wait_ns","work_ns","remaining_ns")
    out={"request_reports":len(items),"helper_entered_reports":len(entered),"eligibility_unknown":len(items)-len(entered),
         "duration_ms":{k:stats([x[k]/1e6 if type(x.get(k)) is int else None for x in entered],len(entered)) for k in keys}}
    for key in (("site","subgate") if section=="admission" else ("mode","status","gate")):out[key+"_reports"]=dict(Counter(x.get(key) for x in dep))
    if section!="admission":out["rpc_flag_coverage"]={k:{"observed_reports":sum(x.get(k) is not None for x in dep),"null_reports":sum(x.get(k) is None for x in dep),"total_reports":len(dep),"rpc_total":None} for k in ("rpc_started","rpc_done")}
    return out
def group(items,arm="l3"):
    return {"requests":len(items),"cohorts":dict(Counter(r["cohort"] for r in items)),
        "native_ttft_ms":stats([metrics[arm][r["client_uuid"]]["time_to_first_token"] for r in items],len(items)),
        "native_per_request_tpot_ms":stats([metrics[arm][r["client_uuid"]]["inter_token_latency"] for r in items],len(items)),
        "native_request_latency_ms":stats([metrics[arm][r["client_uuid"]]["request_latency"] for r in items],len(items)),
        **({"phases":{s:durations(items,s) for s in ("admission","embedding","vector","rerank")}} if arm=="l3" else {})}
observed=[r for r in rows if r["semantic_observation"]["admission"]["site"]]
unknown=[r for r in rows if not r["semantic_observation"]["admission"]["site"]]
assert len(observed)==2768 and len(unknown)==5424 and all(r["schema_valid"] for r in observed)
groups={"baseline_all":group(old["arms"]["baseline"]["rows"],"baseline"),"l3_all":group(rows),"l3_admission_observed":group(observed),"l3_admission_unknown":group(unknown)}
for cohort in ("NEW","REPEAT"):groups["l3_"+cohort]=group([r for r in rows if r["cohort"]==cohort])
for reason in sorted({r["semantic_reason"] for r in rows}):groups["reason_"+reason]=group([r for r in rows if r["semantic_reason"]==reason])
for site,gate in (("workflow","capacity"),("rerank","acquire_timeout"),("embedding","pool_full"),("workflow","acquired")):
    selected=[r for r in rows if (r["semantic_observation"]["admission"]["site"],r["semantic_observation"]["admission"]["subgate"])==(site,gate)]
    groups[site+"_"+gate]=group(selected)
assert [groups[k]["requests"] for k in ("workflow_capacity","rerank_acquire_timeout","embedding_pool_full","workflow_acquired")]==[683,653,28,1404]
binding=read(R/"batches/miss-l3/native/gateway-config-binding.json");private=Path(binding["path"]);assert sha(private)==binding["sha256"]
cfg=yaml.safe_load(private.read_text(encoding="utf-8"))["cache"]["l3"]
actual={"model_pool_capacity":cfg["max_concurrent_queries"],"vector_pool_capacity":cfg["vector_store"]["search_concurrency"],"profile_queue_capacity":cfg["profile_queue_capacity"],"query_budget_ms":cfg["query_budget_ms"],"acquire_timeout_effective_ms":2,"workflow_capacity_selection":"per request4 or1024 from contemporaneous embedding memo check; selected limit/active key count unobserved"}
assert (actual["model_pool_capacity"],actual["vector_pool_capacity"],actual["profile_queue_capacity"])==(4,32,1024)
all_tpot=[metrics["l3"][r["client_uuid"]]["inter_token_latency"] for r in rows]
retry=[metrics["l3"][r["client_uuid"]]["inter_token_latency"] for r in rows if r["semantic_observation"]["admission"]["site"]=="rerank" and r["semantic_observation"]["admission"]["subgate"]=="acquire_timeout"]
assert all(type(x) in (int,float) and math.isfinite(x) for x in all_tpot+retry)
opportunity={"cohort":"653 current rerank acquire_timeout reports","requests":653,"fraction_of8192":653/8192,"mean_tpot_contribution_ms":math.fsum(retry)/8192,"meaning":"Diagnostic-only absolute ideal contribution if every653 request TPOT were reduced to measured0 and every other sample unchanged. This is not predicted gain, cache HIT count, full-range score or an authorized performance pair.","new_requests_directly_in_group":groups["rerank_acquire_timeout"]["cohorts"].get("NEW",0),"recovered_hit_lower_bound":0}
out={"schema":"captured_v1_partial_valid_phase_decision_summary","at_utc":datetime.now(timezone.utc).isoformat(),"source":{"original_failed_analysis_sha256":sha(R/"miss-observation-verification.json"),"native_trace_files":{arm:sha(R/"batches"/("miss-"+arm)/"artifacts/profile_export.jsonl.gz") for arm in metrics},"private_config_sha256":binding["sha256"],"admission_audit_sha256":sha(B/"admission-decision-audit-r004.md")},"actual_configuration":actual,"groups":groups,"ideal_conditional_opportunity":opportunity,
 "not_measured":{"true_same_window_stage_arrival_rates_rps":None,"model_slot_time_average_occupancy":None,"vector_slot_time_average_occupancy":None,"workflow_active_unique_keys_time_average":None,"mean_workflow_unique_key_hold_ms":None,"mean_model_slot_hold_ms":None,"mean_vector_slot_hold_ms":None,"mean_waiter_occupancy":None,"unique_dependency_rpc_counts":None},
 "limits":["Means use actual observed reports and native per-request arithmetic averages, preserving measured0;5424 unknown records never enter phase means as0.","Work is admitted service-helper elapsed, not measured complete slot/key hold. Caller/shared/gate/work overlap and must not be added as exclusive TTFT stages. Modes and RPC coverage count request reports, not unique workers/RPCs.","Scalars lack phase-start/end epoch, worker/key identity, active counters and first-acquire/last-release witnesses. Completed report counts divided by whole HTTP span do not establish stationary same-window arrivals or occupancy; Little's law inference is unavailable, especially with waiters/async work.","Actual pool4/vector32 and selected-limit rule4/1024 are configuration/source facts. The contemporaneous limit or owners length at each of683 refusals is unknown.","No P99 subtraction, causal backend split, official performance score or new execution follows from this summary. Original captured-v1 checkpoint remains incomplete; corrected offline validation is a separate result."]}
dest=R/"phase-gate-fact-coverage-summary.json";assert not dest.exists();dest.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
lines=["# CapturedV1：实际准入与阶段决策摘要","","原捕获与原incomplete历史不变；本表统计原始逐请求native指标及2768条有效准入事实，不作性能达标判断。", "","| 人群 | n | TTFT均值 ms | 逐请求TPOT均值 ms | 准入等待均值 ms |","|---|---:|---:|---:|---:|"]
for key,label in [("l3_all","全部L3"),("l3_admission_observed","准入有观测"),("l3_admission_unknown","准入资格未知"),("workflow_capacity","workflow/capacity"),("rerank_acquire_timeout","rerank/acquire_timeout"),("embedding_pool_full","embedding/pool_full"),("workflow_acquired","workflow/acquired")]:
    g=groups[key];w=g["phases"]["admission"]["duration_ms"]["wait_ns"]["mean"]
    lines.append(f"| {label} | {g['requests']} | {g['native_ttft_ms']['mean']:.3f} | {g['native_per_request_tpot_ms']['mean']:.3f} | {w:.6f} |" if w is not None else f"| {label} | {g['requests']} | {g['native_ttft_ms']['mean']:.3f} | {g['native_per_request_tpot_ms']['mean']:.3f} | 未测 |")
lines += ["","实际模型池4、vector池32；workflow本次阈值依当时memo检查可选4/1024，683条拒绝分别用了哪个阈值未测。1364条拒绝拆为683/653/28；653条均为REPEAT，不能把683条workflow拒绝和其中632条embedding memo跨组拼接。","","| Helper（2768子群） | caller均值/覆盖 ms | work均值/覆盖 ms |","|---|---:|---:|"]
for name in ("embedding","vector","rerank"):
    ph=groups["l3_admission_observed"]["phases"][name];c=ph["duration_ms"]["caller_ns"];w=ph["duration_ms"]["work_ns"]
    lines.append(f"| {name} | {c['mean']:.3f} / {c['observed']}/{ph['helper_entered_reports']} | {w['mean']:.3f} / {w['observed']}/{ph['helper_entered_reports']} |")
lines += ["","Work是准入后服务helper历时，不能冒充完整槽位或唯一key持有均值。join/RPC布尔不求和，投机131、vector refresh_retry3的worker事实维持null。各段可重叠，不相加或作P99差。", "",f"即使把653条当前rerank超时样本的TPOT全降为0，对本8192诊断均值的绝对理想贡献也仅 {opportunity['mean_tpot_contribution_ms']:.3f} ms；新增HIT可为0。增加等待可能延长workflow占用并恶化延迟，此量不是收益预测，也不证明全范围目标。","","同窗真实阶段到达率、模型/vector槽占用、workflow唯一key持有、waiter占用与独立RPC总数均为null：当前缺逐阶段起止/worker-key身份/占用或持有见证，不能用完成条数÷整窗或Little's law补出。"]
(R/"phase-gate-fact-coverage-summary.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
print(json.dumps({"json_sha256":sha(dest),"groups":len(groups),"observed2768":True,"unknown5424_excluded_from_phase_means":True,"rerank653_ideal_contribution_ms":opportunity["mean_tpot_contribution_ms"]}))
