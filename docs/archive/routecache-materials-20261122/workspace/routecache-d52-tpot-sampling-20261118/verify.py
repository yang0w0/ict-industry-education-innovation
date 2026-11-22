"""Verify and join the D52 JSON receipts without contacting the instance."""

from bisect import bisect_right
from collections import Counter
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
import math
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
NODES = ("qwen-gpu1-a", "qwen-gpu1-b")


def read(name):
    return json.loads((HERE / name).read_bytes())


def digest(name):
    return sha256((HERE / name).read_bytes()).hexdigest()


def verify_seal():
    seal = HERE / "SHA256SUMS"
    if seal.is_file():
        for line in seal.read_text(encoding="utf-8").splitlines():
            expected, name = line.split("  ", 1)
            assert Path(name).name == name and digest(name) == expected, name


def derived(name, text):
    target = HERE / name
    data = text.encode("utf-8")
    if (HERE / "SHA256SUMS").is_file():
        assert target.read_bytes() == data, name
    else:
        target.write_bytes(data)


def export_jsonl(name, rows):
    derived(name, "".join(json.dumps(r, separators=(",", ":"), allow_nan=False) + "\n" for r in rows))


def raw_value(counter, integral=False):
    if counter["series"] != 1 or len(counter["tokens"] or ()) != 1:
        return None
    try:
        value = Decimal(counter["tokens"][0])
    except InvalidOperation:
        return None
    if not value.is_finite() or value < 0:
        return None
    if integral and value != value.to_integral_value():
        return None
    return value


def inspect_scrapes(trace):
    assert trace["version"] == 1 and trace["interval_ms"] > 0 and set(trace["nodes"]) == set(NODES)
    assert trace["start_ns"] < trace["end_ns"]
    pairs, capture = {}, {}
    for node, record in trace["nodes"].items():
        rows = record["rows"]
        seqs = [r["seq"] for r in rows]
        assert len(rows) <= trace["limit_per_node"] and seqs == sorted(set(seqs))
        lost = record["started"] - record["dropped_at_limit"] - len(rows)
        assert lost >= 0 and all(1 <= s <= record["started"] for s in seqs)
        previous = None
        expected_after = None
        gaps_ms = []
        for i, row in enumerate(rows):
            t = row["registry"]
            assert t["seq"] == row["seq"] and trace["start_ns"] <= row["start_ns"] <= t["at_ns"] <= row["end_ns"] <= trace["end_ns"]
            assert t["applied"] == (row["outcome"] == "ok")
            if row["body_ns"]:
                assert row["start_ns"] <= row["headers_ns"] <= row["body_ns"] <= t["at_ns"]
            if i:
                assert rows[i-1]["end_ns"] <= row["start_ns"]
                gaps_ms.append((row["start_ns"]-rows[i-1]["start_ns"]) / 1e6)
            a, b = t["before"], t["after"]
            drift = expected_after is not None and expected_after != a and i and row["seq"] == seqs[i-1]+1
            expected_after = b
            raw_sum, raw_count = raw_value(row["raw_sum"]), raw_value(row["raw_count"], integral=True)
            raw_valid = raw_sum is not None and raw_count is not None
            parsed = row["parsed_sum_valid"] and row["parsed_count_valid"]
            assert row["parsed_sum_valid"] == (row["parsed_sum_s"] is not None)
            assert row["parsed_count_valid"] == (row["parsed_count"] is not None)
            parsed_matches_raw = raw_valid and parsed and float(raw_sum) == row["parsed_sum_s"] and int(raw_count) == row["parsed_count"]
            raw_delta = None
            if raw_valid:
                if previous:
                    seq, old_sum, old_count = previous
                    raw_delta = {"previous_seq": seq, "gap": row["seq"]-seq-1,
                                 "sum_s": str(raw_sum-old_sum), "count": int(raw_count-old_count)}
                previous = row["seq"], raw_sum, raw_count
            raw_reset = bool(raw_delta and (Decimal(raw_delta["sum_s"]) < 0 or raw_delta["count"] < 0))
            positive = bool(raw_delta and raw_delta["count"] > 0 and Decimal(raw_delta["sum_s"]) > 0)
            if a["baseline"] and b["baseline"]:
                assert t["delta_count"] == b["count"]-a["count"]
                assert math.isclose(t["delta_sum_s"], b["sum_s"]-a["sum_s"], rel_tol=1e-10, abs_tol=1e-12)
            elif t["delta_count"] is not None or t["delta_sum_s"] is not None:
                drift = True
            if t["sample_written"]:
                assert b["sample_at_ns"] == t["at_ns"] and b["sample_inflight"] == t["inflight"]
                assert b["valid"] and t["delta_count"] == b["sample_count"] > 0
                assert math.isclose(b["sample_ms"], t["delta_sum_s"]*1000/t["delta_count"], rel_tol=1e-10)
            registry_expected_write = (t["applied"] and parsed and a["baseline"] and
                                       row["parsed_count"] > a["count"] and row["parsed_sum_s"] > a["sum_s"])
            if registry_expected_write != t["sample_written"] or (t["applied"] and parsed and (
                    not b["baseline"] or (b["sum_s"], b["count"]) != (row["parsed_sum_s"], row["parsed_count"]))):
                drift = True
            row.update(node=node, raw_pair_valid=raw_valid, parsed_matches_raw=bool(parsed_matches_raw),
                       raw_delta=raw_delta, raw_reset=raw_reset, raw_positive=positive, registry_divergence=bool(drift))
        pairs[node] = rows
        capture[node] = dict(started=record["started"], retained=len(rows), dropped_at_limit=record["dropped_at_limit"],
                             unaccounted=lost, max_start_gap_ms=max(gaps_ms, default=None),
                             gaps_over_1_5_periods=sum(g > trace["interval_ms"]*1.5 for g in gaps_ms))
    return pairs, capture


def qualifies(row, pick):
    if row is None:
        return dict(valid=False, samples=False, age=False, load=False, passed=False)
    valid = row["tpot_registry_valid"] and row["request_tpot_ms"] is not None and row["request_tpot_ms"] > 0
    samples = row["tpot_count"] >= pick["min_samples"]
    age = row["tpot_age_ms"] is not None and 0 <= row["tpot_age_ms"] <= pick["max_age_ms"]
    load = (row["tpot_sample_inflight"] is not None and
            abs(row["effective_inflight"]+1-row["tpot_sample_inflight"]) <= pick["max_inflight_delta"])
    result = dict(valid=valid, samples=samples, age=age, load=load, passed=valid and samples and age and load)
    assert result["passed"] == row["tpot_usable"]
    return result


def align(picks, pairs, completions, groups):
    by_seq = {n: {r["seq"]: r for r in rows} for n, rows in pairs.items()}
    received = {n: [r for r in rows if r["body_ns"]] for n, rows in pairs.items()}
    output = []
    for p in picks:
        at = p["decision_unix_ns"]
        node_rows = {row["node"]: row for row in p["rows"]}
        base, peer = p["original_joint_preference"], p["same_gpu_peer"]
        assert {n for n in groups if n != base and groups[n] == groups[base]} == {peer}
        guards = {n: qualifies(node_rows.get(n), p) for n in node_rows.keys() | {base, peer, *NODES}}
        a, b = node_rows.get(base), node_rows.get(peer)
        cost = bool(a and b and a["request_tpot_ms"] is not None and b["request_tpot_ms"] is not None and
                    a["request_tpot_ms"] > 0 and b["request_tpot_ms"] > 0 and
                    b["first_token_cost_ms"] <= a["first_token_cost_ms"] and b["request_tpot_ms"] <= a["request_tpot_ms"])
        busier = bool(a and b and b["effective_inflight"] > a["effective_inflight"])
        side = {}
        for n in NODES:
            row = node_rows.get(n)
            seen = next((r for r in reversed(received[n]) if r["body_ns"] <= at), None)
            seq = (row or {}).get("tpot_trace_seq")
            event = by_seq[n].get(seq)
            state = event["registry"]["after"] if event else None
            matches = None
            if row and state:
                matches = (row.get("tpot_at_ns", 0) == state["sample_at_ns"] and
                           row["tpot_registry_valid"] == state["valid"] and row["tpot_count"] == state["sample_count"])
                if state["sample_at_ns"]:
                    matches = matches and row["tpot_sample_inflight"] == state["sample_inflight"] and math.isclose(
                        row["request_tpot_ms"], state["sample_ms"], rel_tol=1e-10)
            lo = at-p["max_age_ms"]*1_000_000
            lookback = [r for r in received[n] if lo <= r["body_ns"] <= at]
            fins = completions[n]
            side[n] = dict(registry_seq=seq, registry_matches=matches,
                           registry_update_ns=event["registry"]["at_ns"] if event else None,
                           sample_at_ns=(row or {}).get("tpot_at_ns"),
                           last_raw_seq_as_of_decision=seen["seq"] if seen else None,
                           raw_reads_in_lookback=len(lookback), raw_positive_seqs=[r["seq"] for r in lookback if r["raw_positive"]],
                           raw_count_in_lookback=sum(r["raw_delta"]["count"] for r in lookback if r["raw_positive"]),
                           logged_200_miss_finishes=bisect_right(fins, at)-bisect_right(fins, lo-1),
                           gate=guards[n], sample_count=(row or {}).get("tpot_count"),
                           sample_age_ms=(row or {}).get("tpot_age_ms"), sample_inflight=(row or {}).get("tpot_sample_inflight"),
                           offered_inflight=row["effective_inflight"]+1 if row else None)
        output.append(dict(n=p["n"], seq=p["pick_seq"], decision_ns=at, request_id_sha256=p["request_id_sha256"],
                           base=base, peer=peer, admitted=p["admitted"], gpu1_pair={base, peer} == set(NODES),
                           dual_tpot_qualified=guards[base]["passed"] and guards[peer]["passed"],
                           dual_gpu1_tpot_qualified=all(guards[n]["passed"] for n in NODES),
                           same_gpu_cost_passed=cost, peer_busier=busier, cost_and_busier=cost and busier,
                           joint_reached=not p["probe"], guard=p["guard"], nodes=side))
    return output


def scrape_summary(rows, start, end):
    selected = [r for r in rows if start <= r["registry"]["at_ns"] <= end]
    raw = [r for r in rows if r["body_ns"] and start <= r["body_ns"] <= end]
    writes = [r for r in selected if r["registry"]["sample_written"]]
    positive = [r for r in raw if r["raw_positive"]]
    return dict(rounds=len(selected), raw_bodies=len(raw), raw_valid_pairs=sum(r["raw_pair_valid"] for r in raw),
                raw_positive_batches=len(positive), raw_positive_delta_samples=sum(r["raw_delta"]["count"] for r in positive),
                raw_positive_across_gap=sum(r["raw_delta"]["gap"] > 0 for r in positive),
                raw_resets=sum(r["raw_reset"] for r in raw), parsed_pair_mismatch=sum(r["raw_pair_valid"] and not r["parsed_matches_raw"] for r in raw),
                raw_seq_with_no_write=[r["seq"] for r in positive if not r["registry"]["sample_written"]],
                registry_writes=len(writes), registry_written_samples=sum(r["registry"]["delta_count"] for r in writes),
                registry_divergence=sum(r["registry_divergence"] for r in selected),
                outcomes=dict(Counter(r["outcome"] for r in selected)), reasons=dict(Counter(r["registry"]["reason"] for r in selected)))


def verify_inventory():
    before, start, active, after = (read(name) for name in ("before.json", "before-start.json", "after-window.json", "after.json"))
    assert before["ssh_identity"]["hostname"] == before["hostname"] and before["ssh_identity"]["uid"] == 0
    for state in (start, active, after):
        assert state["hostname"] == before["hostname"] and state["boot"] == before["boot"]
        assert state["hashes"] == before["hashes"] and state["current"]["sha256"] == before["current"]["sha256"]
        assert state["before_mps"]["sha256"] == before["before_mps"]["sha256"] and not state["current"]["mps_enabled"]
    for idle in (before, start, after):
        assert idle["performance_lock_busy"] is False and not idle["listeners"] and not idle["recognized_tasks"]
        assert idle["gpu_clients"] == {"exit": 0, "rows": []} and not any(r["owned_alive"] for r in idle["recorded"])
    assert active["performance_lock_busy"] and len(read("support-ready.json")["health"]) == 7
    assert all(read("support-ready.json")["health"].values())
    cleanup = read("cleanup.json")
    assert cleanup["supervisor_exit"] == 0 and cleanup["supervisor"]["stage"] == "STOPPED"
    assert cleanup["verified_idle"] and cleanup["inventory_matches"] and not any(p["alive"] for p in cleanup["support"]["processes"])
    ready = read("services-ready.json")
    assert ready["diagnostic_port"] == 28093 and ready["original_mode"] == "enforce" and not ready["actual_shared_map"]
    assert len(ready["engines"]) == 4 and all(e["slots"] == 32 and e["batch"] == 8192 and e["context"] == 32768 and
                                             e["args_match_prior_enforce"] for e in ready["engines"])
    assert sorted(Counter(ready["groups"].values()).values()) == [2, 2]
    gpu = {row.split(",")[0].strip(): row.split(",")[2].strip() for row in start["gpu"]["rows"]}
    assert all(e["uuid"] == gpu[e["ordinal"]] for e in ready["engines"]) and all(ready["groups"][n] == gpu["1"] for n in NODES)
    return ready


def main():
    verify_seal()
    transfer = read("transfer.json")
    assert all((HERE / n).stat().st_size == v["size"] and digest(n) == v["sha256"] for n, v in transfer.items())
    build = read("observer-build.json")
    assert build["local_picks_identical"] == 640 and build["local_trace_test_sha256"] == digest("local-validation.jsonl")
    assert build["binary_sha256"] == digest("gateway-opening-linux")
    tests = {r.get("Test") for r in map(json.loads, (HERE/"local-validation.jsonl").read_bytes().splitlines()) if r.get("Action") == "pass"}
    assert {"TestD52TPOTNaturalScrapeSequence", "TestD52TPOTBoundedTrace"} <= tests
    ready = verify_inventory()
    assert ready["binary_sha256"] == build["binary_sha256"] and read("task.json")["stage"] == "COMPLETE"
    phase, receipt = read("phase-times.json"), read("receipt.json")
    assert phase["gateway_exit_code"] == 0 and digest("opening-snapshots.jsonl") == receipt["sha256"]
    assert receipt["measurement"]["native_arguments_match_except_artifact_dir"] and receipt["native_complete"]["returncode"] == 0
    assert receipt["raw_records"] == receipt["native_metric_records"] == receipt["request_logs_matched"] == receipt["window"]["requests"]
    seed = read("seed-gates.json")
    assert [r["n"] for r in seed] == list(range(1, 65)) and all(r["gate_passed"] and r["http_status"] == 200 and r["done"] and r["oracle_ok"] and r["finish_stop"] for r in seed)
    assert receipt["seed"] == read("seed-proof.json") and receipt["seed"]["total"] == 64
    picks = list(map(json.loads, (HERE / "opening-snapshots.jsonl").read_bytes().splitlines()))
    assert [p["n"] for p in picks] == list(range(1, 65)) and len({p["request_id_sha256"] for p in picks}) == 64
    assert [p["pick_seq"] for p in picks] == sorted({p["pick_seq"] for p in picks})
    for p in picks:
        c = p["call"]
        assert c["committed"] and c["attempt"] == 0 and c["node"] == p["admitted"] and c["pick_seq"] == p["pick_seq"]
        assert p["decision_unix_ns"] <= c["dispatch_unix_ns"] and p["actual_joint_mode"] == "enforce" and not p["actual_has_gpu_map"]
        assert (p["min_samples"], p["max_age_ms"], p["max_inflight_delta"]) == (4, 5000, 4)
    assert receipt["admitted_counts"] == Counter(p["admitted"] for p in picks)
    assert receipt["confirmed_backend_headers"] == sum(p["client_backend"] == p["admitted"] for p in picks)
    quality = receipt["opening"]
    for k in ("transport_ok", "oracle_ok"):
        assert quality[k] == sum(p[k] is True for p in picks)
    assert quality["http200"] == sum(p["status"] == 200 for p in picks) and quality["done"] == sum(p["sse_done"] for p in picks)
    opportunities = [p["n"] for p in picks if p["shadow_preference"] != p["original_joint_preference"]]
    assert receipt["opportunity_positions"] == opportunities

    trace = read("natural-tpot.json")
    pairs, capture = inspect_scrapes(trace)
    finish_rows = read("origin-completions.json")["nodes"]
    fins = {n: [r["finish_ns"] for r in v] for n, v in finish_rows.items()}
    assert set(fins) == set(NODES) and all(v == sorted(v) for v in fins.values())
    aligned = align(picks, pairs, fins, ready["groups"])
    first, last = picks[0]["decision_unix_ns"], picks[-1]["decision_unix_ns"]
    wave_end = max(p["client_end_ns"] for p in picks)
    assert trace["start_ns"] < phase["seed_enter_ns"] < phase["seed_return_ns"] < first <= last < wave_end < trace["end_ns"]
    times = dict(first_decision_ns=first, last_decision_ns=last, first_wave_end_ns=wave_end)
    window_start = first-5_000_000_000
    node_summary = {}
    for n, rows in pairs.items():
        post = next((r for r in rows if r["start_ns"] >= wave_end and r["body_ns"]), None)
        assert rows and rows[0]["start_ns"] < phase["seed_return_ns"]
        node_summary[n] = dict(capture=capture[n], full=scrape_summary(rows, trace["start_ns"], trace["end_ns"]),
            to_first_decision=scrape_summary(rows, trace["start_ns"], first),
            five_second_lookback=scrape_summary(rows, window_start, last),
            after_admissions=scrape_summary(rows, last+1, post["end_ns"] if post else wave_end),
            first_wave_last_scrape_seq=post["seq"] if post else None,
            logged_200_miss_finishes_in_lookback=bisect_right(fins[n], last)-bisect_right(fins[n], window_start-1),
            last_logged_miss_finish_before_first=next((ns for ns in reversed(fins[n]) if ns <= first), None),
            first_logged_wave_finish=next((r["finish_ns"] for r in finish_rows[n] if r["first_wave_n"] is not None), None))
    targets = [r for r in aligned if r["gpu1_pair"]]
    summary = dict(times=times, metrics_interval_ms=trace["interval_ms"], decision_count=len(aligned),
        natural_nodes=node_summary, dual_tpot_qualified=[r["n"] for r in aligned if r["dual_tpot_qualified"]],
        all_decisions_dual_gpu1_tpot_qualified=[r["n"] for r in aligned if r["dual_gpu1_tpot_qualified"]],
        gpu1_actual_pair_count=len(targets), gpu1_actual_pair_qualified=[r["n"] for r in targets if r["dual_tpot_qualified"]],
        same_gpu_cost_passed=[r["n"] for r in aligned if r["same_gpu_cost_passed"]],
        cost_and_busier=[dict(n=r["n"], base=r["base"], peer=r["peer"], qualified=r["dual_tpot_qualified"],
                              gpu1_pair=r["gpu1_pair"]) for r in aligned if r["cost_and_busier"]],
        snapshot_links={n: dict(matched=sum(r["nodes"][n]["registry_matches"] is True for r in aligned),
                                disputed=sum(r["nodes"][n]["registry_matches"] is False for r in aligned),
                                missing=sum(r["nodes"][n]["registry_matches"] is None for r in aligned)) for n in NODES},
        opportunities=opportunities, admitted=receipt["admitted_counts"], first_wave=quality, entire_window=receipt["window"],
        release_verified=True, remote_hashes_verified=len(transfer))
    export_jsonl("scrape-deltas.jsonl", (r for n in NODES for r in pairs[n]))
    export_jsonl("decision-alignment.jsonl", aligned)
    derived("analysis.json", json.dumps(summary, indent=2))
    print(json.dumps({k: summary[k] for k in ("decision_count", "dual_tpot_qualified", "gpu1_actual_pair_count",
          "cost_and_busier", "snapshot_links", "opportunities", "release_verified", "remote_hashes_verified")}))


if __name__ == "__main__":
    if len(sys.argv) != 1:
        raise SystemExit("usage: python -B verify.py")
    main()
