"""Stage the optional copy-ready observer beside the existing private step hooks."""

import argparse
import ast
import json
from pathlib import Path

from replay import ARCHIVE, sha256


HERE = Path(__file__).resolve().parent
RUNNER = ARCHIVE / "runner"


def replace(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"Private observer source changed at {before[:65]!r}")
    return source.replace(before, after)


def step_module(source):
    source = replace(source, "def patches(emit, stamp):", "def patches(emit, stamp, *, copy_budget=0, copy_pins=None):")
    start = '    return {\n        "vllm.v1.core.sched.scheduler":'
    source = replace(source, start, '    mapping = {\n        "vllm.v1.core.sched.scheduler":')
    start = "\n\ndef install(emit, stamp):"
    additions = '''    if copy_budget:
        from copy_ready_probe import CopyReadyProbe
        probe = CopyReadyProbe(trace, copy_budget, copy_pins)
        executor = "vllm.v1.executor.uniproc_executor"
        base_executor = mapping[executor]

        def combined_executor(module):
            probe.install_executor(module)
            base_executor(module)

        mapping.update({executor: combined_executor,
                        "vllm.v1.engine.core": probe.install_core,
                        "vllm.v1.worker.gpu_model_runner": probe.verify})
    return mapping
'''
    return replace(source, start, "\n" + additions + start)


def chain_module(source):
    old = "            extensions = {**intake_patches(emit, stamp), **step_patches(emit, stamp)}"
    new = '''            from copy_ready_probe import EVENT, NUMERIC as COPY_NUMERIC
            budget = int(os.environ.get("ROUTECACHE_CPU_CHAIN_COPY_READY_MAX", "0"))
            if budget < 0:
                raise ValueError("Negative copy readiness sample budget")
            if budget:
                emit.events = emit.events | {EVENT}
                emit.numeric = emit.numeric | COPY_NUMERIC
            extensions = {**intake_patches(emit, stamp),
                          **step_patches(emit, stamp, copy_budget=budget, copy_pins=STEP_PINS)}'''
    return replace(source, old, new)


def stage(out):
    out.mkdir()
    sources = {
        "cpu_chain.py": RUNNER / "cpu_chain.py",
        "cpu_step_hooks.py": RUNNER / "cpu_step_hooks.py",
        "cpu_chain_hooks.py": RUNNER / "cpu_chain_hooks.py",
        "cpu_intake_hooks.py": RUNNER / "cpu_intake_hooks.py",
        "sitecustomize.py": RUNNER / "cpu_chain_sitecustomize.py",
        "copy_ready_probe.py": HERE / "copy_ready_probe.py",
    }
    edits = {"cpu_chain.py": chain_module, "cpu_step_hooks.py": step_module}
    for name, path in sources.items():
        data = path.read_bytes()
        if name in edits:
            text = edits[name](path.read_text(encoding="utf-8"))
            ast.parse(text, filename=name)
            data = text.encode("utf-8")
        (out / name).write_bytes(data)
    tree = ast.parse((out / "cpu_chain.py").read_bytes())
    pin_assign = next(node for node in tree.body if isinstance(node, ast.Assign)
                      and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "STEP_PINS")
    pins = ast.literal_eval(pin_assign.value)
    data = dict(scope="Private offline diagnostic overlay; no measured GPU output or formal validation.",
                source_sha256={name: sha256(path) for name, path in sources.items()},
                staged_sha256={name: sha256(out / name) for name in sources}, engine_source_pins=pins,
                enable_with="ROUTECACHE_CPU_CHAIN_COPY_READY_MAX")
    (out / "receipt.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    stage(args.out.resolve())


if __name__ == "__main__":
    main()
