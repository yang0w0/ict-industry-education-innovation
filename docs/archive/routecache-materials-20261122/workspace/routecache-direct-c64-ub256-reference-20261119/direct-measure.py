"""One direct C64 window against the sealed ub256 gateway window."""
import argparse
from collections import Counter
import importlib.util
import json
from pathlib import Path
import sys
import tarfile

import analyze_requests as req


GATEWAY_SHA = "9cf99c2afcf2d85a6dfd1f354a359aa7dbf0d8ab34b1ed28a720f9de26cf2a93"
LIMIT = 64


def validate_command(direct, gateway, urls, workload_sha, base):
    def split(argv):
        skip = {"--url", "--artifact-dir", "--input-file"}
        fixed, targets = [], []
        index = 1
        while index < len(argv):
            option = argv[index]
            if option in skip:
                if option == "--url":
                    targets.append(argv[index + 1])
                if option == "--input-file":
                    assert base.digest(Path(argv[index + 1])) == workload_sha
                index += 2
            else:
                fixed.append(option)
                index += 1
        return fixed, targets

    direct_fixed, direct_urls = split(direct)
    gateway_fixed, gateway_urls = split(gateway)
    assert direct_urls == urls and gateway_urls == ["http://127.0.0.1:19490"]
    assert direct_fixed == gateway_fixed
    assert Path(direct[0]).resolve(strict=True) == Path(gateway[0]).resolve(strict=True)


def stage(reference, out):
    for name in ("seeds.json", "workload.jsonl", "labels.jsonl", "gateway.json"):
        (out/name).symlink_to(reference/"data"/name)
    for name in (".aiperf", "hf-cache"):
        (out/name).symlink_to(reference/"b2048"/name, target_is_directory=True)
    (out/"batch-mode").write_text("off\n")
    (out/"concurrency").write_text(f"{LIMIT}\n")
    runner_file = out/"run.py"
    runner_file.write_bytes((Path(__file__).parent/"run.py").read_bytes())
    spec = importlib.util.spec_from_file_location("direct_run",runner_file)
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    return runner


def replay_seed_warmup(runner, gateway, out, count):
    g = gateway/"ub256/G"
    requests = []
    with (g/"gateway.log").open(encoding="utf-8") as log:
        for line in log:
            if '"msg":"request"' not in line:
                continue
            item = json.loads(line)
            if item.get("path") == "/v1/chat/completions":
                requests.append(item)
    assert len(requests) == count + len(runner.seeds)
    receipts = []
    original = req.load(g/"seeds.json")
    assert len(original) == len(runner.seeds) == 4
    for seed, cached, intercepted in zip(runner.seeds, original, requests[:4], strict=True):
        assert intercepted["cache_status"] == "MISS" and seed["intent"] == cached["intent"]
        destination = intercepted["backend_id"]
        assert destination in ("gpu0", "gpu1", "gpu2", "gpu3")
        record = runner.warm(runner.urls[int(destination[-1])], seed)
        assert record["answer"] == cached["answer"]
        receipts.append({"intent": seed["intent"], "backend": destination, "correct": True})
    req.save(out/"seed-warmup.json", receipts)
    runner.await_idle()


def analyze(base, out, labels, inputs, observe_raw):
    folder = out/"D"
    req.root = out
    rows, full = req.analyze("D", labels, inputs)
    native = full["native"]
    assert native["is_complete"] and native["request_count"]["avg"] == len(rows)
    assert not any(full["audit"].values())
    count, observed = observe_raw(folder/"aiperf")
    assert count == len(rows)
    assert sorted(row["sequence"] for row in rows) == list(range(len(rows)))
    assert len({row["session_id"] for row in rows}) == len(rows) < len(labels)
    assert full["peak"] == LIMIT and 59 <= observed <= 60.2
    lookup = {f"127.0.0.1:{8000+i}": f"gpu{i}" for i in range(4)}
    composition = {node: Counter() for node in lookup.values()}
    for row in rows:
        row["backend"] = lookup[row["backend"]]
        composition[row["backend"]][row["cohort"]] += 1
    nodes = {}
    for node, mix in composition.items():
        count = sum(mix.values())
        engine = full["nodes"][node]
        prefill = int(req.total(full["counter_deltas"][node], "vllm:request_prefill_time_seconds_count"))
        nodes[node] = {"input_requests": count, "cohorts": dict(mix),
                       "vllm_finished": int(engine["success"]), "vllm_prefill_samples": prefill,
                       "counts_match": count == engine["success"] == prefill}
    fields = ("session_id", "sequence", "cohort", "backend", "origin", "success",
              "exact_integer", "start", "end", "ttft_ms", "tpot_ms", "output_tokens")
    with (folder/"requests-analysis.jsonl").open("x", encoding="utf-8") as output:
        for row in sorted(rows,key=lambda item:item["sequence"]):
            output.write(json.dumps({key: row[key] for key in fields}, separators=(",", ":"))+"\n")
    return {"scope":"one fresh direct C64 60-second window against the sealed gateway reference",
            "configured_issue_s":60, "monotonic_first_to_last_issue_s":observed, "peak_in_flight":full["peak"],
            "native_with_drain_duration_s":native["benchmark_duration"]["avg"],
            "native_with_drain_throughput":native["request_throughput"]["avg"],
            "first_pass_count":len(rows), "cohorts":dict(Counter(r["cohort"] for r in rows)),
            "correct":sum(r["success"] and r["exact_integer"] for r in rows),
            "success":full["groups"]["ALL"]["success"], "failures":full["groups"]["ALL"]["error"],
            "client_cancels":full["cancelled"], "warmup":req.load(out/"seed-warmup.json"),
            "ttft_ms":full["groups"]["ALL"]["ttft_ms"], "origin_tpot_ms":full["groups"]["ORIGIN"]["tpot_ms"],
            "origin_nodes":nodes, "assets":base.asset_check()}


def seal(out):
    include = ["comparison.json", "engines-before.json", "engines-after.json", "seed-warmup.json",
               "D/requests-analysis.jsonl","D/receipt.json"]
    for phase in ("before","after"):
        include.extend(f"D/{phase}/gpu{n}.prom" for n in range(4))
    include += [str(p.relative_to(out)) for p in sorted((out/"D/aiperf").rglob("*"))
                if p.is_file() and not p.is_symlink()]
    with tarfile.open(out/"AIPerf-direct-evidence.tar.gz","x:gz") as archive:
        for name in include:
            archive.add(out/name,arcname=name,recursive=False)


def execute(reference, gateway, out):
    sys.path.insert(0,str(reference))
    import common as base
    sys.path.insert(0,str(gateway.with_name(gateway.name+"-tools")))
    from run_default import read_frozen, observe_raw, lease

    with lease(base):
        base.guard()
        assets = base.asset_check()
        assert base.digest(gateway/"AIPerf-evidence.tar.gz")==GATEWAY_SHA
        ref_report = base.read(gateway/"comparison.json")
        assert all(ref_report["assets"].get(k)==v for k,v in assets.items())
        before = base.snapshots(2048)
        assert before==base.read(gateway/"engines-after.json")
        labels, inputs = read_frozen(base,reference)
        original = base.read(gateway/"ub256/G/receipt.json")["command"]
        out.mkdir(mode=0o700)
        base.save(out/"engines-before.json",before)
        runner = stage(reference,out)
        runner.validate_direct_command = lambda cmd: validate_command(
            cmd, original, runner.urls, assets["workload.jsonl"], base)
        base.stamp("WARMUP direct routes replay original gateway seed placements")
        try:
            replay_seed_warmup(runner,gateway,out,ref_report["first_pass_count"])
            base.stamp("START one direct C64 60-second window with four endpoint URLs")
            runner.run_arm("D")
        finally:
            base.guard()
            after = base.snapshots(2048)
            assert before == after
            base.save(out/"engines-after.json",after)
            base.stamp("Benchmark ports are free and the original four 2048 origins are healthy and idle")
        result = analyze(base,out,labels,inputs,observe_raw)
        for n,item in enumerate(after):
            result["origin_nodes"][f"gpu{n}"].update(api_pid=item["api_pid"],
                                                     engine_pid=item["engine_pid"],health=item["health"])
        result["same_vllm_processes_as_gateway"]=True
        result["gateway_reference_archive_sha256"]=GATEWAY_SHA
        base.save(out/"comparison.json",result)
        seal(out)
        base.stamp("DIRECT_WINDOW_FINISHED")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference",type=Path)
    parser.add_argument("gateway",type=Path)
    parser.add_argument("out",type=Path)
    args=parser.parse_args()
    execute(args.reference.resolve(strict=True),args.gateway.resolve(strict=True),args.out.resolve())
