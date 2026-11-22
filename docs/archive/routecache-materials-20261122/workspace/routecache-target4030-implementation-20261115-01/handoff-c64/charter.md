# C64任务宪章

最终目标：同一完整候选版本，在64并发相对同环境同负载固定基线，TTFT P99降低≥40%、全请求平均TPOT降低≥30%；通过约定质量检查后整条任务才能完成。3小时仅checkpoint。

## 原人类授权

```json
{
  "path": "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\AUTHORIZATION.json",
  "file_sha256": "413d8dc948b0d8ced62249518ec34cea9294fbee85a814e37635d508cab7880f",
  "authorization_text_sha256": "3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89",
  "host": "local",
  "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
  "turn_id": "01a1dec5-371a-74b2-9e4b-09b05adef87b",
  "message_id": "01a1df47-7920-7df3-895b-82badbd02ea0",
  "item_index_at_capture": 589,
  "role": "human_user",
  "read_tool": "mcp__codex_app__read_thread",
  "original_message_file": "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\authorization-original-message.txt",
  "original_message_sha256": "b160de360e4389a1fe6a24d967e9d6dbe0cd5e9096dbcf90ffc982174b1edc60",
  "full_instruction_file": "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\authorization-full-instruction.txt",
  "full_instruction_file_sha256": "3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89"
}
```

后继必须用原聊天/turn/message核验human原文和文本SHA，先检查后续停止/变更指令；文件副本不是对后续新指令的替代。

## 固定基线与测量

A必须沿用既有baseline.exe的四Mock后端RR直连代理，不能用gateway cacheOFF替代。
```json
{
  "binary": "workspace/routecache-full-vs-baseline-20261115-01\\bin\\baseline.exe",
  "sha256": "c6f3db00630f6c2992e6df5453d8119ce1157e5c493c5338e2d731ee18359e00",
  "implementation": "existing four-backend RR direct proxy",
  "source": "workspace/routecache-stage-delivery-20261106\\ch15-main\\tools\\baseline\\main.go",
  "source_sha256": "18634895f8bb11a52c6736ea5552896fdcf8bd9a15a051464f2042b776e9ef35",
  "source_binding_manifest": "workspace/routecache-full-vs-baseline-20261115-01\\manifest.json",
  "source_binding_manifest_sha256": "a21b30642f2ae4e5c8fc387f313ba01423f91023ede4f8ad7fb9bd760ff6baf0",
  "concurrency": 64,
  "measurement": "NOT_MEASURED",
  "p99_ms": "NOT_MEASURED",
  "tpot_all": "NOT_MEASURED",
  "tpot_origin": "NOT_MEASURED",
  "substitute_gateway_cache_off_allowed": false
}
```

C64基线必须新实测，绝不从C32/C128插值。保持两快两慢、完整输入/输出工作量、预热排除、60秒dispatch与既有TPOT口径。P99/P95/P55由原始成功请求nearest-rank重算，不平均窗口分位数；TPOT含回放零值，同时报回源均值和RPS。

最终至少预声明8对同批A/B窗口（顺序受控、全保留）；窗口是重复单位。使用95%窗口配对百分比改善Student-t区间、df=pair_count-1，在看结果前冻结具体实现、执行顺序和停止判据；不能把请求当重复。合并成绩须同时达40/30，且两项配对CI下界达到目标；区间跨目标不算稳定，不选择有利窗口。累计收益仅从可比基线与当前数据重算，百分比禁止相加，跨批次只能描述。

## 质量和边界

保持0.92/0.08及完整请求约束。不删Mock节点标记、回显原题等内容合并不同答案，不修改冻结输出/labels/分母，不补expected_answer_id追认正确命中。修改缓存接受逻辑必须有独立正负样本。Mock性能、配置事实答案质量、缓存匹配正确性、真实模型性能分别验收。已测5289 REPEAT/290 HIT-L3事实质量FAIL，不是错配率；缓存来源匹配仍UNKNOWN。

## 自动唯一后继及双向接管

每轮须含实质实现/实验/排除方案的验证。封存所有历史后，当前唯一owner查询正确本地项目/源码并只create_thread一次；异步结果未知时不能重试create。初始消息含本原授权全文、绝对交接路径、SHA、全部历史摘要和下一轮具体任务。

后继先核原human授权、STATE/HISTORY哈希、代码和运行状态，写ACK；前任核对唯一真实successor及ACK后写反向确认并原子移交owner，前任停止写代码/发压，然后可结束，无需等后继整轮。禁止双owner、并行发压、新worktree、切branch或换模型；原chat不归档/删除。元数据/创建操作由root执行，脚本不创建聊天。

工具或权限阻断保存交接包并报告BLOCKED，不能伪称已交接或任务完成。用户后续停止/变更优先，不得换chat绕平台预算/权限。最终正式验收通过才停止创建后继。

## 新目标修订记录

```json
{
  "schema": "routecache-final-target-revision-c64-v1",
  "revision_id": "C64-40-30-v1",
  "created_at": "2026-11-15T21:11:04.191667+08:00",
  "status": "ACTIVE_NOT_ACCEPTED",
  "supersedes_final_concurrency_targets": [
    32,
    128
  ],
  "retains_historical_contracts": [
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\contract-freeze-v1.json",
      "sha256": "896e5637c75e6926cb38a0837a51e92f60a4d647c02c6932c1d3c53d4bb43db2"
    },
    {
      "path": "workspace/routecache-target4030-implementation-20261115-01\\contract-freeze-v2.json",
      "sha256": "e19a681cae185f8071c7210ce8aae6adf903f53abbc7bd9c85fbce4da2a8d851"
    }
  ],
  "authorization": {
    "path": "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\AUTHORIZATION.json",
    "file_sha256": "413d8dc948b0d8ced62249518ec34cea9294fbee85a814e37635d508cab7880f",
    "host": "local",
    "thread_id": "01a1da91-1b19-72e3-980a-f0eefb45cf11",
    "turn_id": "01a1dec5-371a-74b2-9e4b-09b05adef87b",
    "message_id": "01a1df47-7920-7df3-895b-82badbd02ea0",
    "item_index_at_capture": 589,
    "exact_message_sha256": "b160de360e4389a1fe6a24d967e9d6dbe0cd5e9096dbcf90ffc982174b1edc60",
    "authorization_text_sha256": "3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89"
  },
  "goal": {
    "concurrency": 64,
    "ttft_p99_reduction_min_percent": 40,
    "mean_tpot_reduction_min_percent": 30,
    "candidate_ttft_p99_max_ratio": 0.6,
    "candidate_mean_tpot_max_ratio": 0.7,
    "same_complete_candidate_required": true
  },
  "baseline": {
    "definition": "Existing four-backend direct round-robin proxy; cache-disabled gateway with other modules enabled is forbidden as replacement",
    "executable": "workspace/routecache-full-vs-baseline-20261115-01\\bin\\baseline.exe",
    "sha256": "c6f3db00630f6c2992e6df5453d8119ce1157e5c493c5338e2d731ee18359e00",
    "source": "workspace/routecache-stage-delivery-20261106\\ch15-main\\tools\\baseline\\main.go",
    "source_sha256": "18634895f8bb11a52c6736ea5552896fdcf8bd9a15a051464f2042b776e9ef35",
    "source_binding_manifest": "workspace/routecache-full-vs-baseline-20261115-01\\manifest.json",
    "source_binding_manifest_sha256": "a21b30642f2ae4e5c8fc387f313ba01423f91023ede4f8ad7fb9bd760ff6baf0",
    "c64_measurement_status": "NOT_MEASURED",
    "metrics": null,
    "interpolation_from_c32_c128_allowed": false
  },
  "initial_candidate": {
    "executable": "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe",
    "sha256": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
    "source_seal": "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\receipt.json",
    "source_seal_sha256": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
    "scope": "Current engineered candidate, not C64-qualified or claimed deployed",
    "coalesce_profiles": false,
    "canonical_rerank_order": false,
    "runtime_anchor_threads": 16,
    "runtime_anchor_slots": 16,
    "anchor_is_proven_optimum": false
  },
  "retained_workload": {
    "inputs": "workspace/routecache-full-vs-baseline-20261115-01\\inputs.jsonl",
    "inputs_sha256": "529a6e5ee9ad83886698c887e3a872b29c0c065d32d0dd97017002686e3d8e7d",
    "labels": "workspace/routecache-full-vs-baseline-20261115-01\\labels.jsonl",
    "labels_sha256": "1e091a82a39ed3baf5e11b29d215db40c10d7bc6537353dab4fd2023d93a6a08",
    "primes": "workspace/routecache-full-vs-baseline-20261115-01\\primes.json",
    "prime_sha256": "6b73fcef1fba7ae12bc3ef8ab4bb7d43cf23bda08ef76a6931e4fb6c37fd0b6b",
    "mock": {
      "fast_nodes": 2,
      "slow_nodes": 2,
      "fast_base_ms": 120,
      "slow_base_ms": 260,
      "fast_tpot_ms": 8,
      "slow_tpot_ms": 14,
      "queue_threshold": 16,
      "queue_slope_ms": 40,
      "max_queue_delay_ms": 1500,
      "max_inflight": 200,
      "prefix_cache_capacity": 0,
      "deterministic_request_seed": true,
      "model_name": "Qwen3.8-27B",
      "tokens_min": 128,
      "tokens_max": 128,
      "rng_seeds": [
        20261114,
        20261115,
        20261116,
        20261117
      ],
      "ports": [
        19401,
        19402,
        19403,
        19404
      ],
      "stage_timing_header": false
    },
    "semantic_repeat_fraction": 0.5,
    "new_fraction": 0.5,
    "output_work_units": 128,
    "dispatch_seconds": 60,
    "grace_seconds": 120,
    "prime_requests_excluded": 4,
    "aiperf_version": "0.13.0"
  },
  "metrics": {
    "ttft_percentile": "Pooled raw successful requests, exact nearest rank; do not average window P99",
    "tpot": "Mean per-request ms/mock-output-work-unit including cache replay zero values; separately report origin-only TPOT",
    "rps": "Retain native per-window RPS; pooled sum native N / sum native benchmark duration",
    "increment": "Same-batch comparison against previous adopted complete candidate; otherwise NOT_MEASURED",
    "cumulative": "Recompute against comparable fixed C64 initial baseline version; never sum percentage improvements",
    "historical_best": "Separate metric best and version identity; cross-batch differences descriptive only"
  },
  "final_acceptance": {
    "minimum_predeclared_pairs": 8,
    "same_batch_baseline_rerun": true,
    "fixed_baseline_code_config_protocol": true,
    "experimental_unit": "Adjacent baseline/candidate window pair",
    "execution_order": "Predeclare controlled balanced order before execution",
    "confidence_level": 0.95,
    "interval_method": "Paired window percentage-gain Student-t interval, df=pair_count-1; freeze exact implementation and order before formal run",
    "stable_requirement": "Both pooled goals and paired confidence lower bounds reach the goal thresholds, in the same complete candidate, with agreed quality checks passing",
    "adaptive_stopping_or_favorable_window_selection_allowed": false,
    "status": "NOT_MEASURED"
  },
  "quality": {
    "threshold": 0.92,
    "margin": 0.08,
    "complete_request_constraints": "preserved",
    "new_reuse_allowed": 0,
    "http_sse_errors_allowed": 0,
    "cache_acceptance_changes_require_independent_positive_negative_tests": true,
    "fixed_mock_performance": "Separate conclusion, original frozen outputs/labels/denominators immutable",
    "config_fact_answers": "Known facts proven from config; 5289 REPEAT and 290 HIT/L3 current answers FAIL_FACTUAL_ANSWER_QUALITY, not a cache mismatch rate",
    "cache_matching_correctness": "Report separately; no promotion from facts hashes or Mock hit counts",
    "real_model_performance": "NOT_RUN; cannot be inferred from Mock",
    "no_silent_relaxation_of_previously_agreed_quality_checks": true
  },
  "workflow": {
    "checkpoint_hours": 3,
    "checkpoint_is_termination": false,
    "one_runtime_owner_only": true,
    "round_completion_requires_substantive_work": true,
    "automatic_unique_successor_after_sealed_round": true,
    "bidirectional_takeover_confirmation": true,
    "stop_creating_successors_only_after_final_acceptance_or_later_user_stop": true,
    "user_stop_or_change_overrides": true,
    "platform_budget_and_permission_limits_apply": true,
    "chat_handoff_must_not_reset_or_evade_limits": true
  },
  "unmeasured_c64_absolute_thresholds": {
    "ttft_p99_ms": "NOT_MEASURED",
    "mean_tpot_ms": "NOT_MEASURED"
  }
}
```

## 原始授权全文

请根据当前实际进度接续任务，建立逐轮自动交接机制。

我最新确认的最终目标是：
在 64 并发下，整体网关相对同环境、同负载的固定基线：
- TTFT P99 降低至少 40%；
- 平均 TPOT 降低至少 30%。

这是对旧 32/128 并发最终目标的更新。
3 小时只是进度检查点，不是停止条件。
只有最终验收通过，整条优化任务才能标记完成。

我明确授权你及本任务链的后继聊天：
完成一轮后自动创建一个后继聊天，发送本项目交接内容并继续执行；前后继可以交换接管确认。保留本条原始用户授权的聊天和消息位置，供后继核验。
同一时间只允许一个运行负责人，不另起并行压测任务。
用户后续停止或变更指令优先；不得通过换聊天绕过平台预算或权限限制。

一、先接续当前成果，不从零重做

当前执行聊天：
按模块分析压测影响
thread_id：01a1da91-1b19-72e3-980a-f0eefb45cf11

源码目录：
workspace/routecache-stage-delivery-20261106\ch15-main

本轮实现与证据：
workspace/routecache-target4030-implementation-20261115-01

实际压测短路径根目录：
workspace/rc4030-perf

历史完整报告：
workspace/routecache-rigorous-vector16-20261115-01

接管时重新核对以下状态，因为原聊天可能仍在推进：

1. 本轮源码已有未提交修改，已经保存原始 WIP 和候选封存记录。
   不 reset、clean、覆盖或退回旧提交。
   source-seal/receipt.json 是候选来源依据，不能仅凭 git HEAD 判断版本。

2. 已封存候选：
   bin/gateway.exe
   SHA-256：
   3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad
   若当前哈希变化，追查新构建及对应源码，不能继续沿用旧成绩。

3. 已完成：
   cache02：16 窗、20935 请求；
   cpu01：6 窗、7967 请求；
   slots01：6 窗、7993 请求；
   diag01：2 窗、2623 请求。

4. cache02 的缓存关闭→开启结果：
   C32 ISO_CACHE：
   P99 441.7293→454.1310ms；
   TPOT 13.6777→13.0533。
   C128 FULL_CACHE：
   P99 1571.3888→1597.1955ms；
   TPOT 30.1021→29.6487。
   两场景均未证明整体稳定收益。
   这些是缓存开关对照，不是直连基线→全开网关成绩。

5. cpu01、slots01 没有证明稳定胜者。
   16线程/16槽只是保留的实验锚点，不是最优配置。

6. 新开关已经实现：
   cache.l3.coalesce_profiles
   cache.l3.canonical_rerank_order
   上述四阶段窗口中两个开关均为 false。
   已实现、静态检查通过，不等于开启后的性能收益已经验证。

7. affinity01、affinity02 均未完成完整对照。
   保留各自成功和失败窗口，不能跨两次尝试拼成配对。
   以实际 runtime-ended/runtime-failure 为准，不能拿较早的
   PASS_PREPARED_NOT_STARTED 收据冒充运行成功。
   不把修复 CPU 绑核工具变成推进 C64 的无限前置任务。

8. 候选诊断已观察到不同答案身份和不同模型文档。
   不能继续把所有 low_margin 简化成“相同答案副本竞争”。

9. config-fact-audit/facts-returns-01 已明确：
   5289 条 REPEAT 实际返回，包括 290 次 HIT/L3，
   均为模拟文案，事实答案质量检查不通过。
   这是该样本的事实正确性失败，不是缓存错配率。
   不再笼统写成“尚未检查”，也不能补 expected_answer_id 后追认正确命中。

10. 当前这组实验尚未建立 C64 基线。
    旧 C32/C128 数据保留为历史和诊断依据，不计入 C64 累计提升。

二、当前聊天先完成这一轮收口

先检查运行负责人、当前进程和最新文件：
- 若已有测试正在运行，由原负责人完成或按既定安全边界收尾。
- 不因交接重复发压，也不终止其他任务的进程。
- 汇总本轮各实现项、测试、失败、开关状态和未验证内容。
- 核对候选源码、补丁、二进制、配置和证据的对应关系。
- 将最新 C64 目标写成新的目标修订记录，保留旧目标文件原样。
- 不再为了满足旧的两档并发目标继续扩大筛选。
  必要回归仍保留，但不能把旧目标当作 C64 的完成条件。

完成封存后，创建唯一的 C64 后继聊天。
不要要求用户重新复制已有报告或重新提供已落盘事实。

三、建立唯一累计交接台账

在本轮实现目录下维护：
handoff-c64/CHARTER.md
handoff-c64/STATE.json
handoff-c64/HISTORY.jsonl
handoff-c64/HISTORY.md
handoff-c64/BEST.md
handoff-c64/rounds/C64-R001/……

CHARTER：
保存原始授权来源、C64目标、基线定义、指标口径、
安全约束和预先规定的验收方法。

STATE：
保存当前轮次、负责人聊天、源码状态、采用版本、
累计耗时、下一步、阻塞及任务状态。

HISTORY：
先导入已有历史阶段，再逐轮追加。
保留原 campaign 名称，不伪称历史阶段原本就是独立聊天轮次。
失败、无改善、回退和未测都必须保留。
更正通过追加记录完成，不删除旧的不利结果。

BEST：
记录当前真正采用的完整版本、仍生效的历史改动、
已撤销或覆盖的改动，以及两项目标的剩余差距。
单独列出 P99 最佳和 TPOT 最佳是否来自同一版本。
不能拼接两个版本的最佳成绩宣布达标。

每轮至少记录：
轮次、聊天、起止时间、耗时、起点版本、候选版本、
改动、对照、输入/配置/二进制哈希、请求数、
P99/P95、全请求TPOT、回源TPOT、RPS、
命中分母、NEW误复用、错误数、正确性状态、
重复窗口数、置信区间、采用结论及证据路径。

分别记录：
A. 本轮增量：相对上一采用版本。
B. 累计收益：相对固定的 C64 初始基线版本。
C. 相对历史最佳的变化。

禁止相加各轮提升百分比。
累计提升必须从可比的基线和当前版本数据重算。
未测比较写 NOT_MEASURED。
跨批次历史比较只能作描述，不能冒充同批配对证据。
HISTORY.md 必须保留全部轮次摘要，而非只留最近几轮。

四、C64 后继第一轮具体做什么

1. 核对交接和当前运行环境，确认独占执行权。

2. 复用现有压测资产，适配出新的 C64 协议版本。
   不覆盖已经封存的脚本、manifest、输入或旧实验目录。
   运行目录继续用短路径，例如：
   workspace/rc4030-perf\c64-r001
   不把 Qdrant 运行目录移到深层交接目录，避免重蹈路径问题。

3. 实测 C64 两个起始对象：
   A：既有四后端轮询直连基线；
   B：当前封存网关候选，明确记录两个新开关状态。
   不把“缓存关闭但其他模块开启的网关”替换成直连基线。
   固定两快两慢、输入、输出工作量、预热排除及计时口径。
   不由 C32/C128 插值生成 C64 基线。

4. 得到 C64 当前差距后，选择一个最有证据的变量验证。
   两个新增开关尚无开启收益证据，可分别做 OFF/ON 对照；
   不同时打开再声称每项都有效。
   是否调整路由、线程或槽位，由 C64 实测决定，
   不能直接继承 C32/C128 的单窗口排名。

5. 保持 0.92/0.08 安全门槛和完整请求约束。
   不删除 Mock 节点标记、回显原题等内容来人为合并不同答案。
   业务正确性验证与固定 Mock 性能测试分别保存；
   修改缓存接受逻辑时，必须补充对应独立正负样本验证。
   不通过修改已冻结输出、标签或分母制造性能提升。

五、每轮结束后自动交接

一轮必须包含实质性的实现、实验或能够排除某个方案的验证。
仅写计划、重复旧结论，不算完成一轮。

每轮封存后：
1. 更新全部累计台账。
2. 生成本轮 handoff.md，写明：
   原授权来源、最终目标、全部历史摘要、本轮增量、
   当前采用版本、恢复方法、已知失败、未验证假设、
   下一轮具体任务、验收方法和证据哈希。
3. 使用当前可用的聊天管理工具查询项目并 create_thread。
   只创建一个后继，沿用正确的本地项目和核实后的源码目录。
   不擅自切换分支、新建 worktree 或改变模型设置。
4. 初始消息必须带本指令、交接文件绝对路径、关键哈希、
   累计历史摘要及下一步，不能只写“接着做”。
5. 创建异步返回时核实真实聊天标识；结果未明确不得重复创建。
6. 后继先核验台账、代码和运行状态，写接管回执后取得执行权。
7. 前任确认接管成功即可结束本聊天；不必等待后继整轮结束。
   前任停止代码修改和发压，后继继续同一协议。

若工具或权限阻止交接，保存完整交接包并报告 BLOCKED。
不能伪称已交接，也不能把受阻写成目标完成。

六、最终验收和结束条件

最终目标仅针对 C64：
P99降低≥40%，平均TPOT降低≥30%。

改善率 =（对照－候选）/对照×100%。

固定基线的代码、配置和实验协议，正式验收在同批环境中重跑。
最终候选至少完成预先声明的8对基线/候选窗口，
控制执行顺序，保留全部结果。
P99从原始请求重算，不能平均窗口P99；
配对统计以窗口为重复单位，不能把请求当成独立重复实验。

同一完整版本必须同时满足两项目标，
并通过已约定的质量检查。
置信区间仍跨目标门槛时，不称“稳定达到”，继续推进。
不得边看结果边改变停止判据或只保留有利窗口。

全请求TPOT包含缓存回放零值时必须明确标注，
同时报告回源TPOT。
Mock性能、配置事实正确性、缓存匹配正确性和真实模型性能
分别给出结论，不能互相替代。

未达标：
结算本轮，保留结果，有依据地推进下一轮并自动交接。
当前聊天结束不等于整条任务结束。

通过：
交付C64基线与最终成绩、全部轮次累计表、
当前采用代码及恢复方法、验收证据和未覆盖边界，
然后停止创建后继聊天。

现在先收口并封存已经完成的这一轮，
将最新C64目标及全部历史交给唯一的下一轮执行聊天。
