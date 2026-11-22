"""Future ticket-bound native intake; not executed during offline preparation."""
import copy
import hashlib
import json
import shutil
import socket
from pathlib import Path
import base as c
from controller import authorization, read, sha

def filemap(root):
    return {path.relative_to(root).as_posix(): sha(path) for path in root.rglob("*") if path.is_file()}

def prepare(E, runtime):
    bindings, ticket = authorization()
    assert Path(ticket["runtime_root"]).resolve() == runtime.resolve()
    assert not runtime.exists(), "new private runtime only; no retries or bank reuse"
    candidate = bindings["candidate"]
    assert sha(E.parent.parent / "round08-screen-predeclaration.json") == bindings["predeclaration_sha256"]
    assert sha(candidate["patch_path"]) == candidate["patch_sha256"]
    assert sha(candidate["source_pins_path"]) == candidate["source_pins_sha256"]
    pins = read(candidate["source_pins_path"])
    assert filemap(Path(candidate["source_path"])) == pins
    assert sha(candidate["build_receipt_path"]) == candidate["build_receipt_sha256"]
    build = read(candidate["build_receipt_path"])
    assert build["status"] == candidate["build_status"] and build["status"].startswith("PASS")
    assert build["binary"]["sha256"] == candidate["binary_sha256"]
    assert sha(candidate["root_qualification_path"]) == candidate["root_qualification_sha256"]
    qualification = read(candidate["root_qualification_path"])
    status = qualification[candidate["qualification_status_field"]]
    assert status == candidate["qualification_status"] and status.startswith(("ACCEPT", "PASS", "QUALIFIED"))
    for label in ("control", "candidate"):
        assert sha(bindings[label]["binary_path"]) == bindings[label]["binary_sha256"]
    assert bindings["control"]["binary_sha256"] == "cdf05facca15d8df634968b99d2ee762fcb3f3ad48c821b6e74eee58a1dc7a50"
    prior = read(E.parent / "int4-b-dg-round04/intake.json")
    for path, expected in prior["pins"].items():
        assert sha(path) == expected
    baseline_path = E.parent / "int4-b-dg-round04/B.json"
    assert sha(baseline_path) == "d18596d659e68bd9b18796fca57f0989fd8b177393f2dc8872297f2678c86c9e"
    assert sha(c.NATIVE / "bin/shared-gpu.exe") == "3c7b09c198db79a0dc8fc559348fa71ce47a8901112f9813345e8cb539c3b814"
    baseline = read(baseline_path)
    score, function = read(E / "B.json"), read(E / "functional-config.json")
    expected = copy.deepcopy(baseline)
    expected.setdefault("metrics", {}).setdefault("latency_phases", {})["enabled"] = False
    assert score == expected
    expected = copy.deepcopy(score)
    expected["metrics"]["latency_phases"]["enabled"] = True
    assert function == expected and score["routing"]["log_decisions"] is False
    assert score["cache"]["l3"]["sync_budget_ms"] == 1000 and score["cache"]["read_only"] is False
    assert score["cache"]["l3"]["query_memo"] == dict(enabled=False) and score["routing"]["ttft_normalize_ms"] == 3000
    assert sha(E / "profile/qwen38-27b-2xa100-int4.json") == prior["runtime_profile_sha256"]
    xx = [json.loads(line) for line in (c.AS / "inputs/inputs.jsonl").read_text("utf-8").splitlines()]
    yy = [json.loads(line) for line in (c.AS / "inputs/labels.jsonl").read_text("utf-8").splitlines()]
    assert len(xx) == len(yy) == 65536
    digest = hashlib.sha256()
    for row in xx:
        p = row["payload"]
        assert p["model"] == "test-retrieval-opt" and p["max_tokens"] == 128 and "mock_input_units" not in p
        digest.update(c.canon({key: value for key, value in p.items() if key != "model"}) + b"\n")
    assert digest.hexdigest() == prior["nonmodel_ordered_payload_sha256"]
    assert yy[7]["cohort"] == yy[1]["cohort"] == "REPEAT"
    for phase in ("functional", "A1", "B1", "B2", "A2"):
        assert not (E / phase).exists()
    for port in c.PORTS:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", port))
    assert shutil.disk_usage(E).free >= 5 * 1728783901 + 512 * 2**20
    runtime.mkdir()
    (runtime / "OWNER.json").write_text(json.dumps(dict(artifact=str(E), ticket=str(bindings["native_ticket_path"]))), encoding="utf-8")
    (E / "bin").mkdir()
    for label in ("control", "candidate"):
        dest = E / "bin" / ("gateway-" + label + ".exe")
        shutil.copy2(bindings[label]["binary_path"], dest)
        assert sha(dest) == bindings[label]["binary_sha256"] and dest.stat().st_nlink == 1
    c.save("native-intake.json", dict(ticket_sha256=bindings["native_ticket_sha256"], predeclaration_sha256=bindings["predeclaration_sha256"],
        bindings=bindings, full_candidate_source_pins=pins, config_score_sha256=sha(E / "B.json"), functional_config_sha256=sha(E / "functional-config.json"),
        frozen_asset_pins=prior["pins"], score_observationOFF_both=True, pprof_goroutine_M13trace=False, runtime_root=str(runtime),
        phases=["functional", "A1/G", "B1/G", "B2/G", "A2/G"], banks="5fresh original INITIAL full1327SHA/nlink1 verified by unchanged setup before each service",
        original4primes_excluded=True, all_startup_first32_retained=True, C=32, dispatch_seconds=60, grace_seconds=120,
        source_and_qualification_verified=True, formal_pairs=0, real_GPU="NOT_RUN"))
    return score, function, xx, yy
