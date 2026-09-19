"""契约测试：用官方 OpenAI Python SDK 直连网关，验证"业务无感"。

这是赛题"接入 OpenAI 兼容格式"这条要求的硬性验证方式：评审看到的事实不是
"我们自己写的 curl 能通"，而是"官方 SDK 一行代码不改就能通"。

运行前提：3 个 mock 后端（9001/9002/9003）与网关（8080）已启动。

用法：
    python tests/contract_openai_sdk.py
退出码 0 表示全部通过。
"""

from __future__ import annotations

import os
import sys
import time

from openai import OpenAI, APIStatusError, APIConnectionError

BASE_URL = os.environ.get("GATEWAY_BASE", "http://127.0.0.1:8080") + "/v1"
API_KEY = os.environ.get("GATEWAY_KEY", "sk-dev-local-only")
MODEL = os.environ.get("GATEWAY_MODEL", "qwen2.5-14b-instruct")

client = OpenAI(base_url=BASE_URL, api_key=API_KEY)

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    mark = "PASS" if ok else "FAIL"
    line = f"  [{mark}] {name}"
    if detail and not ok:
        line += f" -> {detail}"
    print(line)


def main() -> int:
    print(f"\n=== OpenAI SDK 契约测试 @ {BASE_URL}  model={MODEL} ===")

    # --- 1. models.list：SDK 能读到网关注册的模型 ---
    print("\n[1] client.models.list()")
    try:
        models = client.models.list()
        ids = [m.id for m in models.data]
        check("能列出模型列表", len(ids) > 0, f"ids={ids}")
        check(f"列表包含 {MODEL}", MODEL in ids, f"ids={ids}")
    except Exception as exc:  # noqa: BLE001
        check("能列出模型列表", False, repr(exc))

    # --- 2. 非流式 chat.completions.create ---
    print("\n[2] 非流式 chat.completions.create")
    try:
        t0 = time.perf_counter()
        resp = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": "用一句话说明什么是缓存命中率。"}],
            temperature=0,
            max_tokens=32,
        )
        elapsed = (time.perf_counter() - t0) * 1000
        content = resp.choices[0].message.content or ""
        check("返回 200 且有内容", len(content) > 0, f"content={content[:60]!r}")
        check("choices[0].finish_reason 存在", resp.choices[0].finish_reason is not None)
        check(
            "usage 字段可读",
            resp.usage is not None and (resp.usage.total_tokens or 0) > 0,
            f"usage={resp.usage}",
        )
        check("model 字段回显正确", resp.model == MODEL, f"model={resp.model}")
        print(f"       耗时 {elapsed:.0f} ms, object={resp.object}")
    except Exception as exc:  # noqa: BLE001
        check("非流式调用成功", False, repr(exc))

    # --- 3. 流式 chat.completions.create（含 TTFT 与增量拼接）---
    print("\n[3] 流式 chat.completions.create(stream=True)")
    try:
        t0 = time.perf_counter()
        ttft_ms = -1.0
        chunks = 0
        parts: list[str] = []
        finish_reason = None
        stream = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": "请分三点说明多级缓存的层级设计。"}],
            temperature=0,
            max_tokens=32,
            stream=True,
        )
        for chunk in stream:
            if ttft_ms < 0:
                ttft_ms = (time.perf_counter() - t0) * 1000
            chunks += 1
            if chunk.choices:
                delta = chunk.choices[0].delta
                if delta and delta.content:
                    parts.append(delta.content)
                if chunk.choices[0].finish_reason:
                    finish_reason = chunk.choices[0].finish_reason
        total_ms = (time.perf_counter() - t0) * 1000
        text = "".join(parts)

        check("流式返回了多个 chunk", chunks > 3, f"chunks={chunks}")
        check("增量内容可拼接成完整回答", len(text) > 0, f"text={text[:60]!r}")
        check("收到 finish_reason", finish_reason is not None, f"finish_reason={finish_reason}")
        # 这条是本项最关键断言：若网关做了整体缓冲，TTFT 会接近总时长。
        check(
            "TTFT 显著小于总时长（未整体缓冲）",
            0 < ttft_ms < total_ms * 0.7,
            f"ttft={ttft_ms:.0f}ms total={total_ms:.0f}ms",
        )
        print(f"       TTFT={ttft_ms:.0f} ms  总时长={total_ms:.0f} ms  chunks={chunks}")
    except Exception as exc:  # noqa: BLE001
        check("流式调用成功", False, repr(exc))

    # --- 4. 错误路径：无效 API Key 必须抛 AuthenticationError ---
    print("\n[4] 错误路径：无效 API Key")
    try:
        bad = OpenAI(base_url=BASE_URL, api_key="sk-definitely-wrong")
        bad.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": "hi"}],
            max_tokens=4,
        )
        check("无效 Key 应当报错", False, "竟然调用成功了")
    except APIStatusError as exc:
        check("无效 Key 返回 401", exc.status_code == 401, f"status={exc.status_code}")
    except Exception as exc:  # noqa: BLE001
        check("无效 Key 返回 401", False, repr(exc))

    # --- 5. 错误路径：未知模型必须抛 NotFoundError ---
    print("\n[5] 错误路径：未知模型")
    try:
        client.chat.completions.create(
            model="gpt-nonexistent",
            messages=[{"role": "user", "content": "hi"}],
            max_tokens=4,
        )
        check("未知模型应当报错", False, "竟然调用成功了")
    except APIStatusError as exc:
        check("未知模型返回 404", exc.status_code == 404, f"status={exc.status_code}")
    except Exception as exc:  # noqa: BLE001
        check("未知模型返回 404", False, repr(exc))

    # --- 6. 客户端取消：SDK 中断迭代后网关不应遗留上游任务 ---
    print("\n[6] 客户端取消（只读 2 个 chunk 就断开）")
    try:
        t0 = time.perf_counter()
        got = 0
        stream = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": "写一段较长的文字用于测试中途取消。"}],
            max_tokens=64,
            stream=True,
        )
        for _ in stream:
            got += 1
            if got >= 2:
                break
        stream.close()
        check("能在中途取消而不报错", got >= 2, f"got={got}")
        print(f"       读取 {got} 个 chunk 后主动断开，耗时 {(time.perf_counter()-t0)*1000:.0f} ms")
    except Exception as exc:  # noqa: BLE001
        check("能在中途取消而不报错", False, repr(exc))

    # --- 汇总 ---
    passed = sum(1 for _, ok, _ in results if ok)
    failed = len(results) - passed
    print("\n=== 汇总 ===")
    print(f"  通过 {passed} / 失败 {failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except APIConnectionError as exc:
        print(f"\n无法连接网关 {BASE_URL}：{exc}")
        print("请先启动 mock 后端与网关（见 README 的「本地快速验证」章节）。")
        sys.exit(2)
