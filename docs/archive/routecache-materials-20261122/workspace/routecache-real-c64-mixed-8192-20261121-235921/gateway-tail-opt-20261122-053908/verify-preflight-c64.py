"""Validate the frozen C64 preflight before releasing the benchmark runner."""
import hashlib
import json
from pathlib import Path


def sha(path):
    with Path(path).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def verify():
    raw = Path("preflight.json").read_bytes()
    p = json.loads(raw)
    deploy = json.loads(Path("deployment.json").read_text(encoding="utf-8"))
    build = json.loads(Path("build.json").read_text(encoding="utf-8"))
    expected_probes = {"run-000002", "run-000110", "run-000211"}
    assert p["gateway_semantic_probe_passed"]
    evidence = p["gateway_semantic_probe"]
    assert len(evidence) == len(expected_probes)
    assert {r["id"] for r in evidence if r["cache_layer"] == "L3" and r["units"] > 0} == expected_probes
    assert len(p["backend_smoke"]) == 4 and all(r["units"] > 0 for r in p["backend_smoke"])
    assert len(p["models"]) == 4 and all(any(m["max_model_len"] == 8192 for m in row["data"]) for row in p["models"])
    capacities = p["kv_capacity_tokens_by_replica"]
    assert len(capacities) == 4 and len(set(capacities)) == 1 and capacities[0] > 0
    assert p["embedding_dimension"] == 512 and p["semantic_profiles"] >= 1
    assert p["gateway_exact_replay"]["cache_layer"] in ("L1", "L2")
    assert p["gateway_origin"]["cache_layer"] is None and p["gateway_origin"]["units"] > 0
    assert deploy["reranker_device"] == "cpu" and deploy["context_limit"] == 8192
    assert deploy["l3_profile"]["fast_accept_cosine"] >= .95
    assert deploy["reranker_max_concurrent_documents"] <= deploy["reranker_parallel"]
    for file, key in (("gateway-linux-amd64", "gateway_sha256"), ("config.blueprint.yaml", "profile_sha256"),
                      ("embedding_server.py", "embedding_sha256")):
        assert sha(file) == build[key] == deploy["build"][key], key

    receipt = hashlib.sha256(raw).hexdigest()
    temporary = Path("start-gateway.sha256.new")
    temporary.write_text(receipt + "\n", encoding="ascii")
    temporary.replace("start-gateway.sha256")
    print(f"Verified four origins, exact replay, three L3 answers, and deployment hashes. Receipt {receipt}")


if __name__ == "__main__":
    verify()
