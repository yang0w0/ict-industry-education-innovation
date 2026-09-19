"""并发击穿保护验证：证明 SingleFlight 真的把 N 次并发相同请求合并成 1 次后端调用。

为什么单独用 Python 写这一段而不是放在 PowerShell 里：
PowerShell 的 [Task]::Run 无法访问默认 Runspace，脚本块在后台线程里不能执行；
而缓存击穿恰恰只在真正并发时才暴露。用 Python 的线程池可以干净地发出并发请求。

判据说明：
    期望「MISS 数」远小于并发数。理想情况是恰好 1 次 MISS——
    第一个请求未命中并触发推理，其余请求在推理进行中被合并等待，
    推理完成后它们直接在同一次调用里拿到结果。
    实际允许少量额外 MISS，因为并发请求的到达时间不可能完全一致：
    若推理已经结束、缓存已写入，后续请求会直接 HIT；
    若某个请求在合并窗口关闭后才到达，就会再触发一次 MISS。

用法：
    python tests/p2_singleflight.py
退出码 0 表示通过。
"""

from __future__ import annotations

import concurrent.futures
import os
import sys
import time
import uuid

import httpx

BASE = os.environ.get("GATEWAY_BASE", "http://127.0.0.1:8080")
KEY = os.environ.get("GATEWAY_KEY", "sk-dev-local-only")
MODEL = os.environ.get("GATEWAY_MODEL", "qwen2.5-14b-instruct")
CONCURRENCY = int(os.environ.get("CONCURRENCY", "50"))


def one_request(client: httpx.Client, prompt: str) -> tuple[str, float]:
    """发一个请求，返回 (缓存状态, 耗时毫秒)。"""
    t0 = time.perf_counter()
    resp = client.post(
        f"{BASE}/v1/chat/completions",
        headers={"Authorization": f"Bearer {KEY}"},
        json={
            "model": MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
            "max_tokens": 16,
        },
        timeout=60.0,
    )
    elapsed = (time.perf_counter() - t0) * 1000
    resp.raise_for_status()
    return resp.headers.get("X-Cache-Status", "UNKNOWN"), elapsed


def cross_format_replay(client: httpx.Client) -> int:
    """验证跨传输格式的缓存回放：非流式写入的内容，用流式请求读出时必须仍是 SSE。

    这是一条回归测试。曾经存在的缺陷：回放方式按"缓存条目的形态"决定，
    于是非流式写入的 JSON 被原样返回给 stream=true 的客户端，
    Content-Type 还是 application/json，SDK 按 SSE 解析时直接报错。
    正确行为是回放方式服从**客户端要什么**。
    """
    prompt = f"跨格式回放验证：{uuid.uuid4().hex[:12]}"
    headers = {"Authorization": f"Bearer {KEY}"}
    failures = 0

    # 1) 非流式请求，写入缓存。
    r1 = client.post(
        f"{BASE}/v1/chat/completions",
        headers=headers,
        json={"model": MODEL, "messages": [{"role": "user", "content": prompt}],
              "temperature": 0, "max_tokens": 16},
        timeout=60.0,
    )
    r1.raise_for_status()
    if r1.headers.get("X-Cache-Status") != "MISS":
        print(f"  [FAIL] 首次非流式请求应为 MISS，实际 {r1.headers.get('X-Cache-Status')}")
        return 1
    print("  [PASS] 非流式请求写入缓存")

    # 2) 同一内容改用流式请求，应命中缓存且必须以 SSE 回放。
    r2 = client.post(
        f"{BASE}/v1/chat/completions",
        headers=headers,
        json={"model": MODEL, "messages": [{"role": "user", "content": prompt}],
              "temperature": 0, "max_tokens": 16, "stream": True},
        timeout=60.0,
    )
    r2.raise_for_status()

    status = r2.headers.get("X-Cache-Status")
    ctype = r2.headers.get("Content-Type", "")
    body = r2.text

    if status != "HIT":
        print(f"  [FAIL] 流式请求应命中缓存，实际 {status}")
        failures += 1
    else:
        print("  [PASS] 流式请求命中缓存")

    if not ctype.startswith("text/event-stream"):
        print(f"  [FAIL] 流式命中应返回 text/event-stream，实际 {ctype!r}")
        failures += 1
    else:
        print("  [PASS] Content-Type 为 text/event-stream")

    if not body.startswith("data: "):
        print(f"  [FAIL] 流式命中响应体应以 'data: ' 开头，实际 {body[:80]!r}")
        failures += 1
    elif "[DONE]" not in body:
        print("  [FAIL] 流式命中响应缺少 [DONE] 结束标记")
        failures += 1
    else:
        print("  [PASS] 响应体是合法 SSE 且含 [DONE]")

    return failures


def main() -> int:
    # 每个请求都带唯一的稳定前缀，避免与之前测试的缓存冲突。
    prompt = f"击穿保护验证：请解释多级缓存的读时回填机制。批次 {uuid.uuid4().hex[:12]}"

    print(f"\n=== P2 并发与回放验证 @ {BASE} 并发={CONCURRENCY} ===")

    with httpx.Client() as client:
        print("\n[跨传输格式缓存回放]")
        cross_failures = cross_format_replay(client)

        print(f"\n[防击穿：{CONCURRENCY} 并发相同请求]")
        # 用线程池同时发起，确保请求真正重叠。
        with concurrent.futures.ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
            futures = [pool.submit(one_request, client, prompt) for _ in range(CONCURRENCY)]
            results = [f.result() for f in futures]

    statuses = [s for s, _ in results]
    latencies = [ms for _, ms in results]

    miss = statuses.count("MISS")
    hit = statuses.count("HIT")
    merged = statuses.count("MERGED")
    bypass = statuses.count("BYPASS")
    other = len(statuses) - miss - hit - merged - bypass

    latencies.sort()
    p50 = latencies[len(latencies) // 2]
    p99 = latencies[min(len(latencies) - 1, int(len(latencies) * 0.99))]

    print(f"  状态分布: MISS={miss}  MERGED={merged}  HIT={hit}  BYPASS={bypass}  其他={other}")
    print(f"  延迟: P50={p50:.0f}ms  P99={p99:.0f}ms  最大={latencies[-1]:.0f}ms")

    failures = cross_failures
    if other > 0:
        print(f"  [FAIL] 出现了 {other} 个未知缓存状态")
        failures += 1
    else:
        print("  [PASS] 所有请求都得到了明确的缓存状态")

    # 核心断言：MISS 即"真正打到后端的推理次数"。
    # MERGED / HIT 都表示该请求没有产生额外后端调用。
    if miss <= 2:
        print(f"  [PASS] 击穿保护生效：{CONCURRENCY} 并发只产生 {miss} 次后端推理")
    elif miss <= 5:
        print(f"  [WARN] {CONCURRENCY} 并发产生 {miss} 次推理，合并基本生效但有少量竞态窗口")
    else:
        print(f"  [FAIL] {CONCURRENCY} 并发产生 {miss} 次推理，缓存被击穿，SingleFlight 未生效")
        failures += 1

    print(f"\n=== 结果：{'通过' if failures == 0 else '失败'} ===")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except httpx.ConnectError:
        print(f"无法连接网关 {BASE}，请先启动服务（见 README）")
        sys.exit(2)
