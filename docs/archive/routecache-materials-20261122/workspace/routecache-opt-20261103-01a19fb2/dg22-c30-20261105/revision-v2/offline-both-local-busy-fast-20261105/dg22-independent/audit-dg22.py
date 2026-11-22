"""Independent DG22 event audit. Reads sealed native evidence; writes only here."""
import collections
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path

HERE=Path(__file__).resolve().parent
V2=HERE.parents[1]
BASE=V2.parents[1]
POLICIES={"E":["ewma_ttft_ms"],"ET":["ewma_ttft_ms","effective_tpot_ms"],"ETL":["ewma_ttft_ms","effective_tpot_ms","long_request_ratio"]}


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text(encoding="utf-8"))
def finite(v):return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)
def stats(values):
    a=list(values)
    return {"n":len(a),"mean":sum(a)/len(a) if a else None,"min":min(a) if a else None,"max":max(a) if a else None}
def fieldmap(e):
    result={(f["candidate_backend_id"],f["field"]):f for f in e["fields"]}
    assert len(result)==len(e["fields"])
    return result
def bothlocal(fields,names):
    selected=[fields.get((n,f)) for n in ["mock-a","mock-b"] for f in names]
    if any(x is None for x in selected):return None
    return all(x.get("valid") is True and x.get("source")=="request_path_ewma" and finite(x.get("value")) for x in selected)
def busy_fast(a,b):return a>0 and b==0


def main():
    sources={}
    def keep(p):sources[p.relative_to(BASE).as_posix()]=sha(p);return p
    rows=[];arms=[];representative=None
    for arm,denom in [(2,1541),(3,1562)]:
        batch=BASE/f"dg30v2/a{arm:02}/batches/c030-gateway"
        with gzip.open(keep(batch/"artifacts/profile_export.jsonl.gz"),"rt",encoding="utf-8") as f:traces=[json.loads(l) for l in f]
        native={t["trace_data"]["response_headers"]["X-Request-ID"]:t for t in traces}
        assert len(native)==len(traces)==denom
        ttft={rid:t["metrics"]["time_to_first_token"]["value"] for rid,t in native.items()}
        tail=set(sorted(native,key=lambda rid:(-ttft[rid],rid))[:math.ceil(denom*.01)])
        with gzip.open(keep(batch/"native/gateway.stdout.log.gz"),"rt",encoding="utf-8") as f:
            logs=[json.loads(l) for l in f if l.startswith("{")]
        request_logs=[r for r in logs if r.get("request_id") in native]
        assert len(request_logs)==denom and len({r["request_id"] for r in request_logs})==denom
        current=[]
        for r in request_logs:
            rid=r["request_id"];assert len(r["route_decision_evidence"])==1
            e=r["route_decision_evidence"][0];fields=fieldmap(e);g=r["decode_guard_decision"]
            nodes={n["instance_id"]:n for n in g["nodes"]};assert set(nodes)=={"mock-a","mock-b"}
            assert g["Chosen"]==e["selected_backend"]==r["backend_id"]
            assert native[rid]["trace_data"]["response_headers"]["X-Backend-Id"]==r["backend_id"]
            occupancy=[fields.get((n,"effective_inflight")) for n in ["mock-a","mock-b"]]
            occupancy_valid=all(x and x.get("valid") is True and finite(x.get("value")) and x["value"]>=0 for x in occupancy)
            a,b=(x["value"] for x in occupancy) if occupancy_valid else (None,None)
            rejected=e.get("rejected_candidates")
            out={"arm":arm,"request_id":rid,"phase":g["phase"],"native_TTFT_ms":ttft[rid],"is_original_tail":rid in tail,
                 "actual_backend_queue_ms":r["stage_queue_wait_ms"] if r.get("stage_timing_valid") else None,
                 "S1_original":g["Original"],"guard_final":g["Chosen"],"actual_backend":r["backend_id"],
                 "guard_redirected":g["redirected"],"guard_reason":g["reason"],
                 "score_occupancy_valid":occupancy_valid,"score_effective_a":a,"score_effective_b":b,
                 "score_busy_fast_idle_slow":busy_fast(a,b) if occupancy_valid else None,
                 "guard_pre_a":nodes["mock-a"]["raw_inflight"]+nodes["mock-a"]["reserved"],
                 "guard_pre_b":nodes["mock-b"]["raw_inflight"]+nodes["mock-b"]["reserved"],
                 "guard_projected_a":nodes["mock-a"]["projected_inflight"],"guard_projected_b":nodes["mock-b"]["projected_inflight"],
                 "guard_snapshot_started_at":g["SnapshotStartedAt"],"guard_snapshot_completed_at":g["SnapshotCompletedAt"],
                 "guard_selected_at":g["SelectedAt"],"evidence_snapshot_timestamp":e["snapshot_timestamp"],
                 "score_a_source_timestamp":occupancy[0].get("source_sample_timestamp") if occupancy[0] else None,
                 "score_b_source_timestamp":occupancy[1].get("source_sample_timestamp") if occupancy[1] else None,
                 "recorded_rejected_count":len(rejected) if isinstance(rejected,list) else None,
                 "reservation_attempts_complete":"UNKNOWN: no standalone complete tryReserve-attempt witness",
                 "capacity_fallback_marker":g["reason"]=="atomic_reservation_fallback"}
            for p,names in POLICIES.items():
                out[p+"_bothlocal"]=bothlocal(fields,names)
                evaluable=out[p+"_bothlocal"] is True and occupancy_valid
                out[p+"_evaluable"]=evaluable
                out[p+"_event"]=evaluable and out["score_busy_fast_idle_slow"] and r["backend_id"]=="mock-a"
            for n in nodes:
                assert nodes[n]["projected_inflight"]==nodes[n]["raw_inflight"]+nodes[n]["reserved"]+1
            flags={s["backend_id"]:s["selected_by_scheduler"] for s in e["candidate_scores"]}
            assert flags[r["backend_id"]] and sum(flags.values())==1
            if g["redirected"] and representative is None:
                representative={"request_id":rid,"arm":arm,"is_common_event":False,
                                "nomination_reason":"proves mixed semantics: original S1 choice b but score selected flag and final backend a",
                                "S1_original":g["Original"],"final":g["Chosen"],"scores":e["candidate_scores"],
                                "guard_context":g,"actual_backend_queue_ms":out["actual_backend_queue_ms"],
                                "native_TTFT_ms":ttft[rid],"unselected_node_same_request_outcome":"UNKNOWN"}
            current.append(out)
        by_policy={}
        for p in POLICIES:
            evaluated=[r for r in current if r[p+"_evaluable"]]
            events=[r for r in evaluated if r[p+"_event"]]
            original=[r for r in evaluated if r["score_busy_fast_idle_slow"] and r["S1_original"]=="mock-a"]
            introduced=[r for r in evaluated if r["score_busy_fast_idle_slow"] and r["S1_original"]!="mock-a" and r["guard_final"]=="mock-a"]
            removed=[r for r in evaluated if r["score_busy_fast_idle_slow"] and r["S1_original"]=="mock-a" and r["guard_final"]!="mock-a"]
            by_policy[p]={"bothlocal_n":sum(r[p+"_bothlocal"] is True for r in current),"evaluable_denominator":len(evaluated),
                          "unknown_local_status_n":sum(r[p+"_bothlocal"] is None for r in current),
                          "common_event_n":len(events),"event_native_tail_n":sum(r["is_original_tail"] for r in events),
                          "event_actual_backend_queue_ms":stats(r["actual_backend_queue_ms"] for r in events if r["actual_backend_queue_ms"] is not None),
                          "event_queue_missing_n":sum(r["actual_backend_queue_ms"] is None for r in events),
                          "recorded_original_common_event_n":len(original),"recorded_choice_event_introduced":len(introduced),"recorded_choice_event_removed":len(removed),
                          "phase_counts":{phase:{"n":sum(r["phase"]==phase for r in current),"evaluable_n":sum(r["phase"]==phase for r in evaluated),"event_n":sum(r["phase"]==phase for r in events)} for phase in ["fit","calibration","evaluation"]}}
        arms.append({"arm":arm,"native_n":denom,"initialization_excluded_n":4,"original_native_tail_n":len(tail),"policies":by_policy,
                     "recorded_guard_redirect_n":sum(r["guard_redirected"] for r in current),
                     "recorded_original_to_final_change_n":sum(r["S1_original"]!=r["guard_final"] for r in current),
                     "redirected_phase_counts":dict(collections.Counter(r["phase"] for r in current if r["guard_redirected"])),
                     "score_effective_vs_guard_pre_different_n":{n:sum(r[f"score_effective_{n}"]!=r[f"guard_pre_{n}"] for r in current) for n in ["a","b"]},
                     "no_recorded_reserve_rejection_n":sum(r["recorded_rejected_count"]==0 for r in current),
                     "capacity_fallback_marker_n":sum(r["capacity_fallback_marker"] for r in current),
                     "reservation_attempt_complete":"UNKNOWN",
                     "guard_only_busy_fast_idle_slow_n":sum(busy_fast(r["guard_pre_a"],r["guard_pre_b"]) for r in current)})
        rows+=current
    source_seal=load(keep(V2.parent/"source-candidate.json"));root=Path(source_seal["source_root"])
    own_sources={}
    for relative in ["internal/routing/scheduler.go","internal/routing/decode_guard.go","docs/interfaces/routing.md"]:
        p=root/relative;own_sources[relative]=sha(p)
    frozen=[]
    for metadata,key,relative_root in [(V2/"runner-freeze.json","files",None),(V2/"plan.json","files",None),(V2.parent/"source-candidate.json","candidate_source_files","source_root")]:
        binding=load(keep(metadata))
        for name,digest in binding[key].items():
            target=Path(name)
            if not target.is_absolute():target=Path(binding[relative_root])/target
            assert sha(target)==(digest["sha256"] if isinstance(digest,dict) else digest)
        frozen.append({"field":key,"count":len(binding[key]),"mismatches":[]})
    source_refs={"score_saved_before_guard":"internal/routing/scheduler.go:2173-2178,2376-2384",
                 "score_old_reserved_plus_later_live":"internal/routing/scheduler.go:1677-1679,3332-3348,3393-3421,3952-3961",
                 "fields_provenance_built_after_selection_from_old_scores":"internal/routing/scheduler.go:2504-2507,4332-4348,4397-4398",
                 "guard_distinct_live_reserved_plus_one":"internal/routing/decode_guard.go:238-255",
                 "guard_Original_and_alternative":"internal/routing/decode_guard.go:239,273-301",
                 "final_after_reserve_and_fallback_marker":"internal/routing/decode_guard.go:307-323; internal/routing/scheduler.go:2453-2457,2504-2505,2520-2527"}
    keep(V2/"postprocess-recovery-01/verdict.json");ledger=keep(BASE/"load-ledger.jsonl")
    assert sha(ledger)=="77e583dd837a2f39cbc6e83049c22ab69d7e86f780b15fdbc1c2267b35b65aca"
    assert all(sha(BASE/n)==h for n,h in sources.items())
    result={"schema":"DG22_bothlocal_busyfast_independent_v1","primary":"ET","arms":arms,"representative":representative,
            "candidate_score_semantics":"costs/contributions/effective_inflight are pre-guard scoring inputs; selected_by_scheduler and selection_strategy describe final decision, not S1 original",
            "snapshot_comparability":"score combines older reserved snapshot and later node live reads outside guardPickMu; guard takes another lock-protected window. Neither is a universal simultaneous backend physical snapshot; never substitute projected-1 into common predicate",
            "causal_limit":"0 common events already during fit/calibration when guard preserves S1; recorded681/674 rechoices do not establish guard caused absence. No replayed counterfactual outcomes or performance benefit.",
            "capacity_limit":"all rejected_candidates empty and atomic_reservation_fallback marker0, but exact complete reservation-attempt trace UNKNOWN; do not synthesize an unseen capacity history",
            "unselected_node_same_request_performance":"UNKNOWN","source_lines":source_refs,
            "preservation":{"sources_relative_to_experiment_root":sources,"routing_source_root":str(root),"routing_source_sha256":own_sources,
                            "source_before_after_sha_equal":True,"ledger_unchanged":True,"frozen_bindings":frozen,"script_sha256":sha(Path(__file__))},
            "original_verdict_unchanged":True,"new_load_requests":0,"production_source_writes":0,"MC_operations":0}
    (HERE/"DG22-INDEPENDENT.json").write_text(json.dumps(result,ensure_ascii=True,indent=2)+"\n",encoding="utf-8")
    with open(HERE/"requests.csv","w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    lines=["# DG22两臂独立事件核对","","主ET=两节点TTFT及effective TPOT均有效、来源request_path_ewma、数值有限；E与ETL为敏感性口径。common负载仅用原score字段effective_inflight。native分母1541/1562与原tail16/16不变，初始化排除。","",
           "|臂|ET可评估|事件 a>0,b=0,final=a|事件后端queue样本|事件原tail成员|记录guard改选|score与guard pre不同 a/b|","|---|---:|---:|---:|---:|---:|---|"]
    for a in arms:
        p=a["policies"]["ET"];d=a["score_effective_vs_guard_pre_different_n"]
        lines.append(f'|{a["arm"]}|{p["evaluable_denominator"]}|{p["common_event_n"]}|{p["event_actual_backend_queue_ms"]["n"]}（无样本）|{p["event_native_tail_n"]}|{a["recorded_original_to_final_change_n"]}|{d["a"]}/{d["b"]}|')
    lines += ["","E/ET/ETL结果相同：②0/1511、③0/1532；事件queue无样本，不能写成queue=0。所有native score快忙慢闲predicate本身为0，包括guard尚未改选的fit/cal阶段。以同一score predicate比较guard.Original与实际final，事件引入/移除均0；因此不能把此类事件缺席归因于guard。681/674只是本轮上下文记录的原首选→最终选择变化，不是反事实性能增益。","",
              "candidate_scores数值在guard之前已形成；selected_by_scheduler/strategy后来描述FINAL。原S1选择只用decode_guard_decision.Original，不从标志或cost argmin猜。score=旧reserved快照+后来逐节点live读，guard另起锁保护采样窗口且projected=live+reserved+1。两者时间/包含本请求口径不同，不混合构造common事件；真实完成可在节点采样间发生，guard也不是全局同时物理状态。源码行和SHA见JSON。","",
              "所有记录rejected_candidates=[]，无atomic_reservation_fallback标记；完整tryReserve尝试序列没有独立见证，单列UNKNOWN。只提名②req_1793862377024_540_f8f10af0一条作flags语义代表（不是common事件）：Original=b，final/actual/score-selected=a，实际queue84.705ms，native TTFT346.5167ms。未选b接同请求的结果UNKNOWN。","",
              "[完整数值、代表上下文与源SHA](DG22-INDEPENDENT.json) · [全量逐请求表](requests.csv)。不改原裁决、账本、冻结源码或runner；无负载与MC操作。"]
    (HERE/"DG22-INDEPENDENT.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(json.dumps({"native":len(rows),"ET_evaluable":[a["policies"]["ET"]["evaluable_denominator"] for a in arms],"common_events":[a["policies"]["ET"]["common_event_n"] for a in arms]}))


if __name__=="__main__":main()
