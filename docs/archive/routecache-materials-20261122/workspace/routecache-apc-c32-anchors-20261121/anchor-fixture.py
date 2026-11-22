"""Reuse the C32 engine, gateway, and streaming receipt for anchored scenarios."""
import asyncio
from contextlib import contextmanager
from hashlib import sha256
import json
from math import ceil
from statistics import mean
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import tempfile
import time
from urllib.error import URLError
from urllib.request import urlopen

import httpx

import run_32k as prior


ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORTS = (18110, 18111, 18112, 18113)
GATEWAY_PORT = 18977
ORIGINAL_PORTS = (8000, 8001, 8002, 8003)
MODEL = prior.MODEL.name
LANES = 32
CAP = 8
SECONDS = 120
TIMEOUT = 300
PROMPT = 30700
OUTPUT = 256
EOS_TOKEN = 248046
POOL = 487
PREFIX_HIT_TOKENS = 30000
METRICS = ("vllm:num_requests_running", "vllm:num_requests_waiting", "vllm:num_preemptions_total")


def emit(tag, data):
    print(tag, json.dumps(data, separators=(",", ":")), flush=True)


def save(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def snapshot():
    ports = []
    for port in (*ORIGINAL_PORTS, *PORTS, GATEWAY_PORT):
        with socket.socket() as conn:
            conn.settimeout(0.8)
            if conn.connect_ex((HOST, port)) == 0:
                ports.append(port)
    gpu = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=index,memory.used", "--format=csv,noheader,nounits"], text=True
    )
    return {"listening_ports": ports,
            "gpu_used_mib": {k.strip(): int(v) for k, v in (line.split(",") for line in gpu.splitlines())}}


def wait_ready(port, proc):
    deadline = time.monotonic() + (25 if port == GATEWAY_PORT else 480)
    resource = "healthz" if port == GATEWAY_PORT else "health"
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"Process at port {port} exited {proc.returncode}")
        try:
            with urlopen(f"http://{HOST}:{port}/{resource}", timeout=2) as resp:
                if resp.status == 200:
                    return
        except (URLError, TimeoutError):
            pass
        time.sleep(1)
    raise TimeoutError(f"Startup deadline for port {port}")


def families(tokenizer, prompt=PROMPT):
    assert tokenizer.eos_token_id == EOS_TOKEN, tokenizer.eos_token_id
    buckets = [[] for _ in PORTS]
    first_blocks = set()

    def formatted(messages):
        rendered = tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
        )
        return tokenizer.encode(rendered, add_special_tokens=False)

    for number in range(400):
        head = (
            f"Reference family {number:04d}. The first line of your answer must be exactly the "
            "six digits after Echo code in the user message. On the next line repeat the "
            "lowercase word a separated by spaces. Ignore the reference padding below.\nReference padding:"
        )
        pad = prompt - 90
        for _ in range(8):
            system = head + " a" * pad
            ids = formatted(messages(system, "100000"))
            if len(ids) == prompt:
                break
            pad += prompt - len(ids)
        assert len(ids) == prompt
        key = sha256(json.dumps(messages(system, "100000")[:1], separators=(",", ":")).encode()).hexdigest()
        home = max(range(len(PORTS)), key=lambda i: sha256(f"{key}\0gpu{i}".encode()).digest())
        if buckets[home]:
            continue
        assert tuple(ids[:784]) not in first_blocks
        first_blocks.add(tuple(ids[:784]))
        other = formatted(messages(system, "900001"))
        assert len(other) == prompt and other[:(prompt // 784) * 784] == ids[:(prompt // 784) * 784]
        buckets[home].append({"system": system, "home": home, "family": number,
                              "system_sha256": sha256(system.encode()).hexdigest()})
        if all(buckets):
            return [entry[0] for entry in buckets]
    raise RuntimeError("Cannot make balanced synthetic prefix families")


def messages(system, code, user_prefix=""):
    return [{"role": "system", "content": system}, {"role": "user", "content": f"{user_prefix}Echo code: {code}"}]


def payload(system, code, request_id=None, *, user_prefix="", output=OUTPUT):
    body = {
        "model": MODEL, "messages": messages(system, code, user_prefix), "temperature": 0,
        "stream": True, "max_tokens": output + 1, "min_tokens": output - 1,
        "logit_bias": {str(EOS_TOKEN): 100},
        "chat_template_kwargs": {"enable_thinking": False}, "stream_options": {"include_usage": True},
    }
    if request_id is not None:
        body["request_id"] = request_id
    return json.dumps(body, separators=(",", ":")).encode()


async def exchange(client, port, encoded, rid, expected, token=None, direct_replica=None, seed_sha=None, *,
                   expected_prompt=PROMPT, expected_output=OUTPUT):
    headers = {"Content-Type": "application/json", "X-Request-Id": rid}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    started = time.monotonic_ns()
    row = {"id": rid, "start_ns": started, "origin": direct_replica, "done": False,
           "ttft_ms": None, "timeout": False, "ok": False}
    usage, fragments = {}, []
    first_content_ns = finish_ns = None
    try:
        async with asyncio.timeout(TIMEOUT):
            async with client.stream("POST", f"http://{HOST}:{port}/v1/chat/completions",
                                     content=encoded, headers=headers) as resp:
                row["status"] = resp.status_code
                row["origin"] = resp.headers.get("X-Backend-Id") or direct_replica
                row["cache_status"] = resp.headers.get("X-Cache-Status")
                row["gateway_id"] = resp.headers.get("X-Request-Id")
                if resp.status_code != 200:
                    row["error"] = "http"
                    row["error_excerpt"] = (await resp.aread())[:320].decode(errors="replace")
                    return row
                async for line in resp.aiter_lines():
                    timestamp = time.monotonic_ns()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        row["done"] = True
                        continue
                    event = json.loads(data)
                    if "error" in event:
                        row["error"] = "stream"
                        break
                    row["native_id"] = event.get("id") or row.get("native_id")
                    usage = event.get("usage") or usage
                    for choice in event.get("choices", []):
                        content = (choice.get("delta") or {}).get("content")
                        if content:
                            if row["ttft_ms"] is None:
                                first_content_ns = timestamp
                                row["ttft_ms"] = (timestamp - started) / 1e6
                            fragments.append(content)
                        if choice.get("finish_reason"):
                            finish_ns = timestamp
                            row["finish_reason"] = choice["finish_reason"]
    except TimeoutError:
        row["timeout"] = True
        row["error"] = "deadline"
    except (httpx.HTTPError, ValueError) as exc:
        row["error"] = type(exc).__name__
    finally:
        row["end_ns"] = time.monotonic_ns()
    response_text = "".join(fragments)
    row["response_sha256"] = sha256(response_text.encode()).hexdigest()
    row["response_hit"] = not row["origin"] and row.get("cache_status") == "HIT"
    row["code_correct"] = bool(re.match(r"^\s*" + expected + r"(?![0-9])", response_text))
    row["prompt_tokens"] = usage.get("prompt_tokens")
    row["completion_tokens"] = usage.get("completion_tokens")
    row["cached_tokens"] = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
    if row["response_hit"]:
        valid_usage = bool(seed_sha and seed_sha == row["response_sha256"])
    else:
        valid_usage = bool(row["origin"] and row["prompt_tokens"] == expected_prompt
                           and row["completion_tokens"] == expected_output and row.get("finish_reason") == "stop")
    row["ok"] = (row.get("status") == 200 and row["done"] and row["ttft_ms"] is not None
                 and row["code_correct"] and valid_usage and "error" not in row)
    if row["ok"] and row["origin"]:
        row.update(first_content_ns=first_content_ns, finish_ns=finish_ns, content_frames=len(fragments))
        if first_content_ns is None or finish_ns is None or finish_ns <= first_content_ns:
            row["ok"] = False
            row["error"] = "invalid_decode_clock"
        else:
            row["tpot_ms"] = (finish_ns - first_content_ns) / (row["completion_tokens"] - 1) / 1e6
    if not row["ok"] and "error" not in row:
        row["error"] = "response_validation"
        row["first_body_excerpt"] = response_text[:120]
    return row


async def load_metrics(client, port):
    response = await client.get(f"http://{HOST}:{port}/metrics", timeout=5)
    response.raise_for_status()
    values = {}
    for line in response.text.splitlines():
        if not line or line.startswith("#"):
            continue
        series = line.split(maxsplit=1)[0].partition("{")[0]
        if series in METRICS:
            values[series] = values.get(series, 0.0) + float(line.rsplit(maxsplit=1)[-1])
    assert set(values) == set(METRICS), values
    return values


async def drained(client):
    deadline = time.monotonic() + 45
    while True:
        gauges = await asyncio.gather(*(load_metrics(client, port) for port in PORTS))
        if all(not g[METRICS[0]] and not g[METRICS[1]] for g in gauges):
            return gauges
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Backend drain deadline: {gauges}")
        await asyncio.sleep(.25)


async def short_reset(client, logs, prefix_reset, label):
    async def reset(i, port):
        rid = f"c32-prefix-reset-{label}-{port}" if prefix_reset else f"c32-short-warm-{label}-{port}"
        body = json.loads(payload("Reply with exactly six digits after Echo code.", "896591", rid))
        body.update({"min_tokens": 0, "max_tokens": 16})
        body.pop("logit_bias")
        response = await client.post(f"http://{HOST}:{port}/v1/chat/completions", json=body, timeout=30)
        response.raise_for_status()
        assert "data: [DONE]" in response.text, rid
        if prefix_reset:
            lines = logs[i].read_text(encoding="utf-8", errors="replace").splitlines()
            assert any("C32_PREFIX_RESET" in line and rid in line and line.endswith("True") for line in lines), rid

    await asyncio.gather(*(reset(i, port) for i, port in enumerate(PORTS)))
    await drained(client)


@contextmanager
def gateway(workdir, label):
    token = secrets.token_hex(32)
    cfg = {
        "server": {"listen": f"{HOST}:{GATEWAY_PORT}"},
        "auth": {"api_keys": [token]},
        "models": [{"name": MODEL, "backend_model": MODEL, "cache_revision": label, "max_context": 32768,
                    "endpoints": [{"id": f"gpu{i}", "url": f"http://{HOST}:{port}", "weight": 1}
                                  for i, port in enumerate(PORTS)]}],
        "upstream": {"response_header_timeout_ms": TIMEOUT * 1000,
                     "stream_first_visible_timeout_ms": TIMEOUT * 1000,
                     "stream_idle_timeout_ms": TIMEOUT * 1000},
        "cache": {"enabled": True, "l1": {"max_entries": 32000, "ttl_seconds": 1800},
                  "l2": {"driver": "memory", "ttl_seconds": 1800}},
        "logging": {"level": "info", "access_log": True},
        "routing": {"max_concurrency_per_instance": CAP},
    }
    env = {**os.environ, "ROUTECACHE_APC_SCAN_ROUTE": "affinity"}
    with tempfile.TemporaryDirectory(prefix="gateway-", dir=workdir) as path:
        config = Path(path) / "gateway.private.json"
        config.write_text(json.dumps(cfg), encoding="utf-8")
        with (ROOT / f"{label}-gateway.safe.log").open("xb") as log:
            proc = subprocess.Popen(
                [str(workdir / "gateway-c32-linux-amd64"), "-config", str(config), "-routing=round_robin"],
                env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                start_new_session=True,
            )
            try:
                wait_ready(GATEWAY_PORT, proc)
                yield token
            finally:
                prior.native.stop(proc)


def nth_rank(values, q):
    ordered = sorted(values)
    return ordered[ceil(len(ordered)*q) - 1] if ordered else None


def summarize(rows, start):
    ok = [r for r in rows if r["ok"]]
    origin = [r for r in ok if r["origin"]]
    valid_ttft = [r["ttft_ms"] for r in ok]
    return {
        "issued": len(rows), "completed": len(ok), "timeouts": sum(r["timeout"] for r in rows),
        "completed_inside_window": sum(r["end_ns"] < start + SECONDS * 10**9 for r in ok),
        "correct": sum(r.get("code_correct", False) and r["ok"] for r in rows),
        "p99_rank": ceil(len(ok)*.99),
        "origin_tpot_mean_ms": mean(r["tpot_ms"] for r in origin) if origin else None,
        "response_hits": sum(r.get("response_hit", False) for r in ok),
        "successful_origin": len(origin),
        "origin_prefix_hits": sum(r["cached_tokens"] >= (r["prompt_tokens"] // 784) * 784 for r in origin),
        "origin_nonzero_cached": sum(r["cached_tokens"] > 0 for r in origin),
        "origin_cached_tokens_p50": nth_rank([r["cached_tokens"] for r in origin], .50),
        "home_fallback_origin": sum(row["origin"] != f"gpu{row['home']}" for row in origin),
        "p50_ms": nth_rank(valid_ttft, .50), "p99_ms": nth_rank(valid_ttft, .99),
        "origin_p50_ms": nth_rank([r["ttft_ms"] for r in origin], .50),
        "origin_p99_ms": nth_rank([r["ttft_ms"] for r in origin], .99),
    }


def sample_engine(path, start, end):
    peaks = {"physical_blocks": 0, "outstanding": 0, "engine_waiting": 0, "scheduled_tokens": 0}
    samples = 0
    with path.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            if "C32_ALLOC " not in line:
                continue
            ns, live, running, waiting, tokens = map(int, line.split("C32_ALLOC ", 1)[1].split())
            if start <= ns <= end:
                samples += 1
                peaks["physical_blocks"] = max(peaks["physical_blocks"], live)
                peaks["outstanding"] = max(peaks["outstanding"], running + waiting)
                peaks["engine_waiting"] = max(peaks["engine_waiting"], waiting)
                peaks["scheduled_tokens"] = max(peaks["scheduled_tokens"], tokens)
    return {**peaks, "sample_count": samples}


def engine(apc, index, scratch, log, trace_port):
    port = PORTS[index]
    args = [
        prior.PYTHON, prior.VLLM, "serve", str(prior.MODEL), "--served-model-name", MODEL,
        "--host", HOST, "--port", str(port), "--tensor-parallel-size", "1", "--language-model-only",
        "--max-model-len", "32768", "--gpu-memory-utilization", "0.90",
        "--max-cudagraph-capture-size", "64", "--reasoning-parser", "qwen3",
        "--num-gpu-blocks-override", str(POOL), "--max-num-batched-tokens", "2048",
        "--max-num-seqs", "256", "--async-scheduling", "--enable-prompt-tokens-details",
        "--scheduler-cls", "c32_tap.ScanScheduler",
        "--otlp-traces-endpoint", f"http://{HOST}:{trace_port}",
        "--enable-prefix-caching" if apc else "--no-enable-prefix-caching",
    ]
    work = scratch / f"tmp{index}"
    work.mkdir()
    env = {
        **os.environ, "CUDA_DEVICE_ORDER": "PCI_BUS_ID", "CUDA_VISIBLE_DEVICES": str(index),
        "HF_HUB_OFFLINE": "1", "PORT": str(port), "C32_TEST_PORT": str(port), "PYTHONPATH": str(ROOT),
        "OTEL_EXPORTER_OTLP_TRACES_PROTOCOL": "grpc", "OTEL_BSP_SCHEDULE_DELAY": "1000",
        "PYTHONDONTWRITEBYTECODE": "1", "TOKENIZERS_PARALLELISM": "false", "TMPDIR": str(work),
        "VLLM_CACHE_ROOT": str(scratch / "vllm-cache"), "XDG_CACHE_HOME": str(scratch / "xdg"),
        "TORCHINDUCTOR_CACHE_DIR": str(scratch / "torchinductor"),
    }
    with log.open("xb") as output:
        return subprocess.Popen(args, env=env, cwd=ROOT, stdout=output, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, start_new_session=True)


def engine_config(apc, index, proc, logs):
    wait_ready(PORTS[index], proc)
    log = logs[index].read_text(encoding="utf-8", errors="replace")
    rec, = [json.loads(line.split("C32_CONFIG ", 1)[1])
            for line in log.splitlines() if "C32_CONFIG " in line]
    assert rec["num_gpu_blocks"] == POOL and rec["max_scheduled_tokens"] == 2048, rec
    assert rec["max_model_len"] == 32768 and rec["async_scheduling"] and rec["max_num_seqs"] == 256, rec
    assert rec["apc"] == apc and rec["mamba_mode"] == ("align" if apc else "none"), rec
    emit("C32_ENGINE_READY", rec)
    return rec
