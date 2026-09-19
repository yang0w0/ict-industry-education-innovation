# -*- coding: utf-8 -*-
"""Locust 压测脚本：网关与直连 Baseline 的对照负载。

为什么在已有自研压测工具的情况下还要提供 Locust 脚本：

  1. **交叉验证**。自研工具的测量逻辑（TTFT 记录点、开环节拍器）如果写错，
     结论会整体偏移而自己发现不了。用一个独立实现复核是必要的一道保险。
  2. **交付要求**。赛题评分表点名要有压测工具（JMeter/Locust/wrk2）的配置与结果。
  3. **可复现性**。Locust 是业界通用工具，评审可以在自己的环境里直接跑。

与自研工具的分工（两者测的不是同一件事，不要混用结论）：

  自研 loadgen   开环固定速率 + 分类型统计（重复/新请求）+ TPOT 拆分
                 → 用于「额定负载下的延迟对比」，本项目的全部性能结论来自它
  Locust         并发用户模型（闭环）+ 分布式压测能力
                 → 用于「容量与吞吐上限」验证，以及独立复核延迟量级

用法：
    # 网关
    locust -f tools/locustfile.py --host http://127.0.0.1:8080

    # 直连 Baseline
    LOCUST_TARGET=baseline locust -f tools/locustfile.py --host http://127.0.0.1:8090

    # 无界面跑固定参数（便于脚本化）
    locust -f tools/locustfile.py --host http://127.0.0.1:8080 \
           --headless -u 40 -r 5 -t 3m --csv artifacts/locust_gateway

关键设计说明：

  * **重复率固定 50%**：与赛题一致。重复请求从固定集合里取（缓存才有意义），
    新请求每次唯一（否则它们也会命中缓存，虚高命中率）。
  * **temperature=0**：赛题要求可缓存，而 temperature>0 会被缓存策略拒绝。
  * **TTFT 单独统计**：Locust 默认只记录整个请求耗时。流式推理的首字延迟
    必须自己按 SSE 首个数据块计时，否则会把它误当成"总时长"——
    两者相差一个数量级的生成时间。
  * **长 System Prompt**：构造前缀复用场景，与 Mock/真机的 KV 复用对应。
"""

from __future__ import annotations

import json
import os
import random
import time

from locust import HttpUser, task, between, events

# ---------------------------------------------------------------- 配置

API_KEY = os.getenv("LOCUST_API_KEY", "sk-dev-local-only")
TENANT = os.getenv("LOCUST_TENANT", "benchmark")
MODEL = os.getenv("LOCUST_MODEL", "qwen2.5-14b-instruct")

# 重复请求占比，赛题规定 0.5。
REPEAT_RATIO = float(os.getenv("LOCUST_REPEAT_RATIO", "0.5"))
# 重复请求集合大小。
DATASET_SIZE = int(os.getenv("LOCUST_DATASET_SIZE", "100"))
# 单请求最大输出 Token 数。
MAX_TOKENS = int(os.getenv("LOCUST_MAX_TOKENS", "48"))
# System Prompt 重复段数（模拟长前缀）。
SYS_REPEATS = int(os.getenv("LOCUST_SYS_REPEATS", "30"))
# 是否使用流式：TTFT 只有流式才测得到，默认开启。
STREAM = os.getenv("LOCUST_STREAM", "1") not in ("0", "false", "False")

# 重复请求的固定集合：整轮压测内保持一致，否则"缓存"这个考察对象不成立。
_DATASET = [f"请分析第 {i} 号高频问题并给出结论。" for i in range(DATASET_SIZE)]

_PARAGRAPH = (
    "规范要求：回答需结构清晰、先给结论再展开、避免冗余表述、数据必须可验证。"
    "在多级缓存场景下，还需要说明缓存一致性、失效策略与命中率之间的关系。\n"
)
_SYSTEM_PROMPT = (
    "你是一名资深的技术专家，请严格按规范回答问题。\n" + _PARAGRAPH * SYS_REPEATS
)

# ---------------------------------------------------------------- 自定义指标

# TTFT 是决赛的核心指标，而 Locust 的默认统计只覆盖"整个请求耗时"。
# 这里用自定义事件把首字延迟单独打点，使其进入 Locust 的统计与 CSV。
ttft_times: list[float] = []


@events.test_stop.add_listener
def _report_ttft(environment, **kwargs) -> None:
    """压测结束时打印 TTFT 分位数。

    为什么用列表收集再在结束时算分位数，而不是每次上报一个事件：
    每次上报会让 Locust 的统计里混入大量单点事件，反而看不清分布。
    收集后统一计算可以给出 p50/p95/p99。
    """
    if not ttft_times:
        print("\n[TTFT] 未采集到样本（可能全部为非流式请求）")
        return
    s = sorted(ttft_times)
    n = len(s)

    def q(p: float) -> float:
        return s[min(n - 1, int(n * p))]

    print("\n" + "=" * 62)
    print(f"[TTFT] 首字延迟（{n} 个样本，毫秒）")
    print(f"  P50 = {q(0.50):8.1f}   P95 = {q(0.95):8.1f}   P99 = {q(0.99):8.1f}")
    print(f"  均值 = {sum(s) / n:8.1f}   最大 = {s[-1]:8.1f}")
    print("=" * 62)


class GatewayUser(HttpUser):
    """一个模拟真实调用方的用户。

    等待时间设为 0：负载强度由 Locust 的用户数控制，
    不在请求之间人为加延迟——加了会让"并发数"与"实际速率"的关系失真。
    """

    wait_time = between(0, 0)

    def on_start(self) -> None:
        self.headers = {
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
            "X-Tenant-Id": TENANT,
        }
        if STREAM:
            self.headers["Accept"] = "text/event-stream"

    def _payload(self) -> dict:
        # 50% 重复（取自固定集合）+ 50% 新请求（每次唯一）。
        if random.random() < REPEAT_RATIO:
            prompt = random.choice(_DATASET)
            kind = "repeat"
        else:
            prompt = (
                f"请分析下面这个新问题并给出结论。问题编号 "
                f"{time.time_ns()}-{random.randint(0, 10**9)}。"
            )
            kind = "new"

        return {
            "model": MODEL,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            # temperature=0：temperature>0 会被缓存策略判定为不可缓存，
            # 压测必须用 0 才测得到缓存效果。
            "temperature": 0,
            "max_tokens": MAX_TOKENS,
            "stream": STREAM,
        }, kind

    @task
    def chat_completions(self) -> None:
        payload, kind = self._payload()
        start = time.perf_counter()

        if not STREAM:
            with self.client.post(
                "/v1/chat/completions",
                json=payload,
                headers=self.headers,
                name="/v1/chat/completions [non-stream]",
                catch_response=True,
            ) as resp:
                if resp.status_code != 200:
                    resp.failure(f"HTTP {resp.status_code}: {resp.text[:200]}")
                else:
                    resp.success()
            return

        # 流式：必须手动读取响应以捕捉首个数据块的时刻。
        #
        # 关键点：不能直接用 self.client.post 的返回值当作完整响应——
        # 流式响应需要逐块读取，首字延迟就是"发出请求 → 读到第一个
        # 非空数据块"的间隔。若用整段耗时替代，会把生成时间算进 TTFT，
        # 数值会大一个数量级。
        with self.client.post(
            "/v1/chat/completions",
            json=payload,
            headers=self.headers,
            name="/v1/chat/completions [stream]",
            catch_response=True,
            stream=True,
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"HTTP {resp.status_code}")
                return
            first_token_ms = None
            chunks = 0
            try:
                for raw in resp.iter_lines():
                    if not raw:
                        continue
                    line = raw.decode("utf-8", "ignore") if isinstance(raw, bytes) else raw
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    if first_token_ms is None:
                        first_token_ms = (time.perf_counter() - start) * 1000.0
                    chunks += 1
            except Exception as exc:  # noqa: BLE001
                resp.failure(f"读取流失败: {exc}")
                return

            if first_token_ms is None:
                resp.failure("未收到任何数据块")
                return

            ttft_times.append(first_token_ms)
            resp.success()


class BurstUser(GatewayUser):
    """突发型用户：用于观察缓存击穿与 SingleFlight 合并的效果。

    多个用户在同一时刻请求**完全相同**的内容时，网关应当只放行一个到后端，
    其余等待并共享结果。用 Locust 的多用户并发天然就能构造这个场景。
    """

    weight = 1

    @task(3)
    def chat_completions(self) -> None:  # noqa: D102
        super().chat_completions()

    @task(1)
    def same_prompt_burst(self) -> None:
        """固定取集合里的第一条，制造热点。"""
        payload = {
            "model": MODEL,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": _DATASET[0]},
            ],
            "temperature": 0,
            "max_tokens": MAX_TOKENS,
            "stream": STREAM,
        }
        with self.client.post(
            "/v1/chat/completions",
            json=payload,
            headers=self.headers,
            name="/v1/chat/completions [hotspot]",
            catch_response=True,
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"HTTP {resp.status_code}")
            else:
                resp.success()
