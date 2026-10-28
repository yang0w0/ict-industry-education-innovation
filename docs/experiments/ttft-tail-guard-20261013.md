# 加权路由 TTFT 尾保护验收

代码与实验在 2026-10-12 完成，报告于 2026-10-13 收口。

## 结果与适用范围

半数节点首 Token 变慢的 Mock 场景中，200/1000 RPS 的 TTFT P99 分别下降约 60%。改动版四个案例的语义重复请求为 **18000/18000 命中**；新请求误命中、HTTP 错误、输出完整性失败和回放指纹不一致均为 0。

这是相对上一版 `gateway-text.exe` 的对照，双方均开启相同 L3；不是相对 round-robin，也不能将既有缓存收益归因于此次路由修改。每个案例单轮、测量 15 秒；数据没有证明原节点组普遍加速。原节点组 1000 RPS 的 TTFT mean/P99 分别增加 7.72%/3.70%，因此不默认启用。慢节点 1000 RPS 的 NEW TPOT mean/P99 增加 2.01%/1.78%，本次主要改善 TTFT，不声称 TPOT 同时下降。

| 场景 | RPS | TTFT mean 前→后 ms | TTFT P99 前→后 ms | TTFT P99 变化 | NEW TPOT mean 前→后 ms | NEW TPOT P99 前→后 ms | TPOT P99 变化 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 原节点组 | 200 | 22.569→22.644 | 43.599→43.836 | +0.54% | 1.723→1.730 | 2.492→2.529 | +1.45% |
| 原节点组 | 1000 | 22.008→23.708 | 43.737→45.357 | +3.70% | 1.765→1.805 | 1.880→1.927 | +2.51% |
| 半数节点首 Token 变慢 | 200 | 34.937→22.315 | 110.858→44.775 | -59.61% | 1.728→1.738 | 2.465→2.470 | +0.21% |
| 半数节点首 Token 变慢 | 1000 | 35.783→22.633 | 110.674→44.645 | -59.66% | 1.770→1.805 | 1.890→1.923 | +1.78% |

TTFT 统计全部成功测量请求；TPOT 只统计 NEW，不将缓存回放的零值混入。Mock 输出为 32 个 work units，TPOT 单位来自 Mock 测量，不能据此宣称真实模型每 Token 延迟下降。单轮结果不构成跨环境稳定收益保证。

## 修改内容

- M7 复用 backend identity × 输出档位完成残差窗口，以加权路由已有 EWMA TTFT 作为预测基准。保守估计用于软选择，并保留完整容量回退。
- `weighted_cost_max_delta` 默认 0。显式正值只有在预测基准和保守 TTFT 差均超过不确定范围、且存在新鲜替代候选时才放宽成本范围。在保留池中仍用最低原成本与原 tie 阈值抽取，保留 TPOT 和负载成本的优先级。
- 已校准但陈旧的节点空闲时仍可探测；已经观测到在途请求时避免重复软偏好。它不是原子探测并发门，不改变容量准入。
- 选中候选预测复制到 Decision，修复 M11 指标投影将加权预测覆盖为 0、导致残差窗口不能学习的问题。加入跨 M7/M11 的反馈回归。
- M11 只让成功完整生成反馈残差：流式请求必须正常收到 `[DONE]`。取消、截断和错误不训练；首正文实际值与选中预测配对。
- 未过期窗口读取复用完成时计算的分位数，只有最旧样本过期才重算。独立 128 样本微基准三轮中位数 **3167→45.57 ns/op（-98.56%）**，**5888→0 B/op，2→0 allocs/op**。此数字只代表窗口读取，不代表整次 Pick 或整个请求。

## 配置与复现条件

[候选配置](../../config/config.5000-tail-candidate.yaml) 保留原配置其余字段，并显式开启以下参数；原 `config.5000-exact.yaml` 未开启新功能，现有 23880 面板未重启。

```yaml
routing:
  prediction_guard:
    enabled: true
    mode: enforce
    window_samples: 128
    min_samples: 8
    uncertainty_ms: 25
    weighted_cost_max_delta: 0.12
```

TTL、陈旧时间和分位数沿用既有默认值。回退到 `enabled: false` 或 `mode: shadow` 可恢复原选择；`weighted_cost_max_delta: 0` 只关闭范围放宽。

实验使用每组 16 个独立 Mock，原节点首 Token 基础延迟 20 ms；慢场景前 8 个节点改为 80 ms，其余仍 20 ms。两组均保留交替的 2/3 ms TPOT；输出固定 32，`max-inflight=8000`、`queue-threshold=48`、`queue-slope-ms=4`、`max-queue-delay-ms=400`、`tpot-batch-threshold=24`、`tpot-batch-slope=0.03`、`tpot-max-multiple=4`、`prefix-cache-capacity=512`、诊断计时开启。慢场景只改变自建实例启动参数，未修改 Mock 默认值。

真实 BGE embedding/reranker 各 12 线程，独立 Qdrant。运行器使用 L3 模型共享并发 2、独立向量检索并发 2、`query_budget_ms=75`；候选配置保留原文件的 100 ms，因此它与运行器配置并非逐字段完全相同，精确复现需使用证据中的脱敏运行快照和脚本。

每个案例先排除 1600 个锚点预热请求、512 个与测量 NEW 不重叠的路由校准请求；32 个锚点画像全部可用后测量 50% 语义重复/50% NEW 轨迹。每对 before/after 轨迹 SHA256 相同，回放指纹逐条与各自预热锚点比对。8 个案例合计 72000 个测量请求，12800 个锚点预热和 4096 个校准请求不计入指标。

## 验证与证据

- `go test ./internal/config ./internal/routing ./internal/api ./cmd/gateway -count=1` 通过。
- `go vet ./internal/config ./internal/routing ./internal/api ./cmd/gateway` 通过；实验二进制已成功构建。
- 指定 `MAAS_GATEWAY_PROJECT_ROOT` 后，候选配置 `-check-config` 通过。深层 tmp 目录中的二进制需要显式项目根。
- 结构检查仍有 75 个既有链接问题；全树构建受既有 `tmp/p99-20261011/candidate-source` 残缺源码档案影响，使用上述生产模块验证。
- 本轮 118 个自建进程全部退出，Qdrant 集合清理错误为 0。旧面板与其依赖未操作。

汇总与源码/二进制 SHA256（原实验路径：`../../tmp/performance-tail-20261012/guard-final-summary.json`，未随源代码分发） · 逐案例结果（原实验路径：`../../tmp/performance-tail-20261012/guard-results.json`，未随源代码分发） · 微基准原始结果（原实验路径：`../../tmp/performance-tail-20261012/snapshot-benchmark.json`，未随源代码分发） · 运行位置（原实验路径：`../../tmp/performance-tail-20261012/guard-location.json`，未随源代码分发） · 独立证据包（原实验路径：`../../tmp/performance-tail-20261012/tailguard-evidence.zip`，未随源代码分发）
