"""Stage or run the isolated b216 C64 GPU1/GPU0 reranker placement trial."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import sys

from seed_protocol import PROTOCOLS


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
B216 = "b2161d2b7c437c69413eb4da6df449ba38d502662971b6c2859beedc1e5ecea8"
BINARY = PROJECT / "candidate/corroboration-query-close/gateway-corroboration-query-close"
STATE = PROJECT.parent / "routecache-d52-opening-live-20261118/state.py"
REFERENCE = "c64-b216-mtp3-kv45-20261118-a"
REFERENCE_PINS = {
    "spec.json": "295d0214e1bc2e5768535170aaddf34029417290ba50c96b0815894f5e302ad9",
    f"C64-{REFERENCE}-r2-D/manifest.json": "8e1f1aa7f8bf93b92ea1b407f41ad5ae758e0983a2dbf4b2bd5b084db46d0da3",
    f"C64-{REFERENCE}-r2-G/manifest.json": "bbaf782f1c6fc3624430da13c79765edba082a66c641e44bdfd6b45a96d95992",
}
CAMPAIGN = "4654efccd01ead51ace96f73b957e8cd64fd8c0c3839e4dace1dee28a1b8e7c0"
NATIVE = "efbac1a771e405697f0d494b22770b52c657f02ff7f68ca2477611cad500e661"
INPUT = "991f2c4dc5905900577ef7e7e4ef491a3923e4f8c97f16b6b711650a464229f9"
PORTS = (19011, 19012, 19013, 19014)
MODULES = (
    "reranker_position_cli.py", "run_pair.py", "seed_protocol.py", "resident_services.py",
    "resident_runner.py", "extra_reranker.py", "resident_reranker_position_trial.py", "reranker_position_evidence.py",
    "resident_primary_veto_trial.py", "primary_veto_report.py", "long_stage_detail.py",
    "long_window_summary.py", "cpu_chain_report.py", "cpu_step_report.py",
)
MANIFEST = "upload-sha256.json"
PREPARED = ("campaign.py", "monitor.py", "seed_quality.py", "analyze_results.py", "summarize.py", "evaluate4030.py",
            "helpers", "inputs", "gateway", "active.yaml", "campaign-plan.json")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")


def run_id(root):
    match = re.fullmatch(r"latency-loop-([a-z0-9][a-z0-9-]{0,44})", root.name)
    require(match, "Use a job directory named latency-loop-<lowercase-id>")
    return match[1]


def plan_for(identifier, overlay, engines):
    return dict(id=identifier, reranker_position=True, reranker_position_port=18193, diagnostic_only=True,
                data_disk=True, levels=[64], repeats=2, seconds=60, seed_protocol="historical",
                protocol_id=PROTOCOLS["historical"], candidate_sha=B216, overlay=overlay, engine=None,
                reference_run=dict(id=REFERENCE, gateway_sha256=B216, http_keepalive_seconds=120,
                                   mtp_engine_args=engines, source_sha256=REFERENCE_PINS))


def frozen_reference(folder):
    documents = {}
    for name, digest in REFERENCE_PINS.items():
        raw = (folder / name).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == digest, f"Frozen b216 reference changed: {name}")
        documents[name] = json.loads(raw)
    spec = documents["spec.json"]
    require(spec["id"] == REFERENCE and spec["candidate_sha"] == B216 and spec["seed_protocol"] == "historical"
            and spec["reference_run"]["http_keepalive_seconds"] == 120, "Unexpected b216 reference profile")
    by_role = []
    for role in ("D", "G"):
        arm = documents[f"C64-{REFERENCE}-r2-{role}/manifest.json"]
        require((arm["role"], arm["concurrency"], arm["issue_seconds"], arm["input_sha256"], arm["gateway_sha256"])
                == (role, 64, 60, INPUT, B216), "The b216 reference arm changed")
        engines = arm["engine_identities"]
        require(tuple(engine["port"] for engine in engines) == PORTS, "The b216 reference has unexpected engine ports")
        by_role.append({str(engine["port"]): engine["args"] for engine in engines})
    require(by_role[0] == by_role[1], "The two b216 reference arms use different engine arguments")
    return spec["overlay"], by_role[0]


def stage(root):
    identifier = run_id(root)
    require(not root.exists() and not root.is_symlink(), "Use a new staging directory")
    overlay, engines = frozen_reference(PROJECT / "results" / REFERENCE)
    assets = {name: HERE / name for name in MODULES} | {"state.py": STATE, "candidate.bin": BINARY}
    digests = {name: sha(path) for name, path in assets.items()}
    require(digests["candidate.bin"] == B216, "The frozen b216 gateway changed")
    root.mkdir(mode=0o700)
    for name, path in assets.items():
        shutil.copyfile(path, root / name)
    write(root / "spec.json", plan_for(identifier, overlay, engines))
    write(root / MANIFEST, {**digests, "spec.json": sha(root / "spec.json")})
    return verify_bundle(root)


def verify_bundle(root):
    identifier = run_id(root)
    manifest_path = root / MANIFEST
    require(manifest_path.is_file() and not manifest_path.is_symlink(), "The staged manifest is missing or indirect")
    manifest = read(manifest_path)
    require(set(manifest) == set(MODULES) | {"state.py", "candidate.bin", "spec.json"},
            "The staged file inventory differs")
    for name, digest in manifest.items():
        path = root / name
        require(path.is_file() and not path.is_symlink() and sha(path) == digest, f"Staged file differs: {name}")
    require(manifest["candidate.bin"] == B216 and not any((root / name).exists() or (root / name).is_symlink()
                                                         for name in PREPARED),
            "Use a fresh job directory with the frozen b216 gateway")
    plan = read(root / "spec.json")
    reference = plan["reference_run"]
    engines = reference["mtp_engine_args"]
    require(type(plan["overlay"]) is dict and set(plan["overlay"]) <= {"routing", "cache"}
            and set(engines) == set(map(str, PORTS)) and plan == plan_for(identifier, plan["overlay"], engines),
            "Unexpected reranker placement plan")
    return plan


def verify_resident_source(plan, root, receipt_path, data_disk):
    receipt = read(receipt_path)
    source = Path(receipt["source_job"])
    require(source.is_absolute() and source.resolve(strict=True) == source and source != root
            and source != data_disk and source.is_relative_to(data_disk), "Unexpected resident source directory")
    spec = read(source / "spec.json")
    require(spec.get("candidate_sha") == B216 and spec.get("seed_protocol") == "historical"
            and spec.get("overlay") == plan["overlay"], "Resident b216 plan differs")
    runtime = (source / "runtime.json").read_bytes()
    require(hashlib.sha256(runtime).hexdigest() == receipt.get("retained_service_config_sha256"),
            "Resident runtime differs from its receipt")
    engines = [row for row in json.loads(runtime)["services"] if row.get("port") in PORTS]
    require(len(engines) == len(PORTS) and {str(row["port"]): row["args"] for row in engines}
            == plan["reference_run"]["mtp_engine_args"] and
            all(row["env"].get("VLLM_HTTP_TIMEOUT_KEEP_ALIVE") == "120" for row in engines),
            "Resident engine arguments or HTTP keep-alive differ")


def execute(root):
    require(sys.platform == "linux", "Execution requires the staged D52 Linux job directory")
    require(root.resolve(strict=True) == root and stat.S_IMODE(root.stat().st_mode) == 0o700,
            "The job directory must be private and canonical")
    plan = verify_bundle(root)
    require(not any(name in os.environ for name in ("RC_PRIMARY_VETO_MODE", "ROUTECACHE_PLANNING_POLICY_SHA256",
                                                   "ROUTECACHE_PLANNING_EVIDENCE_JSONL")),
            "An unrelated routing experiment is armed")
    from resident_services import DATA_DISK, RECEIPT
    from resident_reranker_position_trial import run
    from run_pair import BENCH, LOCK, ROOT, prepare_assets, run_pair, save, status

    require(root == ROOT and root != DATA_DISK and root.is_relative_to(DATA_DISK),
            "Stage this trial on the D52 private data volume")
    os.umask(0o077)

    def prepare(verified_plan):
        require(verify_bundle(root) == verified_plan, "The staged plan changed before locked preparation")
        verify_resident_source(verified_plan, root, RECEIPT, DATA_DISK)
        require(sha(BENCH / "campaign.py") == CAMPAIGN and sha(BENCH / "helpers/native.py") == NATIVE,
                "A frozen native benchmark input changed")
        prepare_assets(verified_plan)

    def stop_trial(_signal, _frame):
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        raise KeyboardInterrupt("Placement trial was stopped")

    previous = signal.signal(signal.SIGTERM, stop_trial)
    try:
        return run(plan, root=root, lock_path=LOCK, save=save, status=status, prepare=prepare, pair=run_pair)
    finally:
        signal.signal(signal.SIGTERM, previous)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("stage", help="Assemble a new private bundle from local frozen artifacts").add_argument("directory", type=Path)
    actions.add_parser("preflight", help="Verify a staged bundle without opening D52").add_argument("directory", nargs="?", type=Path, default=HERE)
    actions.add_parser("run", help="Run from the verified staged D52 data-volume job").add_argument("--execute", action="store_true", required=True)
    args = parser.parse_args()
    if args.action == "run":
        return execute(HERE)
    plan = stage(args.directory.absolute()) if args.action == "stage" else verify_bundle(args.directory.resolve(strict=True))
    print(json.dumps(dict(id=plan["id"], staged=True, gateway_sha256=B216, concurrency=64, issue_seconds=60,
                          order=["A-D", "A-G", "B-D", "B-G"], reranker_ports=[18192, 18193])))


if __name__ == "__main__":
    main()
