
import argparse
import copy
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
import types
from pathlib import Path

import psutil

sys.dont_write_bytecode = True
R = Path(__file__).resolve().parent
W = R.parent
HIST = W / "routecache-refactor-smoke-20261116-01"
OLD = W / "rc4030-perf/long01"
FIX = W / "routecache-l3-fast-design-20261116-01/long-round-06"
BINARY_RUN = W / "routecache-mock-c64-no-queue-20261118-215738"
CUDA = FIX.parent / "gpu-runtime/b11175-cuda124/llama-server.exe"
LEASE = W / "routecache-performance-runtime.lock.json"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save(name, value):
    (R / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def replace_one(text, old, new):
    assert text.count(old) == 1, (old, text.count(old))
    return text.replace(old, new)


def prepare():
    assert not (R / "manifest.json").exists()
    original = read(OLD / "manifest.json")
    arm_options = {a["name"]: a for a in original["arms"]}
    arms = []
    for seq, name, template in [(1, "G", "C64B"), (2, "D", "C64A")]:
        arm = copy.deepcopy(arm_options[template])
        arm.update(name=name, title="Local gateway L3" if name == "G" else "Native four-URL direct",
                   gateway_binary=str(R / "bin/gateway.exe") if name == "G" else None,
                   reference="D" if name == "G" else None, sequence_global=seq, order=seq,
                   pair_id="C64_LOCAL_SEMANTIC_60", phase="local-semantic-60s")
        arms.append(arm)
        shutil.copyfile(OLD / f"configs/{template}.json", R / f"configs/{name}.json")

    shutil.copyfile(HIST / "reranker-runtime.json", R / "reranker-runtime.json")
    for old, new in [("gateway.exe", "gateway.exe"), ("mock.exe", "mock-backend.exe")]:
        shutil.copyfile(BINARY_RUN / old, R / "bin" / new)

    runner_text = (HIST / "effective-runner.py").read_text(encoding="utf-8")
    old_launch = """            t=time.monotonic();direct=self.arm['mode']=='direct';port=19491 if direct else 19490
            args=([BIN/'baseline.exe','-addr',f'127.0.0.1:{port}','-backends',','.join(f'http://127.0.0.1:{p}' for p in PORTS[:4])]
                if direct else [gateway_for(self.arm),'-config',R/'configs'/(self.arm['name']+'.json'),'-routing',self.arm['mode'],'-semantic-shutdown-drain','8s'])
            p=self.start('baseline' if direct else 'gateway',args);self.ready(port,'/healthz',p)"""
    native_launch = """            t=time.monotonic();direct=self.arm['mode']=='direct';port=PORTS[0] if direct else 19490
            if not direct:
                args=[gateway_for(self.arm),'-config',R/'configs'/(self.arm['name']+'.json'),'-routing',self.arm['mode'],'-semantic-shutdown-drain','8s']
                p=self.start('gateway',args);self.ready(port,'/readyz',p)"""
    for old, new in [
        (old_launch, native_launch),
        ("response=request(port,'/v1/chat/completions',payload,timeout=120)",
         "response=request(PORTS[i % 4] if self.arm['mode']=='direct' else port,'/v1/chat/completions',payload,timeout=120)"),
        ("'120' if fast else '260','-tpot-ms','8' if fast else '14'", "'120','-tpot-ms','8'"),
        ("'-queue-threshold','16'", "'-queue-threshold','0'"),
        ("'-deterministic-request-seed']", "'-deterministic-request-seed','-answer-fixture',R/'fixture-pointer.json','-answer-fixture-miss','reject']"),
        ("args=[CLIENT/'venv/Scripts/aiperf.exe','profile','--model',MODEL,'--url',f'http://127.0.0.1:{port}',",
         "urls = [v for p in (PORTS[:4] if direct else [port]) for v in ('--url',f'http://127.0.0.1:{p}')]\n"
         "            args=[CLIENT/'venv/Scripts/aiperf.exe','profile','--model',MODEL,*urls,"),
    ]:
        runner_text = replace_one(runner_text, old, new)
    (R / "effective-runner.py").write_text(runner_text, encoding="utf-8")
    shutil.copyfile(HIST / "effective-analyzer.py", R / "effective-analyzer.py")

    paths = {"inputs": FIX / "inputs.jsonl", "labels": FIX / "labels.jsonl",
             "oracle": FIX / "oracle.jsonl", "answers": FIX / "answers.json",
             "primes": Path(original["primes_path"])}
    digests = {name: sha(path) for name, path in paths.items()}
    for name, key in [("inputs", "inputs_sha256"), ("labels", "labels_sha256"),
                      ("answers", "truth_fixture_sha256")]:
        assert digests[name] == original[key], name
    prior = read(BINARY_RUN / "manifest.json")
    gateway_hash = sha(R / "bin/gateway.exe")
    mock_hash = sha(R / "bin/mock-backend.exe")
    assert gateway_hash == prior["artifact_sha256"]["gateway.exe"]
    assert mock_hash == prior["artifact_sha256"]["mock.exe"]
    assert all(Path(runtime).is_file() for runtime in [CUDA, Path(read(R / "reranker-runtime.json")["executable"]),
                W / "tools/l3/qdrant/qdrant.exe", W / "tools/l3/models/bge-small-zh-v1.5-f16.gguf",
                W / "tools/l3/models/bge-reranker-base-q4_k_m.gguf"])
    version = importlib.metadata.version("aiperf")
    assert version == "0.13.0", version
    save("manifest.json", dict(
        gateway_candidate="planning-point-lookup-r2", gateway_sha256=gateway_hash, mock_sha256=mock_hash,
        gateway_overlay_sha256=prior["gateway_overlay_sha256"], aiperf_version=version,
        client=original["client"], lifecycle_source=original["source"], arms=arms,
        paths={k:str(p) for k,p in paths.items()}, fixture_sha256=digests, window_seconds=60,
        concurrency=64, mock_count=4, queue_threshold=0, tpot_batch_profile="legacy",
        mock_base_latency_ms=120, mock_tpot_ms=8, mock_work_units=128, semantic_flag_point_lookup="default_off",
        config_sha256={a["name"]:sha(R / f'configs/{a["name"]}.json') for a in arms},
        runner_sha256=sha(R / "effective-runner.py"), analyzer_sha256=sha(R / "effective-analyzer.py"),
    ))


def initialize(manifest):
    prep = types.ModuleType("prepare")
    paths = {k:Path(p) for k,p in manifest["paths"].items()}
    for name, value in dict(R=R, W=W, SOURCE=Path(manifest["lifecycle_source"]),
            CLIENT=Path(manifest["client"]), INPUT=paths["inputs"], LABELS=paths["labels"],
            PRIMES=paths["primes"], BIN=R/"bin", gateway_for=lambda a:Path(a["gateway_binary"]),
            save=save, sha=sha).items():
        setattr(prep, name, value)
    sys.modules["prepare"] = prep
    runner = load("aiperf60_runner", R / "effective-runner.py")
    start = runner.Arm.start
    def owned_start(self, role, args):
        args = list(args)
        if role == "embedding":
            args[0] = CUDA
            args[args.index("-ngl")+1] = "99"
            args.extend(["--device", "CUDA0"])
        if role.startswith("mock-"):
            args[args.index("-answer-fixture")+1] = paths["answers"]
        return start(self, role, args)

    runner.Arm.start = owned_start
    init = runner.Arm.__init__
    def fenced_init(self, arm):
        init(self, arm)
        self.env = {k:v for k,v in self.env.items() if not k.upper().startswith("ROUTECACHE_")}
        self.env["ROUTECACHE_PLANNING_POINT_LOOKUP"] = "0"

    runner.Arm.__init__ = fenced_init
    return runner, paths


def analyze(arm, paths, manifest):
    analysis = load("aiperf60_analysis", R / "effective-analyzer.py")
    truth = load("aiperf60_truth", FIX.parent / "truth-round-05/make_fixture.py")
    analysis.truth_request_key = truth.key
    analysis.truth_fixture_sha256 = manifest["fixture_sha256"]["answers"]
    analysis.truth_oracle = {x["session_id"]:x for x in analysis.lines(paths["oracle"])}
    labels = {x["session_id"]:x for x in analysis.lines(paths["labels"])}
    inputs = list(analysis.lines(paths["inputs"]))
    summary, rows = analysis.analyze_arm(arm, labels, inputs)
    good = [x for x in rows if x["success"]]
    l3 = [x for x in good if x["cache_layer"].upper() == "L3"]
    summary["correct_l3_hits"] = sum(x["truth_correct"] for x in l3)
    summary["l3_hits"] = len(l3)
    summary["l3_hit_among_repeat"] = len([x for x in l3 if x["cohort"] == "REPEAT"]) / summary["cohort_counts"]["REPEAT"]
    summary["l3_hit_rate_all"] = len(l3) / len(rows)
    summary["seed_count"] = len(read(R / f'runs/{arm["name"]}/primes.json'))
    summary["actual_origin_decode_tpot_ms_per_unit"] = analysis.stats(
        x["mock_decode_ms"]/x["mock_output_work_units"] for x in good if x["origin"]
        and analysis.finite(x["mock_decode_ms"]) and x["mock_output_work_units"])
    summary["cache_group"] = {}
    for key in sorted({x["cache_status"]+'/'+x["cache_layer"] for x in good}):
        group = [x for x in good if x["cache_status"]+'/'+x["cache_layer"] == key]
        summary["cache_group"][key] = dict(n=len(group),
            ttft_ms=analysis.stats(x["ttft_ms"] for x in group),
            tpot_ms=analysis.stats(x["tpot_ms"] for x in group),
            latency_ms=analysis.stats(x["latency_ms"] for x in group))
    summary["slowest_eight"] = [
        {k:x[k] for k in ("sequence","cohort","cache_status","cache_layer","backend","ttft_ms","latency_ms")}
        for x in sorted(good, key=lambda item:-item["ttft_ms"])[:8]]
    config_before = read(R / f'runs/{arm["name"]}/nodes-before.json')
    config_after = read(R / f'runs/{arm["name"]}/nodes-after.json')
    assert all(n["queue_threshold"] == 0 and n["tokens_range"] == [128,128]
               for n in config_before + config_after)
    assert all(x["stage"]["queue_wall_ms"] == 0 for x in good if x["stage"])
    summary["nodes"] = [
        dict(node=b["node_id"], completed=a["completed"]-b["completed"], failed=a["failed"]-b["failed"],
             peak_inflight=max(s["nodes"][i]["inflight"] for s in analysis.lines(R / f'runs/{arm["name"]}/telemetry.jsonl')))
        for i,(b,a) in enumerate(zip(config_before,config_after))]
    save(f'{arm["name"]}.json',summary)
    print(json.dumps(dict(arm=arm["name"], status=summary["status"], requests=summary["requests"],
         errors=summary["errors"], l3_hits=len(l3), p99=summary["raw_wire_ttft_ms"]["p99"],
         issues={k:v for k,v in summary["audit"].items() if v}),ensure_ascii=False),flush=True)
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--arm", choices=["G","D"])
    parser.add_argument("--analyze-only", action="store_true")
    args = parser.parse_args()
    if not (R / "manifest.json").exists():
        prepare()
    manifest = read(R / "manifest.json")
    runner, paths = initialize(manifest)
    arms = [a for a in manifest["arms"] if args.arm is None or a["name"] == args.arm]
    if not args.analyze_only:
        owner = {"pid":os.getpid(), "root":str(R), "started_unix":time.time()}
        with LEASE.open("x",encoding="utf-8") as lock:
            json.dump(owner,lock)
        try:
            assert runner.free_ports()==runner.PORTS, "Benchmark ports already in use"
            assert psutil.virtual_memory().available > 3*2**30
            for arm in arms:
                instance = runner.Arm(arm)
                if not instance.execute():
                    raise RuntimeError(f"Arm {arm['name']} failed; see receipt.json")
        finally:
            if LEASE.exists() and read(LEASE)==owner:
                LEASE.unlink()
            save("closed.json",dict(ports_free=runner.free_ports(), lease_released=not LEASE.exists()))
    summaries = [analyze(arm,paths,manifest) for arm in arms]
    if len(summaries)==2:
        save("results.json",{a["name"]:a for a in summaries})


if __name__ == "__main__":
    main()
