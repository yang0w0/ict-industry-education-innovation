# C32/C64 低间隔诊断候选

现有 per-request 访问日志在启用 phase 观测和双来源校验时，为完整走到重排判定的 `low_margin` 查找写入 `semantic_observation.margin_conflict`。查找沿用父本计算间隔时选出的首个非等价竞争者。来源扫描在响应结束、现有 phase 计时结束后执行，使用重排判定时的时间点核对列表记录。新增日志字段只有整数和布尔值。

- `ranked_count` 是实际参与间隔判定的重排列表长度。`top.rank` 与 `competitor.rank` 从 1 起算。缺少 `competitor` 时也没有 `pair`，该行单独计数。
- `origin_proof` 沿用父本来源证明检查。`same_context` 比对查询与记录的上下文证明。`current_list_proof` 还核对记录 ID、七项隔离范围和新鲜度。`absolute_pass`、`target_match`、`completed` 与 `answer_guard_pass` 保留各侧的单项证据。
- `list_support_rank` 大于零表示在同一重排列表中找到第二条符合本地条件的来源。第二条的记录 ID、请求、提示和完成 ID 均须独立，完成模型与解码文本须一致。零表示列表未提供这样的见证。该字段只证明列表支持，存储二次确认未执行。
- `pair.list_supported_sides` 按两边均获支持、仅一边、两边均无支持记录为 2、1、0。只有单方时可用各侧 `list_support_rank` 确定是哪一边。两侧 `completed` 均为真时才解释 `same_completed_text` 与 `same_completed_model`。文本相同的竞争者仍可能因完成模型或响应结构差异被父本视为非等价。

按请求去重并分别计数 C32/C64。正常判定的分母用 `semantic_reason=low_margin`，被上游选择放弃但实际查找返回该结果的行用 `request_execution_abandoned_lookup_reason=low_margin`，单独报告。每个分母都保留缺少观测、无竞争者与有竞争者的计数。缺少观测归入未知，来源支持率只在有成对证据的行上计算并同时给出全分母。真实冲突分布尚无测量。

在工作区根目录执行 `python -B candidate/margin-observer/build.py` 可离线复建。父本、候选、overlay、定向测试日志及源文件 SHA-256 见 `receipt.json`。构建及定向测试不启动网关或发送测试流量。
