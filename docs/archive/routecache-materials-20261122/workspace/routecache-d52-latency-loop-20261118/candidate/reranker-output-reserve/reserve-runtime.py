"""Attest the temporary reranker with an exec-scoped private libllama."""

import hashlib
import hmac
import json
from pathlib import Path
import re

from build_provider import COMPILE_SHA, CONTEXT_SHA, JOB, LIBRARY, ORIGINAL_SHA, PATCH, PROOF, checked_file
import extra_reranker as owned
import planning_policy_trial as planning
from reranker_numa_trial import maps, settings
from reserve_witness import BYTES_PER_ROW, NATIVE_BATCH, check_startup


MODE_ENV = "ROUTECACHE_RERANK_OUTPUT_PREALLOC"
PROVIDER_ENV = "ROUTECACHE_RERANK_OUTPUT_PROVIDER"
PROMPT_BATCH = re.compile(rb"prompt done, n_tokens = \d+, batch\.n_tokens = (\d+)\b")


def build_proof(root, expected_sha):
    path, library = root / PROOF, root / LIBRARY
    planning.require(all(file.is_file() and not file.is_symlink() for file in (path, library))
                     and checked_file(library, expected_sha) != ORIGINAL_SHA, "Private reserve provider or receipt differs")
    proof = planning.read(path)
    planning.require(proof.get("schema") == "routecache.reranker-output-reserve.build.v1"
                     and proof.get("compiled") == ["llama-context.cpp"]
                     and proof.get("original_reproduced") is True and proof.get("abi_equal") is True
                     and proof.get("original_sha256") == ORIGINAL_SHA and proof.get("compile_db_sha256") == COMPILE_SHA
                     and proof.get("context_sha256") == CONTEXT_SHA and proof.get("patch_sha256") == checked_file(root / PATCH)
                     and proof.get("candidate") == str(library) and proof.get("candidate_sha256") == expected_sha
                     and proof.get("original_executable_sha256") == owned.CUPTI_EXECUTABLE_SHA,
                     "The reviewed provider build or unchanged executable is unbound")
    return proof


def profiler_free(env):
    return not any(key in ("LD_PRELOAD", "LD_AUDIT") or
                   key.startswith(("CUDA_INJECTION", "NV_INJECTION", "ROUTECACHE_CUPTI_", "ROUTECACHE_TS1_"))
                   for key in env)


def configure_clone(root, inherited, receipt, choice):
    from psutil import virtual_memory

    mode = choice["enabled"]
    library = root / LIBRARY
    planning.require(str(root) == JOB and type(mode) is bool and not {MODE_ENV, PROVIDER_ENV} & inherited.keys()
                     and profiler_free(inherited) and library.resolve(strict=True) == library
                     and receipt["executable_sha256"] == owned.CUPTI_EXECUTABLE_SHA
                     and receipt["model_sha256"] == owned.CUPTI_MODEL_SHA,
                     "Original GPU1 identity or private reserve launch differs")
    checked_file(library, choice["library_sha256"])
    if mode:
        planning.require(virtual_memory().available >= BYTES_PER_ROW * NATIVE_BATCH,
                         "Host memory cannot cover the requested pinned reservation")
    return {MODE_ENV: str(int(mode)), PROVIDER_ENV: str(library), "LD_PRELOAD": str(library)}


def snapshot(extra, proof, comparison_key, *, enabled):
    process = owned.resident.process(extra.receipt["pid"], extra.receipt["birth"])
    original = owned.resident.process(extra.original["pid"], extra.original["created"])
    _, _, current = extra.verify(require_drained=True)
    orig_lib = Path(extra.executable).parent / LIBRARY
    candidate = Path(proof["candidate"])
    old_maps, new_maps = maps(original.pid), maps(process.pid)
    planning.require(orig_lib in old_maps and candidate not in old_maps
                     and new_maps == (old_maps - {orig_lib}) | {candidate},
                     "Temporary loader changed more than libllama")
    checked_file(orig_lib, ORIGINAL_SHA)
    checked_file(candidate, proof["candidate_sha256"])
    expected = proof["unchanged_mappings"]
    cuda_hashes = {str(file): checked_file(file, expected.get(str(file))) for file in sorted(old_maps - {orig_lib})}
    launch = check_startup(extra.log, preallocate=enabled)
    env = process.environ()
    planning.require(env.pop(MODE_ENV, None) == str(int(enabled))
                     and env.pop("LD_PRELOAD", None) == env.get(PROVIDER_ENV) == str(candidate)
                     and profiler_free(env) and env.get("CUDA_VISIBLE_DEVICES") == "1"
                     and current["original_gpu_resident_models"] == 6,
                     "The temporary reranker inherited an unrelated or profiled launch")
    signature = json.dumps([process.cmdline(), env], sort_keys=True, ensure_ascii=True).encode()
    identity = dict(signature=hmac.new(comparison_key, signature, hashlib.sha256).hexdigest(),
                    originals=extra.receipt["original_identities"], original_pid=original.pid,
                    affinity=extra.receipt["cpu_affinity"], threads=settings(extra), model_sha256=extra.receipt["model_sha256"],
                    executable_sha256=extra.receipt["executable_sha256"], private_library_sha256=proof["candidate_sha256"],
                    unchanged_library_sha256=cuda_hashes)
    temporary = {key: current["extra_reranker"][key] for key in ("api_pid", "birth", "port", "gpu_index")}
    return dict(startup=dict(launch, enabled=enabled), identity=identity, temporary=temporary)


def pre_native_batches(path, end):
    # The original server's prompt-completion INFO exposes the assembled batch size.
    planning.require(0 < end <= 16 * 1024 * 1024, "The pre-native reranker log cut is unbounded")
    with path.open("rb") as stream:
        data = stream.read(end)
    sizes = [int(value) for value in PROMPT_BATCH.findall(data)]
    complete = len(data) == end and data.endswith(b"\n") and len(sizes) == data.count(b"prompt done,")
    maximum = max(sizes, default=None)
    return dict(passed=bool(complete and sizes and all(0 < size < NATIVE_BATCH for size in sizes)),
                observed_prompt_completions=len(sizes), max_observed_assembled_tokens=maximum,
                bytes=end, sha256=hashlib.sha256(data).hexdigest())


def preserve_launch(root, destination):
    from reranker_numa_trial import preserve_launch as preserve

    preserve(root, destination)
