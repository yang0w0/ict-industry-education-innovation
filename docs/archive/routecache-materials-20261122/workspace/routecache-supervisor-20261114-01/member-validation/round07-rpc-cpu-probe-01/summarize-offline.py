"""Pure offline summaries from sealed raw joins and already parsed pprof logs."""
import collections
import hashlib
import json
from pathlib import Path

E = Path(__file__).resolve().parent
def read(path):
    return json.loads(Path(path).read_text("utf-8-sig"))
def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()
def save(name, value):
    (E / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
def stats(values):
    values = sorted(value for value in values if value is not None)
    if not values:
        return dict(n=0, mean=None, p50=None, p99=None)
    def q(fraction):
        index = (len(values) - 1) * fraction
        lo = int(index)
        return values[lo] + (values[min(lo + 1,len(values)-1)]-values[lo])*(index-lo)
    return dict(n=len(values), mean=sum(values)/len(values), p50=q(.5), p99=q(.99), min=values[0], max=values[-1])

result = read(E / "probe-result.json")
rpc = read(E / "G/rpc-analysis.json")
raw = [json.loads(line) for line in (E / "G/raw/requests.jsonl").read_text("utf-8").splitlines()]
joined = read(E / "G/requests-observation-joined.json")
raw_by_seq = {row["sequence"]:row for row in raw}
assert sorted(raw_by_seq) == list(range(136))
hit_indexes = [index for index,row in enumerate(joined) if raw_by_seq[row["sequence"]].get("cache_status") == "HIT" and row["reused"]]
first_hit_indexes = [index for index in hit_indexes if joined[index]["sequence"] < 32]
owners = rpc["unique_RPC_owners"]
assert len(owners) == 40 and not any(owner["conflict"] for owner in owners)
interval_keys = list(owners[0]["facts"]["intervals_ms"])
summaries = {key:stats(owner["facts"]["intervals_ms"][key] for owner in owners) for key in interval_keys}
slots = []
for index in hit_indexes:
    row = rpc["requests"][index]
    for name, slot in row["slots"].items():
        if slot is not None:
            slots.append(dict(input_index=index, sequence=joined[index]["sequence"], slot=name,
                             intervals_ms=slot["intervals_ms"], rpc_intervals_ms=slot["rpc_intervals_ms"]))
cpu = result["CPU"]
assert cpu["status"] == "PASS_RAW_PROFILE_GZIP_PPROF_PARSE_FLAT_CUM"
out = dict(status="PASS_OFFLINE_RPC_CPU_SUMMARY", business=136, strict_GT_replays=40,
    cache_statuses=dict(collections.Counter(row.get("cache_status") for row in raw)), normal_HIT_n=len(hit_indexes),
    normal_HIT_first32_n=len(first_hit_indexes), normal_HIT_first32_sequences=[joined[index]["sequence"] for index in first_hit_indexes],
    normal_HIT_slot_modes=dict(collections.Counter(row["slot"] for row in slots)),
    root_present=rpc["counts"]["root_present"], root_missing=rpc["counts"]["root_missing"],
    completed_RPC_copies=rpc["counts"]["rpc_copies"], unique_RPC_owners=40, conflicts=0,
    unique_RPC_owner_intervals_ms=summaries, normal_HIT_slot_wall_ms={name:stats(row["intervals_ms"][name] for row in slots) for name in ("caller_wall_ms","worker_wall_ms","worker_run_ms")},
    CPU_sample_header=[line for line in cpu["flat_summary"] if line.startswith(("Duration:","Type:"))],
    CPU_flat=cpu["flat_summary"], CPU_cumulative=cpu["cumulative_summary"],
    clocks="CPU/request send intervals use parent monotonic; RPC points remain gateway-local. Negative elapsed/zero/null retained; no cross-process point subtraction.",
    limitations=["No nested interval sums or duplicate RPC owner counting.","Do-to-headers wall is not service evaluation or per-request CPU.","CPU sampled totals and cumulative percentages are aggregate; nested cumulative nodes must not be added.","One profiler-ON sample cannot establish optimization gains or full workload generalization."],
    raw_join_SHA256=sha(E / "G/requests-observation-joined.json"), rpc_analysis_SHA256=sha(E / "G/rpc-analysis.json"), CPU_profile_SHA256=cpu["profile_SHA256"],
    lease_state=read(E.parent.parent / "integration/active-native-window.json")["state"])
save("offline-summary.json", out)
manifest = read(E / "artifact-manifest.json")
for name,digest in manifest["sha256"].items():
    assert sha(E / name) == digest, name
for log in manifest["Go_logs"]:
    assert sha(log["path"]) == log["sha256"]
for receipt in result["auxiliary"]:
    assert sha(receipt["output_path"]) == receipt["sha256"]
manifest["sha256"].update({name:sha(E / name) for name in ("summarize_offline.py","offline-summary.json")})
manifest["offline_artifact_Go_log_auxiliary_hash_recheck"] = "PASS"
save("artifact-manifest.json",manifest)
print(json.dumps({key:out[key] for key in ("business","normal_HIT_n","normal_HIT_first32_n","normal_HIT_slot_modes","unique_RPC_owner_intervals_ms","CPU_sample_header","lease_state")}))
