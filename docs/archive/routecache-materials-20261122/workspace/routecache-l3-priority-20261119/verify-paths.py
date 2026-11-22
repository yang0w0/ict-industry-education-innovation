"""Exercise the archived r3 point-lookup path over local HTTP and Qdrant."""

import argparse
import collections
import importlib.util
import json
import os
import re
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parent / "routecache-d52-latency-loop-20261118"
MOCK = ARCHIVE / "results/c64-planning-point-r3-mock"
spec = importlib.util.spec_from_file_location("mock_ab", MOCK / "mock_ab.py")
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)

BAKED_GATEWAY = "033c0e7d4910a6e10ef36a1dc41bcc7f37c8f0a69ab43a5dff6c523a771ad5ba"
DELAYS = {"origin_first_chunk_ms": 28, "origin_finish_ms": 190, "embedding_ms": 8, "rerank_ms": 12}
bench.DELAYS.update(DELAYS)


def request_sets():
    for name, expected in (("main.jsonl", bench.INPUT_HASH), ("main.labels.jsonl", bench.LABELS_HASH),
                           ("seed.jsonl", "38913d4b710b9eb94e796955801483846268ec959a785fc016243f4fb7b0a782"),
                           ("seed.labels.jsonl", "1e7f417a18d44d4d3daaf9c0c115c1785f2202b7de2adb985e02d61a3ff1480e")):
        if bench.digest(bench.INPUTS / name) != expected:
            raise ValueError(f"invalid frozen input {name}")
    seeds = bench.load_inputs("seed", 64)
    prompts = bench.load_inputs("main", 1000)
    by_intent = collections.defaultdict(list)
    for row in prompts:
        if row[1]["kind"] == "semantic":
            by_intent[row[1]["intent_id"]].append(row)
    paired, single, tested = seeds[:6], seeds[6:9], seeds[9:13]
    primes = [first for seed in paired for first in (seed, by_intent[seed[1]["intent_id"]][0])] + single
    rewritten = lambda source, index: [by_intent[seed[1]["intent_id"]][index] for seed in source]
    recovery = seeds[15:21]
    recovery_seeds = [first for seed in recovery for first in (seed, by_intent[seed[1]["intent_id"]][0])]
    return {
        "warmup": seeds[60:64],
        "empty_fence": tested,
        "primes": primes,
        "two_sources": rewritten(paired, 1),
        "after_refresh": rewritten(paired, 2),
        "recovery_seeds": recovery_seeds,
        "recovered_sources": rewritten(recovery, 1),
        "one_source": rewritten(single, 0),
        "new_miss": [row for row in prompts if row[1]["kind"] == "new"][:8],
    }


def arm(directory, enabled, groups, refresh_ms, probe_refresh=False, *, gateway=None, extra_flags=None):
    directory.mkdir()
    qdrant_port, grpc_port, gateway_port = bench.port(), bench.port(), bench.port()
    services = [bench.ModelServer() for _ in range(5)]
    for service in services:
        threading.Thread(target=service.serve_forever, daemon=True).start()
    try:
        loopback = {28093: gateway_port, 6333: qdrant_port,
                    18191: services[-1].server_port, 18193: services[-1].server_port}
        loopback.update({19011+i: service.server_port for i, service in enumerate(services[:4])})
        config = re.sub(r"127\.0\.0\.1:(\d+)", lambda m: f"127.0.0.1:{loopback[int(m[1])]}",
                        bench.CONFIG.read_text("utf-8"))
        config, collections_replaced = re.subn(r"(?m)^(      collection:)\s+[^\n]+", rf"\1 {bench.COLLECTION}", config)
        config, refresh_replaced = re.subn(r"(?m)^(      index_refresh_ms:) \d+",
                                            rf"\1 {refresh_ms}", config)
        if collections_replaced != 1 or refresh_replaced != 1:
            raise RuntimeError("unexpected archived config shape")
        config_path = directory / "gateway.yaml"
        config_path.write_text(config, encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("ROUTECACHE_", "QDRANT__"))}
        db_env = env | {"QDRANT__SERVICE__HOST": "127.0.0.1", "QDRANT__SERVICE__HTTP_PORT": str(qdrant_port),
                        "QDRANT__SERVICE__GRPC_PORT": str(grpc_port), "QDRANT__STORAGE__STORAGE_PATH": str(directory / "storage"),
                        "QDRANT__TELEMETRY_DISABLED": "true"}
        gw_env = env | {"ROUTECACHE_PLANNING_POLICY_SHA256": bench.POLICY,
                        "ROUTECACHE_PLANNING_POINT_LOOKUP": str(int(enabled)),
                        "ROUTECACHE_PLANNING_DEFER_RERANK": "1", "ROUTECACHE_RERANK_NO_SPECULATION": "0"}
        if extra_flags:
            gw_env.update(extra_flags)
        gateway_log = directory / "gateway.log"

        def stats():
            return bench.read_http(gateway_port, "/debug/cache")["semantic_l3"]

        def serve(name, concurrency):
            calls = tuple(service.calls.copy() for service in services)
            before = stats()
            if name == "new_miss":
                rows, duration, last = [], 0, before
                for i, request in enumerate(groups[name]):
                    observed, peak, elapsed = bench.fire(gateway_port, [request], concurrency, name)
                    current = stats()
                    row = observed[0]
                    row["index"] = i
                    row["definite_local_miss"] = current["stage"]["stage1_definite_miss"] - last["stage"]["stage1_definite_miss"] == 1
                    row["lookup_rpc"] = {k:v-last["rpc"]["lookup"][k] for k,v in current["rpc"]["lookup"].items()}
                    if row["definite_local_miss"] and any(row["lookup_rpc"].values()):
                        raise RuntimeError("definite MISS started a foreground RPC")
                    rows.append(row)
                    duration += elapsed
                    last = current
            else:
                rows, peak, duration = bench.fire(gateway_port, groups[name], concurrency, name)
            after = stats()
            bench.lookup_rows(gateway_log, rows)
            bench.record_rows(directory / (name.replace("_", "-") + ".jsonl"), rows)
            if not all(bench.good(row) for row in rows):
                raise RuntimeError(f"{directory.name}/{name}: invalid response")
            if any(row["point_marker"] != row["verified_point"] for row in rows):
                raise RuntimeError(f"{directory.name}/{name}: unbound point marker")
            rpc = {k: v-before["rpc"]["lookup"][k] for k,v in after["rpc"]["lookup"].items()}
            delta = list(service.calls - prev for service, prev in zip(services, calls, strict=True))
            return {
                "requests": len(rows), "gateway_l3_hits": sum(row["layer"] == "L3" for row in rows),
                "verified_points": sum(row["verified_point"] for row in rows),
                "source_order": [row["payload_sha256"] for row in rows],
                "stage1_definite_miss": after["stage"]["stage1_definite_miss"]-before["stage"]["stage1_definite_miss"],
                "reasons": dict(collections.Counter(row["semantic_reason"] for row in rows)),
                "foreground_rpc": rpc, "mock_embedding": delta[-1]["embedding"], "mock_rerank": delta[-1]["rerank"],
                "mock_origins": sum(item["origins"] for item in delta[:4]), "peak": peak, "elapsed_s": duration,
            }

        with bench.launch([bench.QDRANT], directory, directory / "qdrant.log", db_env) as db:
            bench.wait_for(lambda: bench.read_http(qdrant_port, "/"), db, "isolated Qdrant")
            if not bench.read_http(qdrant_port, f"/collections/{bench.COLLECTION}",
                                   {"vectors": {"size": 128, "distance": "Cosine"}})["result"]:
                raise RuntimeError("collection not created")
            with bench.launch([gateway or bench.GATEWAY, "-config", config_path], directory, gateway_log, gw_env) as gw:
                bench.wait_for(lambda: stats()["stage1_index"]["ready"], gw, "fresh empty Stage1 index")
                warmup = {}
                for service, (body, label) in zip(services[:4], groups["warmup"], strict=True):
                    rows, _, _ = bench.fire(service.server_port, [(body,label)], 1, "engine-warmup")
                    if not all(bench.good(row) for row in rows):
                        raise RuntimeError("engine prewarm failed")
                    warmup[label["payload_sha256"]] = rows[0]["status"]
                out = {"flag": enabled, "warmup": warmup, "config_sha256": bench.digest(config_path)}
                out["empty_fence"] = serve("empty_fence", 4)
                out["primes"] = serve("primes", len(groups["primes"]))
                expected = len(groups["empty_fence"]) + len(groups["primes"])
                bench.wait_for(lambda: stats()["stores"] == expected and stats()["stage1_index"]["entries"] == expected,
                               gw, "completed source writes and observed index entries")
                out["two_sources"] = serve("two_sources", 1)
                if probe_refresh:
                    preceding = stats()["rpc"]["background"]["vector_scroll"]

                    def refreshed():
                        now = stats()
                        return now["rpc"]["background"]["vector_scroll"] > preceding and (
                            now["stage1_index"]["ready"] and 0 <= now["stage1_index"]["age_ms"] <= 500)

                    bench.wait_for(refreshed, gw, "a completed Stage1 refresh",
                                   timeout=refresh_ms/1000+12)
                    out["after_refresh"] = serve("after_refresh", 1)
                    out["recovery_seeds"] = serve("recovery_seeds", len(groups["recovery_seeds"]))
                    expected += len(groups["recovery_seeds"])
                    bench.wait_for(lambda: stats()["stores"] == expected and stats()["stage1_index"]["entries"] == expected,
                                   gw, "fresh post-refresh source writes")
                    out["recovered_sources"] = serve("recovered_sources", 1)
                for name in ("one_source", "new_miss"):
                    out[name] = serve(name, 1)
                if sum(s.calls["fixture_errors"] for s in services):
                    raise RuntimeError("mock fixture error")
                return out
    finally:
        for service in services:
            service.shutdown()
            service.server_close()


def main():
    if bench.digest(bench.GATEWAY) != BAKED_GATEWAY:
        raise ValueError("archived r3 binary identity mismatch")
    groups = request_sets()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--index-refresh-ms", type=int, default=3000)
    parser.add_argument("--probe-refresh", action="store_true")
    options = parser.parse_args()
    if options.index_refresh_ms <= 0:
        parser.error("index refresh must be positive")
    out = options.out.resolve()
    out.mkdir()
    runs = {}
    for tag, on in (("off-first", False), ("on-second", True), ("on-first", True), ("off-second", False)):
        observed = arm(out / tag, on, groups, options.index_refresh_ms, options.probe_refresh)
        runs[tag] = observed
        print(tag, {n: {k: observed[n][k] for k in ("requests","verified_points","gateway_l3_hits","stage1_definite_miss","reasons")}
                    for n in ("empty_fence","two_sources","after_refresh","recovered_sources","one_source","new_miss")
                    if n in observed}, flush=True)
    for control, treatment in (("off-first", "on-second"), ("off-second", "on-first")):
        off, on = runs[control], runs[treatment]
        assert off["warmup"] == on["warmup"]
        expected_hits = len(groups["two_sources"])
        for name in ("empty_fence", "primes", "two_sources", "one_source", "new_miss"):
            assert off[name]["source_order"] == on[name]["source_order"]
        for observed in (off, on):
            empty = observed["empty_fence"]
            assert empty["requests"] == empty["stage1_definite_miss"] == empty["mock_origins"]
            assert sum(empty["foreground_rpc"].values()) == 0
            novel = observed["new_miss"]
            assert novel["requests"] == novel["mock_origins"] and novel["stage1_definite_miss"] > 0
            assert observed["primes"]["gateway_l3_hits"] == 0
            assert observed["one_source"]["verified_points"] == 0
            assert observed["new_miss"]["gateway_l3_hits"] == 0
            assert observed["two_sources"]["gateway_l3_hits"] == expected_hits
        if options.probe_refresh:
            for name in ("after_refresh","recovery_seeds","recovered_sources"):
                assert off[name]["source_order"] == on[name]["source_order"]
            for observed in (off,on):
                assert observed["after_refresh"]["gateway_l3_hits"] == expected_hits
                assert observed["after_refresh"]["verified_points"] == 0
                assert observed["recovery_seeds"]["gateway_l3_hits"] == 0
                assert observed["recovered_sources"]["gateway_l3_hits"] == expected_hits
            assert off["recovered_sources"]["verified_points"] == 0
            recovered = on["recovered_sources"]
            assert recovered["verified_points"] == expected_hits and recovered["mock_origins"] == 0
            assert recovered["foreground_rpc"]["vector_other"] == 2 * expected_hits
            assert all(recovered["foreground_rpc"][k] == 0 for k in ("embedding","vector_search","rerank"))
        actual = on["two_sources"]
        assert off["two_sources"]["verified_points"] == 0
        assert actual["verified_points"] == expected_hits and actual["mock_origins"] == 0
        assert actual["foreground_rpc"]["vector_other"] == 2 * expected_hits
        assert all(actual["foreground_rpc"][k] == 0 for k in ("embedding","vector_search","rerank"))
    bench.write_json(out/"receipt.json", {
        "scope": "Windows recorded r3 binary, real isolated Qdrant, fixed deterministic HTTP model substitutes.",
        "same_ordered_preheat": True, "pair_order": ["off/on", "on/off"], "archived_gateway_sha256": BAKED_GATEWAY,
        "mock_delays_ms": DELAYS, "stage1_index_refresh_ms": options.index_refresh_ms,
        "observed_refresh_in_every_arm": options.probe_refresh, "runs": runs,
    })


if __name__ == "__main__":
    main()
