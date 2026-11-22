"""Load one sealed EngineCore implementation while leaving the vLLM install intact."""

from hashlib import sha256
from importlib.machinery import PathFinder
import json
import os
from pathlib import Path
import stat
import sys


ENV = "ROUTECACHE_CORE_QUEUE_OVERLAY"
CORE = "vllm.v1.engine.core"
CORE_FILE = "vllm_core_observed.py"
MANIFEST = "overlay-manifest.json"
SCHEMA = "routecache.engine-core-queue-overlay.v1"
PINS = {
    "vllm/v1/engine/core.py": "cf9cbde601afb80925254aae814033abeab3817f9c4fe7bf01ca92edc9d10c2d",
    "vllm/v1/executor/uniproc_executor.py": "b37bfccb4dfef03b441febeaa8713e18450fc9bcf6f8d0b425a8197770866642",
    "vllm/v1/worker/gpu_model_runner.py": "6250ca0670c4593aa2f7c4567c9c71d6cb3d8182624a985d4d4e33d5bf054666",
}
FILES = ("sitecustomize.py", "routecache_core_queue_loader.py", "routecache_core_queue.py", "lease.py",
         "queue_report.py", "core-observe.patch", CORE_FILE)
RETAINED = ("sitecustomize.py", "cpu_chain.py", "cpu_chain_hooks.py", "cpu_intake_hooks.py", "cpu_step_hooks.py")


def private_dir(path):
    if not path.is_absolute() or path.resolve(strict=True) != path or not path.is_dir():
        raise ValueError("Expected a canonical private directory")
    info = path.stat()
    if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError("Expected an owned 0700 directory")


def read_file(path):
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Invalid regular source file: {path.name}")
    return path.read_bytes()


def check_native_sources(site):
    for relative, expected in PINS.items():
        if sha256(read_file(site / relative)).hexdigest() != expected:
            raise ValueError(f"D52 vLLM 0.23.0 source pin differs: {relative}")


def verify_overlay(root):
    manifest = json.loads(read_file(root / MANIFEST))
    inventory = manifest["files_sha256"]
    if manifest.get("schema") != SCHEMA or manifest.get("source_sha256") != PINS or set(inventory) != set(FILES):
        raise ValueError("Invalid core-queue overlay inventory")
    sources = {name: read_file(root / name) for name in FILES}
    if any(sha256(payload).hexdigest() != inventory[name] for name, payload in sources.items()):
        raise ValueError("A sealed core-queue overlay file changed")
    return inventory, sources[CORE_FILE]


class CoreOverlayLoader:
    def __init__(self, delegate, code, attestation):
        self.delegate, self.code, self.attestation = delegate, code, attestation

    def create_module(self, spec):
        return self.delegate.create_module(spec)

    def exec_module(self, module):
        exec(self.code, module.__dict__)
        self.attestation()


class CoreOverlayFinder:
    def __init__(self, code, attestation):
        self.code, self.attestation = code, attestation

    def find_spec(self, fullname, path=None, target=None):
        if fullname != CORE:
            return None
        if target is not None:
            raise ImportError("Core overlay reload is unsupported")
        spec = PathFinder.find_spec(fullname, path)
        if spec is None or not spec.origin or spec.loader is None:
            raise ImportError("The exact EngineCore source could not be resolved")
        origin = Path(spec.origin)
        site = origin.parents[3]
        if origin.resolve(strict=True) != site / "vllm/v1/engine/core.py":
            raise ImportError("EngineCore source escaped the vLLM package")
        check_native_sources(site)
        spec.loader = CoreOverlayLoader(spec.loader, self.code, self.attestation)
        return spec


def install(root):
    private_dir(root)
    if root != Path(__file__).resolve().parent or CORE in sys.modules:
        raise ValueError("Core overlay must be active before importing EngineCore")
    if os.environ.get("ROUTECACHE_CPU_CHAIN_STEPS") != "1" or "ROUTECACHE_CPU_CHAIN_CLIENT" in os.environ:
        raise ValueError("Core overlay requires the retained engine-side H/Q and step taps")
    observe = Path(os.environ["ROUTECACHE_CPU_CHAIN_ENGINE"])
    private_dir(observe)
    if observe.name != "cpu-chain-private":
        raise ValueError("Unexpected resident H/Q root")
    port = int(os.environ["ROUTECACHE_CPU_CHAIN_PORT"])
    source = observe.parent
    pins = json.loads(read_file(source / "upload-sha256.json"))
    for name in RETAINED:
        path = source / name
        if pins.get(name) != sha256(read_file(path)).hexdigest():
            raise ValueError(f"Retained H/Q source pin differs: {name}")
        if name != "sitecustomize.py":
            spec = PathFinder.find_spec(path.stem)
            if spec is None or spec.origin is None or Path(spec.origin).resolve(strict=True) != path:
                raise ValueError(f"Retained H/Q import differs: {name}")
    hashes, core_source = verify_overlay(root)
    logs = root / "logs"
    private_dir(logs)
    if logs.stat().st_dev == observe.stat().st_dev:
        raise ValueError("Core detail and resident H/Q logs must use separate filesystems")
    code = compile(core_source, str(root / CORE_FILE), "exec", dont_inherit=True)

    import cpu_chain
    import routecache_core_queue

    if port not in cpu_chain.PORTS or Path(routecache_core_queue.__file__).resolve(strict=True) != root / "routecache_core_queue.py":
        raise ValueError("Core overlay helper or port differs")
    routecache_core_queue.configure(logs)
    cpu_chain.bootstrap()
    if CORE in sys.modules or any(CORE in getattr(finder, "patches", {}) for finder in sys.meta_path):
        raise ValueError("Competing EngineCore import hook")

    def attest():
        pid = os.getpid()
        receipt = dict(pid=pid, port=port, source_sha256=PINS, overlay_sha256=hashes[CORE_FILE],
                       loaded_at=cpu_chain.stamp(), **cpu_chain.clock())
        path = logs / f"loaded-core-{port}-{pid}.json"
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            json.dump(receipt, file)
            file.write("\n")

    sys.meta_path.insert(0, CoreOverlayFinder(code, attest))
