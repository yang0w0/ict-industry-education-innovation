# RouteCache 四卡 DeepSeek 33B INT4 综合评测

**阶段 0 未通过，正式压测未发出请求。**

预检 1/18。使用 AIPerf 0.13.0 与冻结的 150,000 条唯一请求、72 个锚点，正式轨迹采用 JSON 替代口径。

Linux AMD64 网关 SHA256 为 6ec8b3881c4b85ace02f6a71855894e6fe42c76b1d8e93dac5d8a5672078d1e0。配置、ONNX 侧车和归档数据集的哈希见 selected-build.json。

模型为 DeepSeek Coder 33B Instruct，GPTQ INT4，权重 SHA256 为 e00c3c6cab74a1d6fe9a267b47a75c58c6328a4b601700ad2243a27e77abc099。
四卡每卡一个 float16 副本，TP=1，8192 上下文，32 序列，2048 批次 token，显存使用上限为 0.85。实测 KV 容量为 [42208, 42208, 42208, 42208] token。

用 DeepSeek 原生模板核验 150,000 条请求与 72 个锚点，最大输入加请求输出上限为 6,800 token。19,782 条标准答案长度达到或超过冻结输出上限。分位及标注口径见 workload-manifest.json。

阶段 0 失败为 `RuntimeError: Mandatory preflight check failed: four_real_models`。

每轮重置前缀缓存并用同一批锚点预热。TTFT 取 AIPerf 原生聚合。客户端 TPOT 按 SSE 首末有效内容间隔除以模型上报生成 token 数减一。纯回源 TPOT 只统计真实回源 SSE 请求。

## 表 1　闭环 C64，600 秒

| 组别 | 成功 RPS | TTFT P99 ms | 全量 TPOT 均值 / P99 ms | 纯回源 TPOT 均值 / P99 ms | L3 命中 | Hard Negative 误命中 | 绕过合规 | 确定性正确 | HTTP/SSE 错误 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Direct ×4 | 未执行 | — | — | — | — | — | — | — | — |
| Gateway Full | 未执行 | — | — | — | — | — | — | — | — |

## 表 2　同速率开环，600 秒

| 指标（ms 或 ms/token） | Direct ×4 | Gateway Full | 相对降幅 % | 赛题七卓越档 |
| --- | --- | --- | --- | --- |
| TTFT P99 | — | — | — | 30% |
| 全量 TPOT 均值 | — | — | — | 20% 对照 |
| 全量 TPOT P99 | — | — | — | 20% 对照 |
| 纯回源 TPOT 均值 | — | — | — | — |
| 纯回源 TPOT P99 | — | — | — | — |

## 表 3　分场景审计

| 轮次 | 场景 | 请求 | L3 命中 | 误命中 | TTFT P99 ms | 正确／有效 |
| --- | --- | --- | --- | --- | --- | --- |
| — | 正式轮缺测 | — | — | — | — | — |

预检同域负样本

| 场景 | 向量检索 | 回源 | 答案 | 守卫结果 |
| --- | --- | --- | --- | --- |

## 表 4　阶梯寻优与 600 秒极限复验

| 轮次 | 目标 RPS | 窗口完成 RPS | TTFT P99 ms | 全量 TPOT 均值 / P99 | HTTP/SSE 错误 | 健康摘除 | HN 误命中 | L3 答案正确 | 回源格式正确 | L3 / Rerank 超时 | SLA | ≤Direct C64 P99 | ≤1000 ms | ≤2×同速 Direct P99 | 过载信号 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 未执行 | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — |

阶段 2C 未执行。

## 与 Qwen36-27B INT4 的同口径简表

| 指标 | Qwen36-27B INT4 | DeepSeek 33B GPTQ INT4 |
| --- | --- | --- |
| C64 Direct 成功 RPS | 5.61 | 未测 |
| C64 Gateway 成功 RPS | 11.08 | 未测 |
| C64 Gateway TTFT P99（ms） | 2953.48 | 未测 |
| 2A 同速率目标 RPS | 3.87 | 未测 |
| 2A TTFT P99 降幅 | 33.87% | 未测 |
| 2B 首个过载档（RPS） | 12.91 | 未测 |

两组各自按 Direct C64 标定 2A 到达速率。2B 的 SLA 口径在本次按要求改为 Direct C64 的 TTFT P99，表中比较首个过载档。

清理结果。四卡占用 1 / 1 / 1 / 1 MiB。显存已回到启动前空闲基线。
独立复核确认所有测试服务已退出，GPU 计算进程为 0。
