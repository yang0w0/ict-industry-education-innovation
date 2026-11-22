# 大库原生矩阵：已准备，尚未执行

`native_matrix.py` 是新增的参数化入口；已执行的 1k 脚本、原始结果和三轮结论保持原样。它默认仅打印离线计划，**必须显式 `--run` 才访问依赖**。等待 root 明确大库 ready 且主机空闲后再运行。

计划中的 10k 事实×3表达应核实为真实 30000 个 native points，不以“事实数×3”替代 exact count。复制采用256点分页、完整原生point JSONL留存及 SQLite ID/payload/float32位哈希，避免一次加载30000×512向量。新 target 必须不存在；已存在就失败留证，不覆盖。维护八项 keyword，等 green/optimizer ok/indexed count 确认后才计时。

参数示例中的 collection 名为占位，尚未确定，也没有执行：

```powershell
python native_matrix.py --source SOURCE_READY --target NEW_EXCLUSIVE_TARGET --output workspace/l3-retrieval-opt-20261111-01\qdrant-large --corpus CORPUS_DIRECTORY --bank-map TRAIN_BANK_MAP.jsonl --expected-points 30000
```

root 确认可执行时，在同一命令后增加 `--run`。source、target、output、corpus 均由命令传入；可调整依赖URL、query数、requests、concurrency及索引等待时间。默认源依赖为28333/28181，程序拒绝28090，也不启动/停止服务或修改生产源。

`--corpus` 目录只读取 `anchors.jsonl`、`train-queries.jsonl`。查询仅取 `split=calibration` 且 `expected_l3_hit=true` 的分族正例，默认64个不同intent；不读取 heldout。每个完整 native point 必须有精确的表达→intent 映射：

- anchors 原有 `prompt/intent_id` 会自动使用。
- 对新增表达，通过可重复的 `--bank-map` 传入训练bank的原始 `prompt/intent_id` JSONL。
- 或通过 `--point-intent-map` 提供权威 `point_id/intent_id` JSONL。

不根据答案相似或数字相同猜 intent。映射不全/有冲突就停止留证，防止将一个事实的另外两种合法表达误计为错误 gold。每查询的 expected IDs 包含同 intent 的全部原生表达；八项scope取真实点，跨scope歧义不猜。

为做真正的规模配对，可加 `--reuse-query-vectors`，指向1k冻结的 `queries.vectors.jsonl`。程序要求每个 query ID 和 prompt SHA 在新 corpus 的 calibration 正例中精确匹配，复用原真实向量，重新绑定新库的八scope与原生gold IDs。匹配失败则停止，不能说是同query规模比较。默认不传时，真实调用BGE重新嵌入本次分族校准例，报告只称新校准矩阵。

默认矩阵为：K20 exact C1 oracle + auto/ef32/64/128三轮交错，每case C64/4096；K40只追加auto/ef64单轮及新oracle。可用 `--skip-k40` 禁用额外筛选。每case保留独立 stdout/stderr/退出码、实际并发、RPC与服务端time、Recall@K、独立intent goldID、围栏及collection前后快照。复制/构图等待不计入查询窗口；失败保留且不覆盖旧attempt。

## 实际 Stage1 与 has_id 分布

原生 broad dense 计时不运行 M8 Stage1，也不接触源码/网关。因此不传 `--stage1-observations` 时，`stage1-context.json` 明确为 `UNKNOWN_NOT_CAPTURED`；collection总点数不当作Stage1候选数。

如 root 已在独立的校准窗口捕获实际数据，可传入**仅含本批选中 calibration query** 的 JSONL。每行必须有 `query_id`、`split:"calibration"`、与选中原问题一致的 `prompt_sha256`，并区分两种来源：

```json
{"query_id":"REAL_CALIBRATION_RECORD_ID","split":"calibration","prompt_sha256":"ACTUAL_PROMPT_SHA","kind":"gateway_stage1_trace","stage1_verdict":"candidates","stage1_candidate_count":17}
{"query_id":"REAL_CALIBRATION_RECORD_ID","split":"calibration","prompt_sha256":"ACTUAL_PROMPT_SHA","kind":"qdrant_search_request","collection":"ACTUAL_SOURCE_COLLECTION","request_body":{"filter":{"must":[{"has_id":["ACTUAL_ID_1","ACTUAL_ID_2"]}]}}}
```

以上只是格式示例，不是观测值。实际 request 捕获应保留完整 body/八围栏和原始来源文件；用于统计的是 top-level `filter.must` 中真实提交的唯一 `has_id` 条件。脚本分别报告：Stage1计划候选数、实际has_id原始/去重数量的 min/avg/P50/P95/P99/max、≤5/20/40条数、没有has_id的已观测search、缺失query覆盖、重复ID与不在native快照中的ID数量。

Stage1计划有候选不代表最终发出Qdrant请求；definite_miss可能根本没有dense RPC。has_id列表长度也只是提交的ID上限，八围栏可进一步过滤，不是HNSW访问节点/距离计算数量。分布只作上下文说明，不把broad dense耗时改名为“实际Stage1收窄后的耗时”。

1k三轮RPC/RPS差异约1%、范围重叠，未证明auto胜出；该结论继续保留。大库也只报告已测矩阵，不预设HNSW有利，不把原生ANN结果冒充最终L3质量。
