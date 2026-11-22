# 四 Mock 节点 C64 AIPerf 逐请求对照

每臂连续发压 60 秒，结束后排空在途请求。基线实发 6348 条，网关实发 7207 条，有 6348 条按派发序号和 payload SHA-256 配对。两臂各通过 64 条种子。基线由 AIPerf 轮询直连。网关启用动态选点、准入、前缀亲和、L1/L2/L3、双来源校验和 r3。

四台 Mock 实际是四个本地 HTTP 实例。两快的配置为首包 120 ms、分片间隔 8 ms，两慢为 260 ms、14 ms。每次回源输出 24 个模拟分片。在途超过 16 时，每多一条增加 40 ms 的模拟等待，上限 1,500 ms。网关使用本地 Qdrant 与 Mock embedding、重排，开启每请求 L3 诊断。

## 全窗和分组指标

| 组 | 基线 n | 基线首字 P50/P99 ms | 网关 n | 网关首字 P50/P99 ms | 基线/网关 E2E P99 ms | 基线/网关回源 TPOT 均值 ms/分片 |
|---|---:|---:|---:|---:|---:|---:|
| 各自全窗 | 6348 | 211.16 / 981.38 | 7207 | 682.58 / 823.48 | 1303.60 / 1007.66 | 11.02 / 8.02 |
| 首遍语义 | 3174 | 147.68 / 981.38 | 3603 | 35.73 / 827.14 | 1303.71 / 1011.47 | 11.01 / 8.03 |
| NEW | 3174 | 260.75 / 981.34 | 3604 | 722.57 / 763.62 | 1303.58 / 947.79 | 11.02 / 8.01 |
| 所有共同键 | 6348 | 211.16 / 981.38 | 6348 | 682.57 / 823.56 | 1303.60 / 1007.79 | 11.02 / 8.02 |
| 网关 L3 命中同键 | 2652 | 260.89 / 981.41 | 2652 | 35.37 / 69.67 | 1303.83 / 69.67 | 11.03 / — |
| 两臂均回源同键 | 3696 | 132.93 / 981.28 | 3696 | 722.73 / 826.73 | 1303.56 / 1011.19 | 11.00 / 8.02 |

实际 HTTP 峰值并发 64/64。AIPerf RPS 103.66/118.28。网关正确 L3 3028 条、点读命中 0 条、NEW 误复用 0 条。两臂传输失败和错答均为 0。

| 面 | 语义/NEW 实发 | 首末发起间隔 s | 末次发起到末完成 s | 首发到末完成 s |
|---|---:|---:|---:|---:|
| 基线 | 3174 / 3174 | 59.974 | 1.260 | 61.234 |
| 网关 | 3603 / 3604 | 59.981 | 0.944 | 60.925 |

## 四节点实际派发

| 节点 | 基线语义/NEW | 网关语义/NEW | 基线/网关在途峰值 | 基线/网关 Mock 实测排队 P99 ms |
|---|---:|---:|---:|---:|
| mock-fast-1 | 794 / 793 | 278 / 1812 | 17 / 32 | 0.00 / 640.53 |
| mock-slow-1 | 793 / 794 | 1 / 0 | 35 / 1 | 720.53 / 0.00 |
| mock-fast-2 | 794 / 793 | 295 / 1792 | 16 / 32 | 0.00 / 640.52 |
| mock-slow-2 | 793 / 794 | 1 / 0 | 27 / 1 | 360.58 / 0.00 |

每组八条按 0、1、2、3、5、4、7、6 重排原始序号，消除交替输入与四路轮询的周期重合。明细中的 source_index 是原始请求序号。

## 网关 L3 和派发阶段

| 阶段 | n | P50 ms | P95 ms | P99 ms |
|---|---:|---:|---:|---:|
| gateway_auth_ms | 7207 | 0.00 | 0.00 | 0.52 |
| gateway_parse_ms | 7207 | 0.00 | 0.00 | 0.54 |
| cache_exact_ms | 7207 | 0.00 | 0.53 | 0.68 |
| cache_semantic_ms | 7207 | 3.62 | 65.65 | 68.75 |
| dispatch_ms | 4179 | 0.00 | 0.51 | 0.54 |
| conn_wait_ms | 4179 | 0.00 | 0.00 | 0.51 |
| upstream_headers_ms | 4179 | 721.09 | 761.25 | 761.72 |
| first_token_ms | 4179 | 0.00 | 0.53 | 0.59 |
| decode_ms | 4179 | 184.48 | 184.78 | 184.97 |
| admission.wait_ms | 3603 | 0.00 | 0.00 | 0.00 |
| embedding.caller_ms | 3603 | 25.93 | 26.70 | 27.31 |
| embedding.gate_wait_ms | 3603 | 0.00 | 0.00 | 0.51 |
| embedding.work_ms | 3603 | 25.90 | 26.63 | 27.06 |
| vector.caller_ms | 3603 | 2.09 | 3.18 | 4.21 |
| vector.gate_wait_ms | 3603 | 0.00 | 0.00 | 0.00 |
| vector.work_ms | 3603 | 2.08 | 2.86 | 3.53 |
| rerank.caller_ms | 888 | 31.88 | 32.75 | 60.57 |
| rerank.gate_wait_ms | 776 | 0.00 | 0.00 | 29.01 |
| rerank.work_ms | 776 | 31.90 | 32.58 | 32.94 |
| l3_stage1_ms | 7207 | 0.00 | 1.02 | 1.53 |

## 优先核对的代码路径

最慢 1% 共 73 条，其中 73 条回源。同一请求比较 L3、Mock 排队和 Mock 预填充到首包，最长段的计数为 Mock 排队 73 条。

| 语义结果 | 语义组条数 |
|---|---:|
| source_singleton | 194 |
| verified_planning | 2715 |
| accepted | 313 |
| source_evidence_changed | 381 |

## 网关首字最慢请求

| 请求序号 | 类型 | 首字 ms | L3 ms | Mock 排队 ms | Mock 预填充到首包 ms | 路径 |
|---:|---|---:|---:|---:|---:|---|
| 53 | semantic | 849.59 | 120.99 | 600.45 | 120.66 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 61 | semantic | 849.27 | 122.52 | 600.24 | 120.58 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 5928 | semantic | 832.59 | 70.24 | 640.41 | 120.54 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 5973 | semantic | 832.00 | 69.96 | 640.47 | 120.55 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 5495 | semantic | 831.18 | 68.14 | 640.42 | 121.44 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 4216 | semantic | 831.04 | 68.87 | 640.22 | 120.91 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 2152 | semantic | 829.38 | 66.40 | 640.56 | 121.13 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 6543 | semantic | 829.19 | 66.96 | 640.35 | 120.41 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 7016 | semantic | 829.01 | 66.20 | 640.54 | 120.67 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 6040 | semantic | 828.89 | 66.57 | 640.16 | 120.32 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 2981 | semantic | 828.80 | 66.44 | 640.39 | 120.62 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 2829 | semantic | 828.80 | 66.70 | 640.04 | 120.35 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_evidence_changed） → 选点（first_token_steady_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |

## 逐请求证据

- `requests.csv` 每行给出请求在实际发出它的各臂的路径和阶段时间。共同键可按首字差值筛选，只有单臂发出的请求保留另一臂空值。
- `requests-by-key.jsonl` 保留原始 AIPerf HTTP 时间戳、Gateway 阶段和尝试、L3 候选证据、Mock 队列及每个分片的发送完成时间。
- 基线和回源都有实际 Mock 阶段。缓存重放的 Mock 阶段和回源 TPOT 留空。服务阶段与其外层 HTTP 等待可能重叠，各阶段 P99 按独立分布计算。
- 首字取客户端收到第一段非空 SSE 内容的时间，E2E 使用 AIPerf 原生 request_latency。TPOT 可用于比较模拟分片交付；完整路径包含诊断日志成本。
