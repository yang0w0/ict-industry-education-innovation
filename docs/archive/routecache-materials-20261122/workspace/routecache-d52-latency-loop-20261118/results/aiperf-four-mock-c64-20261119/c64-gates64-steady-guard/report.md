# 四 Mock 节点 C64 AIPerf 逐请求对照

每臂连续发压 60 秒，结束后排空在途请求。基线实发 6348 条，网关实发 14347 条，有 6348 条按派发序号和 payload SHA-256 配对。两臂各通过 64 条种子。基线由 AIPerf 轮询直连。网关启用动态选点、准入、前缀亲和、L1/L2/L3、双来源校验和 r3。

四台 Mock 实际是四个本地 HTTP 实例。两快的配置为首包 120 ms、分片间隔 8 ms，两慢为 260 ms、14 ms。每次回源输出 24 个模拟分片。在途超过 16 时，每多一条增加 40 ms 的模拟等待，上限 1,500 ms。网关使用本地 Qdrant 与 Mock embedding、重排，开启每请求 L3 诊断。

## 全窗和分组指标

| 组 | 基线 n | 基线首字 P50/P99 ms | 网关 n | 网关首字 P50/P99 ms | 基线/网关 E2E P99 ms | 基线/网关回源 TPOT 均值 ms/分片 |
|---|---:|---:|---:|---:|---:|---:|
| 各自全窗 | 6348 | 211.16 / 981.38 | 14347 | 122.22 / 326.70 | 1303.60 / 648.14 | 11.02 / 9.97 |
| 首遍语义 | 3174 | 147.68 / 981.38 | 7174 | 34.50 / 331.37 | 1303.71 / 649.44 | 11.01 / 9.98 |
| NEW | 3174 | 260.75 / 981.34 | 7173 | 202.65 / 283.67 | 1303.58 / 586.23 | 11.02 / 9.96 |
| 所有共同键 | 6348 | 211.16 / 981.38 | 6348 | 122.37 / 329.57 | 1303.60 / 648.27 | 11.02 / 9.98 |
| 网关 L3 命中同键 | 2540 | 260.81 / 981.41 | 2540 | 33.63 / 67.11 | 1303.84 / 67.11 | 11.02 / — |
| 两臂均回源同键 | 3808 | 134.91 / 981.27 | 3808 | 203.33 / 346.30 | 1303.53 / 649.54 | 11.01 / 9.98 |

实际 HTTP 峰值并发 64/64。AIPerf RPS 103.66/236.98。网关正确 L3 6112 条、点读命中 3 条、NEW 误复用 0 条。两臂传输失败和错答均为 0。

| 面 | 语义/NEW 实发 | 首末发起间隔 s | 末次发起到末完成 s | 首发到末完成 s |
|---|---:|---:|---:|---:|
| 基线 | 3174 / 3174 | 59.974 | 1.260 | 61.234 |
| 网关 | 7174 / 7173 | 59.961 | 0.575 | 60.536 |

## 四节点实际派发

| 节点 | 基线语义/NEW | 网关语义/NEW | 基线/网关在途峰值 | 基线/网关 Mock 实测排队 P99 ms |
|---|---:|---:|---:|---:|
| mock-fast-1 | 794 / 793 | 375 / 2401 | 17 / 32 | 0.00 / 200.09 |
| mock-slow-1 | 793 / 794 | 186 / 1156 | 35 / 21 | 720.53 / 0.00 |
| mock-fast-2 | 794 / 793 | 339 / 2440 | 16 / 32 | 0.00 / 200.28 |
| mock-slow-2 | 793 / 794 | 162 / 1176 | 27 / 21 | 360.58 / 0.00 |

每组八条按 0、1、2、3、5、4、7、6 重排原始序号，消除交替输入与四路轮询的周期重合。明细中的 source_index 是原始请求序号。

直连基线复用同输入、同持续时间、同 Mock 计算规则的已核验归档。归档目录为 workspace/routecache-d52-latency-loop-20261118\results\aiperf-four-mock-c64-20261119\duration-60s-live-metrics\baseline。

| 网关采到的 Mock 指标 | 窗内抓取数 | 运行峰值 | 等待峰值 |
|---|---:|---:|---:|
| mock-fast-1 | 13 | 16 | 16 |
| mock-slow-1 | 13 | 15 | 0 |
| mock-fast-2 | 13 | 17 | 15 |
| mock-slow-2 | 13 | 15 | 0 |

## 网关 L3 和派发阶段

| 阶段 | n | P50 ms | P95 ms | P99 ms |
|---|---:|---:|---:|---:|
| gateway_auth_ms | 14347 | 0.00 | 0.00 | 0.51 |
| gateway_parse_ms | 14347 | 0.00 | 0.00 | 0.52 |
| cache_exact_ms | 14347 | 0.00 | 0.52 | 0.60 |
| cache_semantic_ms | 14347 | 4.12 | 64.32 | 66.95 |
| dispatch_ms | 8235 | 0.00 | 0.51 | 0.52 |
| conn_wait_ms | 8235 | 0.00 | 0.00 | 0.52 |
| upstream_headers_ms | 8235 | 201.28 | 261.71 | 295.03 |
| first_token_ms | 8235 | 0.00 | 0.52 | 0.54 |
| decode_ms | 8235 | 184.60 | 322.66 | 322.80 |
| admission.wait_ms | 7174 | 0.00 | 0.00 | 0.00 |
| embedding.caller_ms | 7171 | 25.86 | 26.54 | 26.92 |
| embedding.gate_wait_ms | 7171 | 0.00 | 0.00 | 0.51 |
| embedding.work_ms | 7171 | 25.82 | 26.48 | 26.86 |
| vector.caller_ms | 7171 | 2.07 | 3.16 | 4.31 |
| vector.gate_wait_ms | 7171 | 0.00 | 0.00 | 0.00 |
| vector.work_ms | 7171 | 2.06 | 3.09 | 3.64 |
| rerank.caller_ms | 1662 | 31.81 | 32.51 | 32.97 |
| rerank.gate_wait_ms | 1447 | 0.00 | 0.00 | 0.51 |
| rerank.work_ms | 1447 | 31.83 | 32.51 | 32.99 |
| l3_stage1_ms | 14347 | 0.00 | 1.01 | 1.27 |

## 优先核对的代码路径

最慢 1% 共 144 条，其中 144 条回源。同一请求比较 L3、Mock 排队和 Mock 预填充到首包，最长段的计数为 Mock 排队 68 条、Mock 预填充到首包 76 条。

| 语义结果 | 语义组条数 |
|---|---:|
| source_singleton | 363 |
| verified_planning | 5512 |
| source_evidence_changed | 699 |
| accepted | 600 |

## 网关首字最慢请求

| 请求序号 | 类型 | 首字 ms | L3 ms | Mock 排队 ms | Mock 预填充到首包 ms | 路径 |
|---:|---|---:|---:|---:|---:|---|
| 21 | semantic | 855.33 | 82.43 | 640.26 | 120.51 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 53 | semantic | 850.45 | 81.42 | 640.34 | 120.68 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 34 | semantic | 812.25 | 80.38 | 600.39 | 120.78 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 50 | semantic | 809.43 | 80.38 | 600.05 | 120.44 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 26 | semantic | 773.45 | 79.88 | 560.24 | 120.41 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 29 | semantic | 773.42 | 79.87 | 561.00 | 120.59 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 37 | semantic | 731.09 | 78.85 | 520.65 | 120.82 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 48 | semantic | 729.18 | 79.35 | 520.23 | 120.87 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 39 | semantic | 688.21 | 77.78 | 480.41 | 120.72 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 58 | semantic | 685.93 | 77.65 | 480.44 | 120.87 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 55 | semantic | 646.15 | 77.27 | 440.05 | 121.34 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 61 | semantic | 644.40 | 77.26 | 440.70 | 121.34 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |

## 逐请求证据

- `requests.csv` 每行给出请求在实际发出它的各臂的路径和阶段时间。共同键可按首字差值筛选，只有单臂发出的请求保留另一臂空值。
- `requests-by-key.jsonl` 保留原始 AIPerf HTTP 时间戳、Gateway 阶段和尝试、L3 候选证据、Mock 队列及每个分片的发送完成时间。
- 基线和回源都有实际 Mock 阶段。缓存重放的 Mock 阶段和回源 TPOT 留空。服务阶段与其外层 HTTP 等待可能重叠，各阶段 P99 按独立分布计算。
- 首字取客户端收到第一段非空 SSE 内容的时间，E2E 使用 AIPerf 原生 request_latency。TPOT 可用于比较模拟分片交付；完整路径包含诊断日志成本。
