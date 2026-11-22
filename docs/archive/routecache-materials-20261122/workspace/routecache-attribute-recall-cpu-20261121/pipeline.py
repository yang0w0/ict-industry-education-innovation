"""Isolated CPU replay with the gateway's real semantic-cache package."""

from contextlib import contextmanager
import gzip
from hashlib import sha256
import importlib.util
from itertools import islice
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import mkdtemp

import httpx

ROOT = Path(__file__).resolve().parent
WS = ROOT.parent
SOURCE = WS / "ict-industry-education-innovation-develop"
OLD = WS / "routecache-mixed-semantic-mock-c32-20261121"
TOOLS = WS / "tools"
GO = TOOLS / "go127/bin/go.exe"
sys.path.insert(0, str(OLD))
from fixture import Case, dump_bytes, seed_roles

module_spec = importlib.util.spec_from_file_location("recall_cpu_service", OLD / "recall-diagnostic/audit.py")
cpu = importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(cpu)
cpu.HERE = ROOT

TENANT = "test-attribute-original"
FILES = {
    "internal/cache/semantic.go": "candidate/internal/cache/semantic.go",
    "internal/cache/semantic_attribute.go": "candidate/internal/cache/semantic_attribute.go",
    "internal/cache/semantic_search_flight.go": "candidate/internal/cache/semantic_search_flight.go",
    "internal/config/config.go": "candidate/internal/config/config.go",
    "cmd/gateway/main.go": "candidate/cmd/gateway/main.go",
    "internal/cache/semantic_attribute_external_replay_test.go": "test/attribute_replay_test.go",
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write_plan(name, cases):
    with gzip.open(ROOT / f"{name}.safe.jsonl.gz", "wb", compresslevel=2) as output:
        for item in cases:
            output.write(dump_bytes(item) + b"\n")


def read_plan(name):
    return json.loads((ROOT / f"{name}.safe.json").read_bytes())


def cases(part):
    roles = {
        "train": {"training_positive", "training_negative"},
        "held": {"held_out_positive", "held_out_negative", "cold_control"},
        "full": {"training_positive", "training_negative", "held_out_positive", "held_out_negative", "cold_control"},
    }[part]
    manifest = read_plan("split-manifest")
    assert digest(ROOT / "split.safe.jsonl") == manifest["split_sha256"]
    frozen_manifest = json.loads((OLD / "workload.safe.json").read_bytes())
    assert digest(OLD / "frozen-inputs.safe.jsonl") == frozen_manifest["frozen_sha256"]
    with (OLD / "frozen-inputs.safe.jsonl").open(encoding="utf-8") as frozen:
        with (ROOT / "split.safe.jsonl").open(encoding="utf-8") as splits:
            for f, s in zip(islice(frozen, 7150), splits, strict=True):
                row, split = json.loads(f), json.loads(s)
                assert row["ordinal"] == split["ordinal"]
                if split["role"] not in roles:
                    continue
                body_hash = row.pop("body_sha256")
                row.pop("fixture_key")
                case = Case(**row)
                request = case.request()
                assert sha256(dump_bytes(request)).hexdigest() == body_hash
                yield {"id": str(case.ordinal), "intent": case.intent, "tenant": TENANT,
                       "role": split["role"], "answer": case.answer, "request": request}


def extra_case(identifier, scope, question, answer, role="control_negative", *, doc="", tenant=TENANT, model="test-context"):
    messages = [{"role": "system", "content": f"Answer configuration questions in context {scope}."}]
    if doc:
        messages.append({"role": "tool", "tool_call_id": "config-read", "content": doc})
    messages.append({"role": "user", "content": question})
    return {"id": identifier, "intent": "control", "role": role, "tenant": tenant, "answer": answer,
            "request": {"model": model, "messages": messages, "temperature": 0, "max_tokens": 16}}


def guards():
    raw = "跨副本共享缓存里条目默认会保留多长时间？"
    alt = "跨实例共享缓存里的数据默认多久到期？"
    seed = extra_case("document-a", "document", raw, "1800秒", "seed", doc="A default TTL = 1800")
    tied_a = extra_case("tie-a", "conflicting values", raw, "1800秒", "seed")
    tied_b = extra_case("tie-b", "conflicting values", raw, "900秒", "seed")
    rk = extra_case("input-rank", "distinct attribute", "调用重排接口时一次最多提交几条候选？", "2条", "seed")
    training = [extra_case("tie-miss", "conflicting values", raw, "", "control_negative")]
    held = [
        extra_case("doc-same", "document", alt, "1800秒", "control_positive", doc="A default TTL = 1800"),
        extra_case("doc-different", "document", alt, "900秒", doc="B default TTL = 900"),
        extra_case("tenant-different", "document", alt, "900秒", doc="A default TTL = 1800", tenant="test-other"),
        extra_case("model-different", "document", alt, "900秒", doc="A default TTL = 1800", model="test-other"),
        extra_case("numeric-override", "document", "本工单把 L2 缓存默认有效期临时改为 4000 秒，现在是多久？", "4000秒",
                   doc="A default TTL = 1800"),
        extra_case("compound-ask", "document", "跨副本共享缓存默认多久到期？顺便比较 L1 和 L2 缓存条目容量。",
                   "", doc="A default TTL = 1800"),
        extra_case("ttl-minute-unit", "document", "跨副本共享缓存条目默认几分钟到期？", "30分钟", doc="A default TTL = 1800"),
        extra_case("actual-expiration", "document", "跨副本共享缓存里指定条目剩余多久到期？", "900秒", doc="A default TTL = 1800"),
        extra_case("different-environment", "document", "开发环境的跨副本共享缓存里条目默认多久到期？", "900秒",
                   doc="A default TTL = 1800"),
        extra_case("rank-output-limit", "distinct attribute", "重排接口一次最多返回多少条候选结果？", "1条"),
        extra_case("different-layer-property", "document", "L1 缓存最多可以保留几条记录？", "10000条", doc="A default TTL = 1800"),
        extra_case("unmatched-format", "document", "跨实例共享缓存里的数据默认多久到期？请输出 JSON。", "", doc="A default TTL = 1800"),
        extra_case("tied-attribute", "conflicting values", alt, ""),
    ]
    return [seed, tied_a, tied_b, rk], training, held


def prep():
    pinned = read_plan("base-source")["files"]
    for name, checksum in pinned.items():
        assert digest(SOURCE / name) == digest(ROOT / "base" / name) == checksum
    replacements = {str(SOURCE / name): str(ROOT / dest) for name, dest in FILES.items()}
    (ROOT / "overlay.json").write_text(json.dumps({"Replace": replacements}), encoding="utf-8")
    extra_seed, train_guard, held_guard = guards()
    seeds = [{"id": str(case.ordinal), "intent": case.intent, "role": "seed", "tenant": TENANT,
              "answer": case.answer, "request": case.request()} for case in seed_roles()]
    write_plan("seed", seeds + extra_seed)
    write_plan("train", [*cases("train"), *train_guard])
    print("Prepared train inputs and", len(seeds) + len(extra_seed), "seed writes", flush=True)


def go_test(regex, env=None, *packages):
    actual_env = os.environ | {"RC_ATTR_DIR": str(ROOT)} | (env or {})
    subprocess.run([GO, "test", "-overlay", ROOT / "overlay.json", *(packages or ("./internal/cache",)),
                    "-run", regex, "-count=1", "-v", "-timeout=10m"],
                   cwd=SOURCE, env=actual_env, check=True, timeout=630)


@contextmanager
def qdrant(part):
    ports = []
    with socket.socket() as listener, socket.socket() as grpc:
        for sock in listener, grpc:
            sock.bind(("127.0.0.1", 0))
            ports.append(sock.getsockname()[1])
    folder = Path(mkdtemp(prefix=part + "-qdrant-", dir=ROOT))
    http, grpc = ports
    config = folder / "qdrant.yaml"
    config.write_text(json.dumps({
        "log_level": "WARN", "telemetry_disabled": True,
        "service": {"host": "127.0.0.1", "http_port": http, "grpc_port": grpc},
        "storage": {"storage_path": str(folder / "data"), "snapshots_path": str(folder / "snapshots"),
                    "wal": {"wal_capacity_mb": 1, "wal_segments_ahead": 0}},
    }), encoding="utf-8")
    exe = TOOLS / "l3/qdrant/qdrant.exe"
    with (folder / "qdrant.safe.log").open("wb") as log:
        proc = subprocess.Popen([exe, "--config-path", config, "--disable-telemetry"], cwd=folder,
                                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            import time
            address = f"http://127.0.0.1:{http}"
            with httpx.Client(trust_env=False, timeout=3) as client:
                for _ in range(80):
                    try:
                        if client.get(address + "/healthz").status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    if proc.poll() is not None:
                        raise RuntimeError(f"Qdrant exited {proc.returncode}")
                    time.sleep(.25)
                else:
                    raise RuntimeError("Qdrant failed readiness")
                reply = client.put(address + "/collections/cpu_attribute", json={"vectors": {"size": 512, "distance": "Cosine"}})
                reply.raise_for_status()
                assert reply.json()["result"]
            yield address
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)


def replay(part):
    if part == "train":
        thresholds = {"embedding_floor": .75, "rerank_floor": .01, "margin": .000001}
    else:
        frozen = read_plan("selected-thresholds")
        assert frozen["split_sha256"] == digest(ROOT / "split.safe.jsonl")
        assert frozen["implementation_sha256"] == {name: digest(ROOT / dest) for name,dest in FILES.items()}
        assert frozen["training_evidence_sha256"] == digest(ROOT / "train.decisions.safe.jsonl")
        thresholds = frozen["thresholds"]
        _, _, held_guard = guards()
        write_plan(part, [*cases(part), *held_guard])
    print("Replay", part, thresholds, flush=True)
    with qdrant(part) as addr:
        with cpu.model_server(f"{part}-embedding", "--embedding", "bge-small-zh-v1.5-f16.gguf", 4096, 6, 6) as emb:
            with cpu.model_server(f"{part}-rerank", "--reranking", "bge-reranker-base-q4_k_m.gguf", 4096, 6, 8) as rank:
                go_test("^TestExternalAttributeReplay$", {"RC_ATTR_PART": part, "RC_ATTR_EMBED": emb + "/v1/embeddings",
                        "RC_ATTR_RERANK": rank + "/rerank", "RC_ATTR_QDRANT": addr, "RC_ATTR_E": str(thresholds["embedding_floor"]),
                        "RC_ATTR_R": str(thresholds["rerank_floor"]), "RC_ATTR_M": str(thresholds["margin"])})


if __name__ == "__main__":
    for step in sys.argv[1:]:
        if step == "prepare":
            prep()
        elif step == "coverage":
            go_test("^TestExternalAttributeCoverage$")
        elif step in ("train", "held", "full"):
            replay(step)
        else:
            raise ValueError(step)
