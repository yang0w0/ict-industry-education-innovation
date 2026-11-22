"""Read only closed exploratory batches. Never launches services or sends HTTP."""
from collections import Counter, defaultdict
import base64
import csv
from datetime import datetime
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import time

root = Path(sys.argv[1]).resolve(strict=True)
repo = Path(sys.argv[2]).resolve(strict=True)
sys.path.insert(0, str(repo / "tests/l3-acceptance"))
import storage_diagnostic as SD
out_path = root / "b/full-range-bottleneck-readiness.json"
inputs = {}
decoded_gzip = {}


def stamp(path):
    path = Path(path)
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1048576), b""):
            digest.update(block)
    inputs[str(path.relative_to(root))] = dict(bytes=path.stat().st_size, sha256=digest.hexdigest())
    return path


def load(path):
    return json.loads(stamp(path).read_bytes())


def lines(path):
    path = stamp(path)
    opener = gzip.open if path.suffix == ".gz" else open
    digest, count, size = hashlib.sha256(), 0, 0
    with opener(path, "rb") as source:
        for raw in source:
            digest.update(raw)
            count += 1
            size += len(raw)
            if raw.strip():
                yield raw.decode("utf-8")
    if path.suffix == ".gz":
        decoded_gzip[str(path.relative_to(root))] = dict(bytes=size, sha256=digest.hexdigest(), lines=count)


def quantile(values):
    values = sorted(v for v in values if v is not None and math.isfinite(v))
    if not values:
        return dict(n=0, min=None, p50=None, p95=None, p99=None, max=None)
    return dict(n=len(values), min=values[0], p50=values[math.ceil(.50 * len(values)) - 1],
                p95=values[math.ceil(.95 * len(values)) - 1],
                p99=values[math.ceil(.99 * len(values)) - 1], max=values[-1])


def epoch(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def output_tier(units):
    return "20-40" if units <= 40 else "41-60" if units <= 60 else "61-80"


def get_metric(text, prefix):
    result = []
    for line in text.splitlines():
        if line.startswith(prefix + "{") or line.startswith(prefix + " "):
            result.append(float(line.rsplit(" ", 1)[1]))
    return sum(result) if result else None


groups = {}
for name in ("b-d-12", "b-g-12", "b-o-12"):
    batch = root / "batches" / name
    receipt = load(batch / "run/runtime-receipt.json")
    independent = load(batch / "independent-review.json")
    assert receipt["all_original_instances_exited"] is True and receipt["first_failure"] is None
    assert independent["experiment_valid"] is True
    with stamp(batch / "run/formal/requests.csv").open(encoding="utf-8-sig", newline="") as source:
        clients = {int(row["trace_index"]): row for row in csv.DictReader(source)}
    raws = {}
    for raw in lines(batch / "run/formal/responses.jsonl.gz"):
        value = json.loads(raw)
        events = [json.loads(part[5:].strip()) for part in base64.b64decode(value["response_entity_base64"]).splitlines()
                  if part.startswith(b"data:") and part[5:].strip() != b"[DONE]"]
        diagnostics = next((event["mock_diagnostic"] for event in events if "mock_diagnostic" in event), None)
        raws[int(value["trace_index"])] = dict(body_sha256=value["request_body_sha256"], diagnostic=diagnostics)
    mock = {}
    unkeyed_mock = 0
    for raw in lines(batch / "run/runtime/logs/mock.log"):
        at = raw.find('{"event":"mock_request_stages"')
        if at < 0:
            continue
        value = json.loads(raw[at:])
        if value.get("request_id"):
            assert value["request_id"] not in mock
            mock[value["request_id"]] = value
        else:
            unkeyed_mock += 1
    accesses = {}
    non_json_gateway_lines = 0
    if independent["arm"] != "D":
        for raw in lines(batch / "run/runtime/logs/gateway-business.log.gz"):
            if not raw.lstrip().startswith("{"):
                non_json_gateway_lines += 1
                continue
            value = json.loads(raw)
            if value.get("msg") == "request":
                assert value["request_id"] not in accesses
                accesses[value["request_id"]] = value
    joined = []
    for index, client in sorted(clients.items()):
        units = int(client["completion_tokens"])
        row = dict(trace_index=index, kind=client["kind"], units=units, output_tier=output_tier(units),
                   ttft_ms=int(client["first_content_elapsed_ns"]) / 1e6,
                   new_window_ms=(int(client["last_content_elapsed_ns"]) - int(client["first_content_elapsed_ns"])) / 1e6 / (units - 1),
                   request_write_ms=int(client["request_written_elapsed_ns"]) / 1e6,
                   body_sha256=raws[index]["body_sha256"], cache=client["cache_status"],
                   diagnostic=raws[index]["diagnostic"])
        request_id = client["request_id"]
        if request_id:
            access = accesses[request_id]
            row["gateway_dispatch_ms"] = access.get("gateway_dispatch_started_elapsed_ms")
            row["semantic_query_ms"] = access.get("semantic_query_ms")
            row["queue_wait_ms"] = access.get("queue_wait_ms")
            row["queue_reject"] = access.get("queue_reject")
            if isinstance(access.get("first_visible_ttft_ns"), int):
                row["client_minus_gateway_visible_span_ms"] = row["ttft_ms"] - access["first_visible_ttft_ns"] / 1e6
            if request_id in mock:
                backend = mock[request_id]
                assert backend["status"] == "completed" and backend["output_work_units"] == units
                assert abs(row["diagnostic"]["decode_wall_ms"] - backend["decode_wall_ms"]) < 1e-7
                row["mock"] = {key: backend[key] for key in ("queue_rule_ms", "queue_wall_ms", "prefill_rule_ms", "prefill_wall_ms", "first_content_elapsed_ms", "decode_wall_ms", "decode_sleep_sum_ms")}
                if isinstance(access.get("first_visible_ttft_ns"), int):
                    row["gateway_minus_mock_visible_span_ms"] = access["first_visible_ttft_ns"] / 1e6 - backend["first_content_elapsed_ms"]
        joined.append(row)
    assert len(joined) == 720 and len(raws) == 720
    start = min(epoch(c["scheduled_at"]) for c in clients.values())
    memory, working_sets, cpu, rss_peaks = [], [], defaultdict(list), defaultdict(list)
    sample_complete, sample_incomplete = 0, 0
    for raw in lines(batch / "run/samples.jsonl"):
        sample = json.loads(raw)
        if sample.get("logical_bytes") is None:
            sample_incomplete += 1
        else:
            sample_complete += 1
        resources = sample.get("resources", {})
        available = resources.get("host_available_physical_bytes")
        if available is not None:
            memory.append(available)
        live = [p for p in resources.get("processes", []) if p.get("alive")]
        if live and all(p.get("working_set_bytes") is not None for p in live):
            working_sets.append(sum(p["working_set_bytes"] for p in live))
        for p in resources.get("processes", []):
            if p.get("peak_working_set_bytes") is not None:
                rss_peaks[p["label"]].append(p["peak_working_set_bytes"])
            if p.get("cpu_percent_one_core") is not None:
                cpu[p["label"]].append(p["cpu_percent_one_core"])
    metrics = defaultdict(list)
    obs_file = batch / "run/runtime-observation/runtime-samples.jsonl"
    observer_lines = 0
    for raw in lines(obs_file):
        value = json.loads(raw)
        observer_lines += 1
        wall = value["host_processes"]["sample_unix_ns"] / 1e9
        if not start <= wall < start + 60:
            continue
        for request in value["requests"]:
            assert request["status"] == 200 and request["error"] is None
            if request["endpoint"] == "mock_metrics":
                for metric, label in (("vllm:num_requests_running", "mock_running_including_waiting"),
                                      ("vllm:num_requests_waiting", "mock_waiting")):
                    v = get_metric(request["response"], metric)
                    if v is not None:
                        metrics[label].append(v)
            else:
                v = get_metric(request["response"], "routecache_queue_depth")
                if v is not None:
                    metrics["gateway_queue_depth"].append(v)
    inventory_paths = sorted((batch / "run/inventory").glob("*-final.json"))
    assert len(inventory_paths) == 1
    inventory_path = inventory_paths[0]
    inventory_meta = load(inventory_path)
    if inventory_meta.get("base_path"):
        stamp(inventory_path.parent / inventory_meta["base_path"])
    inventory = SD.read_inventory(inventory_path)
    assert not inventory["scan_errors"] and inventory["logical_bytes"] is not None
    components = defaultdict(lambda:dict(files=0, logical_bytes=0, allocated_bytes=0, allocated_unknown=0))
    def component(path):
        if "runtime/qdrant-storage/" in path: return "native_database"
        if "runtime-observation/" in path: return "host_and_public_metrics_observation"
        if "native-capture/" in path: return "native_source_capture"
        if "responses.jsonl.gz.index.jsonl" in path: return "response_evidence_index"
        if path.endswith("responses.jsonl.gz"): return "complete_raw_response_gzip"
        if "runtime/logs/gateway" in path: return "gateway_access_log"
        if "runtime/logs/mock.log" in path: return "mock_stage_log"
        if "runtime/logs/" in path: return "other_service_logs"
        if path.endswith("requests.csv"): return "client_CSV"
        if path.endswith("samples.jsonl"): return "client_and_resource_live_metadata"
        if "/source-audit/" in path or "source-ledger" in path: return "source_audit"
        if "/input/" in "/"+path or path.endswith("trace.jsonl"): return "frozen_inputs_and_trace_copies"
        return "other_metadata"
    for item in inventory["files"]:
        value = components[component(item["path"])]
        value["files"] += 1
        value["logical_bytes"] += item["logical_bytes"]
        if item["allocated_bytes"] is None:
            value["allocated_unknown"] += 1
        else:
            value["allocated_bytes"] += item["allocated_bytes"]
        path = batch / item["path"]
        if path.suffix == ".gz" and str(path.relative_to(root)) not in decoded_gzip:
            assert path.stat().st_size == item["logical_bytes"]
            digest, size = hashlib.sha256(), 0
            with gzip.open(stamp(path), "rb") as source:
                for block in iter(lambda: source.read(65536), b""):
                    digest.update(block); size += len(block)
            decoded_gzip[str(path.relative_to(root))] = dict(bytes=size, sha256=digest.hexdigest(), lines=None)
    groups[name] = dict(arm=independent["arm"], clients=clients, joined=joined,
                       public=dict(complete_formal=720, preregistered_NEW=360, failures=0,
                          source_audit_valid=independent["source_ledger"]["valid"],
                          joined_physical_formal=len([r for r in joined if "mock" in r]),
                          non_json_gateway_log_lines=non_json_gateway_lines,
                          direct_unkeyed_physical_logs=unkeyed_mock,
                          ttft_ms=quantile([r["ttft_ms"] for r in joined]),
                          new_window_ms=quantile([r["new_window_ms"] for r in joined if r["kind"] == "novel"]),
                          actual_units=dict(Counter(r["units"] for r in joined)),
                          actual_length_strata={tier:dict(n=sum(r["output_tier"] == tier for r in joined),
                               NEW_n=sum(r["output_tier"] == tier and r["kind"] == "novel" for r in joined))
                               for tier in ("20-40", "41-60", "61-80")},
                          metrics={key:quantile(value) for key,value in metrics.items()},
                          resources=receipt["resources"], min_available_bytes=min(memory),
                          max_simultaneous_live_working_set_bytes=max(working_sets),
                          OS_peak_working_set_by_label={key:max(values) for key,values in rss_peaks.items()},
                          cpu_percent_one_core_by_label={key:quantile(values) for key,values in cpu.items()},
                          samples_complete=sample_complete, samples_incomplete=sample_incomplete,
                          observer=dict(bytes=obs_file.stat().st_size, samples=observer_lines,
                               average_bytes_per_sample=obs_file.stat().st_size / observer_lines),
                          final_inventory=dict(logical_bytes=inventory["logical_bytes"], allocated_bytes=inventory["allocated_bytes"], components=dict(components))))

g, d, o = (groups[k] for k in ("b-g-12", "b-d-12", "b-o-12"))
g_by = {r["trace_index"]:r for r in g["joined"]}
d_by = {r["trace_index"]:r for r in d["joined"]}
o_by = {r["trace_index"]:r for r in o["joined"]}
assert all(g_by[k]["body_sha256"] == d_by[k]["body_sha256"] == o_by[k]["body_sha256"] for k in g_by)
def stage_summary(rows):
    result = dict(n=len(rows), queue_wait_field_present=sum(r.get("queue_wait_ms") is not None for r in rows),
                  semantic_query_field_present=sum(r.get("semantic_query_ms") is not None for r in rows))
    for key in ("request_write_ms", "gateway_dispatch_ms", "semantic_query_ms", "queue_wait_ms", "client_minus_gateway_visible_span_ms", "gateway_minus_mock_visible_span_ms"):
        result[key] = quantile([r.get(key) for r in rows])
    for key in ("queue_rule_ms", "queue_wall_ms", "prefill_rule_ms", "prefill_wall_ms", "first_content_elapsed_ms", "decode_wall_ms", "decode_sleep_sum_ms"):
        result["mock_" + key] = quantile([r.get("mock", {}).get(key) for r in rows])
    return result

resources = {}
for name in groups:
    value = groups[name]["public"]
    resources[name] = dict(observed=value["resources"], observer=value["observer"],
       min_available_bytes=value["min_available_bytes"],
       max_simultaneous_live_working_set_bytes=value["max_simultaneous_live_working_set_bytes"],
       conditional_12rps600s_10x_historical_peak_plus_original_reserves_bytes=
            10 * max(value["resources"].values()) + 112 * 1048576 + 64 * 1048576,
       conditional_observer_600s_cap_bytes=math.ceil(value["observer"]["average_bytes_per_sample"] * 660 * 1.5 + 1048576),
       not_strict_growth_bound=True)
g_reference_forecasts = {}
for rps in (12, 18):
    multiplier = max(10, (rps * 600 + 68) / 788)
    historical = max(g["public"]["resources"].values())
    projected_pre_audit = math.ceil(historical * multiplier * 1.5)
    total = projected_pre_audit + 112 * 1048576 + 64 * 1048576
    g_reference_forecasts[str(rps)] = dict(seconds=600, formal_requests=rps*600, all_business=rps*600+68,
       request_time_multiplier=multiplier, safety_factor=1.5,
       historical_pre_audit_peak_bytes=historical,
       projected_pre_audit_bytes=projected_pre_audit,
       original_audit_reserve_bytes=112*1048576, original_finish_reserve_bytes=64*1048576,
       projected_with_audit_and_finish_bytes=total, headroom_below_768MiB_bytes=768*1048576-total,
       observed_runner_OS_peak_RSS_bytes=g["public"]["OS_peak_working_set_by_label"]["runner"],
       deliberately_conservative_runner_RSS_scaling_bytes=math.ceil(g["public"]["OS_peak_working_set_by_label"]["runner"]*multiplier*1.5),
       predicted_source_and_resource_audit_still_required=True, admission_authorized=False,
       estimate_scope="Conditional forecast, not strict peak proof. Actual fixed components also scaled; no records deleted or observer/source gate relaxed.")
report = dict(schema="extreme_load_B_full_range_bottleneck_readiness_v1", created_unix_ns=time.time_ns(),
 prior_scope="Closed old-protocol 60s mixed exploratory cells only, not three formal rounds or full-range acceptance.",
 cohorts={key:value["public"] for key,value in groups.items()},
 matched_D_G_input_identity=dict(formal_rows=720, same_request_body_hashes=720,
    matched_actual_units=sum(g_by[k]["units"] == d_by[k]["units"] for k in g_by),
    paired_G_minus_D_ttft_ms=quantile([g_by[k]["ttft_ms"] - d_by[k]["ttft_ms"] for k in g_by]),
    scope="Paired input/actual-unit observations in serial windows; temporal drift remains, not pure Gateway causal cost or a theoretical lower bound."),
 same_request_G_physical=stage_summary(g["joined"]),
 same_request_O_NEW_physical=stage_summary([r for r in o["joined"] if r["kind"] == "novel"]),
 same_request_O_repeat_physical=stage_summary([r for r in o["joined"] if r["kind"] != "novel" and "mock" in r]),
 O_hit_applicability=dict(formal_HIT=sum(r["cache"] == "HIT" for r in o["joined"]),
                        new_HIT=sum(r["kind"] == "novel" and r["cache"] == "HIT" for r in o["joined"]),
                        no_generation_metric_for_hits=True),
 exploratory_GO_effects=dict(ttft_reduction_percent=100*(1-o["public"]["ttft_ms"]["p99"]/g["public"]["ttft_ms"]["p99"]),
                           NEW_window_reduction_percent=100*(1-o["public"]["new_window_ms"]["p99"]/g["public"]["new_window_ms"]["p99"]),
                           both_50_30_targets_supported=False, formal_qualification=False),
 bottleneck_evidence=dict(at_12rps="Generator arrivals and complete successes passed the original independent short screen. Mock physical queue and Gateway queue fields are measured separately. No obvious transport/write bottleneck is established by this short low-load sample.",
  candidate_avoidable_cost="O NEW per-request semantic_query and Gateway dispatch timings quantify existing synchronous semantic work before ordinary Mock generation. Optimization opportunity requires evidence-directed code ownership; no production change is proposed from percentile subtraction.",
  conditional_backend_constraint="For these exact observed physical requests, Mock reported prefill_rule_ms120, applied before content. If a future all-MISS/low-load cell keeps this no-prefix-hit rule and must generate every response, removing only Gateway work cannot remove that imposed Mock wait. This conditional per-request constraint is not a proved universal lower bound for all future workloads or optimized policies.",
  prohibited_conclusions=["G/D P99 differences are not additive module attribution.","No claim that every future all-MISS cell is mathematically impossible.","Observed mixed/HIT benefits do not demonstrate 0% hit, cold-cache, low-end or every output-stratum targets.","Mock work units are not real model tokens."]),
 workload_readiness=dict(current_scenarios=["mixed","miss","hot"],
  output_length="All frozen requests have max_tokens512 and empty length_tier. Mock draws20-80 units from a global seeded PRNG; its contract explicitly disclaims per-request equal-length matching. No tool currently assigns an independently preselected short/medium/long actual-output length to every identity.",
  permissible_new_analysis="Freeze actual-output bins20-40/41-60/61-80 before measurement, retain unknown-length failures and all planned counts, report strata honestly. Current strata are exploratory; not retroactive formal cells. Input-length bins and routing output_class=long do not establish actual-output length bins.",
  cold_cache="Fresh process/empty native collection at batch start is established, but4 source and64 warmup requests execute before formal; formal is not globally cold. Unique NEW keys do not prove empty semantic/prefix state.",
  dynamic_cache="Current generator has no cold-to-warm, eviction, TTL-expiry or registered dynamic state schedule. Any such scenario needs a new frozen trace/category/phase plan and full chronological origin audit; no shared service reset.",
  all_HIT="Current hot scenario intentionally reuses4 exact source prompts. Existing source auditor explicitly marks exact-cache/MERGED provenance unsupported. NEW generation is absent at a true all-HIT point and its P99 is not applicable, never zero.",
  references=["docs/interfaces/mock-backend.md:75-103","tests/l3-acceptance/extreme_load_workload.py","pd31/c/build_formal_data.py"]),
 resources=resources,
 G_reference_600s_forecasts=g_reference_forecasts,
 final_closed_inventory_note="Component totals are the original final monitor snapshots, not an atomic present-time tree or an upper bound; central independent-review files and later metadata are additional costs.",
 gzip_decoded_byte_and_hash_accounting=decoded_gzip,
 resource_cautions=["The10x value is a conservative request/time scaling scenario from60s, not a certified peak bound or authorization. Preserve actual new600s monitor and complete audit headroom.","G600 has no native semantic evidence growth; do not transfer O capture/RSS growth to G.","Observer size increases with host-process list, Prometheus cardinality and counter representations. Freeze new per-cell cap from actual byte rates; do not drop samples.","Do not sum peak RSS values from unrelated timestamps as an observed simultaneous peak.","Old1GiB hard/768MiB early/112MiB audit/64MiB finish remain unchanged; any new group policy needs its own approval/evidence."],
 changed_production_files=[], changed_frozen_tools=[], business_requests_by_B=0, service_starts_by_B=0,
 inputs=inputs)
with out_path.open("x", encoding="utf-8") as output:
    json.dump(report, output, ensure_ascii=True, indent=2)
    output.write("\n")
print(json.dumps(dict(report=str(out_path), bytes=out_path.stat().st_size,
                     sha256=hashlib.sha256(out_path.read_bytes()).hexdigest(),
                     G_reference_600s_forecasts=g_reference_forecasts), ensure_ascii=True))
