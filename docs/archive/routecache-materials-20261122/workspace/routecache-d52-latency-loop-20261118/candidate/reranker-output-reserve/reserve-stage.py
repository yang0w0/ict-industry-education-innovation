"""Stage the fixed-window output-reserve diagnostic and its private provider build."""

import argparse
import json
from pathlib import Path, PurePosixPath
import shutil
import sys

from build_provider import JOB, PATCH, PINNED, PINNED_SHA


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
RUNNER = PROJECT / "runner"
if (RUNNER / "planning_policy_trial.py").is_file():
    sys.path.insert(0, str(RUNNER))
import planning_defer_trial as defer
import planning_policy_trial as planning


D52_JOB = PurePosixPath(JOB)
GATEWAY_SHA = defer.NO_SPEC_SHA
MODULES, GATEWAY, _ = defer.bundle_spec(False, no_speculation_ab=True)
MODULES += ("reranker_launch_trial.py", "reranker_numa_trial.py")
SCORE_REF = "reserve-warm-reference.json"
SCORE_SHA = "285d0e761639ecaaf3764a3e17d59a288556f7b03d975d7be9e3b3cd4c931218"
FROZEN = {
    "batch_trial.py": "4f63c76944cff44b16aeed1a1e15e77c3c03f352106b57410f2a9326db4816f6",
    "batch_report.py": "68cee1c207c604e7cde161284cb1fa93f75807c213b4ed2c0affcec3bba85182",
    "batch_domain.py": "98df142d0dd0474b45dba3d2d7a2e34a917ac35d4eeaaddd4c5018e82a836fbe",
    "batch_probe.py": "5a2cec9f0c10a207eeb69629a47678e42386bd893a8a2ff990eedaf01de6f5b8",
}
LOCAL = ("reserve_stage.py", "reserve_runtime.py", "reserve_witness.py", "build_provider.py", PATCH)
INVENTORY = set((*MODULES, *LOCAL, "reserve_trial.py", "reserve_report.py", "batch_probe.py", "batch_domain.py",
                 PINNED, SCORE_REF, "state.py", "candidate.bin"))


def anchored(source, *edits):
    for old, new in edits:
        planning.require(source.count(old) == 1, f"Frozen reserve staging anchor changed: {old.splitlines()[0]}")
        source = source.replace(old, new, 1)
    return source


def runner_adapter(source):
    source = anchored(
        source,
        ("CPU_TRAMPOLINE = AFFINITY_SETUP", """RESERVE_TRAMPOLINE = AFFINITY_SETUP + (
    "os.execve(sys.argv[2],sys.argv[2:],dict(os.environ,LD_PRELOAD=os.environ['ROUTECACHE_RERANK_OUTPUT_PROVIDER']))")
CPU_TRAMPOLINE = AFFINITY_SETUP"""),
        ("def _launch_new(campaign, job_root, expected_root, port, *, gpu=0, ubatch=None, cupti=None):",
         "def _launch_new(campaign, job_root, expected_root, port, *, gpu=0, ubatch=None, cupti=None, reserve=None):"),
        ("    env.update(CUDA_VISIBLE_DEVICES=str(gpu), **work_env)",
         """    if reserve is not None:
        from reserve_runtime import configure_clone

        resident.require((gpu, ubatch, port) == (1, 512, EXTRA_PORT) and cupti is None,
                         "Output reserve requires the private unprofiled GPU1 512/512 clone")
        work_env.update(configure_clone(root, env, receipt, reserve))
        trampoline = RESERVE_TRAMPOLINE
    env.update(CUDA_VISIBLE_DEVICES=str(gpu), **work_env)"""),
        ('    if trampoline == CPU_TRAMPOLINE:\n        del env["LD_PRELOAD"]',
         '    if trampoline in (CPU_TRAMPOLINE, RESERVE_TRAMPOLINE):\n        del env["LD_PRELOAD"]'),
        ("def temporary_reranker(campaign, *, job_root, expected_root=None, port=EXTRA_PORT, gpu=0, ubatch=None, cupti=None):",
         "def temporary_reranker(campaign, *, job_root, expected_root=None, port=EXTRA_PORT, gpu=0, ubatch=None, cupti=None, reserve=None):"),
        ("    extra, child, registry_owner = _launch_new(campaign, job_root, expected_root, port, **settings)",
         '    if reserve is not None:\n        settings["reserve"] = reserve\n'
         "    extra, child, registry_owner = _launch_new(campaign, job_root, expected_root, port, **settings)"),
    )
    return source


def trial_adapter(source):
    result = anchored(
        source,
        ("Run a locked C64 pair with identical native 512/512 and one coalescing switch.",
         "Run a locked C64 pair with only output-buffer startup reservation toggled."),
        ("from batch_stage import D52_JOB, GATEWAY_SHA, SCORE_REF, stage, verify",
         "from reserve_stage import D52_JOB, GATEWAY_SHA, SCORE_REF, stage, verify"),
        ("from batch_runtime import preserve_launch, split_witness", "from reserve_runtime import preserve_launch"),
        ('            split = split_witness(extra.log.read_bytes(), enabled=mode)\n', ""),
        ("original_warm=reference, split=split,", "original_warm=reference,"),
        ('              and a["split"] is None and isinstance(b["split"], dict)\n', ""),
        ("Warm, complete long-input, first-cut or clone parity", "Warm, complete long-input, pinned reservation or clone parity"),
        ("from batch_runtime import preserve_launch, snapshot",
         "from reserve_runtime import pre_native_batches, preserve_launch, snapshot"),
        ("    from batch_domain import audit_log", "    from batch_domain import audit_log\n    from reserve_witness import observe_growth"),
        ("                domain = audit_log(extra.log, offset[0], extra.log.stat().st_size)",
         """                end = extra.log.stat().st_size
                domain = audit_log(extra.log, offset[0], end)
                growth = observe_growth(extra.log, offset[0], end)
                domain["output_growth"] = growth
                domain["passed"] &= not growth["observed_allocation_failures_mib"] and (
                    not enabled or growth["observed_growth_count"] == 0)"""),
        ('                offset.append(extra.log.stat().st_size)\n                yield guard',
         '''                offset.append(extra.log.stat().st_size)
                before_native = pre_native_batches(extra.log, offset[0])
                save(f"{case.name}/pre-native-output-reserve.safe.json", before_native)
                planning.require(before_native["passed"] is True,
                                 "Pre-native warmup or seeds could already have raised the output high-water mark to 512")
                yield guard'''),
        ("                                      rb1=dict(enabled=mode, binary_sha256=server_sha))",
         "                                      reserve=dict(enabled=mode, library_sha256=library_sha))"),
        ("def trial_window(comparison, server_sha, proof):", "def trial_window(comparison, library_sha, proof):"),
        ('extra_name="reranker-gpu1-rb1"', 'extra_name="reranker-gpu1-output-reserve"'),
        ("from batch_report import report", "from reserve_report import report"),
        ('run.add_argument("--server-sha256", required=True)', 'run.add_argument("--library-sha256", required=True)'),
        ("from batch_runtime import MODE_ENV, build_proof, profiler_free",
         "from reserve_runtime import MODE_ENV, PROVIDER_ENV, build_proof, profiler_free"),
        ("and args.reviewed_policy_sha256 == planning.POLICY and MODE_ENV not in os.environ",
         "and args.reviewed_policy_sha256 == planning.POLICY and not {MODE_ENV, PROVIDER_ENV} & os.environ.keys()"),
    )
    return (result.replace("args.server_sha256", "args.library_sha256")
            .replace("reranker-batch-384", "reranker-output-reserve").replace("reranker-coalesce-384", "reranker-output-reserve")
            .replace("rb1-precheck-", "reserve-precheck-").replace("reranker-rb1-lifecycle", "reranker-output-reserve-lifecycle"))


def stage(root):
    planning.require(root.name == D52_JOB.name and RUNNER.is_dir(), "Stage from the source package to a fresh latency-loop-or1")
    previous = HERE.parent / "reranker-coalesce-384"
    for name, digest in FROZEN.items():
        planning.require(planning.sha(previous / name) == digest, f"Reused short-window source differs: {name}")
    previous_report = (previous / "batch_report.py").read_text(encoding="utf-8")
    generated = {
        "extra_reranker.py": runner_adapter((RUNNER / "extra_reranker.py").read_text(encoding="utf-8")),
        "reserve_trial.py": trial_adapter((previous / "batch_trial.py").read_text(encoding="utf-8")),
        "reserve_report.py": previous_report.replace("COALESCING_TARGET", "STARTUP_ROWS")
            .replace('{"A": None, "B": 384}', '{"A": 16, "B": 512}')
            .replace("prompt_coalescing_target_tokens", "startup_output_rows")
            .replace("prompt coalescing", "output reserve").replace("reranker-coalesce-384", "reranker-output-reserve"),
    }
    files = {name: RUNNER / name for name in MODULES} | {name: HERE / name for name in LOCAL}
    files.update({name: previous / name for name in ("batch_probe.py", "batch_domain.py")})
    files.update({"state.py": defer.STATE, "candidate.bin": GATEWAY, PINNED: PROJECT / "analysis" / PINNED,
                  SCORE_REF: PROJECT / "results/c64-reranker-cupti/reranker-cupti-score-parity.safe.json"})
    for name, digest in {"candidate.bin": GATEWAY_SHA, PINNED: PINNED_SHA, SCORE_REF: SCORE_SHA}.items():
        planning.require(planning.sha(files[name]) == digest, f"Pinned staging input differs: {name}")
    planning.require(all(file.is_file() for file in files.values()), "Missing reserve staging source")
    root.mkdir(mode=0o700)
    for name in sorted(INVENTORY):
        if name in generated:
            (root / name).write_text(generated[name], encoding="utf-8", newline="\n")
        else:
            shutil.copyfile(files[name], root / name)
    manifest = {name: planning.sha(root / name) for name in sorted(INVENTORY)}
    (root / defer.MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return verify(root)


def verify(root):
    manifest = planning.read(root / defer.MANIFEST)
    planning.require(root.name == D52_JOB.name and set(manifest) == INVENTORY and manifest["candidate.bin"] == GATEWAY_SHA
                     and manifest[PINNED] == PINNED_SHA and manifest[SCORE_REF] == SCORE_SHA, "Unexpected reserve inventory")
    for name, digest in manifest.items():
        path = root / name
        planning.require(path.is_file() and not path.is_symlink() and planning.sha(path) == digest, f"Staged file differs: {name}")
    return len(manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    print(stage(parser.parse_args().directory.resolve()))
