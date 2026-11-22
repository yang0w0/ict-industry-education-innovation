import argparse
import ast
import json
from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parent
PREVIOUS = ROOT.parent / "routecache-rerank-slot64-20261119-140248"
RECONCILIATION = ROOT.parent / "routecache-rerank-slot32-20261119-142444"


def replace(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"expected one pinned runner location for {old!r}")
    return source.replace(old, new)


def write(name, source):
    ast.parse(source, filename=name)
    (ROOT / name).write_text(source, encoding="utf-8")


def main(*, lite):
    verbosity = 3 if lite else 5
    shutil.copyfile(PREVIOUS / "common.py", ROOT / "common.py")
    shutil.copyfile(PREVIOUS / "cuda_reranker.py", ROOT / "cuda_reranker.py")
    shutil.copyfile(RECONCILIATION / "analyze_requests.py", ROOT / "analyze_requests.py")
    shutil.copyfile(RECONCILIATION / "compare-remote.py", ROOT / "compare_gateway.py")
    old = json.loads((PREVIOUS / "measurement.json").read_text(encoding="utf-8"))
    (ROOT / "expected-pins.json").write_text(json.dumps({
        key: old[key] for key in ("gateway_assets_sha256", "engine_config_sha256", "go_l3_max_concurrent_queries")
    }, sort_keys=True) + "\n", encoding="ascii")

    driver = (PREVIOUS / "driver.py").read_text(encoding="utf-8")
    driver = replace(driver, "    startup = snapshots(2048)\n", '''    peer = root.parent / "routecache-rerank-ub128-20261119"
    for required in ("comparison.json", "engines-after.json"):
        if not (peer / required).is_file():
            raise RuntimeError(f"waiting for ub128 completion receipt {required}")
    startup = snapshots(2048)
    peer_engines = read(peer / "engines-after.json")
    same_engine(startup, peer_engines)
    cuda_pids = {str(row[key]) for row in startup for key in ("api_pid", "engine_pid")}
    compute = subprocess.check_output(["nvidia-smi", "--query-compute-apps=gpu_uuid,pid",
        "--format=csv,noheader,nounits"], text=True)
    gpu2_owners = []
    for line in compute.splitlines():
        if not line.strip():
            continue
        uuid, pid = (item.strip() for item in line.split(",", 1))
        if uuid == pin:
            gpu2_owners.append(pid)
    if not gpu2_owners or not set(gpu2_owners) <= cuda_pids:
        raise RuntimeError(f"GPU2 is not released to the verified Qwen engine: {gpu2_owners}")
    save(root/"prelaunch-gate.json", {"peer_receipts": ["comparison.json", "engines-after.json"],
        "gpu2_owner_pids": gpu2_owners, "performance_lock_acquired": True, "ports_free": True,
        "qwen_budget": 2048, "qwen_replicas_idle": len(startup)})
''')
    driver = replace(driver, '        fixed = asset_digests(original)\n', '''        fixed = asset_digests(original)
        expected = read(root/"expected-pins.json")
        if (fixed != expected["gateway_assets_sha256"] or
                config_hash(stable_config(startup)) != expected["engine_config_sha256"] or
                current["cache"]["l3"]["max_concurrent_queries"] != expected["go_l3_max_concurrent_queries"]):
            raise RuntimeError("configuration differs from historical 64-slot run")
''')
    driver = replace(driver, '"arm_order":[16,64]', '"arm_order":[64]')
    driver = replace(driver, 'for slots in (16,64):', 'for slots in (64,):')
    driver = replace(driver, '"baseline_strategy":"fresh 16: b2048 lacks per-RPC and Go gate timing, and phase reference did not pass raw evidence compatibility",',
                     '"baseline_strategy":"comparison against the historical uninstrumented 64-slot arm",\n'
                     f'            "instrumentation":{{"logger_verbosity":{verbosity},"cupti":"Activity API without replay",'
                     '"trace_sha256":digest(root/"trace.so")},')
    write("driver.py", driver)

    run = (PREVIOUS / "run.py").read_text(encoding="utf-8")
    run = replace(run, 'import subprocess\n', 'import subprocess\nimport sys\n')
    run = replace(run, 'root=Path(__file__).resolve().parent\n', '''root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from analyze_trace import verify_smoke
if time.get_clock_info("monotonic").implementation != "clock_gettime(CLOCK_MONOTONIC)":
    raise RuntimeError("runner and CUPTI must share CLOCK_MONOTONIC")
''')
    run = replace(run, '    arguments=reranker_command(cuda_bin,rerank_model,19482,verbosity=3,slots=slots)\n    x=start("reranker",arguments,cuda_env,cwd=cuda_bin.parent)\n', f'''    arguments=reranker_command(cuda_bin,rerank_model,19482,verbosity={verbosity},slots=slots)
    app=cuda_bin.parent/"llama-b11175-cuda"/"llama-b11175"
    lib=cuda_bin.parent/"ubuntu24-runtime"/"root"/"usr"/"lib"/"x86_64-linux-gnu"
    loader=(lib/"ld-linux-x86-64.so.2").resolve(strict=True)
    binary=(app/"llama-server").resolve(strict=True)
    preload=(root.parent/"trace.so").resolve(strict=True)
    arguments=[loader,"--library-path",f"{{lib}}:{{app}}:/usr/local/cuda/targets/x86_64-linux/lib",
               "--preload",preload,binary,*arguments[1:]]
    arguments=[str(argument) for argument in arguments]
    x=start("reranker",arguments,cuda_env|{{"RC_SLOT_TRACE_FILE":str(folder/"trace.tsv")}},cwd=app)
''')
    run = replace(run, '    if scores[0] <= scores[1]:\n        raise RuntimeError("CUDA reranker failed its startup ranking sample")\n', '''    if scores[0] <= scores[1]:
        raise RuntimeError("CUDA reranker failed its startup ranking sample")
    dump(folder/"trace-smoke.json",verify_smoke(folder/"trace.tsv",len(probe_docs),allow_missing_enqueue=TRACE_LITE))
    print("Trace smoke verified candidate lifecycle and CUDA coverage",flush=True)
''')
    run = replace(run, 'allow_missing_enqueue=TRACE_LITE', f'allow_missing_enqueue={lite}')
    run = replace(run, '        "benchmark_log_verbosity":3,', f'        "benchmark_log_verbosity":{verbosity},')
    run = replace(run, '        dump(directory/"reranker-log-offset.json",{', '        dump(directory/"trace-clock.json",{"monotonic_ns":time.monotonic_ns(),"unix_ns":time.time_ns()})\n        dump(directory/"reranker-log-offset.json",{')
    write("run.py", run)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--lite", action="store_true")
    main(lite=parser.parse_args().lite)
