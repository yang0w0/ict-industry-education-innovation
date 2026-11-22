"""Independently verify the exported D52 opening receipt without contacting the server."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent


def load(name):
    return json.loads((HERE/name).read_bytes())


def main():
    receipt=load("receipt.json")
    data=(HERE/"opening-snapshots.jsonl").read_bytes()
    rows=[json.loads(line) for line in data.splitlines()]
    assert sha256(data).hexdigest()==receipt["sha256"]
    assert [p["n"] for p in rows]==[p["pick_seq"] for p in rows]==list(range(1,65))
    assert len({p["request_id_sha256"] for p in rows})==64
    ready=load("services-ready.json")
    groups=ready["groups"]
    before,after=load("before.json"),load("after.json")
    active=load("after-window.json")
    assert before["hostname"]==after["hostname"]==active["hostname"]
    assert before["current"]["sha256"]==after["current"]["sha256"]
    assert before["hashes"]==after["hashes"] and before["boot"]==after["boot"]
    for state in [before,after]:
        assert not state["current"]["mps_enabled"] and state["performance_lock_busy"] is False
        assert not state["listeners"] and not state["gpu_clients"]["rows"]
    assert active["performance_lock_busy"] and len(active["gpu_clients"]["rows"])==6
    assert len(ready["engines"])==4 and all(e["args_match_prior_enforce"] and len(e["gpu_pids"])==1
        and (e["slots"],e["batch"],e["context"])==(32,8192,32768) for e in ready["engines"])
    assert Counter(e["uuid"] for e in ready["engines"])==Counter(groups.values())
    counts=Counter()
    outcome=Counter()
    ages={"ttft":[],"tpot":[]}
    sample_counts={}
    few_pairs=gap_pairs=opportunities=0
    fixed_blockers=Counter()
    few_sides=Counter()
    gap_sides=Counter()
    fixed_pass=[]
    eligible_cost_load=[]
    for p in rows:
        assert p["actual_joint_mode"]=="enforce" and not p["actual_has_gpu_map"]
        assert p["pre_admission_preference"]==p["admitted"]==p["call"]["node"]==p["client_backend"]
        assert p["call"]["committed"] and p["call"]["attempt"]==0 and p["call"]["dispatch_unix_ns"]>=p["decision_unix_ns"]
        assert p["transport_ok"] and p["sse_done"] and p["status"]==200 and p["oracle_ok"] and p["cache_status"]=="MISS"
        candidates={s["node"]:s for s in p["rows"]}
        assert candidates.keys()==groups.keys() and not p["rejected"]
        for s in p["rows"]:
            assert s["ttft_source"]=="completed" and s["ttft_sample_inflight"]==1
            assert s["tpot_sample_inflight"]==0 and s["tpot_registry_valid"]
            assert s["slots"]==32 and s["ttft_signal_valid"] and not s["tpot_usable"]
            ages["ttft"].append(s["ttft_age_ms"])
            ages["tpot"].append(s["tpot_age_ms"])
            sample_counts.setdefault(s["node"],set()).add(s["tpot_count"])
        a,b=candidates[p["original_joint_preference"]],candidates[p["same_gpu_peer"]]
        assert a!=b and groups[a["node"]]==groups[b["node"]]
        # Re-evaluate from native numeric values. tpot_usable incorporates
        # age, so reusing this boolean would silently reintroduce the age gate.
        flags=set()
        if p["probe"]: flags.add("probe_bypasses_joint")
        for side,s in [("base",a),("peer",b)]:
            if not s["ttft_signal_valid"] or s["ttft_ms"] is None: flags.add(side+".ttft_missing")
            if not s["tpot_registry_valid"] or s["request_tpot_ms"] is None or s["request_tpot_ms"]<=0: flags.add(side+".tpot_invalid")
            if s["tpot_count"]<p["min_samples"]: flags.add(side+".tpot_few")
            if abs(s["effective_inflight"]+1-s["tpot_sample_inflight"])>p["max_inflight_delta"]: flags.add(side+".tpot_load_gap")
        if b["effective_inflight"]<=a["effective_inflight"]: flags.add("peer_not_busier")
        if b["first_token_cost_ms"]>a["first_token_cost_ms"]: flags.add("peer_higher_first_token_cost")
        if b["request_tpot_ms"]>a["request_tpot_ms"]: flags.add("peer_higher_tpot")
        assert flags=={c for c in p["conditions"] if not c.endswith((".ttft_stale",".tpot_stale"))}
        fixed_blockers.update(flags)
        for suffix,tally in [("tpot_few",few_sides),("tpot_load_gap",gap_sides)]:
            sides=[k for k in ("base","peer") if k+"."+suffix in flags]
            tally["+".join(sides) or "neither"]+=1
        if not flags: fixed_pass.append(p["n"])
        if not {"peer_not_busier","peer_higher_first_token_cost","peer_higher_tpot"} & flags:
            eligible_cost_load.append(p["n"])
            assert a["node"]=="qwen-gpu1-a" and b["node"]=="qwen-gpu1-b"
            assert (a["tpot_count"],b["tpot_count"])==(1,3) and "peer.tpot_load_gap" in flags
        fresh=all(s["ttft_signal_valid"] and s["ttft_age_ms"]<=p["max_age_ms"] and s["tpot_usable"] for s in [a,b])
        prefer=not p["probe"] and fresh and b["effective_inflight"]>a["effective_inflight"] and b["first_token_cost_ms"]<=a["first_token_cost_ms"] and b["request_tpot_ms"]<=a["request_tpot_ms"]
        assert p["shadow_preference"]==(b["node"] if prefer else a["node"])
        opportunities+=int(prefer)
        few_pairs+=int(min(a["tpot_count"],b["tpot_count"])<p["min_samples"])
        gap_pairs+=int(any(abs(s["effective_inflight"]+1-s["tpot_sample_inflight"])>p["max_inflight_delta"] for s in [a,b]))
        counts[p["admitted"]]+=1
        outcome[p["guard"]]+=1
    assert dict(counts)==receipt["admitted_counts"] and dict(outcome)==receipt["primary_guards"]
    assert opportunities==receipt["opportunities"]==0 and receipt["first_opportunity"] is None
    assert len(ages["ttft"])==receipt["candidate_rows"]==256 and min(ages["ttft"])>5000 and min(ages["tpot"])>5000
    assert few_pairs==64 and gap_pairs==54
    assert not fixed_pass and eligible_cost_load==list(range(19,64,4))
    assert receipt["raw_records"]==receipt["native_metric_records"]==receipt["request_logs_matched"]
    assert receipt["first64_native_ids_overlap"]==receipt["confirmed_backend_headers"]==64
    assert all(x==64 or x is True for x in load("seed-proof.json").values())
    assert receipt["window"]["reused"]==receipt["window"]["reused_oracle_ok"] and receipt["window"]["new_reused"]==0
    old=json.loads((HERE.parent/"routecache-joint4030-local-20261118/source-manifest.json").read_bytes())["files"]
    new=json.loads((HERE.parent/"routecache-joint4030-offline-20261118/source-manifest.json").read_bytes())
    same_core=["internal/routing/scheduler.go","internal/routing/first_token.go","internal/registry/request_tpot.go",
               "internal/registry/registry.go","internal/api/server.go","cmd/gateway/main.go"]
    assert all(old[name]==new[name] for name in same_core)
    print(json.dumps(dict(verified=True, decisions=len(rows), candidate_rows=len(ages["ttft"]), admitted=counts,
          opportunities=opportunities, first=receipt["first_opportunity"], primary_guards=outcome,
          ttft_age_ms=[min(ages["ttft"]),max(ages["ttft"])],tpot_age_ms=[min(ages["tpot"]),max(ages["tpot"])],
          tpot_count_by_node={k:sorted(v) for k,v in sample_counts.items()},
          pairs_with_low_count=few_pairs,pairs_with_load_gap=gap_pairs,
          fixed_pair_without_age=dict(blocked=64-len(fixed_pass), pass_positions=fixed_pass,
               original_pairs_and_loads_frozen=True, overlapping_non_age_flags=dict(sorted(fixed_blockers.items())),
               low_sample_count_sides=dict(few_sides),load_gap_sides=dict(gap_sides),
               busier_peer_with_neither_cost_higher=eligible_cost_load),
          production_before_after_hashes_match=True,performance_lock_released=True,source_core_hashes_match=same_core,
          trace_sha256=receipt["sha256"]),indent=2))


if __name__=="__main__":
    main()
