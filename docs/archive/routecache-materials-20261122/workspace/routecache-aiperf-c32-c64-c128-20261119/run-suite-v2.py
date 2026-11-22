"""Run three sequential AIPerf pairs against the four existing Qwen replicas."""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REFERENCE = ROOT / "routecache-c64-blend-confirm-blend0-3-20261119"
SOURCE = ROOT / "routecache-c64-balanced-cohort-20261119" / "first-token-retest-20261119"
ORIGINAL = ROOT / "routecache-first-token-gateway-pair-20261119"
WINDOWS = ((64, 600), (128, 60), (32, 60))
PROMPT_SUFFIXES = (
    "",
    " 还请直接给出整数。",
    " 请依照上面的说明答复。",
    " 仅写所求数值即可。",
    " 麻烦只回答相关数字。",
    " 以资料给出的值为准。",
)
SIZE = 120_000
CONFIG_SHA = "6956a8b3c6b6e87373ead09b559032c550b249b0eeb9f8f734e2a7a3267d55a8"
BINARY_SHA = "5be92e8f444dfa06fc836f6e5b50bed0aa71137dfbc2608ca5ee03fd0bd28dd7"
SOURCE_WORKLOAD_SHA = "4761759f98e6044441ff5b1c0749bd6c0352720d743ba91f6deee55416190d18"
SOURCE_LABELS_SHA = "a0aa053a9a31b51e7ad3252220f8c3712de6be8f7c4a3a467880ee9f418526b2"
RESTORE_SHA = "de042baf073513aa3d4b6744ce9bc1237bc35face53a2a50acb36212d6315e95"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save(path, obj):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def jsonl(path):
    with path.open(encoding="utf-8") as stream:
        yield from map(json.loads, stream)


def write_line(stream, obj):
    stream.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")


def freeze():
    data = HERE / "workload.jsonl"
    truth = HERE / "labels.jsonl"
    manifest_file = HERE / "workload.safe.json"
    if manifest_file.is_file():
        manifest = read(manifest_file)
        assert manifest["workload_sha256"] == digest(data)
        assert manifest["labels_sha256"] == digest(truth)
        return manifest

    assert digest(ORIGINAL / data.name) == SOURCE_WORKLOAD_SHA
    assert digest(ORIGINAL / truth.name) == SOURCE_LABELS_SHA
    original = list(zip(jsonl(ORIGINAL / data.name), jsonl(ORIGINAL / truth.name), strict=True))
    assert len(original) == 20_000 and SIZE == len(original) * len(PROMPT_SUFFIXES)
    assert Counter(label["cohort"] for _, label in original) == {"NEW": 10_000, "REPEAT": 10_000}
    assert not data.exists() and not truth.exists()

    data_tmp = data.with_suffix(".staging")
    truth_tmp = truth.with_suffix(".staging")
    prompts = set()
    sessions = set()
    new_answers = set()
    counts = Counter()
    with data_tmp.open("x", encoding="utf-8") as workload, truth_tmp.open("x", encoding="utf-8") as labels:
        for part, suffix in enumerate(PROMPT_SUFFIXES):
            for row, label in original:
                sid = row["session_id"]
                cohort = label["cohort"]
                payload = deepcopy(row["payload"])
                prompt = payload["messages"][-1]["content"]
                assert sid == label["session_id"] and prompt == label["prompt"] and cohort in ("NEW", "REPEAT")
                idx = part * 10_000 + int(sid.split("-")[-1])
                expected = label["expected"]
                if part and cohort == "NEW":
                    ticket = f"N{idx:05d}"
                    expected = str(100_000 + idx * 7_919 % 900_000)
                    old_phrase = f"{label['intent']} 的独立核验值是 {label['expected']}"
                    assert prompt.count(old_phrase) == 1
                    prompt = prompt.replace(old_phrase, f"{ticket} 的独立核验值是 {expected}", 1)
                    label = dict(label, intent=ticket)
                if cohort == "NEW":
                    assert expected not in new_answers
                    new_answers.add(expected)
                else:
                    prompt += suffix
                if part:
                    sid = f"{cohort}-{idx:05d}"
                assert prompt not in prompts and sid not in sessions
                prompts.add(prompt)
                sessions.add(sid)
                counts[cohort] += 1
                assert abs(counts["NEW"] - counts["REPEAT"]) <= 2
                payload["messages"][-1]["content"] = prompt
                label = dict(label, session_id=sid, sequence=len(sessions) - 1, expected=expected, prompt=prompt,
                             prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest())
                write_line(workload, {"session_id": sid, "payload": payload})
                write_line(labels, label)
    assert counts == {"NEW": SIZE // 2, "REPEAT": SIZE // 2}
    data_tmp.replace(data)
    truth_tmp.replace(truth)
    manifest = {"rows": SIZE, "cohorts": dict(counts), "workload_sha256": digest(data), "labels_sha256": digest(truth),
                "reference_workload_sha256": SOURCE_WORKLOAD_SHA, "reference_labels_sha256": SOURCE_LABELS_SHA,
                "reference_prefix_rows": len(original), "semantic_suffixes_after_prefix": PROMPT_SUFFIXES[1:]}
    save(manifest_file, manifest)
    return manifest


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"reference runner anchor changed: {old.strip()}")
    return source.replace(old, new, 1)


def timed_source(source, duration):
    source = replace_once(source, '"--request-count","20000","--benchmark-duration","60"',
                          f'"--request-count","{SIZE}","--benchmark-duration","{duration}"')
    source = replace_once(source, "timeout=240,check=False", f"timeout={duration + 210},check=False")
    source = replace_once(source, 'print(f"START {arm} C64 60s",flush=True)',
                          'print(f"START {arm} C{command[command.index(\'--concurrency\')+1]} '
                          + f'{duration}s",flush=True)')
    source = replace_once(source, "if result.returncode:",
                          'if result.returncode and not (folder/"aiperf"/"profile_export_aiperf.json").is_file():')
    return source


def validate_argv(argv, urls, cap, duration, manifest):
    actual_urls = [argv[i + 1] for i, part in enumerate(argv) if part == "--url"]
    assert actual_urls == urls
    for key, value in {"--concurrency": str(cap), "--request-count": str(SIZE),
                       "--benchmark-duration": str(duration), "--benchmark-grace-period": "60",
                       "--dataset-sampling-strategy": "sequential", "--export-level": "raw",
                       "--random-seed": "20261119"}.items():
        assert argv.count(key) == 1 and argv[argv.index(key) + 1] == value, key
    assert {"--no-fixed-schedule", "--streaming", "--export-http-trace"} <= set(argv)
    assert digest(Path(argv[argv.index("--input-file") + 1])) == manifest["workload_sha256"]


def setup_direct(load, balanced, cap, duration, manifest):
    direct = HERE / f"c{cap}-direct"
    direct.mkdir(mode=0o700)
    for literal, target in (("gateway.json", ORIGINAL / "gateway.json"), ("workload.jsonl", HERE / "workload.jsonl"),
                            ("labels.jsonl", HERE / "labels.jsonl"), ("seeds.json", balanced.ref / "data" / "seeds.json"),
                            (".aiperf", balanced.ref / "b2048" / ".aiperf"),
                            ("hf-cache", balanced.ref / "b2048" / "hf-cache")):
        (direct / literal).symlink_to(target.resolve(strict=True))
    (direct / "batch-mode").write_text("off\n")
    (direct / "concurrency").write_text(f"{cap}\n")
    source = timed_source((REFERENCE / "run.py").read_text(encoding="utf-8"), duration)
    entry = direct / "run.py"
    entry.write_text(source, encoding="utf-8")
    runner = load(entry, f"aiperf_c{cap}_direct")
    runner.validate_direct_command = lambda argv: validate_argv(argv, runner.urls, cap, duration, manifest)
    return direct, runner


def setup_gateway(balanced, helpers, warm, cap, duration, config, gateway_binary):
    container = ROOT / f"{HERE.name}-c{cap}"
    container.mkdir(mode=0o700)
    (container / "gateway.json").symlink_to(config)
    folder, runner = balanced.c.original_stage(container, balanced.ref, balanced.base, 256)
    for name, target in (("gateway", gateway_binary), ("labels.jsonl", HERE / "labels.jsonl"),
                         ("workload.jsonl", HERE / "workload.jsonl")):
        path = folder / name
        assert path.is_symlink()
        path.unlink()
        path.symlink_to(target)
    (folder / "concurrency").write_text(f"{cap}\n")
    entry = folder / "run.py"
    source = helpers.remove_unavailable_probes(entry.read_text(encoding="utf-8"))
    marker = '        snapshot(folder,"before",hosts)'
    source = replace_once(source, marker, "        warm_semantic_dependencies(folder, cfg)\n        await_idle()\n" + marker)
    source = timed_source(source, duration)
    entry.write_text(source, encoding="utf-8")
    rerank, slots = runner.reranker_command, runner.slot_context
    exec(compile(source, str(entry), "exec"), runner.__dict__)
    runner.reranker_command, runner.slot_context = rerank, slots
    runner.warm_semantic_dependencies = warm
    assert digest(folder / "gateway.json") == CONFIG_SHA
    assert digest(folder / "gateway") == BINARY_SHA
    return folder, runner


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    manifest = freeze()
    print("WORKLOAD", manifest["rows"], manifest["workload_sha256"], flush=True)
    if args.prepare_only:
        return

    sys.path.insert(0, str(SOURCE))
    import run_gateway_ab as helpers
    balanced = helpers.load(SOURCE.parent / "balanced.py", "confirmed_benchmark")
    warm = helpers.load(SOURCE / "run_blend_confirm_blend0_3.py", "confirmed_semantic_warm").warm_semantic_dependencies
    base = balanced.base
    config = REFERENCE / "blend0.json"
    gateway_binary = SOURCE / "native-tpot-package" / "gateway"
    assert digest(config) == CONFIG_SHA and digest(gateway_binary) == BINARY_SHA
    restore = SOURCE / "gpu0-sync-rollback-receipt.safe.json"
    assert digest(restore) == RESTORE_SHA
    expected = read(SOURCE.parent / "engines-after.json")
    expected[0] = read(restore)["after"]
    check = subprocess.run([gateway_binary, "-config", config, "-check-config"], capture_output=True, timeout=25)
    assert check.returncode == 0, "selected gateway config failed -check-config"
    aiperf = balanced.ref / "b2048" / ".aiperf" / "bin" / "aiperf"
    aiperf_version = subprocess.check_output([aiperf, "--version"], text=True, timeout=20).strip()
    progress = {"status": "running", "started_unix": time.time(), "aiperf_version": aiperf_version,
                "workload": manifest, "config_sha256": CONFIG_SHA, "gateway_binary_sha256": BINARY_SHA,
                "arms": [], "formal_acceptance": False,
                "free_bytes_before": shutil.disk_usage(HERE).free}
    progress_file = HERE / "execution.safe.json"
    if progress_file.exists():
        raise FileExistsError(progress_file)
    print(aiperf_version, flush=True)

    with base.job_lock():
        base.asset_check()
        try:
            for cap, duration in WINDOWS:
                for arm in ("D", "G"):
                    base.guard()
                    assert base.snapshots(2048) == expected
                    status = {"concurrency": cap, "seconds": duration, "arm": arm, "started_unix": time.time()}
                    progress["arms"].append(status)
                    save(progress_file, progress)
                    base.stamp(f"PAIR C{cap} {arm} {duration}s prepare")
                    try:
                        if arm == "D":
                            window, runner = setup_direct(helpers.load, balanced, cap, duration, manifest)
                        else:
                            window, runner = setup_gateway(balanced, helpers, warm, cap, duration, config, gateway_binary)
                        status["folder"] = str((window / arm).relative_to(ROOT))
                        save(progress_file, progress)
                        balanced.prime(runner)
                        runner.run_arm(arm)
                        receipt = read(window / arm / "receipt.json")
                        validate_argv(receipt["command"], runner.urls if arm == "D" else [runner.gateway],
                                      cap, duration, manifest)
                        status["exit_code"] = receipt["exit_code"]
                    except Exception as error:
                        status["runner_error"] = type(error).__name__
                        traceback.print_exc()
                    finally:
                        status["finished_unix"] = time.time()
                        save(progress_file, progress)
                    base.guard()
                    assert base.snapshots(2048) == expected
        finally:
            base.guard()
            progress["engine_identity_preserved"] = base.snapshots(2048) == expected
            progress["loopback_ports_clean"] = True
            progress["free_bytes_after"] = shutil.disk_usage(HERE).free
            progress["finished_unix"] = time.time()
            progress["status"] = "finished" if all("exit_code" in arm for arm in progress["arms"]) and len(progress["arms"]) == 6 else "incomplete"
            save(progress_file, progress)
    base.stamp("AIPERF_SIX_ARMS_FINISHED")


if __name__ == "__main__":
    main()
