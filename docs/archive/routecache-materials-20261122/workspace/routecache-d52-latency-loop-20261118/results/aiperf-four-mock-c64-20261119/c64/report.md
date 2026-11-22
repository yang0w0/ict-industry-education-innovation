# 四 Mock 节点 C64 AIPerf 逐请求对照

每臂 2000 条，首遍语义组和 NEW 各 1000 条。逐请求按数据集序号与 payload SHA-256 配对。两臂各通过 64 条种子。基线由 AIPerf 轮询直连；网关启用动态选点、准入、前缀亲和、L1/L2/L3、双来源校验和 r3。

四台 Mock 实际是四个本地 HTTP 实例。两快的配置为首包 120 ms、分片间隔 8 ms，两慢为 260 ms、14 ms。每次回源输出 24 个模拟分片。在途超过 16 时，每多一条增加 40 ms 的模拟等待，上限 1,500 ms。网关使用本地 Qdrant 与 Mock embedding、重排，开启每请求 L3 诊断。

## 全窗和分组指标

| 组 | 基线 n | 基线首字 P50/P99 ms | 网关 n | 网关首字 P50/P99 ms | 基线/网关 E2E P99 ms | 基线/网关回源 TPOT 均值 ms/分片 |
|---|---:|---:|---:|---:|---:|---:|
| 全窗 | 2000 | 209.76 / 740.84 | 2000 | 682.46 / 824.19 | 1063.22 / 1008.40 | 11.02 / 8.01 |
| 首遍语义 | 1000 | 121.11 / 154.88 | 1000 | 34.00 / 825.00 | 339.69 / 1009.21 | 8.02 / 8.01 |
| NEW | 1000 | 581.21 / 741.36 | 1000 | 722.37 / 762.91 | 1063.72 / 947.19 | 14.02 / 8.01 |
| 网关 L3 命中同键 | 740 | 121.10 / 121.61 | 740 | 33.58 / 67.22 | 306.09 / 67.22 | 8.01 / — |
| 两臂均回源同键 | 1260 | 541.26 / 741.26 | 1260 | 722.52 / 824.69 | 1063.56 / 1008.86 | 12.78 / 8.01 |

实际 HTTP 峰值并发 64/64。AIPerf RPS 102.89/109.10。网关正确 L3 740 条、点读命中 0 条、NEW 误复用 0 条。两臂传输失败和错答均为 0。

## 四节点实际派发

| 节点 | 基线回源 | 网关回源 | 基线/网关在途峰值 | 基线/网关 Mock 实测排队 P99 ms |
|---|---:|---:|---:|---:|
| mock-fast-1 | 500 | 630 | 16 / 32 | 0.00 / 640.42 |
| mock-slow-1 | 500 | 0 | 28 / 0 | 480.39 / — |
| mock-fast-2 | 500 | 630 | 16 / 32 | 0.00 / 640.54 |
| mock-slow-2 | 500 | 0 | 26 / 0 | 360.56 / — |

## 网关 L3 和派发阶段

| 阶段 | n | P50 ms | P95 ms | P99 ms |
|---|---:|---:|---:|---:|
| gateway_auth_ms | 2000 | 0.00 | 0.00 | 0.51 |
| gateway_parse_ms | 2000 | 0.00 | 0.00 | 0.54 |
| cache_exact_ms | 2000 | 0.00 | 0.52 | 0.77 |
| cache_semantic_ms | 2000 | 17.03 | 64.48 | 88.29 |
| dispatch_ms | 1260 | 0.00 | 0.51 | 0.55 |
| conn_wait_ms | 1260 | 0.00 | 0.51 | 0.92 |
| upstream_headers_ms | 1260 | 720.98 | 761.15 | 761.66 |
| first_token_ms | 1260 | 0.00 | 0.51 | 0.55 |
| decode_ms | 1260 | 184.49 | 184.77 | 185.06 |
| admission.wait_ms | 1000 | 0.00 | 0.00 | 0.00 |
| embedding.caller_ms | 1000 | 25.86 | 26.61 | 43.75 |
| embedding.gate_wait_ms | 1000 | 0.00 | 0.00 | 17.90 |
| embedding.work_ms | 1000 | 25.84 | 26.48 | 27.52 |
| vector.caller_ms | 1000 | 1.75 | 2.72 | 3.37 |
| vector.gate_wait_ms | 1000 | 0.00 | 0.00 | 0.00 |
| vector.work_ms | 1000 | 1.64 | 2.34 | 3.17 |
| rerank.caller_ms | 356 | 31.84 | 54.65 | 59.96 |
| rerank.gate_wait_ms | 326 | 0.00 | 22.10 | 28.26 |
| rerank.work_ms | 326 | 31.81 | 32.48 | 32.99 |
| l3_stage1_ms | 2000 | 0.00 | 0.52 | 0.60 |

## 网关首字最慢请求

| 请求序号 | 类型 | 首字 ms | L3 ms | Mock 排队 ms | Mock 预填充到首包 ms | 路径 |
|---:|---|---:|---:|---:|---:|---|
| 52 | semantic | 896.98 | 117.62 | 640.53 | 120.55 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 60 | semantic | 890.26 | 116.30 | 640.39 | 120.72 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 54 | semantic | 852.05 | 112.81 | 600.20 | 120.60 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 62 | semantic | 846.86 | 114.22 | 600.42 | 120.74 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 94 | semantic | 827.72 | 62.90 | 640.08 | 120.50 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 1154 | semantic | 826.40 | 64.55 | 640.36 | 120.47 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 1776 | semantic | 826.28 | 64.40 | 640.08 | 120.73 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 410 | semantic | 826.13 | 64.41 | 640.17 | 120.58 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 98 | semantic | 825.37 | 61.67 | 640.46 | 120.32 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 534 | semantic | 825.10 | 63.27 | 640.22 | 120.52 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 1490 | semantic | 825.00 | 63.59 | 640.10 | 120.45 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 102 | semantic | 824.89 | 61.14 | 640.21 | 120.77 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |

## 逐请求证据

- `requests.csv` 每行是同一个请求在两臂的路径和阶段时间。可按请求序号、节点、L3 原因及首字差值筛选。
- `requests-paired.jsonl` 保留原始 AIPerf HTTP 时间戳、Gateway 阶段和尝试、L3 候选证据、Mock 队列及每个分片的发送完成时间。
- 基线和回源都有实际 Mock 阶段。缓存重放的 Mock 阶段和回源 TPOT 留空。服务阶段与其外层 HTTP 等待可能重叠，各阶段 P99 按独立分布计算。
- 首字取客户端收到第一段非空 SSE 内容的时间，E2E 使用 AIPerf 原生 request_latency。TPOT 可用于比较模拟分片交付；完整路径包含诊断日志成本。
