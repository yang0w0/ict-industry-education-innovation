# 四 Mock 节点 C64 AIPerf 逐请求对照

每臂连续发压 60 秒，结束后排空在途请求。基线实发 6348 条，网关实发 7326 条，有 6348 条按派发序号和 payload SHA-256 配对。两臂各通过 64 条种子。基线由 AIPerf 轮询直连。网关启用动态选点、准入、前缀亲和、L1/L2/L3、双来源校验和 r3。

四台 Mock 实际是四个本地 HTTP 实例。两快的配置为首包 120 ms、分片间隔 8 ms，两慢为 260 ms、14 ms。每次回源输出 24 个模拟分片。在途超过 16 时，每多一条增加 40 ms 的模拟等待，上限 1,500 ms。网关使用本地 Qdrant 与 Mock embedding、重排，开启每请求 L3 诊断。

## 全窗和分组指标

| 组 | 基线 n | 基线首字 P50/P99 ms | 网关 n | 网关首字 P50/P99 ms | 基线/网关 E2E P99 ms | 基线/网关回源 TPOT 均值 ms/分片 |
|---|---:|---:|---:|---:|---:|---:|
| 各自全窗 | 6348 | 211.16 / 981.38 | 7326 | 643.51 / 826.48 | 1303.60 / 1010.88 | 11.02 / 8.02 |
| 首遍语义 | 3174 | 147.68 / 981.38 | 3663 | 35.64 / 829.07 | 1303.71 / 1013.17 | 11.01 / 8.02 |
| NEW | 3174 | 260.75 / 981.34 | 3663 | 722.27 / 763.83 | 1303.58 / 948.14 | 11.02 / 8.02 |
| 所有共同键 | 6348 | 211.16 / 981.38 | 6348 | 643.65 / 827.28 | 1303.60 / 1011.58 | 11.02 / 8.02 |
| 网关 L3 命中同键 | 2677 | 122.98 / 981.41 | 2677 | 35.45 / 72.45 | 1303.79 / 72.45 | 11.01 / — |
| 两臂均回源同键 | 3671 | 260.81 / 981.29 | 3671 | 722.58 / 829.05 | 1303.56 / 1013.16 | 11.02 / 8.02 |

实际 HTTP 峰值并发 64/64。AIPerf RPS 103.66/120.35。网关正确 L3 3131 条、点读命中 0 条、NEW 误复用 0 条。两臂传输失败和错答均为 0。

| 面 | 语义/NEW 实发 | 首末发起间隔 s | 末次发起到末完成 s | 首发到末完成 s |
|---|---:|---:|---:|---:|
| 基线 | 3174 / 3174 | 59.974 | 1.260 | 61.234 |
| 网关 | 3663 / 3663 | 59.956 | 0.907 | 60.863 |

## 四节点实际派发

| 节点 | 基线语义/NEW | 网关语义/NEW | 基线/网关在途峰值 | 基线/网关 Mock 实测排队 P99 ms |
|---|---:|---:|---:|---:|
| mock-fast-1 | 794 / 793 | 250 / 1847 | 17 / 32 | 0.00 / 640.50 |
| mock-slow-1 | 793 / 794 | 1 / 2 | 35 / 1 | 720.53 / 0.00 |
| mock-fast-2 | 794 / 793 | 281 / 1811 | 16 / 32 | 0.00 / 640.56 |
| mock-slow-2 | 793 / 794 | 0 / 3 | 27 / 1 | 360.58 / 0.00 |

每组八条按 0、1、2、3、5、4、7、6 重排原始序号，消除交替输入与四路轮询的周期重合。明细中的 source_index 是原始请求序号。

直连基线复用同输入、同持续时间、同 Mock 计算规则的已核验归档。归档目录为 workspace/routecache-d52-latency-loop-20261118\results\aiperf-four-mock-c64-20261119\duration-60s-live-metrics\baseline。

| 网关采到的 Mock 指标 | 窗内抓取数 | 运行峰值 | 等待峰值 |
|---|---:|---:|---:|
| mock-fast-1 | 12 | 15 | 24 |
| mock-slow-1 | 12 | 1 | 0 |
| mock-fast-2 | 12 | 14 | 25 |
| mock-slow-2 | 12 | 1 | 0 |

## 网关 L3 和派发阶段

| 阶段 | n | P50 ms | P95 ms | P99 ms |
|---|---:|---:|---:|---:|
| gateway_auth_ms | 7326 | 0.00 | 0.00 | 0.52 |
| gateway_parse_ms | 7326 | 0.00 | 0.00 | 0.54 |
| cache_exact_ms | 7326 | 0.00 | 0.53 | 0.66 |
| cache_semantic_ms | 7326 | 18.03 | 66.29 | 70.64 |
| dispatch_ms | 4195 | 0.00 | 0.52 | 0.55 |
| conn_wait_ms | 4195 | 0.00 | 0.00 | 0.60 |
| upstream_headers_ms | 4195 | 721.01 | 761.40 | 761.90 |
| first_token_ms | 4195 | 0.00 | 0.54 | 0.67 |
| decode_ms | 4195 | 184.44 | 184.79 | 185.02 |
| admission.wait_ms | 3663 | 0.00 | 0.00 | 0.00 |
| embedding.caller_ms | 3663 | 25.98 | 26.90 | 27.97 |
| embedding.gate_wait_ms | 3663 | 0.00 | 0.00 | 0.00 |
| embedding.work_ms | 3663 | 25.96 | 26.86 | 27.91 |
| vector.caller_ms | 3663 | 2.10 | 3.68 | 4.97 |
| vector.gate_wait_ms | 3663 | 0.00 | 0.00 | 0.00 |
| vector.work_ms | 3663 | 2.08 | 3.21 | 4.23 |
| rerank.caller_ms | 871 | 32.00 | 33.16 | 38.40 |
| rerank.gate_wait_ms | 758 | 0.00 | 0.00 | 0.52 |
| rerank.work_ms | 758 | 32.04 | 33.18 | 38.89 |
| l3_stage1_ms | 7326 | 0.00 | 1.02 | 1.13 |

## 优先核对的代码路径

最慢 1% 共 74 条，其中 74 条回源。同一请求比较 L3、Mock 排队和 Mock 预填充到首包，最长段的计数为 Mock 排队 74 条。

| 语义结果 | 语义组条数 |
|---|---:|
| source_singleton | 208 |
| accepted | 339 |
| verified_planning | 2792 |
| source_evidence_changed | 324 |

## 网关首字最慢请求

| 请求序号 | 类型 | 首字 ms | L3 ms | Mock 排队 ms | Mock 预填充到首包 ms | 路径 |
|---:|---|---:|---:|---:|---:|---|
| 56 | semantic | 888.98 | 115.58 | 640.48 | 120.93 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 42 | semantic | 846.90 | 111.83 | 600.39 | 120.40 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 55 | semantic | 842.46 | 109.69 | 600.56 | 120.55 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 370 | semantic | 833.45 | 69.24 | 640.49 | 120.93 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 1919 | semantic | 833.44 | 69.89 | 640.34 | 121.45 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 154 | semantic | 833.30 | 68.54 | 640.38 | 120.84 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 170 | semantic | 832.55 | 68.58 | 640.52 | 120.95 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 157 | semantic | 832.54 | 68.62 | 640.32 | 120.68 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 1960 | semantic | 832.53 | 68.36 | 640.42 | 120.48 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 328 | semantic | 832.09 | 68.48 | 640.35 | 121.11 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 287 | semantic | 832.00 | 68.10 | 640.51 | 121.13 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 160 | semantic | 831.91 | 68.14 | 640.24 | 120.94 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |

## 逐请求证据

- `requests.csv` 每行给出请求在实际发出它的各臂的路径和阶段时间。共同键可按首字差值筛选，只有单臂发出的请求保留另一臂空值。
- `requests-by-key.jsonl` 保留原始 AIPerf HTTP 时间戳、Gateway 阶段和尝试、L3 候选证据、Mock 队列及每个分片的发送完成时间。
- 基线和回源都有实际 Mock 阶段。缓存重放的 Mock 阶段和回源 TPOT 留空。服务阶段与其外层 HTTP 等待可能重叠，各阶段 P99 按独立分布计算。
- 首字取客户端收到第一段非空 SSE 内容的时间，E2E 使用 AIPerf 原生 request_latency。TPOT 可用于比较模拟分片交付；完整路径包含诊断日志成本。
