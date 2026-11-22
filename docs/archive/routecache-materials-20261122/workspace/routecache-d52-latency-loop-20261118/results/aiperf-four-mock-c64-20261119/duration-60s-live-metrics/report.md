# 四 Mock 节点 C64 AIPerf 逐请求对照

每臂连续发压 60 秒，结束后排空在途请求。基线实发 6348 条，网关实发 7185 条，有 6348 条按派发序号和 payload SHA-256 配对。两臂各通过 64 条种子。基线由 AIPerf 轮询直连。网关启用动态选点、准入、前缀亲和、L1/L2/L3、双来源校验和 r3。

四台 Mock 实际是四个本地 HTTP 实例。两快的配置为首包 120 ms、分片间隔 8 ms，两慢为 260 ms、14 ms。每次回源输出 24 个模拟分片。在途超过 16 时，每多一条增加 40 ms 的模拟等待，上限 1,500 ms。网关使用本地 Qdrant 与 Mock embedding、重排，开启每请求 L3 诊断。

## 全窗和分组指标

| 组 | 基线 n | 基线首字 P50/P99 ms | 网关 n | 网关首字 P50/P99 ms | 基线/网关 E2E P99 ms | 基线/网关回源 TPOT 均值 ms/分片 |
|---|---:|---:|---:|---:|---:|---:|
| 各自全窗 | 6348 | 211.16 / 981.38 | 7185 | 682.80 / 823.20 | 1303.60 / 1007.40 | 11.02 / 8.02 |
| 首遍语义 | 3174 | 147.68 / 981.38 | 3593 | 36.30 / 828.13 | 1303.71 / 1012.39 | 11.01 / 8.01 |
| NEW | 3174 | 260.75 / 981.34 | 3592 | 722.63 / 763.78 | 1303.58 / 948.13 | 11.02 / 8.02 |
| 所有共同键 | 6348 | 211.16 / 981.38 | 6348 | 682.83 / 823.49 | 1303.60 / 1007.54 | 11.02 / 8.02 |
| 网关 L3 命中同键 | 2626 | 122.35 / 981.40 | 2626 | 35.87 / 69.96 | 1303.81 / 69.96 | 10.98 / — |
| 两臂均回源同键 | 3722 | 260.88 / 981.29 | 3722 | 722.86 / 827.91 | 1303.56 / 1012.15 | 11.04 / 8.02 |

实际 HTTP 峰值并发 64/64。AIPerf RPS 103.66/118.05。网关正确 L3 3006 条、点读命中 0 条、NEW 误复用 0 条。两臂传输失败和错答均为 0。

| 面 | 语义/NEW 实发 | 首末发起间隔 s | 末次发起到末完成 s | 首发到末完成 s |
|---|---:|---:|---:|---:|
| 基线 | 3174 / 3174 | 59.974 | 1.260 | 61.234 |
| 网关 | 3593 / 3592 | 59.975 | 0.885 | 60.860 |

## 四节点实际派发

| 节点 | 基线语义/NEW | 网关语义/NEW | 基线/网关在途峰值 | 基线/网关 Mock 实测排队 P99 ms |
|---|---:|---:|---:|---:|
| mock-fast-1 | 794 / 793 | 302 / 1779 | 17 / 32 | 0.00 / 640.54 |
| mock-slow-1 | 793 / 794 | 0 / 3 | 35 / 1 | 720.53 / 0.00 |
| mock-fast-2 | 794 / 793 | 285 / 1807 | 16 / 32 | 0.00 / 640.47 |
| mock-slow-2 | 793 / 794 | 0 / 3 | 27 / 1 | 360.58 / 0.00 |

每组八条按 0、1、2、3、5、4、7、6 重排原始序号，消除交替输入与四路轮询的周期重合。明细中的 source_index 是原始请求序号。

直连基线复用同输入、同持续时间、同 Mock 计算规则的已核验归档。归档目录为 workspace/routecache-d52-latency-loop-20261118\results\aiperf-four-mock-c64-20261119\duration-60s\baseline。

| 网关采到的 Mock 指标 | 窗内抓取数 | 运行峰值 | 等待峰值 |
|---|---:|---:|---:|
| mock-fast-1 | 12 | 15 | 22 |
| mock-slow-1 | 12 | 1 | 0 |
| mock-fast-2 | 12 | 16 | 23 |
| mock-slow-2 | 12 | 1 | 0 |

## 网关 L3 和派发阶段

| 阶段 | n | P50 ms | P95 ms | P99 ms |
|---|---:|---:|---:|---:|
| gateway_auth_ms | 7185 | 0.00 | 0.00 | 0.52 |
| gateway_parse_ms | 7185 | 0.00 | 0.00 | 0.54 |
| cache_exact_ms | 7185 | 0.00 | 0.53 | 1.01 |
| cache_semantic_ms | 7185 | 30.09 | 66.04 | 69.18 |
| dispatch_ms | 4179 | 0.00 | 0.52 | 0.56 |
| conn_wait_ms | 4179 | 0.00 | 0.00 | 0.52 |
| upstream_headers_ms | 4179 | 721.10 | 761.29 | 761.77 |
| first_token_ms | 4179 | 0.00 | 0.53 | 0.59 |
| decode_ms | 4179 | 184.49 | 184.79 | 184.98 |
| admission.wait_ms | 3593 | 0.00 | 0.00 | 0.00 |
| embedding.caller_ms | 3593 | 25.99 | 26.76 | 27.48 |
| embedding.gate_wait_ms | 3593 | 0.00 | 0.00 | 0.52 |
| embedding.work_ms | 3593 | 25.94 | 26.68 | 27.14 |
| vector.caller_ms | 3593 | 2.13 | 3.26 | 4.34 |
| vector.gate_wait_ms | 3593 | 0.00 | 0.00 | 0.00 |
| vector.work_ms | 3593 | 2.10 | 3.12 | 3.64 |
| rerank.caller_ms | 842 | 31.89 | 32.82 | 60.93 |
| rerank.gate_wait_ms | 730 | 0.00 | 0.53 | 29.20 |
| rerank.work_ms | 730 | 31.91 | 32.59 | 32.87 |
| l3_stage1_ms | 7185 | 0.00 | 1.04 | 1.57 |

## 优先核对的代码路径

最慢 1% 共 72 条，其中 72 条回源。同一请求比较 L3、Mock 排队和 Mock 预填充到首包，最长段的计数为 Mock 排队 72 条。

| 语义结果 | 语义组条数 |
|---|---:|
| source_singleton | 195 |
| verified_planning | 2751 |
| accepted | 255 |
| source_evidence_changed | 392 |

## 网关首字最慢请求

| 请求序号 | 类型 | 首字 ms | L3 ms | Mock 排队 ms | Mock 预填充到首包 ms | 路径 |
|---:|---|---:|---:|---:|---:|---|
| 29 | semantic | 896.31 | 126.14 | 640.13 | 120.72 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 45 | semantic | 894.07 | 124.60 | 640.21 | 120.76 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 23 | semantic | 856.56 | 124.07 | 600.53 | 120.59 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 21 | semantic | 856.36 | 124.07 | 600.63 | 120.61 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 2581 | semantic | 833.24 | 71.10 | 640.37 | 120.47 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 6104 | semantic | 831.98 | 68.92 | 640.48 | 120.76 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 6343 | semantic | 831.24 | 69.03 | 640.23 | 120.33 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 6272 | semantic | 830.31 | 66.95 | 640.46 | 120.98 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 6813 | semantic | 830.25 | 68.13 | 640.35 | 120.80 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 4031 | semantic | 829.91 | 67.64 | 640.13 | 120.82 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 4032 | semantic | 829.59 | 66.59 | 640.51 | 120.85 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 3269 | semantic | 829.50 | 66.75 | 640.56 | 120.55 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |

## 逐请求证据

- `requests.csv` 每行给出请求在实际发出它的各臂的路径和阶段时间。共同键可按首字差值筛选，只有单臂发出的请求保留另一臂空值。
- `requests-by-key.jsonl` 保留原始 AIPerf HTTP 时间戳、Gateway 阶段和尝试、L3 候选证据、Mock 队列及每个分片的发送完成时间。
- 基线和回源都有实际 Mock 阶段。缓存重放的 Mock 阶段和回源 TPOT 留空。服务阶段与其外层 HTTP 等待可能重叠，各阶段 P99 按独立分布计算。
- 首字取客户端收到第一段非空 SSE 内容的时间，E2E 使用 AIPerf 原生 request_latency。TPOT 可用于比较模拟分片交付；完整路径包含诊断日志成本。
