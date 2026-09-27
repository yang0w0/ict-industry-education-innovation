<!--
  本目录是「最终收口阶段」的交付文档与证据报告（入库副本）。
  为遵守仓库跨设备路径规范（AGENTS.md 铁律 7 / docs/governance/path-and-naming-standard.md），
  入库副本做了**声明式路径替换**；逐字原件保留在实验工作区（不在仓库内）。占位符含义：
      <WORKSPACE>  本机项目工作区根目录
      <HOME>       本机用户目录
      <MODELS>     GGUF 模型所在目录
      <ABS>        其它本机绝对路径前缀
  只替换路径前缀文本；**数字、结论、判据、代码行号一律未改**。
-->
# AUTHORISED-CHANGES —— 裁决授权的新增与修正（防夹带差集的第二张表）

> **用途**：防夹带差集的判据是 `actual == declared ∪ authorised`，未声明必须为 0。
> `declared` = 5 份补丁的 `git diff --git` 头解析出的文件集（49 个，见 `_logs/declared.json`）。
> `authorised` = 本表。合并的本质是**执行裁决**，而裁决必然带来补丁清单之外的新增与修正。
> 强行把它们塞进已声明文件只会污染文件或把授权改动藏起来——两者都比多一张表糟。
>
> **两条硬闸门（不得放宽）**
> 1. 凡**不在这两张表**里的任何变化 ⇒ **停手上报**。
> 2. 本表**每次追加都必须写清依据裁决**；无依据条目的行**视为违规**。
>
> **来源**：本表内容**从幂等脚本的执行记录反推**（`post_merge_fixes.py` C1/C2/C3、
> `a2_fixes.py` F1–F4、`ruling_b_fixes.py` B1–B4、§2 的新增测试；收尾阶段为
> `_b14\finish\f1_s8.py` … `f8_docs.py`），而不是手写。
>
> **本表的 SHA256 由脚本按落盘内容现算**（`f9_ledger.py`），因此不会像手写表格那样漂移。

| 文件 | SHA256 | 依据裁决 | 性质 |
|---|---|---|---|
| `internal/routing/control.go` | `6CCDCA2FBCC9366D31B5E17DCFEB2B6FA18B8BCA048752D8B220BC44F9F4E915` | 裁决 N1 + Kind 表（`baseline_age_ms` = kindFloat）：`ControlStateView` 四元组去重、`BaselineAgeMS` 取 float64、填值点加显式转换 | 授权修正 |
| `internal/routing/servicecurve.go` | `69565524248570E0A164AEC322D5ED679F353C1B3C53007B38C2D054F1A8BD64` | P0 裁决：`ServiceCurveSnapshot` 的 `serviceWin` **先判 nil 再用**（独立核验复现并隔离证明）；另含 B-b 的**注释同步**（声明唯一构造点在 M11，仅注释、零行为变化） | 授权修正 |
| `internal/routing/servicecurve_test.go` | `446B61E82D6883511F91313E24BE62DCF1B8CD620352C8A88CB4DE4876313939` | P0 裁决要求 3：新增 `TestServiceCurveSnapshotOnUntouchedScheduler` 回归测试；另含 B-b 的**注释同步**（仅注释） | 授权修正 |
| `internal/api/servicecurve_production_path_test.go` | `815DA3A78F6654CFD72EB5C43E3CD9B06D68B7794F14FF1F926570E5FF2D6D85` | §2 裁决（选项 A）+ 强制验证：**必须新增一条走生产路径的测试**，不得直接调 `ObserveDecode`，并做反向验证 | **授权新增** |
| `internal/api/server.go` | `0A332196D09204600725343355A110221CB5C0AAD9C25D4BF4A803ED496F0526` | A2 裁决（m11 `structToJSONMap` 骨架 + `cellAt`/`prefixJoint` 并入）+ 裁决 A（`PrefixHitTokens` 按**来源**拆成 `ServiceCellPrefixHitTokens` / `PrefixJointHitTokens`）+ 裁决 B（六处 `BaselineAgeMS` 全 float64）；**本轮追加**：§8-(b) 三键恒出现、裁决 1/1c/1d（`*_source` 三值 + `*_provenance`）、裁决 2/2b（`instances[].slots` 与 `signals` 三个条件键改指针、显式 `nil`、**不用 `omitempty`**）、D2 余项（`guard_state_source` 恒发）、D3（删除把 `signal_confidence` 拷进 `confidence` 的赋值）、B-b 注释同步 | 授权修正（该文件同时也在 declared 表内） |
| `internal/api/projection.go` | `2F1110B7AA8D7644C28B56653C48E5614721BF557D0C87B34037B0B8EB5F20DC` | §8-(b) 上级裁决：三键恒出现 + `*_source="unavailable"`；裁决 1/1b/1c/1d（`*_source` 语义三值、来源名移到 `*_provenance` 并加模块前缀、**格序继承** rank-min）；裁决 2/2b（同层真伪键、`null` 不用 `omitempty`）；D1/D2/D3（`baseline_age_ms` 输入集含 `inputControl`、`guard_state` 的 `normal` 零观测 ⇒ config、`confidence` 不可用 ⇒ `null` 且来源改名 `metrics_confidence_source`）；R1（撤回对 M7 透传键的**猜测别名**，既有键编码不得被顺手改掉）；B-b（唯一构造点归一、白名单每条带理由） | 授权修正 |
| `internal/api/projection_test.go` | `50C6746C2F59291647B017431604E87C054ADF991CB20A323CD0EE7DD9F49202` | §8-(b) 上级裁决：`required` 从 7 键扩到 **26 条（25 唯一键）** + 值/真伪一致性断言 + 修正名不副实的注释；裁决 1b：期望值改为**测试自己声明的冻结字面量**（rank 表、`frozenConditionalTriples`、别名表），**不引用实现的映射**；裁决 2：跨面一致性断言；裁决 1d：洗白原型常驻用例；R2/R3/R4 常驻判据；R1 的值层面证伪测试；B-b：两条正则加宽 + 白名单理由串；审计 F1/F1b/F6/F10 的注释与断言对齐 | 授权修正 |
| `internal/registry/workload.go` | `F9353649628AA694EEAA3B691784E6B209E0A51CEAC1FC0FDF9E9D3CEB61975F` | B-b 裁决（跨模块 M4 改动已授权）：`PureDecodeTPOTMS` 由"自己做除法"降级为**消费/访问器**，签名改为 `(pureTPOTMS float64, valid bool)`——否则全仓有两个分母形成点 | 授权修正 |
| `internal/registry/registry.go` | `35BA22F10FD2C2F84036999552B96B9FD6416CA582622B707CCE7455C2478178` | B-b 的**注释同步**：入库口径的说明由"`PureDecodeTPOTMS` 的输出"改为"M11 的 `DecodeObservation.TPOTPureMS`"（仅注释、零行为变化） | 授权修正 |
| `internal/routing/knee_admission_test.go` | `30D7D4B6992FDA2CA1D51188690627CE65D5A23BCD4A9B3AB379589468D62498` | C 裁决：6 条**恒真断言**（引用被测常量做期望值）改为**测试自己声明的冻结字面量**`wantKneeDefaultStreams=4` / `wantKneeStreamFloor=2`；接受判据 = 变异矩阵 6/6（M3/M4 由 NOT CAUGHT 翻 CAUGHT，M1/M2/M5/M6 保持 CAUGHT） | 授权修正 |
| `docs/interfaces/api.md` | `AEF46100B4C4002109746BB8F229DFDC92742607DEB1B60F1A38A56B0C120FF1` | §8-(b) 与裁决 1/1c/1d/2 的契约文本：三键恒出现、`*_source` 语义三值词汇、`*_provenance` 加模块前缀且**永远不得作为 Prometheus 标签**、**每个键的输入集 + 判定结果 + 理由**、R2/R3/R4 自洽收敛及其作用范围 | 授权修正 |
| `docs/interfaces/registry.md` | `07179058AACF7790EA20089E33159EF78280EA9A7981D9734DF9CD1E95AC33F2` | B-b 裁决：契约文本由"唯一实现是 `registry.PureDecodeTPOTMS`"改为"**唯一构造点是 M11 的 `DecodeObservation`；M4 只读消费**"，并补变更记录 | 授权修正 |
| `docs/interfaces/routing.md` | `75931B23524F0D54DEFA24CC9B3B9D5D080CF661A7075DECC6DB7184E2BF6ECC` | B-b 裁决：禁止事项 44 的契约文本同步（"唯一实现"→"唯一构造点"），并补变更记录 | 授权修正 |
| `cmd/gateway/main.go` | `BBC307EFF963B21B70DE17AAF160DE39454C4BA89021B977DFA500F45DC1CBCC` | **C 的 13 键接线已批准**：`cache.l3.stage1.*`(7) + `max_concurrent_queries` / `acquire_timeout_ms` / `min_stage2_budget_ms` / `fp_sample_capacity` + `cache.l3.breaker.*`(2) 此前 M0 解析、`Validate` 校验、example 文档齐全却**一个字段都没装配**（实测 13 键全部改成非默认值后生效值逐字节不变）；新增 `l3Stage1AndTuning` 并补 `cacheOpts.Semantic.Stage1` / `.Tuning`，`min_stage2_budget_ms` 未配置时显式取 `DefaultSemanticTuning()` 的默认值（M8 的 `< 0` 判据放过 0，不补则预算门永远关着）。**A 的服务曲线策略选择已批准**：新增策略常量 `RoutingStrategyServiceCurve`、`RoutingServiceCurveConf` + `RoutingConfig.ServiceCurve`、`applyServiceCurveConfig` 装配与 `service_curve` 启动日志字段；另加可观测性字段 `l3_admission`。before `FC106DBF3CB82FA0B0972D3B08B6ED3D0C8AAFB97CE8ACF1989C2A03C06CC84B`（40898 B，取自独立核验者 06:56 对 live 树的快照 `verify/R4_reach/repo_live/cmd/gateway/main.go`，与 `repo/` 下同名文件逐字节相同；本仓库无 VCS，故 before 为**派生值**而非我在改动时记录的）→ after 见表内 SHA | 授权修正（本轮接线；M12 装配层） |
| `cmd/gateway/wiring_test.go` | `10927C26A7D5CDA79495166C2750462C3E226C427EA4195A38E4375572BB81E4` | **C/A 的接线单测**（新增文件，before = 不存在）：13 键"配了就到达"与"没配就保持零值 / 指针为 nil"两端、`repeat_miss_ttl_ms` 的合法 0、`min_stage2_budget_ms` 未配置时等于文档声明的 20ms（**冻结字面量**，不引用实现常量，避免恒真断言）、M8 `Default*()` 与示例配置声明的字面量一致、`RoutingStrategyServiceCurve` 与 M7 `StrategyServiceCurve` 逐字相同、`RoutingServiceCurveTierNames` 与 M7 `OutputClass.String()` 一致、`applyServiceCurveConfig` 的三态（含三个指针键的显式 0）与逐字段到达 | **授权新增**（依据 A/C 批准） |
| `docs/interfaces/gateway.md` | `D20E06DF8047D0B1273B9432A1A9FC968F35B03AC3196FFC4EA671684DACD552` | **铁律 3 的契约同步**：`routing_strategy_mode` 字段表新增 `service_curve`、`cache_enabled` 新增 `l3_admission` 字段的语义与"只打印数值"的脱敏约定、变更记录新增本轮 C/A 接线的完整条目（含"未配置 `min_stage2_budget_ms` 的部署生效值由 `0s` 变为 `20ms`"这一唯一行为变化）。before `58DD3337E872EA41388AC803447AD206F920E322B897B05075A3E7588E548B42`（`MERGE-BASELINE.md` 记录的合并前指纹，本轮之前未被动过）→ after 见表内 SHA | 授权修正（依据 A/C 批准；M12 接口文档） |
| `internal/api/l3_deadline_test.go` | `4F47A3C7E6BBC86E8F1EA47DD1F8E42952CBD28811A16DEF090C0196F2C66412` | **T-2 裁决（上级第三轮）：作用域受限的 L3 deadline**。新增文件，为"L3 预算门的时间作用域"配三条判据：① 子上下文有 deadline 且锚在请求起点；② **主请求上下文没有 deadline**（防止修法退化成"给全请求装几十毫秒 deadline"，那会取消每一个正常请求）；③ 取消子上下文不向上传播（`Join`/选点/上游调用继续用父 ctx）。另加 `TestL3QueryBudgetComesFromAnExistingKey`（预算取**已有的** `cache.l3.query_budget_ms`，不新增键；未启用/未配置/为 0 ⇒ 不装 deadline）与 `TestL3BudgetGateArithmeticMatchesTheDocumentedConstruct`（把"什么构造才会触发"变成算术：触发条件等价于 `已消耗 > queryBudget − minStage2Budget`） | **授权新增**（依据 T-2 裁决） |

## 说明

- `internal/api/server.go` **同时**出现在 `declared`（4 条流声明）与 `authorised`（授权修正）——
  这不冲突：`declared ∪ authorised` 是并集，判据仍是"未声明 = 0"。
- 只有 `internal/api/servicecurve_production_path_test.go` 是**纯授权新增**（不在任何补丁的文件清单里）。
- 每个已落库的修正都有对应的幂等脚本步骤，可逐条追溯到执行记录（脚本会打印 before/after SHA）。
- **收尾阶段的脚本序列**（全部"先断言前后置条件、不满足则拒绝落盘"）：
  `f1_s8.py`（§8-(b)）→ `f3_frozen.py`（裁决 1/1c/1d/2/2b）→ `f4_tests.py`（测试侧冻结字面量）→
  `relax_guard.py --apply` + `f2_bb.py`（B-b）→ `f5_sources.py`（唯一计算点 `sourceRankOf` + D1/D2/D3）→
  `f6_r2close.py`（R2/R4 收口）→ `f7_r1d2.py`（R1 诊断与修复 + D2 余项）→ `f8_docs.py`（api.md 契约文本）。
- **未列入本表的改动 = 0**（见 `_b14\finish\out\f9_smuggle_union.txt`）。

