# 四 Mock 节点 C64 AIPerf 逐请求对照

每臂 2000 条，首遍语义组和 NEW 各 1000 条。逐请求按派发序号与 payload SHA-256 配对。两臂各通过 64 条种子。基线由 AIPerf 轮询直连；网关启用动态选点、准入、前缀亲和、L1/L2/L3、双来源校验和 r3。

四台 Mock 实际是四个本地 HTTP 实例。两快的配置为首包 120 ms、分片间隔 8 ms，两慢为 260 ms、14 ms。每次回源输出 24 个模拟分片。在途超过 16 时，每多一条增加 40 ms 的模拟等待，上限 1,500 ms。网关使用本地 Qdrant 与 Mock embedding、重排，开启每请求 L3 诊断。

## 全窗和分组指标

| 组 | 基线 n | 基线首字 P50/P99 ms | 网关 n | 网关首字 P50/P99 ms | 基线/网关 E2E P99 ms | 基线/网关回源 TPOT 均值 ms/分片 |
|---|---:|---:|---:|---:|---:|---:|
| 全窗 | 2000 | 207.97 / 701.92 | 2000 | 645.27 / 827.53 | 1024.36 / 1011.52 | 11.02 / 8.02 |
| 首遍语义 | 1000 | 208.00 / 741.13 | 1000 | 50.07 / 828.64 | 1063.23 / 1012.33 | 11.02 / 8.01 |
| NEW | 1000 | 206.95 / 701.80 | 1000 | 684.51 / 763.88 | 1024.22 / 948.19 | 11.02 / 8.02 |
| 网关 L3 命中同键 | 710 | 121.92 / 741.40 | 710 | 44.69 / 108.65 | 1063.61 / 108.65 | 11.01 / — |
| 两臂均回源同键 | 1290 | 260.86 / 701.80 | 1290 | 685.91 / 827.85 | 1024.20 / 1012.03 | 11.02 / 8.02 |

实际 HTTP 峰值并发 64/64。AIPerf RPS 102.69/107.02。网关正确 L3 710 条、点读命中 0 条、NEW 误复用 0 条。两臂传输失败和错答均为 0。

## 四节点实际派发

| 节点 | 基线语义/NEW | 网关语义/NEW | 基线/网关在途峰值 | 基线/网关 Mock 实测排队 P99 ms |
|---|---:|---:|---:|---:|
| mock-fast-1 | 250 / 250 | 149 / 496 | 16 / 32 | 0.00 / 640.56 |
| mock-slow-1 | 250 / 250 | 0 / 0 | 28 / 0 | 480.35 / — |
| mock-fast-2 | 250 / 250 | 141 / 504 | 16 / 32 | 0.00 / 640.14 |
| mock-slow-2 | 250 / 250 | 0 / 0 | 26 / 0 | 400.27 / — |

每组八条按 0、1、2、3、5、4、7、6 重排原始序号，消除交替输入与四路轮询的周期重合。明细中的 source_index 是原始请求序号。

## 网关 L3 和派发阶段

| 阶段 | n | P50 ms | P95 ms | P99 ms |
|---|---:|---:|---:|---:|
| gateway_auth_ms | 2000 | 0.00 | 0.00 | 0.55 |
| gateway_parse_ms | 2000 | 0.00 | 0.53 | 0.85 |
| cache_exact_ms | 2000 | 0.00 | 0.63 | 1.53 |
| cache_semantic_ms | 2000 | 22.15 | 78.21 | 98.16 |
| dispatch_ms | 1290 | 0.00 | 0.53 | 0.64 |
| conn_wait_ms | 1290 | 0.00 | 0.52 | 1.06 |
| upstream_headers_ms | 1290 | 681.81 | 761.05 | 761.92 |
| first_token_ms | 1290 | 0.52 | 1.01 | 1.56 |
| decode_ms | 1290 | 184.34 | 184.99 | 186.29 |
| admission.wait_ms | 1000 | 0.00 | 0.00 | 0.52 |
| embedding.caller_ms | 1000 | 26.74 | 29.11 | 37.16 |
| embedding.gate_wait_ms | 1000 | 0.00 | 0.00 | 10.00 |
| embedding.work_ms | 1000 | 26.66 | 28.56 | 30.99 |
| vector.caller_ms | 1000 | 3.62 | 8.33 | 20.11 |
| vector.gate_wait_ms | 1000 | 0.00 | 0.00 | 0.00 |
| vector.work_ms | 1000 | 3.31 | 7.19 | 13.32 |
| rerank.caller_ms | 411 | 32.45 | 42.70 | 49.13 |
| rerank.gate_wait_ms | 381 | 0.00 | 10.39 | 16.84 |
| rerank.work_ms | 381 | 32.38 | 34.59 | 36.09 |
| l3_stage1_ms | 2000 | 0.00 | 0.55 | 1.04 |

## 网关首字最慢请求

| 请求序号 | 类型 | 首字 ms | L3 ms | Mock 排队 ms | Mock 预填充到首包 ms | 路径 |
|---:|---|---:|---:|---:|---:|---|
| 58 | semantic | 891.52 | 101.26 | 640.57 | 121.18 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 63 | semantic | 885.75 | 102.81 | 640.46 | 120.67 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 53 | semantic | 852.66 | 100.77 | 600.35 | 121.34 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 56 | semantic | 850.99 | 100.23 | 600.06 | 121.07 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 168 | semantic | 834.24 | 63.14 | 640.11 | 120.62 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 154 | semantic | 830.99 | 67.89 | 640.14 | 120.71 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 146 | semantic | 830.92 | 67.59 | 640.17 | 120.66 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 96 | semantic | 829.35 | 66.02 | 640.35 | 120.91 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 157 | semantic | 829.33 | 66.10 | 640.44 | 120.64 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 202 | semantic | 828.72 | 65.37 | 640.26 | 120.73 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 160 | semantic | 828.64 | 65.54 | 640.24 | 121.01 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 106 | semantic | 828.19 | 62.86 | 640.35 | 120.56 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |

## 逐请求证据

- `requests.csv` 每行是同一个请求在两臂的路径和阶段时间。可按请求序号、节点、L3 原因及首字差值筛选。
- `requests-paired.jsonl` 保留原始 AIPerf HTTP 时间戳、Gateway 阶段和尝试、L3 候选证据、Mock 队列及每个分片的发送完成时间。
- 基线和回源都有实际 Mock 阶段。缓存重放的 Mock 阶段和回源 TPOT 留空。服务阶段与其外层 HTTP 等待可能重叠，各阶段 P99 按独立分布计算。
- 首字取客户端收到第一段非空 SSE 内容的时间，E2E 使用 AIPerf 原生 request_latency。TPOT 可用于比较模拟分片交付；完整路径包含诊断日志成本。
