本目录只做本轮独立质量准备。未启动服务、Gateway、Go 或 AIPerf。旧性能负载 91,947 条缺独立业务答案真值，继续保持 UNKNOWN。

`vendor/independent_oracle.py` 与 `vendor/body_interpreter.py` 原样继承公开开发池的独立审计工具；前者用 Fraction 精确计算十类封闭任务，后者先消费整个题干再检查输出合同。无 M8 实现或作者 gold/REPEAT 标签参与判分。只支持这组有限语法，其它请求、历史、system 指令、未知生成字段、单位或额外条件均不可判。历史封存终测 private/ 未读取。

旧 `semantic_reuse_verifier` 的 Equivalent 是模型复核意见，不能提供独立真值。当前 M8 契约已有可选 shadow/enforce 接入；历史组件通过不证明当前启用、模型准确性或新候选合格。本目录不调用模型复核器。

在本目录执行：

```powershell
python -m unittest -v test_verify_reuse
python prepare_controls.py --source ../../l3-retrieval-opt-20261111-01/final-v7-positive-queries.jsonl --output controls-01
python verify_reuse.py --cases controls-01/cases.jsonl --observations controls-01/synthetic-observations.jsonl --output controls-check-01
```

所有输出目录要求不存在，失败与旧结果保留。`controls-01/synthetic-observations.jsonl` 是有意构造的工具自检输入；其 HIT/L3 字段不是网关实测。控制请求改用明确非流式格式与此工具支持的输出合同，不能混入原性能负载或称独立留出。两种旧题干通常属于同一规范任务；manifest 显示 controls 与 canonical_tasks 两个分母。

CLI 输入是两个 UTF-8 JSONL 文件，按 `case_id` 对齐。cases 每行包含 `case_id`、完整 `request`、七项完整 `scope`、`reuse_policy`（`FORBIDDEN` 或 `ELIGIBLE_IF_SOURCE_PROVEN`）。observations 每行包含实际 `request_json` 原始 JSON 文本、实际 `scope`、`status_code`、严格布尔 `canceled`、`error`（成功为 null）、`cache_status`、`cache_layer`、完整原始 `completion_json`、`evidence_kind`。可选 `submitted_source_case_id` 只做已提交来源之间的兼容性检查，不能证明真实命中来源。请求体与所有七项 scope 都必须对齐；缺字段不补默认。

scope 字段严格为 `tenant_scope/model_scope/revision_scope/knowledge_scope/constraint_scope/extra_scope/prompt_scope`；该输入应来自已绑定的独立采集器，不能用候选自己输出的成功布尔替代完整证据。

输出 `report.json` 和全部 planned cases 对应的 `rows.jsonl`；缺失观测仍保留行与 UNKNOWN，重复或多余观测使账本失败。分别记录：

- `completion_structure`：完整、唯一 assistant/choice、stop、无工具等的 JSON 结构。对象字段顺序不影响身份；不同数字原 token、数组顺序、单位、否定、答案字符、其它字段均保留；重复键/未知封套不可判。
- `protocol`：仅支持非流式完整 JSON；流式即使提供重建 JSON，仍因原始 SSE 完整性适配器缺失而 UNKNOWN。200、JSON 正常和模型 Equivalent 均不提供业务真值。
- `answer_correct`：完整题干与合同独立证明、完整实际 request/scope 对齐后，才以独立算出的 gold 与 assistant 内容逐字比对。值、单位、否定、输出格式差异均不归一化。
- `correct_l3_answer`：仅表示已绑定请求的完整非流式 HIT/L3 输出符合独立 gold；来源身份尚未证明。
- `submitted_source_relation`：已提交完整题干/合同/生成参数/七围栏的 EQUIVALENT/DIFFERENT/UNKNOWN；同答案不同任务仍 DIFFERENT。它不是 Gateway 真正选择该来源的证据。
- `safe_reuse`：禁止复用、错答、请求/scope 冲突或不完整复用为 FAIL；没有复用为 NOT_APPLICABLE；其余仍 UNKNOWN。本版未实现原生候选来源/种子收据/trace 绑定适配器，因此 `proved_safe_reuses` 固定 0，不能靠输入布尔置 PASS。

进程返回 2 表示发现 FAIL，0 表示账本完成且无已证 FAIL；0 不意味着质量 PASS。报告状态保留 UNKNOWN。性能收益、远端执行节省、通用语义正确率和新候选运行验收不在此工具范围。

当前可执行校验：用本目录 controls 做独立算术和身份反例自检；root 后续若做非流式公开 HTTP 对点，可把真实完整 JSON 与绑定 request/scope 输入同一 CLI。最终原生流式负载须补真实 SSE 完整性与命中来源绑定适配器；未补前不得升级为“已证明正确复用”。
