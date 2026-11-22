import hashlib
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "steady-pack" / "src"
VECTOR = HERE.parent / "steady-vector"
CACHE = HERE.parent / "vector-immediate"
GO = HERE.parents[2] / "tools/go127/bin/go.exe"
EXPECTED = "936aab78c0e8d01cec08173263f83803b290b1f95a295608ff167f086be67618"
CONFIG_SHA = "09115195d50b4dcef2dbecdc86a2c02436d9272e028dd41fef21505ba681519f"
ENV = dict(os.environ, GOTOOLCHAIN="go1.27.4", GOWORK="off", GOPROXY="off", GOFLAGS="",
           GOTELEMETRY="off", GOTELEMETRYDIR=str(HERE / "telemetry"), GOTMPDIR=str(HERE / "tmp"),
           GOCACHE=str(HERE / "go-cache"))
TARGET = dict(ENV, GOOS="linux", GOARCH="amd64", GOAMD64="v1", CGO_ENABLED="0")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def overlay(path, replacements):
    path.write_text(json.dumps({"Replace": replacements}, indent=2) + "\n", encoding="utf-8")


def run(*args, env=ENV):
    print("go", *args, flush=True)
    subprocess.run([GO, *args], cwd=SRC, env=env, check=True)


def baseline():
    (HERE / "tmp").mkdir(exist_ok=True)
    receipt = json.loads((VECTOR / "receipt.json").read_bytes())
    cache = json.loads((CACHE / "receipt.json").read_bytes())
    assert receipt["candidate_binary_sha256"] == EXPECTED
    assert sha(VECTOR / "cold-steady-config-overlay.json") == CONFIG_SHA
    assert sha(CACHE / "receipt.json") == receipt["source_candidate_receipt"]
    assert receipt["changed_production_files"] == cache["overlay_source_files"]
    replacements = {}
    for name, digest in receipt["changed_production_files"].items():
        src = SRC / "internal/cache" / name
        assert sha(src) == cache["frozen_source_files"][name]
        assert sha(CACHE / name) == digest
        replacements[str(src)] = str(CACHE / name)
    path = HERE / "baseline-go-overlay.json"
    overlay(path, replacements)
    output = HERE / "verified-baseline.tmp"
    try:
        run("build", "-mod=readonly", "-trimpath", "-overlay", path, "-o", output, "./cmd/gateway", env=TARGET)
        actual = sha(output)
        print("source baseline SHA-256", actual, flush=True)
        assert actual == EXPECTED
    finally:
        output.unlink(missing_ok=True)
    return replacements




def main():
    replacements = baseline()
    evidence = HERE.parents[1] / "analysis/cold-steady-vector-dispatch-eligible.json"
    history = json.loads(evidence.read_bytes())
    upload = HERE.parents[1] / "results/cold-steady-vector-20261118-a/upload-sha256.json"
    assert json.loads(upload.read_bytes())["candidate.bin"] == EXPECTED
    try:
        assert sha(VECTOR / "gateway-steady-vector") == EXPECTED
        archived = "SHA-256 matched"
    except PermissionError as exc:
        archived = f"direct read denied (errno {exc.errno}); source rebuild and upload receipt both match"
    test_receipt = json.loads((CACHE / "race-final-verified.json").read_bytes())
    for name, digest in test_receipt["source"].items():
        assert sha(CACHE / name) == digest
        if name.endswith("_test.go"):
            replacements[str(SRC / "internal/cache" / name)] = str(CACHE / name)

    sources = {}
    for p in sorted((HERE / "source").rglob("*.go")):
        name = p.relative_to(HERE / "source").as_posix()
        replacements[str(SRC / name)] = str(p)
        sources[name] = sha(p)
    build_overlay = HERE / "go-overlay.json"
    overlay(build_overlay, replacements)

    config_overlay = json.loads((VECTOR / "cold-steady-config-overlay.json").read_bytes())
    joint = config_overlay["routing"]["first_token_joint"]
    joint["prefill_cohort"] = True
    config_path = HERE / "config-overlay.json"
    config_path.write_text(json.dumps(config_overlay, indent=2) + "\n", encoding="utf-8")
    example_path = HERE / "config-check.json"
    example = {
        "server": {"listen": "127.0.0.1:8080"},
        "auth": {"allow_anonymous": True},
        "routing": {
            "strategy": "first_token",
            "first_token_joint": {"mode": "enforce", **joint},
            "max_concurrency_per_instance": 32,
        },
        "models": [{"name": "qwen", "backend_model": "qwen", "endpoints": [
            {"id": name, "url": f"http://127.0.0.1:{9001 + idx}", "weight": 1}
            for idx, name in enumerate(joint["steady_gpu_groups"])
        ]}],
    }
    example_path.write_text(json.dumps(example, indent=2) + "\n", encoding="utf-8")

    test_filter = "^Test(PrefillCohort|VectorImmediate|SteadyGPU|ColdGPU|FirstTokenJoint|LiveWorkSnapshot)"
    test_cmd = ["test", "-mod=readonly", "-overlay", str(build_overlay), "-v", "-run", test_filter, "-count=1",
                "./internal/api", "./internal/cache", "./internal/config", "./internal/registry", "./internal/routing"]
    print("go", *test_cmd, flush=True)
    test_log = HERE / "tests.log"
    with test_log.open("wb") as log:
        subprocess.run([GO, *test_cmd], cwd=SRC, env=dict(ENV, VECTOR_IMMEDIATE_ARM="proposed"),
                       check=True, stdout=log, stderr=subprocess.STDOUT)

    check_bin = HERE / "config-check.tmp.exe"
    invalid_path = HERE / "invalid-config.tmp.json"
    output = HERE / "candidate.tmp"
    try:
        run("build", "-mod=readonly", "-overlay", build_overlay, "-o", check_bin, "./cmd/gateway")
        with (HERE / "config-check.log").open("wb") as log:
            subprocess.run([check_bin, "-config", example_path, "-check-config"],
                           cwd=HERE, check=True, stdout=log, stderr=subprocess.STDOUT)
            del example["routing"]["first_token_joint"]["steady_gpu_groups"]["qwen-gpu0-a"]
            invalid_path.write_text(json.dumps(example), encoding="utf-8")
            invalid = subprocess.run([check_bin, "-config", invalid_path, "-check-config"],
                                     cwd=HERE, capture_output=True)
            log.write(invalid.stdout + invalid.stderr)
            assert invalid.returncode and b"requires every endpoint" in invalid.stdout + invalid.stderr
        run("build", "-mod=readonly", "-trimpath", "-overlay", build_overlay, "-o", output, "./cmd/gateway", env=TARGET)
        with output.open("rb") as elf:
            assert elf.read(4) == b"\x7fELF"
        result = {
            "status": "PASS_OFFLINE",
            "source_rebuilt_baseline_sha256": EXPECTED,
            "archived_binary": archived,
            "historical_upload_receipt_sha256": sha(upload),
            "baseline_cold_steady_config_sha256": CONFIG_SHA,
            "dispatch_evidence_sha256": sha(evidence),
            "historical_opportunities": {
                key.split("-")[0]: [item["counts"]["alternative_prefill_card_at_most_one_busier"],
                                    item["counts"]["post_first_second_dispatches"]]
                for key, item in history["windows"].items()
            },
            "historical_scope": history["scope"],
            "unchanged_cache_overlay_sha256": json.loads((VECTOR / "receipt.json").read_bytes())["changed_production_files"],
            "candidate_sha256": sha(output),
            "candidate_config_overlay_sha256": sha(config_path),
            "config_check_example_sha256": sha(example_path),
            "source_files": sources,
            "toolchain": "go1.27.4 linux/amd64 GOAMD64=v1 CGO_ENABLED=0 -trimpath",
            "tests_log_sha256": sha(test_log),
            "config_check_log_sha256": sha(HERE / "config-check.log"),
            "live_run": False,
        }
        (HERE / "receipt.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        output.replace(HERE / "gateway-prefill-cohort")
        print("candidate SHA-256", result["candidate_sha256"], flush=True)
    finally:
        for path in (check_bin, invalid_path, output):
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
