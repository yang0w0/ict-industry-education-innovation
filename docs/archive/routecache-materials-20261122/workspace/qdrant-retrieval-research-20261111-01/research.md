# Qdrant 1.15.1：1k/10k、C64 检索参数候选

这是版本核查与未执行的实验矩阵，不能称为已测最优。没有启动服务、导入数据或发送真实压测请求；`microbench.py` 只通过离线假 HTTP 自测。

## 已核实的版本边界

1. v1.15.1 默认 `m=16`、`ef_construct=100`，构图阈值和全扫阈值均为 `10000 KB`。服务器 YAML 使用 `indexing_threshold_kb/full_scan_threshold_kb`；collection REST 使用 `optimizers_config.indexing_threshold/hnsw_config.full_scan_threshold`。这些是数据量单位，不能当点数。[v1.15.1 默认配置](https://github.com/qdrant/qdrant/blob/v1.15.1/config/config.yaml)
2. REST 的 `full_scan_threshold` 最小值为 **10**，不要照其他版本教程填 0。`SearchRequest.params` 支持 `hnsw_ef/exact/quantization/indexed_only`；量化检索可指定 `ignore/rescore/oversampling`。512 维、Cosine、原向量与 HNSW 的 `on_disk` 均可配置；没有较新文档中的 `memory:cold/pinned`。[v1.15.1 OpenAPI](https://github.com/qdrant/qdrant/blob/v1.15.1/docs/redoc/master/openapi.json)
3. 查询执行取决于实际过滤基数：强过滤可转全扫。`exact=true` 走非近似路径并禁用量化；`indexed_only=true` 可能遗漏尚未索引的数据，不能用它换取本轮的漂亮耗时。[v1.15.1 搜索实现](https://github.com/qdrant/qdrant/blob/v1.15.1/lib/segment/src/index/hnsw_index/hnsw.rs)

推算：512 维 float32 原向量约 2 KiB/点，1k 约 1.95 MiB，10k 约 19.53 MiB，均不含图、payload、模型和进程开销。默认阈值下，1k 通常不建 HNSW；10k 也可能因分段而未建图。即便已经构图，七围栏或 M8 的 `has_id` 收窄后仍可能全扫。必须记录 `indexed_vectors_count`、每次候选数量和原生检索 telemetry，不能凭 collection 总点数宣称 ef 已生效。

## Payload 索引与接口归属

M8 当前契约要求八项 keyword：`entry_kind`、`tenant_scope`、`model_scope`、`revision_scope`、`knowledge_scope`、`constraint_scope`、`extra_scope`、`prompt_scope`。每项 `PUT /collections/{name}/index?wait=true`，不添加第九项身份版本索引，也不放宽围栏。应先建索引，再上传数据、生成 HNSW；若后建 payload index，需要重建图才能利用过滤边。[官方索引说明](https://qdrant.tech/documentation/manage-data/indexing/)

核查起点的 M0/M8 契约未公开 SearchParams。root 已协调新增 `cache.l3.vector_store.hnsw_ef` → M8 `HNSWEF`：0 省略、非负、Qdrant 专属；实际参数必须进入请求身份/在途合并键，防止不同 ef 请求错误共用结果。本研究不改生产源。其余 `exact/quantization` 暂只在独立原生微基准中使用；需要放进网关时应另走 M0/M8/M12 契约，不硬编码到调用方。

## 最小矩阵

`matrix.json` 含四份独占 collection 创建模板、八份索引模板、十个核心读取 case。固定同一批真实 CPU BGE 512 维向量、同一查询顺序、同一八围栏、K20、C64、FP32/RAM；同规模的 auto 与 indexed collection 必须由同一冻结语料生成。

| 每个规模 1k/10k | 构建参数 | 查询参数 | 用途 |
|---|---|---|---|
| exact oracle | auto collection | exact=true、quantization.ignore=true | 同过滤条件的 Recall@20 参考 |
| native auto | m16/ef_construct100、两阈值10000KB | 默认 params | 当前规划器对照 |
| indexed ef32 | m16/ef_construct100、full_scan10KB、indexing256KB | hnsw_ef32 | 较小搜索预算 |
| indexed ef64 | 同上，同一索引 | hnsw_ef64 | 中间预算 |
| indexed ef128 | 同上，同一索引 | hnsw_ef128 | 较高召回预算 |

单目标 segment 是微基准固定因子，不是默认生产优化结论；实际分段仍须核验。先按“同八围栏的大候选”“真实围栏选择率”“真实 M8 has_id 收窄”分别报告，避免把总库 10k、有效候选 20 的查询说成全库 10k 搜索。

建议先冻结准入标准：技术 Recall@K 相对 exact 至少 0.99、围栏越界 0、端到端不安全回放 0、业务正例正确命中不劣于冻结基准；分数和 margin 保持。原生 Recall@K 与最终缓存答案正确率是不同指标，不能互相替代。

每规模仅对质量合格的前两个候选试 K40，并重新生成 K40 exact oracle。随后 full pipeline 在 C64 下先固定 model pool=4、扫 rerank2/4/8，再固定选中的 rerank、扫 `max_concurrent_queries=4/8/16`，向量池不同时改。K 不应大于显式 ef；可在初筛时统一 ef128 比较 K20/40，避免把两项同时改变解释成纯 K 效果。最后仅保留两个候选，至少三次交错复核，报告 p95/p99、RPS、模型/向量准入等待、timeout/busy、正确 HIT/MISS、CPU/RSS。不枚举 54 个全组合。

`m=8/32`、`ef_construct=200` 是条件扩展：只有初筛的召回/资源目标未满足或有足够余量时才追加，避免无收益重建。

## 量化与磁盘

v1.15.1 支持 scalar INT8、quantile 0.5–1.0、`always_ram`；本轮可选固定 quantile0.99、rescore=true、oversampling2。rescore 用原向量重新计分，仍不能补回未选中的候选；oversampling 要单独记录。[v1.15.1 类型定义](https://github.com/qdrant/qdrant/blob/v1.15.1/lib/segment/src/types.rs)、[官方量化说明](https://qdrant.tech/documentation/manage-data/quantization/)

1k/10k 原向量仅约 2/20 MiB，因此优先测试 FP32/RAM；模型和 payload 内存可能占主要部分。只有测得内存压力时，才分别追加 `vectors.on_disk=true` 与 `hnsw_config.on_disk=true` 单因素实验，不能同时切换后声称某一个参数有效。INT8 与磁盘模式需要重新核对候选召回、最终门控和尾延迟，不预设更快。

构建、重建、上传及 optimizer 等待单独计时。查询窗口开始前应有 green/optimizer ok、点数和索引状态快照；测试时冻结写入，结束后复核同一 config 和点数。热身规则各组相同，冷/热结果分开，不强制清系统缓存。对外最多称“这套语料、规模、过滤条件、C64 与已测矩阵下的优胜候选”。

## 独立只读 helper

查询 JSONL 每行需要 `query_id`、真实 `vector[512]`、包含八项等值条件的原生 `filter`，可加 `expected_ids` 供业务 gold 命中统计。scope 的实际空字符串也必须保留等值条件，不能省略。helper 不生成假向量、不加载模型、不写 collection、不建索引；返回投影固定为八项围栏，不读取答案，因而只能作为原生 RPC 微基准。

默认命令仅离线校验并打印计划，**零 HTTP**：

```powershell
python microbench.py --queries queries.jsonl --collection rc_native_n1000_indexed --params '{"hnsw_ef":64}'
```

由 root 另行启动服务、上传冻结语料并明确开始后，可先生成 exact oracle，再实测；以下命令在本研究中没有执行：

```powershell
python microbench.py --run --queries queries.jsonl --collection rc_native_n1000_auto --oracle-out oracle_n1000_k20.jsonl --output evidence/oracle_n1000_k20
python microbench.py --run --queries queries.jsonl --collection rc_native_n1000_indexed --params '{"hnsw_ef":64}' --oracle oracle_n1000_k20.jsonl --concurrency 64 --requests 4096 --output evidence/n1000_ef64
```

复用每 worker 的 HTTP 连接，保留客户端 RPC 与服务端 `time` 两种耗时，输出平均/P50/P95/P99、RPS、原始并发、Recall@K、围栏违规及逐请求 CSV。exact oracle 的 vector/filter/K 哈希必须一致；point count 相同本身不证明两 collection 内容相同，仍需 root 的语料哈希绑定。`offline_selftest.py` 使用内存假 HTTP 连接验证流程，未对本机 Qdrant 发请求。

官方版本核查结果与源文件 SHA256：`api-1.15.1-fields.json`；纯计划生成器：`make_matrix.py`。生产源与历史压测证据未改。
