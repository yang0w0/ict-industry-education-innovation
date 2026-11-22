"""Rebuild the sealed selector in a temporary tree and repeat the first-wave regression offline."""
import argparse
from collections import Counter
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SEALED = ROOT / "routecache-joint4030-offline-20261118"
D52 = ROOT / "routecache-d52-config-20261118"
WORKLOAD = ROOT / "routecache-joint4030-local-20261118" / "inputs" / "main.jsonl"
BASE = "c4858c06f9aac3a03acd4326d6a4a4798a96408f"
DELTA = "7c14cf6d178084f62c8ee11dd89f3ac04000c846c766df3b43c52180678f78a3"
TAIL = "f8e852d6a9f5b06a8813cd40631bbad18463dee11bd6a879634e538152e04dae"
YAML = "41c52edfb1a58d9a6cf57765ec772eabf429591968d7ccfe60e76ad4e5a4e074"
CASES = ("cold", "stale", "fresh_equal", "seed_offset", "fresh_offset")
TESTS = ("TestC64OpeningDiagnostic", "TestNodeConcurrencyLimitsDriveAdmission",
         "TestFirstTokenJointKeepsNativeCapacityAndExplainReadOnly", "TestSharedGPUPreferenceReachesPickAndShadowIsPassive")


def load(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify_inputs():
    build = load(SEALED / "build-receipt.json")
    manifest = load(SEALED / "package-manifest.json")["files"]
    bundle = SEALED / "routecache-joint4030-offline-candidate.tar.gz"
    values = {
        "base_commit": BASE,
        "source_delta_sha256": digest(SEALED / "source-delta.tar.gz"),
        "source_manifest_sha256": digest(SEALED / "source-manifest.json"),
        "candidate_linux_sha256": digest(SEALED / "gateway-candidate"),
        "candidate_bundle_sha256": digest(bundle),
        "joint_enforce_sha256": digest(SEALED / "joint-enforce.json"),
        "validation_yaml_sha256": digest(SEALED / "validation-enforce.yaml"),
        "workload_sha256": digest(WORKLOAD),
        "d52_tail_sha256": digest(D52 / "tail-timebin-summary.json"),
        "d52_topology_sha256": digest(D52 / "configuration-receipt.json"),
        "source_delta_files": build["source_files"],
    }
    require(build["base_commit"] == BASE and values["source_delta_sha256"] == build["source_archive_sha256"] == DELTA,
            "base or sealed source delta changed")
    require(values["candidate_linux_sha256"] == build["binary_sha256"] == manifest["gateway-candidate"]
            and values["candidate_bundle_sha256"] == load(SEALED / "package-validation.json")["archive_sha256"],
            "candidate binary or bundle changed")
    require(values["source_manifest_sha256"] == manifest["source-manifest.json"] and
            values["joint_enforce_sha256"] == manifest["joint-enforce.json"] and values["validation_yaml_sha256"] == YAML,
            "source manifest, map or routing fixture changed")
    require(values["workload_sha256"] == build["benchmark_input_sha256"] and values["d52_tail_sha256"] == TAIL,
            "D52 benchmark inputs changed")
    joint = load(SEALED / "joint-enforce.json")["routing"]["first_token_joint"]
    groups = joint["shared_gpu"]
    topo = load(D52 / "configuration-receipt.json")
    require(joint["mode"] == "enforce" and groups == {n["id"]: n["gpu_uuid"] for n in topo["nodes"]}
            and sorted(Counter(groups.values()).values()) == [2, 2]
            and all(n["native_max_num_seqs"] == 32 and n["context"] == 32768 for n in topo["nodes"]),
            "D52 topology does not match the sealed map or native slots")
    data = load(D52 / "tail-timebin-summary.json")
    rounds = []
    for n in range(1, 4):
        key = f"C64-r{n}-enforce-G"
        window = data[key]
        opening = window["time_bins"]["0-1s"]
        tail = window["slowest_1pct"]
        require(opening["backend_counts"] == dict.fromkeys(groups, 16) and
                opening["ttft_ms"]["n"] == opening["origin_tpot_ms"]["n"] == 64, key)
        rounds.append(dict(window=key, opening=64, backend_counts=opening["backend_counts"],
                           tail=tail["n"], tail_sent_in_first_second=tail["time_bins"]["0-1s"]))
    with WORKLOAD.open("rb") as f:
        body_hashes = [sha256(next(f).rstrip(b"\r\n")).hexdigest() for _ in range(64)]
    return values, groups, rounds, body_hashes


def materialize(repo, temp):
    tree = temp / "src"
    tree.mkdir()
    base_tar = temp / "base.tar"
    subprocess.run(["git", "-C", str(repo), "archive", "--format=tar", "-o", str(base_tar), BASE,
                    "--", "go.mod", "go.sum", "cmd/gateway", "internal"], check=True)
    with tarfile.open(base_tar) as archive:
        archive.extractall(tree, filter="data")
    manifest = load(SEALED / "source-manifest.json")
    with tarfile.open(SEALED / "source-delta.tar.gz") as archive:
        members = archive.getmembers()
        require(len(members) == len(manifest) == 28 and {m.name for m in members} == set(manifest)
                and all(m.isfile() for m in members), "source delta member mismatch")
        archive.extractall(tree, filter="data")
    for name, expected in manifest.items():
        require(digest(tree / name) == expected, f"unsealed source: {name}")
    for src, target in [("opening_test.go", "cmd/gateway/c64_opening_diag_test.go"),
                        ("opening_observer.go", "internal/routing/c64_opening_observer.go")]:
        require(not (tree / target).exists(), "diagnostic path conflicts with sealed source")
        shutil.copyfile(HERE / src, tree / target)
    return tree


def gate(pick, groups):
    if pick["joint_evaluated_delta"] == 0:
        return pick["strategy"], ["probe_bypasses_joint"]
    if not pick["mapped"]:
        return "no_map", ["base_not_mapped"]
    scores = {s["id"]: s for s in pick["scores"]}
    base = scores[pick["before_shared"]]
    peer_id, = [key for key, group in groups.items() if group == groups[base["id"]] and key != base["id"]]
    peer = scores[peer_id]
    flags = []
    for name, s in [("base", base), ("peer", peer)]:
        if not s["ttft_valid"]:
            flags.append(name + ".missing_ttft")
        elif s["ttft_age_ms"] > 5000:
            flags.append(name + ".stale_ttft")
        if not s["tpot_samples"]:
            flags.append(name + ".missing_tpot")
        else:
            if s["tpot_samples"] < 4:
                flags.append(name + ".few_tpot_samples")
            if not 0 <= s["tpot_age_ms"] <= 5000:
                flags.append(name + ".stale_tpot")
            if abs(s["inflight"] + 1 - s["tpot_sample_inflight"]) > 4:
                flags.append(name + ".tpot_load_gap")
        require(s["request_tpot_usable"] == (s["request_tpot_ms"] > 0 and s["tpot_samples"] >= 4
                and 0 <= s["tpot_age_ms"] <= 5000 and abs(s["inflight"] + 1 - s["tpot_sample_inflight"]) <= 4),
                "selector TPOT validity disagrees with recorded guards")
    if peer["inflight"] <= base["inflight"]:
        flags.append("peer_not_busier")
    if peer["cost_ms"] > base["cost_ms"]:
        flags.append("peer_higher_ttft_cost")
    if peer["request_tpot_ms"] > base["request_tpot_ms"]:
        flags.append("peer_higher_tpot")
    require((not flags) == bool(pick["shared_counter_delta"]), f"gate reconstruction mismatch: {pick}")
    if not flags:
        return "redirect", []
    for cause in ("missing", "stale", "few_tpot_samples", "tpot_load_gap", "peer_not_busier",
                  "peer_higher_ttft_cost", "peer_higher_tpot"):
        if any(cause in flag for flag in flags):
            return cause, flags
    raise ValueError(flags)


def summarize(picks, groups, bodies):
    require(len(picks) == len(CASES) * 2 * 64, "wrong pick count")
    results = {}
    for case in CASES:
        rows = {}
        result = {}
        for mapped, arm in [(False, "original"), (True, "mapped")]:
            seq = [p for p in picks if p["scenario"] == case and p["mapped"] == mapped]
            require([p["body_sha256"] for p in seq] == bodies and
                    [p["n"] for p in seq] == [p["held_after_commit"] for p in seq] == list(range(1, 65)) and
                    [p["offset_ms"] for p in seq] == list(range(0, 640, 10)), f"input or occupancy mismatch: {case}/{arm}")
            counts = dict.fromkeys(groups, 0)
            changes = []
            for p in seq:
                require(p["after_shared"] == p["admitted"] and
                        p["shared_counter_delta"] == int(p["before_shared"] != p["admitted"]), "admission mismatch")
                p["outcome"], p["blocking_conditions"] = gate(p, groups)
                counts[p["admitted"]] += 1
                if p["shared_counter_delta"]:
                    changes.append(p["n"])
            require(max(counts.values()) <= 32 and sum(counts.values()) == 64, "budget mismatch")
            result[arm] = dict(admitted=counts, actual_redirects=len(changes), first_redirect=next(iter(changes), None),
                               redirect_picks=changes, outcomes=dict(Counter(p["outcome"] for p in seq)),
                               joint_evaluated=sum(p["joint_evaluated_delta"] for p in seq))
            rows[arm] = seq
        different = []
        for a, b in zip(rows["original"], rows["mapped"], strict=True):
            diff = a["admitted"] != b["admitted"]
            a["sequence_diff"] = b["sequence_diff"] = diff
            if diff:
                different.append(a["n"])
            if a["scores"] == b["scores"]:
                require(a["before_shared"] == b["before_shared"], "ordinary joint choice changed on identical inputs")
        result["sequence_diff_count"] = len(different)
        result["sequence_diff_picks"] = different
        result["first_sequence_diff"] = next(iter(different), None)
        result["sequence_diff_without_actual_redirect"] = sorted(set(different) - set(result["mapped"]["redirect_picks"]))
        result["actual_redirect_without_sequence_diff"] = sorted(set(result["mapped"]["redirect_picks"]) - set(different))
        results[case] = result
    require(results["cold"]["mapped"]["actual_redirects"] == results["stale"]["mapped"]["actual_redirects"]
            == results["fresh_equal"]["mapped"]["actual_redirects"] == 0 and
            results["fresh_offset"]["mapped"]["actual_redirects"] > 0, "negative or positive control failed")
    return results


def save_or_verify(name, contents, destination):
    path = (destination or HERE) / name
    if path.exists():
        require(path.read_bytes() == contents, f"saved {name} differs")
    elif destination:
        destination.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(contents)
    else:
        raise FileNotFoundError(f"{name} missing; pass --out DIR to create results")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=ROOT / "routecache-stage-delivery-20261106" / "ch15-main",
                        help="local Git checkout containing the base commit")
    parser.add_argument("--out", type=Path, help="write results to this directory (default: verify saved results)")
    args = parser.parse_args()
    values, groups, rounds, bodies = verify_inputs()
    with tempfile.TemporaryDirectory(prefix="rc-c64-opening-") as tmp:
        temp = Path(tmp)
        tree = materialize(args.repo, temp)
        env = dict(os.environ, GOTOOLCHAIN="go1.27.4", GOWORK="off", GOPROXY="off", GOFLAGS="",
                   OPENING_INPUT=str(WORKLOAD), OPENING_CONFIG=str(SEALED / "validation-enforce.yaml"),
                   OPENING_GROUPS=json.dumps(groups))
        command = ["go", "test", "-count=1", "-tags=c64diagnostic", "-run", "^("+"|".join(TESTS)+")$",
                   "./cmd/gateway", "./internal/routing"]
        for run in (1, 2):
            trace = temp / f"picks-{run}.jsonl"
            subprocess.run(command, cwd=tree, env=dict(env, OPENING_TRACE=str(trace)), check=True)
        first = (temp / "picks-1.jsonl").read_bytes()
        require(first == (temp / "picks-2.jsonl").read_bytes(), "two independent Go test processes diverged")
    picks = [json.loads(line) for line in first.splitlines()]
    results = summarize(picks, groups, bodies)
    trace = b"".join((json.dumps(p, separators=(",", ":"), ensure_ascii=False)+"\n").encode() for p in picks)
    programs = {name: digest(HERE / name) for name in ("opening_test.go", "opening_observer.go", "replay.py")}
    receipt = dict(inputs=values, diagnostic_sha256=programs, go_toolchain=env["GOTOOLCHAIN"], topology=groups,
                   node_slots=32, real_d52=rounds,
                   protocol=dict(workload_rows="main.jsonl 1..64 in file order", issued_step_ms=10,
                                 first_token_events_in_burst=0, releases_in_burst=0, seed_tpot_ms=50,
                                 tpot_samples_per_delta=10, equal_ttft_ms=1000, offset_ttft_a_b_ms=[1000, 1050],
                                 signal_max_age_ms=5000, tpot_max_inflight_delta=4, tpot_min_samples=4,
                                 stale_seed_age_ms=6000, scoped_test_command=command),
                   trace_rows=len(picks), trace_sha256=sha256(trace).hexdigest(), identical_independent_runs=2,
                   tests=list(TESTS), scenarios=results)
    save_or_verify("picks.jsonl", trace, args.out)
    save_or_verify("receipt.json", (json.dumps(receipt, indent=2, ensure_ascii=False)+"\n").encode(), args.out)
    for case, result in results.items():
        m = result["mapped"]
        print(case, "actual", m["actual_redirects"], "first", m["first_redirect"], "seq_diff",
              result["sequence_diff_count"], "nodes", list(m["admitted"].values()), "outcomes", m["outcomes"])
    print("PASS", len(picks), "picks per run;", "trace SHA-256", receipt["trace_sha256"])


if __name__ == "__main__":
    main()
