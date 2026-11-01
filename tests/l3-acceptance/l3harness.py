#!/usr/bin/env python3
"""L3 语义缓存验收：最小可复现环境编排与固定判定口径。

--- 模块边界声明 ---
模块: M16 测试与验证 (tests/)
职责: 端到端跑通「真实 Embedding / 检索 / Reranker + Mock 推理后端」的 L3 功能验收，
      并把逐请求证据落盘成可复核的 JSON。
接口文档: docs/interfaces/tests.md
允许修改: tests/l3-acceptance/ 下的脚本与用例
禁止修改: 被测源码、config/ 下既有配置、生产阈值与隔离规则、评审入口的 L3 开关
边界: 本模块只通过 HTTP（网关、Qdrant REST）与子进程编排工作，不 import 任何内部包，
      也不修改仓库内任何既有文件。
--- 说明: 路径全部来自环境变量或脚本自身位置；仓库外依赖缺失时**明确报缺项**，
      绝不静默切换假向量 / Mock Embedding / 假检索。

配套入口:
  run_functional.py    小型功能回归（种子回源、精确重复、同义改写 L3、负例不复用）
  run_eval_matrix.py  两档配置对照（0.55/0.05 与 0.92/0.08）
"""

from __future__ import annotations

import json
import math
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

try:  # pragma: no cover - 仅在缺少第三方库时给出明确指引
    import requests
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "缺少依赖 requests。请先安装：python -m pip install requests pyyaml"
    ) from exc

try:  # pragma: no cover
    import yaml
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "缺少依赖 PyYAML。请先安装：python -m pip install requests pyyaml"
    ) from exc


REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]

# ---- 验收固定参数（与仓库既有契约一致，见 docs/interfaces/mock-backend.md）----
MOCK_COMMON_ARGS = [
    "-base-latency-ms", "120",
    "-tpot-ms", "8",
    "-queue-threshold", "16",
    "-queue-slope-ms", "30",
    "-max-queue-delay-ms", "800",
    "-max-inflight", "200",
    "-tpot-batch-threshold", "6",
    "-tpot-batch-slope", "0.08",
    "-prefix-cache-capacity", "64",
    "-prefix-cache-hit-factor", "0.25",
    "-model-name", "mock",
]

EMBEDDING_MODEL_NAME = "BAAI/bge-small-zh-v1.5"
RERANKER_MODEL_NAME = "BAAI/bge-reranker-base"
EMBEDDING_DIM = 512

# 验收专用测试身份：L3 逐请求轨迹要求鉴权后租户与对外模型都以 "test-" 开头。
API_KEY = "sk-l3-accept-tenant-a"
TENANT_ID = "test-tenant-a"
MODEL_NAME = "test-model-a"
MODEL_REVISION = "test-model-a-r1"


class DependencyError(RuntimeError):
    """依赖缺失。调用方必须把它当成失败，不得降级继续。"""


class EvidenceError(RuntimeError):
    """证据不足，无法判定。"""


def parse_rerank_response(response: dict, document_count: int) -> dict:
    """Validate raw scores and map explicit result indexes to input documents."""
    if type(document_count) is not int or document_count < 1:
        raise EvidenceError("rerank document count must be a positive integer")
    results = response.get("results") if isinstance(response, dict) else None
    if not isinstance(results, list) or len(results) != document_count:
        raise EvidenceError("rerank results must contain exactly one result per document")
    records: list[dict | None] = [None] * document_count
    for position, item in enumerate(results):
        if not isinstance(item, dict):
            raise EvidenceError("rerank result must be an object")
        index = item.get("index")
        if type(index) is not int or not 0 <= index < document_count or records[index] is not None:
            raise EvidenceError("rerank indexes must uniquely cover all input documents")
        fields = [name for name in ("score", "relevance_score") if name in item]
        if not fields:
            raise EvidenceError("rerank result has no score or relevance_score")
        raw_scores = {name: item[name] for name in fields}
        for value in raw_scores.values():
            try:
                valid = type(value) in (int, float) and math.isfinite(value)
            except OverflowError:
                valid = False
            if not valid:
                raise EvidenceError("rerank score must be a finite JSON number")
        if len(fields) == 2 and item["score"] != item["relevance_score"]:
            raise EvidenceError("rerank score and relevance_score conflict")
        records[index] = {
            "index": index,
            "response_position": position,
            "score": float(item[fields[0]]),
            "field_source": "+".join(fields),
            "raw_scores": raw_scores,
        }
    return {
        "scores": [record["score"] for record in records],
        "score_records": records,
        "score_semantics": "unknown",
        "raw_response": response,
    }


# --------------------------------------------------------------------- 路径


def repo_root() -> pathlib.Path:
    """仓库根目录：由脚本自身位置推导，不依赖当前工作目录。"""
    return REPO_ROOT


def run_id() -> str:
    """本轮运行标识：时间戳，保证产物目录与集合名不与历史运行冲突。"""
    stamp = os.environ.get("L3_ACCEPT_RUN_ID", "").strip()
    if stamp:
        return stamp
    return time.strftime("%Y%m%d-%H%M%S")


def prepare_workdir(kind: str) -> pathlib.Path:
    """为本轮运行准备一个**独占**的产物目录（同一目录下不得有上轮残留状态）。"""
    path = artifacts_root() / "l3-acceptance-repro-20261030" / f"{kind}-{run_id()}"
    if path.exists():
        raise DependencyError(
            f"产物目录已存在，疑似上轮残留（{path}）。请清理它或设置 L3_ACCEPT_RUN_ID 换一个标识。"
        )
    path.mkdir(parents=True, exist_ok=True)
    return path


def cleanup_runtime_storage(workdir: pathlib.Path) -> int:
    """删除本轮创建的 Qdrant 运行时存储（临时存储，不是证据）。

    证据（日志与 JSON）保留在 workdir 下；向量库的临时文件不保留。
    返回被删除的字节数。
    """
    freed = 0
    for name in ("qdrant-storage", "qdrant-temp", "qdrant-snapshots"):
        target = workdir / name
        if target.exists():
            freed += dir_size_bytes(target)
            shutil.rmtree(target, ignore_errors=True)
    return freed


def artifacts_root() -> pathlib.Path:
    """产物根目录。

    优先 MAAS_GATEWAY_ARTIFACTS_ROOT（仓库既有约定），未设置时用仓库父目录。
    必须是绝对路径。
    """
    raw = os.environ.get("MAAS_GATEWAY_ARTIFACTS_ROOT", "").strip()
    if not raw:
        return REPO_ROOT.parent
    path = pathlib.Path(raw).expanduser()
    if not path.is_absolute():
        raise DependencyError(f"MAAS_GATEWAY_ARTIFACTS_ROOT 必须是绝对路径，实际 {raw}")
    return path


def _require_abs_path(raw: str, what: str) -> pathlib.Path:
    path = pathlib.Path(raw).expanduser()
    if not path.is_absolute():
        raise DependencyError(f"{what} 必须是绝对路径，实际 {raw}")
    return path


def dependency_path(env_name: str, what: str, *, default: pathlib.Path | None = None) -> pathlib.Path:
    """解析一个必须由环境变量注入的外部依赖路径。

    缺失、相对路径或文件不存在都直接报缺项——这是本验收的硬要求：
    不能因为缺依赖就静默换成假向量或跳过断言。
    """
    raw = os.environ.get(env_name, "").strip()
    if not raw:
        if default is not None and default.exists():
            return default
        raise DependencyError(
            f"缺少依赖：环境变量 {env_name} 未设置（{what}）。\n"
            f"请把它指向该依赖的绝对路径后重跑；本验收不会用假向量或 Mock Embedding 顶替。"
        )
    path = _require_abs_path(raw, f"环境变量 {env_name}（{what}）")
    if not path.exists():
        raise DependencyError(f"缺少依赖：环境变量 {env_name} 指向的路径不存在：{path}")
    return path


def gateway_binary() -> pathlib.Path:
    return dependency_path(
        "L3_ACCEPT_GATEWAY_BIN",
        "网关二进制 gateway.exe",
        default=REPO_ROOT / "bin" / "gateway.exe",
    )


def mock_binary() -> pathlib.Path:
    return dependency_path(
        "L3_ACCEPT_MOCK_BIN",
        "仿真后端 mock-backend.exe",
        default=REPO_ROOT / "bin" / "mock-backend.exe",
    )


def qdrant_binary() -> pathlib.Path:
    return dependency_path("L3_ACCEPT_QDRANT_BIN", "Qdrant 可执行文件 qdrant.exe")


def llama_server_binary() -> pathlib.Path:
    return dependency_path("L3_ACCEPT_LLAMA_SERVER_BIN", "llama.cpp 的 llama-server.exe")


def embedding_model_path() -> pathlib.Path:
    return dependency_path("L3_ACCEPT_EMBEDDING_MODEL", "嵌入模型 GGUF（bge-small-zh-v1.5）")


def reranker_model_path() -> pathlib.Path:
    return dependency_path("L3_ACCEPT_RERANKER_MODEL", "重排模型 GGUF（bge-reranker-base）")


# --------------------------------------------------------------------- 端口


class PortMap:
    """本轮独占端口组。占用时直接失败，不复用他人端口。"""

    def __init__(self, base: int) -> None:
        self.qdrant_http = base
        self.qdrant_grpc = base + 1
        self.embedding = base + 2
        self.reranker = base + 3
        self.mock = base + 4
        self.gateway = base + 5

    @classmethod
    def from_env(cls) -> "PortMap":
        raw = os.environ.get("L3_ACCEPT_PORT_BASE", "").strip()
        base = int(raw) if raw else 49310
        return cls(base)

    def values(self) -> list[int]:
        return [
            self.qdrant_http,
            self.qdrant_grpc,
            self.embedding,
            self.reranker,
            self.mock,
            self.gateway,
        ]

    def check_free(self) -> None:
        busy = []
        for port in self.values():
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    sock.bind(("127.0.0.1", port))
                except OSError:
                    busy.append(port)
        if busy:
            raise DependencyError(
                "以下端口已被占用，本轮拒绝复用（换个 L3_ACCEPT_PORT_BASE 再跑）：" + ", ".join(map(str, busy))
            )


# --------------------------------------------------------------------- 工具


def wait_http(url: str, *, timeout: float = 180.0, ok: tuple[int, ...] = (200,)) -> None:
    deadline = time.time() + timeout
    last = "no attempt"
    while time.time() < deadline:
        try:
            resp = requests.get(url, timeout=5)
            last = f"status={resp.status_code}"
            if resp.status_code in ok:
                return
        except Exception as exc:  # noqa: BLE001 - 启动期轮询，异常只作为状态记录
            last = repr(exc)
        time.sleep(1.0)
    raise EvidenceError(f"等待 {url} 超时（最后状态：{last}）")


def kill_tree(pid: int) -> None:
    """结束一个进程及其子进程（Windows 任务树）。"""
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(pid)],
            capture_output=True,
            check=False,
        )
    else:
        try:
            os.kill(pid, 15)
        except ProcessLookupError:
            pass


class ProcessGroup:
    """一组由本轮创建的子进程；停止时只结束自己拉起的进程。"""

    def __init__(self, log_dir: pathlib.Path) -> None:
        self.log_dir = log_dir
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self._procs: list[tuple[str, subprocess.Popen]] = []

    def spawn(self, label: str, argv: list[str], env: dict[str, str] | None = None,
              cwd: pathlib.Path | None = None) -> subprocess.Popen:
        log_path = self.log_dir / f"{label}.log"
        handle = open(log_path, "ab", buffering=0)
        proc = subprocess.Popen(
            argv,
            stdout=handle,
            stderr=subprocess.STDOUT,
            cwd=str(cwd) if cwd else None,
            env=env,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
        self._procs.append((label, proc))
        return proc

    def stop(self) -> list[str]:
        stopped = []
        for label, proc in self._procs:
            if proc.poll() is None:
                kill_tree(proc.pid)
                stopped.append(label)
        for _label, proc in self._procs:
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                pass
        return stopped

    def log_path(self, label: str) -> pathlib.Path:
        return self.log_dir / f"{label}.log"


# --------------------------------------------------------------------- 依赖栈


class L3Stack:
    """本轮独占的依赖栈：Qdrant + Embedding + Reranker + Mock。

    网关不放在这里——它按配置档启动（两档对照需要两个独立网关进程）。
    """

    def __init__(self, workdir: pathlib.Path, ports: PortMap) -> None:
        self.workdir = workdir
        self.ports = ports
        self.group = ProcessGroup(workdir / "logs")
        self.qdrant_url = f"http://127.0.0.1:{ports.qdrant_http}"
        self.embedding_url = f"http://127.0.0.1:{ports.embedding}"
        self.reranker_url = f"http://127.0.0.1:{ports.reranker}"
        self.mock_url = f"http://127.0.0.1:{ports.mock}"
        self.started: list[str] = []

    # -- 启停 ---------------------------------------------------------------
    def start(self) -> None:
        self._start_qdrant()
        self._start_llama(
            "embedding",
            self.ports.embedding,
            embedding_model_path(),
            extra=["--embedding", "-c", "2048", "-np", "8"],
        )
        self._start_llama(
            "reranker",
            self.ports.reranker,
            reranker_model_path(),
            extra=["--reranking", "-c", "1024", "-np", "4"],
        )
        self._start_mock()
        self._selfcheck()

    def _start_qdrant(self) -> None:
        config = {
            "log_level": "WARN",
            "service": {
                "enable_cors": False,
                "grpc_port": self.ports.qdrant_grpc,
                "host": "127.0.0.1",
                "http_port": self.ports.qdrant_http,
            },
            "storage": {
                "performance": {"max_optimization_threads": 2, "max_search_threads": 8},
                "snapshots_path": str(self.workdir / "qdrant-snapshots"),
                "storage_path": str(self.workdir / "qdrant-storage"),
                "temp_path": str(self.workdir / "qdrant-temp"),
                "wal": {"wal_capacity_mb": 1, "wal_segments_ahead": 0},
            },
            "telemetry_disabled": True,
        }
        cfg_path = self.workdir / "qdrant.yaml"
        cfg_path.write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
        self.group.spawn("qdrant", [str(qdrant_binary()), "--config-path", str(cfg_path)])
        wait_http(f"{self.qdrant_url}/readyz", timeout=120)
        self.started.append("qdrant")

    def _cuda_available(self) -> bool:
        if os.environ.get("L3_ACCEPT_LLAMA_DEVICE", "").strip().lower() in ("cpu", "none"):
            return False
        return shutil.which("nvidia-smi") is not None

    def _start_llama(self, label: str, port: int, model: pathlib.Path, extra: list[str]) -> None:
        threads = os.environ.get("L3_ACCEPT_LLAMA_THREADS", "4").strip() or "4"
        argv = [
            str(llama_server_binary()),
            "-m", str(model),
            "--host", "127.0.0.1",
            "--port", str(port),
            "--no-webui",
            "-t", threads,
        ]
        if self._cuda_available():
            argv += ["-ngl", "99", "--device", "CUDA0"]
        else:
            argv += ["-ngl", "0"]
        argv += extra
        self.group.spawn(label, argv)
        wait_http(f"http://127.0.0.1:{port}/health", timeout=300)
        self.started.append(label)

    def _start_mock(self) -> None:
        argv = [
            str(mock_binary()),
            "-addr", f"127.0.0.1:{self.ports.mock}",
            "-node-id", "mock-a",
            *MOCK_COMMON_ARGS,
        ]
        self.group.spawn("mock", argv)
        wait_http(f"{self.mock_url}/health", timeout=60)
        self.started.append("mock")

    def stop(self) -> list[str]:
        return self.group.stop()

    # -- 语义组件自检 -------------------------------------------------------
    def _selfcheck(self) -> dict:
        """真实语义链路自检：维度、真实重排分数语义。

        任何一项不通过都直接失败——不允许「拿假向量把流程跑通」。
        """
        emb = requests.post(
            f"{self.embedding_url}/v1/embeddings",
            json={"model": EMBEDDING_MODEL_NAME, "input": ["语义缓存自检问题"]},
            timeout=60,
        )
        if emb.status_code != 200:
            raise EvidenceError(f"嵌入服务自检失败：status={emb.status_code} body={emb.text[:200]}")
        dim = len(emb.json()["data"][0]["embedding"])
        if dim != EMBEDDING_DIM:
            raise EvidenceError(f"嵌入维度不是 {EMBEDDING_DIM}，实际 {dim}；不接受非预期实现")
        rr = requests.post(
            f"{self.reranker_url}/rerank",
            json={
                "model": RERANKER_MODEL_NAME,
                "query": "缓存存活时间",
                "documents": ["缓存存活时间是 1800 秒", "今天午饭吃什么"],
            },
            timeout=60,
        )
        if rr.status_code != 200:
            raise EvidenceError(f"重排服务自检失败：status={rr.status_code} body={rr.text[:200]}")
        parsed = parse_rerank_response(rr.json(), 2)
        self.semantic_selfcheck = {
            "embedding_dim": dim,
            "embedding_model": EMBEDDING_MODEL_NAME,
            "reranker_model": RERANKER_MODEL_NAME,
            "rerank_scores": parsed["scores"],
            "rerank_score_records": parsed["score_records"],
            "rerank_raw_response": parsed["raw_response"],
            "rerank_score_semantics": parsed["score_semantics"],
            "note": "真实 llama.cpp + GGUF 推理，不是假向量",
        }
        return self.semantic_selfcheck


# --------------------------------------------------------------------- 网关


def build_gateway_config(
    out_path: pathlib.Path,
    *,
    ports: PortMap,
    collection: str,
    threshold: float,
    margin: float,
    knowledge_revision: str,
    stage1_index_refresh_ms: int = 3000,
    query_budget_ms: int = 1000,
    embedding_timeout_ms: int = 1000,
    rerank_timeout_ms: int = 1000,
    base_config: pathlib.Path | None = None,
) -> pathlib.Path:
    """由仓库既有 dev 配置派生一份**本轮独占**的网关配置。

    仓库内的 config/config.dev.yaml 不会被修改；派生文件写到产物目录。
    L3 段的关键覆盖项都在这里，改动会体现在产物里的 generated-gateway.yaml。
    """
    base = base_config or (REPO_ROOT / "config" / "config.dev.yaml")
    if not base.exists():
        raise DependencyError(f"找不到基准配置：{base}")
    cfg = yaml.safe_load(base.read_text(encoding="utf-8"))

    cfg["server"]["listen"] = f"127.0.0.1:{ports.gateway}"
    cfg["auth"] = {
        "api_keys": [API_KEY],
        "key_tenants": {API_KEY: TENANT_ID},
        "allow_anonymous": False,
        "admin_api_keys": ["sk-l3-accept-admin"],
        "allow_admin_with_api_key": False,
    }
    cfg["models"] = [
        {
            "name": MODEL_NAME,
            "backend_model": MODEL_NAME,
            "cache_revision": MODEL_REVISION,
            "max_context": 32768,
            "endpoints": [
                {"id": "mock-a", "url": f"http://127.0.0.1:{ports.mock}", "weight": 1},
            ],
        }
    ]
    cfg["logging"]["level"] = "info"
    cfg["logging"]["access_log"] = True
    cfg["prefix"]["enabled"] = False
    cfg["routing"]["log_decisions"] = False

    cache = cfg.setdefault("cache", {})
    cache["enabled"] = True
    # L2 用内存驱动：本轮只需要单副本精确层，不需要跨副本共享，
    # 因此不依赖 Redis / Docker，缺依赖的风险面更小。
    cache["l2"] = {"driver": "memory", "ttl_seconds": 1800, "redis_addr": ""}
    l3 = cache["l3"]
    l3["enabled"] = True
    l3["mode"] = "enforce"
    l3["knowledge_revision"] = knowledge_revision
    l3["rerank_candidates"] = 2
    l3["query_budget_ms"] = query_budget_ms
    l3["max_concurrent_queries"] = 2
    l3["score"]["threshold"] = threshold
    l3["score"]["margin"] = margin
    l3["embedding"].update(
        {
            "endpoint": f"http://127.0.0.1:{ports.embedding}/v1/embeddings",
            "model": EMBEDDING_MODEL_NAME,
            "api_key": "",
            "timeout_ms": embedding_timeout_ms,
        }
    )
    l3["vector_store"].update(
        {
            "driver": "qdrant",
            "address": f"http://127.0.0.1:{ports.qdrant_http}",
            "collection": collection,
            "api_key": "",
            "search_concurrency": 32,
        }
    )
    l3["reranker"].update(
        {
            "endpoint": f"http://127.0.0.1:{ports.reranker}/rerank",
            "model": RERANKER_MODEL_NAME,
            "api_key": "",
            "timeout_ms": rerank_timeout_ms,
        }
    )
    l3["stage1"] = {"index_refresh_ms": stage1_index_refresh_ms, "local_budget_us": 10000}

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return out_path


class Gateway:
    """一个网关进程。L3 逐请求轨迹只在该进程上显式开启。"""

    def __init__(self, config_path: pathlib.Path, workdir: pathlib.Path, ports: PortMap,
                 group: ProcessGroup) -> None:
        self.config_path = config_path
        self.ports = ports
        self.group = group
        self.url = f"http://127.0.0.1:{ports.gateway}"
        self.log_path = group.log_path("gateway")
        self.label = "gateway"

    def start(self, extra_env: dict[str, str] | None = None) -> None:
        env = dict(os.environ)
        env["MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS"] = "1"
        if extra_env:
            env.update(extra_env)
        self.group.spawn(self.label, [str(gateway_binary()), "-config", str(self.config_path)], env=env)
        wait_http(f"{self.url}/healthz", timeout=120)

    def stop(self) -> None:
        # 只结束本进程（ProcessGroup.stop 会按 pid 结束整棵树）。
        for label, proc in self.group._procs:  # noqa: SLF001 - 同模块内定向停止
            if label == self.label and proc.poll() is None:
                kill_tree(proc.pid)
                return


# --------------------------------------------------------------------- Qdrant


def qdrant_ensure_collection(address: str, name: str, dim: int = EMBEDDING_DIM) -> dict:
    resp = requests.put(
        f"{address}/collections/{name}",
        json={"vectors": {"size": dim, "distance": "Cosine"}, "wal_config": {"wal_capacity_mb": 1}},
        timeout=30,
    )
    if resp.status_code not in (200, 409):
        raise EvidenceError(f"创建 collection {name} 失败：status={resp.status_code} {resp.text[:200]}")
    info = requests.get(f"{address}/collections/{name}", timeout=30).json()
    size = info["result"]["config"]["params"]["vectors"]["size"]
    if size != dim:
        raise EvidenceError(f"collection {name} 的向量维度是 {size}，预期 {dim}")
    return info


def qdrant_list_points(address: str, name: str, limit: int = 1000) -> list[dict]:
    resp = requests.post(
        f"{address}/collections/{name}/points/scroll",
        json={"filter": {"must": []}, "limit": limit, "with_payload": True, "with_vector": False},
        timeout=60,
    )
    if resp.status_code != 200:
        raise EvidenceError(f"读取 collection {name} 失败：status={resp.status_code}")
    return resp.json()["result"]["points"]


def qdrant_delete_points(address: str, name: str, ids: list[str]) -> int:
    if not ids:
        return 0
    resp = requests.post(
        f"{address}/collections/{name}/points/delete",
        json={"points": ids},
        timeout=60,
    )
    if resp.status_code != 200:
        raise EvidenceError(f"删除 collection {name} 的点失败：status={resp.status_code} {resp.text[:200]}")
    return len(ids)


def qdrant_get_point(address: str, name: str, point_id: str) -> dict | None:
    resp = requests.get(f"{address}/collections/{name}/points/{point_id}", timeout=30)
    if resp.status_code != 200:
        return None
    result = resp.json().get("result")
    return result if isinstance(result, dict) else None


def qdrant_drop_collection(address: str, name: str) -> None:
    requests.delete(f"{address}/collections/{name}", timeout=30)


# --------------------------------------------------------------------- 请求


def chat(
    gateway_url: str,
    text: str,
    *,
    model: str = MODEL_NAME,
    key: str = API_KEY,
    max_tokens: int = 64,
    timeout: float = 120.0,
) -> dict:
    """发一条业务请求，返回状态、响应头与正文摘要。"""
    body = {
        "model": model,
        "messages": [{"role": "user", "content": text}],
        "temperature": 0,
        "max_tokens": max_tokens,
    }
    resp = requests.post(
        f"{gateway_url}/v1/chat/completions",
        json=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        timeout=timeout,
    )
    try:
        payload = resp.json()
    except ValueError:
        payload = {"raw": resp.text[:400]}
    content = ""
    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        content = ""
    return {
        "status": resp.status_code,
        "headers": {k: v for k, v in resp.headers.items()},
        "request_id": resp.headers.get("X-Request-Id", ""),
        "cache_status": resp.headers.get("X-Cache-Status", ""),
        "cache_layer": resp.headers.get("X-Cache-Layer", ""),
        "backend_id": resp.headers.get("X-Backend-Id", ""),
        "semantic_query_ms": resp.headers.get("X-Semantic-Query-Ms", ""),
        "content": content,
        "content_sha_prefix": content[:60],
        "body_keys": sorted(payload.keys()) if isinstance(payload, dict) else [],
    }


# --------------------------------------------------------------------- 证据


def read_access_log(log_path: pathlib.Path) -> list[dict]:
    """读取网关访问日志里的 request 行（每行一个 JSON）。"""
    rows: list[dict] = []
    if not log_path.exists():
        return rows
    for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("msg") == "request":
            rows.append(row)
    return rows


def find_access_row(log_path: pathlib.Path, request_id: str) -> dict | None:
    for row in read_access_log(log_path):
        if row.get("request_id") == request_id:
            return row
    return None


def wait_for_access_row(log_path: pathlib.Path, request_id: str, timeout: float = 10.0) -> dict | None:
    """等访问日志把这一行刷出来。

    访问日志不是同步落盘的：请求刚返回时那一行可能还没写进文件。
    直接读会得到「找不到」并把证据判成缺失，因此这里显式等待。
    """
    deadline = time.time() + timeout
    while True:
        row = find_access_row(log_path, request_id)
        if row is not None:
            return row
        if time.time() >= deadline:
            return None
        time.sleep(0.2)


def trace_stages(row: dict | None) -> list[dict]:
    """取出 l3_diagnostic.stages（扁平列表，每段自带 stage 名）。"""
    if not row:
        return []
    diag = row.get("l3_diagnostic") or {}
    stages = diag.get("stages")
    return stages if isinstance(stages, list) else []


def stage_by_name(row: dict | None, name: str) -> dict | None:
    for stage in trace_stages(row):
        if stage.get("stage") == name:
            return stage
    return None


def mock_served_request(log_path: pathlib.Path, request_id: str) -> bool:
    """Mock 后端日志里是否出现过这个 request_id（= 该请求真的回源了）。"""
    if not log_path.exists():
        return False
    return request_id in log_path.read_text(encoding="utf-8", errors="replace")


def mock_request_count(log_path: pathlib.Path) -> int:
    if not log_path.exists():
        return 0
    text = log_path.read_text(encoding="utf-8", errors="replace")
    return text.count('"event":"mock_request_stages"')


# --------------------------------------------------------------------- 判定


def judge_l3_hit(
    *,
    request: dict,
    row: dict | None,
    seed_question: str,
    qdrant_address: str,
    collection: str,
    mock_log: pathlib.Path,
) -> dict:
    """按固定口径判定一次 L3 命中，并给出五项证据。

    五项缺一不可：
      E1 改写文本不同于种子；
      E2 命中层为 L3；
      E3 命中来源对应预期种子（查 Qdrant 命中 profile 的 payload.question）；
      E4 真实语义链路实际执行（embedding / qdrant / rerank 三段轨迹齐备）；
      E5 该请求没有新增 Mock 回源。
    """
    evidence: dict = {}
    probe_text = request.get("probe_text", "")

    evidence["E1_text_differs_from_seed"] = bool(seed_question) and probe_text.strip() != seed_question.strip()

    evidence["E2_cache_layer_is_l3"] = request.get("cache_layer") == "L3" and request.get("cache_status") == "HIT"

    final = stage_by_name(row, "final") or {}
    profile_id = final.get("profile_id", "")
    hit_payload = None
    if profile_id:
        hit_payload = qdrant_get_point(qdrant_address, collection, profile_id)
    hit_question = ""
    if isinstance(hit_payload, dict):
        hit_question = str((hit_payload.get("payload") or {}).get("question", ""))
    evidence["E3_hit_source_is_expected_seed"] = bool(profile_id) and hit_question.strip() == seed_question.strip()
    evidence["E3_profile_id"] = profile_id
    evidence["E3_hit_question"] = hit_question

    embedding_stage = stage_by_name(row, "embedding") or {}
    qdrant_stage = stage_by_name(row, "qdrant") or {}
    rerank_stage = stage_by_name(row, "rerank") or {}
    evidence["E4_semantic_chain_executed"] = bool(
        embedding_stage.get("status") in ("ok", "completed", "success")
        and qdrant_stage.get("candidates")
        and rerank_stage.get("candidates")
    )
    evidence["E4_embedding_status"] = embedding_stage.get("status")
    evidence["E4_embedding_dim"] = embedding_stage.get("dimension")
    evidence["E4_qdrant_candidate_count"] = len(qdrant_stage.get("candidates") or [])
    evidence["E4_rerank_candidate_count"] = len(rerank_stage.get("candidates") or [])
    evidence["E4_rerank_status"] = rerank_stage.get("status")

    request_id = request.get("request_id", "")
    evidence["E5_no_new_mock_origin"] = bool(request_id) and not mock_served_request(mock_log, request_id)
    evidence["E5_no_backend_id_header"] = not request.get("backend_id")

    passed = all(
        evidence[key]
        for key in (
            "E1_text_differs_from_seed",
            "E2_cache_layer_is_l3",
            "E3_hit_source_is_expected_seed",
            "E4_semantic_chain_executed",
            "E5_no_new_mock_origin",
            "E5_no_backend_id_header",
        )
    )
    return {"passed": passed, "evidence": evidence}


def write_json(path: pathlib.Path, payload: object) -> pathlib.Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def dir_size_bytes(path: pathlib.Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for item in path.rglob("*"):
        if item.is_file():
            total += item.stat().st_size
    return total


def eprint(*args: object) -> None:
    print(*args, file=sys.stderr, flush=True)


def stdout_utf8() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):  # pragma: no cover
        pass
