"""Attest the owned GPU1 coalescing clone and its only A/B setting."""

import hashlib
import hmac
import json
import os
from pathlib import Path
import re

from batch_stage import BUILD_RECEIPT, D52_JOB, HEADER, PATCH, PREFLIGHT_SHA, SERVER
import extra_reranker as owned
import planning_policy_trial as planning
from reranker_numa_trial import maps, settings


MODE_ENV = "ROUTECACHE_RERANK_COALESCE_384"
ARTIFACTS = tuple("extra-reranker-gpu1-512" + suffix for suffix in (".log", "-attempt.json", "-cache"))
PROBE_PREFIX = re.compile(rb"routecache_rerank_coalesce_384: enabled=(\d+) n_batch=(\d+) n_ubatch=(\d+)")
FIRST_SPLIT = re.compile(rb"routecache_rerank_coalesce_384: first_split tokens=(\d+) slices=(\d+) first=(\d+)")
SLOT = re.compile(rb"\bload_model: id\s+(\d+) \| task -1 \| new slot, n_ctx = (\d+)")


def build_proof(root, expected_sha):
    binary, receipt = (root / name for name in (SERVER, BUILD_RECEIPT))
    planning.require(all(path.is_file() and not path.is_symlink() for path in (binary, receipt))
                     and os.access(binary, os.X_OK) and planning.sha(binary) == expected_sha != owned.CUPTI_EXECUTABLE_SHA,
                     "The reviewed RB1 server binary or build receipt differs")
    proof = planning.read(receipt)
    planning.require(proof.get("schema") == "routecache.reranker-rb1.server-build.v1"
                     and proof.get("compiled") == ["server-context.cpp"]
                     and proof.get("preflight_sha256") == PREFLIGHT_SHA and proof.get("binary_sha256") == expected_sha
                     and proof.get("binary") == str(binary) and proof.get("patch_sha256") == planning.sha(root / PATCH)
                     and proof.get("source_sha256", {}).get(HEADER) == planning.sha(root / HEADER)
                     and isinstance(proof.get("loaded"), dict) and bool(proof["loaded"]),
                     "The isolated server build witness is unbound")
    return proof


def profiler_free(env):
    return not any(key in ("LD_PRELOAD", "LD_AUDIT") or
                   key.startswith(("CUDA_INJECTION", "NV_INJECTION", "ROUTECACHE_CUPTI_", "ROUTECACHE_TS1_"))
                   for key in env)


def configure_clone(root, inherited, receipt, choice):
    planning.require(root == Path(str(D52_JOB)) and type(choice["enabled"]) is bool
                     and receipt["executable_sha256"] == owned.CUPTI_EXECUTABLE_SHA
                     and receipt["model_sha256"] == owned.CUPTI_MODEL_SHA
                     and MODE_ENV not in inherited and profiler_free(inherited),
                     "The inherited resident reranker or isolated RB1 launch differs")
    return dict(executable=str(root / SERVER), binary_sha256=choice["binary_sha256"], enabled=choice["enabled"])


def start_witness(prefix, enabled):
    mode = [tuple(map(int, fields)) for fields in PROBE_PREFIX.findall(prefix)]
    slots = [tuple(map(int, fields)) for fields in SLOT.findall(prefix)]
    n_ctx = set(re.findall(rb"\bllama_context:\s+n_ctx_seq\s*=\s*(\d+)\b", prefix))
    cuda = re.search(rb"CUDA : ARCHS = 1200 \| USE_GRAPHS = 1", prefix)
    pooling = set(re.findall(rb"llama_init_from_model: model default pooling_type is \[-?\d+\], but \[(\d+)\] was specified",
                             prefix))
    noncausal = set(re.findall(rb"\bllama_context:\s+causal_attn\s*=\s*(\d+)", prefix))
    planning.require(mode == [(int(enabled), 512, 512)] and sorted(slots) == [(i, 512) for i in range(16)]
                     and n_ctx == {b"512"} and cuda is not None and pooling == {b"4"} and noncausal == {b"0"},
                     "RB1 mode, actual batching, 16×512 slot context or CUDA RANK startup differs")
    return dict(enabled=enabled, n_batch=512, n_ubatch=512, slots=16, per_slot_context=512, cuda_graphs=True, pooling="rank")


def split_witness(raw, *, enabled):
    rows = [tuple(map(int, fields)) for fields in FIRST_SPLIT.findall(raw)]
    if not enabled:
        return None if not rows else False
    if len(rows) != 1:
        return False
    total, slices, first = rows[0]
    if not (384 < total <= 512 and 2 <= slices <= 512 and 0 < first < total):
        return False
    return dict(total_tokens=total, slices=slices, first_slice_tokens=first)


def snapshot(extra, proof, comparison_key, *, enabled):
    process = owned.resident.process(extra.receipt["pid"], extra.receipt["birth"])
    original = owned.resident.process(extra.original["pid"], extra.original["created"])
    _, _, current = extra.verify(require_drained=True)
    original_maps, extra_maps = maps(original.pid), maps(process.pid)
    expected = {Path(row["path"]): row["sha256"] for row in proof["loaded"].values()}
    planning.require(original_maps == extra_maps and expected.keys() <= extra_maps
                     and all(planning.sha(path) == digest for path, digest in expected.items()),
                     "Temporary and resident llama/ggml/CUDA mappings differ from the reviewed providers")
    with extra.log.open("rb") as stream:
        prefix = stream.read(1024 * 1024)
    launch = start_witness(prefix, enabled)
    threads = settings(extra)
    env = process.environ()
    planning.require(env.pop(MODE_ENV, None) == str(int(enabled)) and profiler_free(env)
                     and env.get("CUDA_VISIBLE_DEVICES") == "1"
                     and extra.startup["n_batch"] == extra.startup["n_ubatch"] == 512
                     and extra.startup["offload"] == "13/13"
                     and current["original_gpu_resident_models"] == 6,
                     "Owned GPU1 launch identity or batch settings differ")
    signature = json.dumps([process.cmdline(), env], sort_keys=True, ensure_ascii=True).encode()
    identity = dict(signature=hmac.new(comparison_key, signature, hashlib.sha256).hexdigest(),
                    originals=extra.receipt["original_identities"],
                    original_pid=original.pid, affinity=extra.receipt["cpu_affinity"], threads=threads,
                    model_sha256=extra.receipt["model_sha256"], executable_sha256=extra.receipt["executable_sha256"],
                    library_sha256={str(path): digest for path, digest in expected.items()})
    temporary = {key: current["extra_reranker"][key] for key in ("api_pid", "birth", "port", "gpu_index")}
    return dict(startup=launch, identity=identity, temporary=temporary)


def preserve_launch(root, destination):
    for name in ARTIFACTS:
        source, target = root / name, destination / name
        planning.require(source.exists() and not source.is_symlink() and not os.path.lexists(target),
                         "Owned clone launch artifacts changed")
        source.rename(target)
