# 四 Mock 节点 C64 AIPerf 逐请求对照

每臂连续发压 60 秒，结束后排空在途请求。基线实发 6349 条，网关实发 14272 条，有 6349 条按派发序号和 payload SHA-256 配对。两臂各通过 64 条种子。基线由 AIPerf 轮询直连。网关启用动态选点、准入、前缀亲和、L1/L2/L3、双来源校验和 r3。

四台 Mock 实际是四个本地 HTTP 实例。两快的配置为首包 120 ms、分片间隔 8 ms，两慢为 260 ms、14 ms。每次回源输出 24 个模拟分片。在途超过 16 时，每多一条增加 40 ms 的模拟等待，上限 1,500 ms。网关使用本地 Qdrant 与 Mock embedding、重排，开启每请求 L3 诊断。

## 全窗和分组指标

| 组 | 基线 n | 基线首字 P50/P99 ms | 网关 n | 网关首字 P50/P99 ms | 基线/网关 E2E P99 ms | 基线/网关回源 TPOT 均值 ms/分片 |
|---|---:|---:|---:|---:|---:|---:|
| 各自全窗 | 6349 | 136.32 / 941.50 | 14272 | 122.52 / 329.35 | 1263.90 / 649.75 | 11.01 / 9.95 |
| 首遍语义 | 3174 | 135.71 / 941.48 | 7136 | 35.93 / 344.43 | 1263.87 / 652.20 | 11.01 / 9.89 |
| NEW | 3175 | 260.71 / 941.51 | 7136 | 202.83 / 283.78 | 1263.95 / 587.09 | 11.02 / 9.96 |
| 所有共同键 | 6349 | 136.32 / 941.50 | 6349 | 122.69 / 333.14 | 1263.90 / 650.76 | 11.01 / 9.96 |
| 网关 L3 命中同键 | 2520 | 121.87 / 941.53 | 2520 | 34.42 / 73.72 | 1263.90 / 73.72 | 10.99 / — |
| 两臂均回源同键 | 3829 | 260.83 / 941.49 | 3829 | 204.13 / 357.06 | 1263.88 / 655.58 | 11.03 / 9.96 |

实际 HTTP 峰值并发 64/64。AIPerf RPS 103.63/235.63。网关正确 L3 6049 条、点读命中 2 条、NEW 误复用 0 条。两臂传输失败和错答均为 0。

| 面 | 语义/NEW 实发 | 首末发起间隔 s | 末次发起到末完成 s | 首发到末完成 s |
|---|---:|---:|---:|---:|
| 基线 | 3174 / 3175 | 59.985 | 1.276 | 61.261 |
| 网关 | 7136 / 7136 | 59.991 | 0.574 | 60.564 |

## 四节点实际派发

| 节点 | 基线语义/NEW | 网关语义/NEW | 基线/网关在途峰值 | 基线/网关 Mock 实测排队 P99 ms |
|---|---:|---:|---:|---:|
| mock-fast-1 | 794 / 794 | 374 / 2409 | 16 / 32 | 0.00 / 167.95 |
| mock-slow-1 | 793 / 794 | 172 / 1157 | 27 / 21 | 360.56 / 0.00 |
| mock-fast-2 | 794 / 793 | 373 / 2410 | 16 / 32 | 0.00 / 200.30 |
| mock-slow-2 | 793 / 794 | 168 / 1160 | 34 / 21 | 720.24 / 0.00 |

每组八条按 0、1、2、3、5、4、7、6 重排原始序号，消除交替输入与四路轮询的周期重合。明细中的 source_index 是原始请求序号。

直连数据来自本轮刚完成的 60 秒发压。首次启动网关前，Qdrant 建集合遇到 Windows 路径错误。缩短工作目录后，继续完成同一轮的网关发压。直连原档见 本轮直连记录（原始记录路径 `../c64-steady-guard-fresh-20261119-091641/baseline/command.json`）。

网关窗内 Mock 重排服务出现连接中止日志。客户端 14,272 条均完成且答案正确，L3 计数的依赖失败和超时均为 0。后台画像任务丢弃 5,282 条。本轮使用本地 Mock，D52 保持关机。

| 网关采到的 Mock 指标 | 窗内抓取数 | 运行峰值 | 等待峰值 |
|---|---:|---:|---:|
| mock-fast-1 | 12 | 15 | 3 |
| mock-slow-1 | 12 | 16 | 0 |
| mock-fast-2 | 12 | 16 | 6 |
| mock-slow-2 | 12 | 15 | 0 |

## 网关 L3 和派发阶段

| 阶段 | n | P50 ms | P95 ms | P99 ms |
|---|---:|---:|---:|---:|
| gateway_auth_ms | 14272 | 0.00 | 0.00 | 0.51 |
| gateway_parse_ms | 14272 | 0.00 | 0.00 | 0.53 |
| cache_exact_ms | 14272 | 0.00 | 0.52 | 0.60 |
| cache_semantic_ms | 14272 | 4.64 | 65.40 | 70.36 |
| dispatch_ms | 8223 | 0.00 | 0.51 | 0.54 |
| conn_wait_ms | 8223 | 0.00 | 0.00 | 0.52 |
| upstream_headers_ms | 8223 | 201.32 | 261.77 | 282.61 |
| first_token_ms | 8223 | 0.00 | 0.53 | 0.60 |
| decode_ms | 8223 | 184.62 | 322.68 | 322.86 |
| admission.wait_ms | 7136 | 0.00 | 0.00 | 0.00 |
| embedding.caller_ms | 7134 | 25.98 | 26.75 | 27.43 |
| embedding.gate_wait_ms | 7134 | 0.00 | 0.00 | 0.52 |
| embedding.work_ms | 7134 | 25.93 | 26.70 | 27.41 |
| vector.caller_ms | 7134 | 2.12 | 3.68 | 5.70 |
| vector.gate_wait_ms | 7134 | 0.00 | 0.00 | 0.00 |
| vector.work_ms | 7134 | 2.08 | 3.23 | 4.70 |
| rerank.caller_ms | 1706 | 31.88 | 32.71 | 33.60 |
| rerank.gate_wait_ms | 1506 | 0.00 | 0.00 | 0.51 |
| rerank.work_ms | 1506 | 31.91 | 32.72 | 33.62 |
| l3_stage1_ms | 14272 | 0.00 | 1.02 | 1.56 |

## 优先核对的代码路径

最慢 1% 共 143 条，其中 143 条回源。同一请求比较 L3、Mock 排队和 Mock 预填充到首包，最长段的计数为 Mock 排队 73 条、Mock 预填充到首包 70 条。

| 语义结果 | 语义组条数 |
|---|---:|
| source_singleton | 362 |
| verified_planning | 5430 |
| accepted | 619 |
| source_evidence_changed | 725 |

## 网关首字最慢请求

| 请求序号 | 类型 | 首字 ms | L3 ms | Mock 排队 ms | Mock 预填充到首包 ms | 路径 |
|---:|---|---:|---:|---:|---:|---|
| 18 | semantic | 854.65 | 80.26 | 640.56 | 120.33 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 47 | semantic | 850.90 | 80.11 | 640.21 | 120.39 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 16 | semantic | 813.84 | 79.06 | 600.52 | 120.29 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 53 | semantic | 808.43 | 80.83 | 600.08 | 120.26 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 32 | semantic | 771.16 | 78.54 | 560.38 | 120.53 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 50 | semantic | 769.78 | 80.32 | 560.41 | 120.49 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 8 | semantic | 733.63 | 80.38 | 520.12 | 120.56 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 21 | semantic | 731.57 | 77.51 | 520.31 | 120.57 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 24 | semantic | 691.15 | 78.46 | 480.52 | 120.58 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 26 | semantic | 689.72 | 76.49 | 480.37 | 120.66 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 40 | semantic | 646.48 | 77.43 | 440.37 | 120.56 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-1 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |
| 55 | semantic | 646.07 | 77.94 | 440.33 | 120.52 | AIPerf → RouteCache → L1/L2 查找 → L3 本地筛选 → Embedding → Qdrant 检索 → 重排 → 阈值和分差判定 → 双来源校验 → MISS（source_singleton） → 选点（first_token_cold_gpu） → mock-fast-2 → Mock 收包 → Mock 排队 → Mock 首包 → Mock 流式输出 → 客户端接收 |

## 逐请求证据

- `requests.csv` 每行给出请求在实际发出它的各臂的路径和阶段时间。共同键可按首字差值筛选，只有单臂发出的请求保留另一臂空值。
- `requests-by-key.jsonl` 保留原始 AIPerf HTTP 时间戳、Gateway 阶段和尝试、L3 候选证据、Mock 队列及每个分片的发送完成时间。
- 基线和回源都有实际 Mock 阶段。缓存重放的 Mock 阶段和回源 TPOT 留空。服务阶段与其外层 HTTP 等待可能重叠，各阶段 P99 按独立分布计算。
- 首字取客户端收到第一段非空 SSE 内容的时间，E2E 使用 AIPerf 原生 request_latency。TPOT 可用于比较模拟分片交付；完整路径包含诊断日志成本。
