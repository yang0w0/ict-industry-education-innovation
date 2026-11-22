# 四 Mock 节点 C64 AIPerf 逐请求对照

每臂 128 条，首遍语义组和 NEW 各 64 条。逐请求按数据集序号与 payload SHA-256 配对。两臂各通过 64 条种子。基线由 AIPerf 轮询直连；网关启用动态选点、准入、前缀亲和、L1/L2/L3、双来源校验和 r3。

四台 Mock 实际是四个本地 HTTP 实例。两快的配置为首包 120 ms、分片间隔 8 ms，两慢为 260 ms、14 ms。每次回源输出 24 个模拟分片。在途超过 16 时，每多一条增加 40 ms 的模拟等待，上限 1,500 ms。网关使用本地 Qdrant 与 Mock embedding、重排，开启每请求 L3 诊断。

## 全窗和分组指标

| 组 | 基线 n | 基线首字 P50/P99 ms | 网关 n | 网关首字 P50/P99 ms | 基线/网关 E2E P99 ms | 基线/网关回源 TPOT 均值 ms/分片 |
|---|---:|---:|---:|---:|---:|---:|
| 全窗 | 128 | 208.77 / 573.12 | 128 | 578.94 / 882.74 | 895.52 / 1067.08 | 11.04 / 8.02 |
| 首遍语义 | 64 | 131.84 / 155.72 | 64 | 721.01 / 892.21 | 340.45 / 1076.72 | 8.04 / 8.01 |
| NEW | 64 | 291.07 / 583.82 | 64 | 205.53 / 738.11 | 906.44 / 922.36 | 14.04 / 8.03 |
| 网关 L3 命中同键 | 0 | — / — | 0 | — / — | — / — | — / — |
| 两臂均回源同键 | 128 | 208.77 / 573.12 | 128 | 578.94 / 882.74 | 895.52 / 1067.08 | 11.04 / 8.02 |

实际 HTTP 峰值并发 64/64。AIPerf RPS 85.58/66.32。网关正确 L3 0 条、点读命中 0 条、NEW 误复用 0 条。两臂传输失败和错答均为 0。

## 四节点实际派发

| 节点 | 基线回源 | 网关回源 | 基线/网关在途峰值 | 基线/网关 Mock 实测排队 P99 ms |
|---|---:|---:|---:|---:|
| mock-fast-1 | 32 | 66 | 16 / 32 | 0.00 / 640.60 |
| mock-slow-1 | 32 | 0 | 24 / 0 | 307.91 / — |
| mock-fast-2 | 32 | 62 | 16 / 32 | 0.00 / 640.53 |
| mock-slow-2 | 32 | 0 | 24 / 0 | 308.14 / — |

## 网关 L3 和派发阶段

| 阶段 | n | P50 ms | P95 ms | P99 ms |
|---|---:|---:|---:|---:|
| gateway_auth_ms | 128 | 0.00 | 0.00 | 0.00 |
| gateway_parse_ms | 128 | 0.00 | 0.00 | 0.65 |
| cache_exact_ms | 128 | 0.00 | 0.65 | 1.94 |
| cache_semantic_ms | 128 | 18.01 | 112.64 | 117.13 |
| dispatch_ms | 128 | 0.00 | 0.00 | 0.51 |
| conn_wait_ms | 128 | 0.00 | 1.02 | 1.26 |
| upstream_headers_ms | 128 | 481.69 | 761.41 | 762.58 |
| first_token_ms | 128 | 0.00 | 0.20 | 0.53 |
| decode_ms | 128 | 184.45 | 185.17 | 186.35 |
| admission.wait_ms | 64 | 0.00 | 0.00 | 0.19 |
| embedding.caller_ms | 64 | 26.69 | 48.65 | 52.22 |
| embedding.gate_wait_ms | 64 | 0.00 | 22.92 | 26.17 |
| embedding.work_ms | 64 | 26.08 | 30.80 | 33.11 |
| vector.caller_ms | 64 | 2.11 | 3.73 | 3.85 |
| vector.gate_wait_ms | 64 | 0.00 | 0.00 | 0.00 |
| vector.work_ms | 64 | 2.11 | 3.73 | 3.85 |
| rerank.caller_ms | 64 | 43.01 | 61.08 | 62.03 |
| rerank.gate_wait_ms | 62 | 21.09 | 29.23 | 29.72 |
| rerank.work_ms | 62 | 31.99 | 33.07 | 33.29 |
| l3_stage1_ms | 128 | 0.00 | 0.52 | 0.63 |

## 网关首字最慢请求

| 请求序号 | 类型 | 首字 ms | L3 ms | Mock 排队 ms | Mock 预填充到首包 ms | 路径 |
|---:|---|---:|---:|---:|---:|---|
| 62 | semantic | 892.71 | 119.49 | 640.28 | 120.65 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 60 | semantic | 891.91 | 117.41 | 640.53 | 120.65 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 50 | semantic | 857.96 | 116.37 | 600.28 | 120.52 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 54 | semantic | 853.13 | 114.84 | 600.41 | 120.48 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 90 | semantic | 831.20 | 63.11 | 640.52 | 120.81 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 94 | semantic | 827.42 | 62.40 | 640.31 | 120.68 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 108 | semantic | 825.07 | 61.22 | 640.56 | 120.65 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 106 | semantic | 824.55 | 60.94 | 640.47 | 120.41 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 104 | semantic | 824.30 | 60.67 | 640.48 | 120.29 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 114 | semantic | 824.17 | 61.56 | 640.68 | 120.61 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 98 | semantic | 823.91 | 61.30 | 640.36 | 120.50 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 100 | semantic | 823.90 | 61.32 | 640.37 | 120.72 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |

## 逐请求证据

- `requests.csv` 每行是同一个请求在两臂的路径和阶段时间。可按请求序号、节点、L3 原因及首字差值筛选。
- `requests-paired.jsonl` 保留原始 AIPerf HTTP 时间戳、Gateway 阶段和尝试、L3 候选证据、Mock 队列及每个分片的发送完成时间。
- 基线和回源都有实际 Mock 阶段。缓存重放的 Mock 阶段和回源 TPOT 留空。服务阶段与其外层 HTTP 等待可能重叠，各阶段 P99 按独立分布计算。
- 首字取客户端收到第一段非空 SSE 内容的时间，E2E 使用 AIPerf 原生 request_latency。TPOT 可用于比较模拟分片交付；完整路径包含诊断日志成本。
