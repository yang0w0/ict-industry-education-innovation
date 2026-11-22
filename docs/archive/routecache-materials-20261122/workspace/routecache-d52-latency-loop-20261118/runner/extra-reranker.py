"""Register and verify one separate reranker under the caller's D52 lock."""

from contextlib import contextmanager
import csv
from dataclasses import dataclass
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError

import psutil

import resident_services as resident


REGISTRY = resident.RECEIPT.parent / "extra-reranker.json"
ORIGINAL_PORT = 18192
EXTRA_PORT = 18193
MIN_FREE_MIB = 2048
AFFINITY_SETUP = "import os,sys; os.sched_setaffinity(0,{int(x) for x in sys.argv[1].split(',')}); "
TRAMPOLINE = AFFINITY_SETUP + "os.execv(sys.argv[2],sys.argv[2:])"
CPU_TRAMPOLINE = AFFINITY_SETUP + (
    "os.execve(sys.argv[2],sys.argv[2:],dict(os.environ,LD_PRELOAD=os.environ['CUDA_INJECTION64_PATH']))")
CUPTI_EXECUTABLE_SHA = "fb2fd54f0795dc5260e4e24468a63b4dd94152bf9ca2657d123c5ccddde281dc"
CUPTI_MODEL_SHA = "954e09a08ae26f39497aad78ede79349dd2097cd7887dc68124df9dc6e8d1ac6"
CUPTI_LLAMA_PROVIDER = "libllama.so.0.0.0"
CUPTI_LLAMA_PROVIDER_SHA = "706061fc79f892adb1be112cc08043026e4208d183ffb4872edba33598419d2e"
CUPTI_EXPANDED_MAX_BYTES = 192 * 1024 * 1024


@dataclass(frozen=True)
class CuptiTrace:
    library: Path
    output: Path
    token: str
    latency: bool = False
    launch_api: bool = False
    llama_cpu: bool = False
    max_bytes: int | None = None

    def environment(self, root, inherited):
        resident.require(not any(key.startswith(("CUDA_INJECTION", "NV_INJECTION", "ROUTECACHE_CUPTI_"))
                                 for key in inherited), "Resident reranker already has profiling environment")
        resident.require(isinstance(self.library, Path) and isinstance(self.output, Path)
                         and self.library.parent == self.output.parent == root
                         and self.library.suffix == ".so" and self.library.is_file()
                         and not self.library.is_symlink() and self.library.resolve(strict=True) == self.library
                         and self.output.suffix == ".jsonl" and not os.path.lexists(self.output)
                         and isinstance(self.token, str) and re.fullmatch(r"[0-9a-f]{32}", self.token)
                         and type(self.latency) is bool and type(self.launch_api) is bool and type(self.llama_cpu) is bool,
                         "Invalid private CUPTI library, output or scope token")
        variables = {"CUDA_INJECTION64_PATH": str(self.library), "ROUTECACHE_CUPTI_FILE": str(self.output),
                     "ROUTECACHE_CUPTI_TOKEN": self.token, "ROUTECACHE_CUPTI_LATENCY": str(int(self.latency))}
        if self.max_bytes is not None:
            resident.require(type(self.max_bytes) is int and self.max_bytes == CUPTI_EXPANDED_MAX_BYTES,
                             "The optional CUPTI limit must be exactly 192 MiB")
            variables["ROUTECACHE_CUPTI_MAX_BYTES"] = str(self.max_bytes)
        if self.launch_api:
            variables["ROUTECACHE_CUPTI_LAUNCH_API"] = "1"
        if self.llama_cpu:
            resident.require(self.launch_api and not {"LD_PRELOAD", "LD_AUDIT"}.intersection(inherited)
                             and re.search(r"[:\s]", os.path.splitdrive(str(self.library))[1]) is None,
                             "CPU tracing needs CUDA launch tracing and an exclusive preload path")
            variables.update(ROUTECACHE_CUPTI_LLAMA_CPU="1", LD_PRELOAD=str(self.library))
        return variables


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write_new(path, value):
    data = json.dumps(value, indent=2, allow_nan=False).encode() + b"\n"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    opened = os.fstat(fd)
    owner = opened.st_dev, opened.st_ino
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
    except BaseException:
        if os.path.lexists(path):
            current = path.lstat()
            if (current.st_dev, current.st_ino) == owner:
                path.unlink()
        raise
    return owner


def identity(path):
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def service_identities(proof):
    return {name: {key: service[key] for key in ("api_pid", "birth", "gpu_workers") if key in service}
            for name, service in proof["services"].items()}


def gpu_free(runtime, index):
    rows = list(csv.reader(resident.device_query("index,uuid,name,memory.free", "gpu").splitlines(),
                           skipinitialspace=True))
    devices = {int(number): (uuid, name, int(free)) for number, uuid, name, free in rows}
    resident.require([devices[n][0] for n in sorted(devices)] == runtime["gpu_uuids"]
                     and len(devices) == 2 and devices[0][1] == devices[1][1], "Unexpected reranker GPU inventory")
    return devices[index][2]


def tcp_listener(port, pid=None):
    entries = [entry for entry in psutil.net_connections(kind="inet")
               if entry.status == psutil.CONN_LISTEN and entry.laddr.port == port]
    if pid is None:
        return not entries
    return len(entries) == 1 and entries[0].pid == pid and entries[0].laddr.ip == "127.0.0.1"


def rerank_idle(campaign, port):
    metrics = resident.get(campaign, port, "/metrics").decode()
    return {"processing": resident.count_metric(metrics, "llamacpp:requests_processing"),
            "deferred": resident.count_metric(metrics, "llamacpp:requests_deferred")}


def drain_rerankers(campaign, *ports, timeout=120):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        activity = [rerank_idle(campaign, port) for port in ports]
        if all(not any(counts.values()) for counts in activity):
            return
        time.sleep(0.25)
    raise TimeoutError("Reranker queues did not drain")


def clone_args(args, port, ubatch=None):
    resident.require(resident.flag(args, "--host") == "127.0.0.1" and resident.flag(args, "--port") == str(ORIGINAL_PORT)
                     and args.count("--port") == 1 and "--reranking" in args and "--metrics" in args,
                     "Unexpected original reranker argv")
    replacement = list(args)
    replacement[replacement.index("--port") + 1] = str(port)
    if ubatch is not None:
        previous = [arg for arg in args if arg.split("=", 1)[0] in ("-ub", "--ubatch-size")]
        if previous:
            resident.require(len(previous) == 1 and resident.flag(args, previous[0].split("=", 1)[0]) == "512",
                             "The original reranker ubatch must be 512")
            index = replacement.index(previous[0])
            del replacement[index:index + (1 if "=" in previous[0] else 2)]
        replacement.extend(["-ub", str(ubatch)])
    return replacement


def source_config(expected_root):
    receipt = read(resident.RECEIPT)
    source = Path(receipt["source_job"])
    resident.require(source.resolve(strict=True) == source and source.is_relative_to(resident.DATA_DISK)
                     and source != resident.DATA_DISK, "Unexpected resident source directory")
    if expected_root is not None:
        resident.require(Path(expected_root).resolve(strict=True) == source, "Unexpected resident source job")
    config = source / "runtime.json"
    raw = config.read_bytes()
    resident.require(hashlib.sha256(raw).hexdigest() == receipt["retained_service_config_sha256"],
                     "Original runtime digest changed")
    runtime = json.loads(raw)
    original, = (item for item in receipt["services"] if item["name"] == "reranker")
    service, = (item for item in runtime["services"] if item["name"] == "reranker")
    return source, runtime, original, service


class ExtraReranker:
    def __init__(self, campaign, source, runtime, original, service, receipt):
        self.campaign, self.source, self.runtime = campaign, source, runtime
        self.original, self.service, self.receipt = original, service, receipt
        self.port = receipt["port"]
        self.gpu = receipt["gpu_index"]
        self.ubatch = receipt.get("ubatch")
        self.argv = clone_args(service["args"], self.port, self.ubatch)
        self.executable = Path(self.argv[0])
        self.model = Path(resident.flag(self.argv, "-m"))
        self.log = Path(receipt["log"])
        self.cwd = Path(service["cwd"] if self.ubatch is None else receipt["cwd"]).resolve(strict=True)
        self.work_env = {} if self.ubatch is None else receipt["work_env"]
        resident.require(self.executable.is_absolute() and self.model.is_absolute() and self.log.is_absolute()
                         and self.log.resolve(strict=True) == self.log
                         and (self.log.is_relative_to(resident.DATA_DISK) if self.ubatch is None else self.log.parent == self.cwd)
                         and sha(self.executable) == receipt["executable_sha256"] and sha(self.model) == receipt["model_sha256"],
                         "Registered reranker assets or log differ")
        if self.ubatch is not None:
            from reranker_position_evidence import startup

            self.startup = startup(self.log, batch=self.ubatch, full=True)
        self.asset_identity = identity(self.executable), identity(self.model)
        original_proc = resident.process(original["pid"], original["created"])
        self.affinity = sorted(original_proc.cpu_affinity())
        resident.require(bool(self.affinity) and self.affinity == receipt["cpu_affinity"], "Original CPU affinity changed")
        self.resident_view = self._exact_resident_view()

    def _exact_resident_view(self):
        spec = importlib.util.spec_from_file_location("_resident_extra_reranker_view", resident.__file__)
        view = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(view)
        raw_gpu_state = view.gpu_state

        def known_gpu_clients(expected):
            clients = raw_gpu_state(expected)
            pid = self.receipt["pid"]
            proc = resident.process(pid, self.receipt["birth"])
            attached = clients.get(pid)
            resident.require(attached is not None and attached[0] == self.gpu and attached[1] > 0
                             and self.executable.samefile(Path(f"/proc/{proc.pid}/exe")),
                             "Exact extra GPU client is absent or differs")
            self._last_attachment_mib = attached[1]
            return {key: value for key, value in clients.items() if key != pid}

        view.gpu_state = known_gpu_clients
        return view

    def drain(self, timeout=120):
        """Wait for both reranker queues without starting any requests."""
        drain_rerankers(self.campaign, ORIGINAL_PORT, self.port, timeout=timeout)

    def verify(self, require_drained=False):
        """Return the original runtime and its proof plus the exact registered clone."""
        original = resident.process(self.original["pid"], self.original["created"])
        proc = resident.process(self.receipt["pid"], self.receipt["birth"])
        env = original.environ()
        extra_env = proc.environ()
        # The Python exec trampoline can set Python-only loader metadata.
        relevant = ("CUDA_", "LLAMA_", "GGML_", "LD_", "OMP_", "MKL_", "OPENBLAS_", "GOMP_", "KMP_")
        original_env = {key: value for key, value in env.items() if key.startswith(relevant)}
        extra_expected = {**original_env, "CUDA_VISIBLE_DEVICES": str(self.gpu),
                          **{key: value for key, value in self.work_env.items() if key.startswith(relevant)}}
        resident.require(original.cmdline() == self.service["args"] and proc.cmdline() == self.argv
                         and env.get("CUDA_VISIBLE_DEVICES") == "1"
                         and {key: value for key, value in extra_env.items() if key.startswith(relevant)} == extra_expected
                         and sorted(original.cpu_affinity()) == sorted(proc.cpu_affinity()) == self.affinity
                         and Path(original.cwd()).resolve() == Path(self.service["cwd"]).resolve()
                         and Path(proc.cwd()).resolve() == self.cwd
                         and all(extra_env.get(key) == value for key, value in self.work_env.items())
                         and os.getsid(proc.pid) == os.getpgid(proc.pid) == proc.pid
                         and tcp_listener(self.port, proc.pid)
                         and self.log.samefile(Path(f"/proc/{proc.pid}/fd/1"))
                         and self.executable.samefile(Path(f"/proc/{original.pid}/exe"))
                         and self.executable.samefile(Path(f"/proc/{proc.pid}/exe"))
                         and (identity(self.executable), identity(self.model)) == self.asset_identity,
                         "Extra reranker launch identity, files, affinity, or visibility changed")
        resident.get(self.campaign, self.port, "/health")
        resident.model_api(self.campaign, self.port, {resident.flag(self.argv, "--alias"), str(self.model)})
        original_idle = rerank_idle(self.campaign, ORIGINAL_PORT)
        extra_idle = rerank_idle(self.campaign, self.port)
        resident.require(not require_drained or not any((*original_idle.values(), *extra_idle.values())),
                         "Reranker processing or deferred queue is not drained")
        engines, runtime, proof = self.resident_view.verify(self.campaign, expected_root=self.source, require_drained=require_drained)
        resident.require(runtime == self.runtime and service_identities(proof) == self.receipt["original_identities"]
                         and proc.create_time() == self.receipt["birth"], "Original resident service identity changed")
        free = gpu_free(runtime, self.gpu)
        resident.require(free >= self.receipt["minimum_free_mib"], "Extra reranker GPU headroom fell below its reserve")
        extra = {"api_pid": proc.pid, "birth": proc.create_time(), "port": self.port, "gpu_index": self.gpu,
                 "gpu_memory_mib": self._last_attachment_mib, "gpu_free_mib": free, "api_healthy": True,
                 "cpu_affinity_matches_original": True, "model_api_verified": True, **extra_idle}
        if self.ubatch is not None:
            extra.update(ubatch=self.ubatch, startup=self.startup, cwd=str(self.cwd))
        proof.update(original_gpu_resident_models=proof["gpu_resident_models"], gpu_resident_models=7,
                     total_service_count=8, extra_reranker=extra, original_reranker_activity=original_idle)
        return engines, runtime, proof


def attach(campaign, *, expected_root=None, port=EXTRA_PORT):
    """Admit the previously registered extra reranker without starting anything."""
    receipt = read(REGISTRY)
    resident.require(port == receipt.get("port") and receipt.get("gpu_index") == 0
                     and receipt.get("minimum_free_mib") == MIN_FREE_MIB and receipt.get("ubatch") is None,
                     "Unexpected extra reranker registration")
    source, runtime, original, service = source_config(expected_root)
    resident.require(receipt.get("source_job") == str(source), "Registered extra reranker belongs to another source")
    extra = ExtraReranker(campaign, source, runtime, original, service, receipt)
    extra.verify(require_drained=True)
    return extra


def release_failed_launch(child, birth, *, graceful=False):
    if child.poll() is not None:
        return
    try:
        proc = resident.process(child.pid, birth)
        resident.require(proc.ppid() == os.getpid() and os.getsid(proc.pid) == proc.pid,
                         "New reranker no longer belongs to this launch")
        caught = 0
        if graceful:
            try:
                status = Path(f"/proc/{proc.pid}/status").read_text(encoding="ascii")
                mask = next((line.split()[1] for line in status.splitlines() if line.startswith("SigCgt:\t")), "0")
                caught = int(mask, 16)
            except (OSError, ValueError):
                pass
        if caught & (1 << (signal.SIGINT - 1)):
            proc.send_signal(signal.SIGINT)
        else:
            proc.terminate()
    except (ProcessLookupError, psutil.NoSuchProcess, RuntimeError):
        if child.poll() is None:
            raise
        return
    try:
        child.wait(timeout=8)
    except subprocess.TimeoutExpired:
        if child.poll() is None:
            try:
                resident.process(child.pid, birth).kill()
            except (ProcessLookupError, psutil.NoSuchProcess, RuntimeError):
                if child.poll() is None:
                    raise
        child.wait(timeout=5)


def acquire(campaign, *, job_root, expected_root=None, port=EXTRA_PORT):
    """Reuse or create the GPU0 clone. The caller holds the performance lock."""
    resident.require(port == EXTRA_PORT, "Only the independent loopback reranker port is permitted")
    if REGISTRY.exists():
        return attach(campaign, expected_root=expected_root, port=port)
    extra, _, _ = _launch_new(campaign, job_root, expected_root, port)
    return extra


def _launch_new(campaign, job_root, expected_root, port, *, gpu=0, ubatch=None, cupti=None):
    source, runtime, original, service = source_config(expected_root)
    _, current, proof = resident.verify(campaign, expected_root=source, require_drained=True)
    resident.require(current == runtime and tcp_listener(port)
                     and not any(rerank_idle(campaign, ORIGINAL_PORT).values()), "Original service inventory is not ready")
    before_free = gpu_free(runtime, gpu)
    resident.require(before_free >= MIN_FREE_MIB + proof["services"]["reranker"]["gpu_memory_mib"],
                     f"GPU{gpu} has insufficient measured headroom to load the second reranker")
    root = Path(job_root).resolve(strict=True)
    stem = "extra-reranker-gpu0"
    cwd, work_env = service["cwd"], {}
    if ubatch is None:
        resident.require(root.is_relative_to(resident.DATA_DISK) and root != source and root != resident.DATA_DISK,
                         "Extra reranker requires an independent private data-disk job")
    else:
        from planning_policy_trial import system_job

        system_job(Path(job_root), resident.DATA_DISK, fresh=False)
        stem = f"extra-reranker-gpu1-{ubatch}"
        cwd = str(root)
        tmp, cache = root / "tmp", root / f"{stem}-cache"
        resident.require(tmp.resolve(strict=True) == tmp and tmp.is_dir(), "Private trial temp is unavailable")
        work_env = {key: str(tmp) for key in ("TMPDIR", "TMP", "TEMP")}
        work_env.update(XDG_CACHE_HOME=str(cache), CUDA_CACHE_PATH=str(cache / "cuda"))
    log = root / f"{stem}.log"
    original_proc = resident.process(original["pid"], original["created"])
    env = original_proc.environ()
    argv = clone_args(original_proc.cmdline(), port, ubatch)
    executable, model = Path(argv[0]), Path(resident.flag(argv, "-m"))
    affinity = sorted(original_proc.cpu_affinity())
    resident.require(original_proc.cmdline() == service["args"] and env.get("CUDA_VISIBLE_DEVICES") == "1"
                     and not any(key.startswith("CUDA_MPS_") for key in env) and bool(affinity)
                     and executable.samefile(Path(f"/proc/{original_proc.pid}/exe")), "Original reranker is not a safe launch template")
    receipt = {"source_job": str(source), "port": port, "gpu_index": gpu, "log": str(log),
               "executable_sha256": sha(executable), "model_sha256": sha(model), "cpu_affinity": affinity,
               "original_identities": service_identities(proof), "minimum_free_mib": MIN_FREE_MIB,
               f"gpu{gpu}_free_before_start_mib": before_free}
    if ubatch is not None:
        resident.require(not any(key.startswith("LLAMA_ARG_") for key in env),
                         "Unexpected llama argument environment overrides")
        receipt.update(ubatch=ubatch, cwd=cwd, work_env=work_env)
    trampoline = TRAMPOLINE
    if cupti is not None:
        resident.require((gpu, ubatch, port) == (1, 512, EXTRA_PORT) and isinstance(cupti, CuptiTrace)
                         and receipt["executable_sha256"] == CUPTI_EXECUTABLE_SHA
                         and receipt["model_sha256"] == CUPTI_MODEL_SHA,
                         "CUPTI requires the frozen GPU1 512 reranker")
        work_env.update(cupti.environment(root, env))
        receipt["cupti_library_sha256"] = sha(cupti.library)
        if cupti.llama_cpu:
            provider = executable.parent / CUPTI_LLAMA_PROVIDER
            resident.require(provider.resolve(strict=True) == provider and sha(provider) == CUPTI_LLAMA_PROVIDER_SHA,
                             "CPU tracing requires the exact resident libllama provider")
            receipt["llama_cpu_provider"] = str(provider)
            work_env["ROUTECACHE_CUPTI_LLAMA_PROVIDER"] = str(provider)
            trampoline = CPU_TRAMPOLINE
    env.update(CUDA_VISIBLE_DEVICES=str(gpu), **work_env)
    if trampoline == CPU_TRAMPOLINE:
        del env["LD_PRELOAD"]
    if cupti is not None and cupti.max_bytes is not None:
        from planning_policy_trial import OUTPUT_RESERVE_BYTES, free_space

        space = free_space(cupti.output.parent, resident.DATA_DISK, OUTPUT_RESERVE_BYTES + cupti.max_bytes)
        receipt["cupti_output_capacity"] = dict(space, trace=str(cupti.output), max_bytes=cupti.max_bytes,
                                                output_reserve_bytes=OUTPUT_RESERVE_BYTES)
    if ubatch is not None:
        cache.mkdir(mode=0o700)
        (cache / "cuda").mkdir(mode=0o700)
    fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stdout:
        child = subprocess.Popen([sys.executable, "-I", "-B", "-c", trampoline, ",".join(map(str, affinity)), *argv],
                                 cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=stdout,
                                 stderr=subprocess.STDOUT, start_new_session=True)
    birth = psutil.Process(child.pid).create_time()
    try:
        receipt.update(pid=child.pid, birth=birth)
        attempt_name = "extra-reranker-attempt.json" if ubatch is None else f"{stem}-attempt.json"
        write_new(root / attempt_name, receipt)
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            resident.require(child.poll() is None, "New reranker exited during startup")
            if tcp_listener(port, child.pid):
                try:
                    status, _ = campaign.request(f"http://127.0.0.1:{port}/health", timeout=5)
                except HTTPError as error:
                    if error.code != 503:
                        raise
                except (URLError, ConnectionError, TimeoutError):
                    pass
                else:
                    if status == 200:
                        break
            time.sleep(0.5)
        else:
            raise TimeoutError("New reranker did not become healthy")
        extra = ExtraReranker(campaign, source, runtime, original, service, receipt)
        extra.verify(require_drained=True)
        owner = write_new(REGISTRY, receipt)
        return extra, child, owner
    except BaseException:
        release_failed_launch(child, birth)
        raise


@contextmanager
def extra_reranker(campaign, *, job_root, expected_root=None, port=EXTRA_PORT, gpu=0):
    resident.require(gpu == 0, "The extra reranker belongs only on physical GPU0")
    yield acquire(campaign, job_root=job_root, expected_root=expected_root, port=port)


@contextmanager
def temporary_reranker(campaign, *, job_root, expected_root=None, port=EXTRA_PORT, gpu=0, ubatch=None, cupti=None):
    """Own one loopback reranker just for the caller's locked trial."""
    resident.require(port == EXTRA_PORT and type(gpu) is int and (gpu == 0 and ubatch is None or
                     gpu == 1 and type(ubatch) is int and ubatch in (512, 1024)),
                     "Only the independent GPU0 or GPU1 ubatch reranker is permitted")
    resident.require(not os.path.lexists(REGISTRY) and tcp_listener(port),
                     "The temporary reranker requires an unused registration and port")
    settings = {} if ubatch is None else {"gpu": gpu, "ubatch": ubatch}
    if cupti is not None:
        resident.require(type(gpu) is int and type(ubatch) is int and (gpu, ubatch) == (1, 512)
                         and isinstance(cupti, CuptiTrace), "CUPTI requires the owned GPU1 512 clone")
        settings["cupti"] = cupti
    extra, child, registry_owner = _launch_new(campaign, job_root, expected_root, port, **settings)
    try:
        yield extra
    finally:
        try:
            if child.poll() is None:
                extra.drain()
                extra.verify(require_drained=True)
        finally:
            if cupti is None:
                release_failed_launch(child, extra.receipt["birth"])
            else:
                release_failed_launch(child, extra.receipt["birth"], graceful=True)
            if os.path.lexists(REGISTRY):
                registered = REGISTRY.lstat()
                resident.require((registered.st_dev, registered.st_ino) == registry_owner
                                 and read(REGISTRY) == extra.receipt,
                                 "Temporary reranker registration changed ownership")
                REGISTRY.unlink()
            resident.require(tcp_listener(port), "Temporary reranker port is still occupied")
            _, runtime, proof = resident.verify(campaign, expected_root=extra.source, require_drained=True)
            resident.require(runtime == extra.runtime and proof["gpu_resident_models"] == 6
                             and service_identities(proof) == extra.receipt["original_identities"],
                             "Original resident service identities differ after temporary reranker cleanup")
