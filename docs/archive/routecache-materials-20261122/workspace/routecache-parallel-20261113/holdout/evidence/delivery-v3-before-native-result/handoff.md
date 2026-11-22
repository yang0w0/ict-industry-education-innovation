# 独立泛化留出交接

Goal 登记仍为 blocked，原生分支等待明确 holdout-native-v1 窗口回执；未完成、未取消。之后收到明确离线续工指令，已完成方法附录及最终候选盲集封存，见下节。原三轮阻塞记录保留，不沿用该计数判定本轮无进展。冻结v7源码短测效用门FAIL；原生批次已准备。主线和原库未修改。

阻塞复核：最新 parallel-window-queue-v9.json 为组合E2E后运行旧v7原生诊断，排期或RELEASED均不授权启动；尚无本线原生GRANTED回执。实际回源仍NOT_RUN，不能据源码短测关闭目标。Goal工具无active恢复接口，勿另建Goal或在原生证据缺失时标记complete。

## 新增离线交付

public/SOURCE-GATE-METHOD.md / SOURCE-GATE-METHOD-VERIFIED.json 绑定实际执行的适配器、原封存源码和参数，明确固定3维向量、固定rerank、每请求单种子新实例及直接LookupSemantic路径。准入通过不等于实际入队、Put或索引就绪；未观察环节为UNKNOWN。

public/SOURCE-GATE-METHOD-EXACT-CONTROL.md / .json 复核每臂60条精确对照：G0为accepted 6、missing_slot 54；guard为accepted 6、missing_slot 6、no_fence_entries 48。无缺行、重复或未知最终原因；没有逐题task_relation轨迹，不能把missing_slot全归因于问号。附录不改旧封印，不含题目/GT/模板或逐题身份。

terminal-blind-v1/ 已独立预封存：80规范原题组件、80种子、792查询、十算子；872条映射实际为86结构模板族、608角色保留规范任务，答案冲突及跨开发分区模板冲突均0。独立算式、完整答案渲染、80取消GT和全部封印/结构映射离线验证PASS；记录 evidence/terminal-blind-v1-full-validation.json。隔离仅覆盖登记语料与旧v1/v2/v3，不声称覆盖未登记数据。候选执行0，未建立OPEN。

新集父封印 terminal-blind-v1/public/SEAL.json SHA `3f830d37cdae3b1c6e393568db17f6dfc5f1f1d1f7a9c8ba6307b72840f8d685`；结构映射与附注总封印 public/FINAL-SEAL.json SHA `65a033bdffd18029ba314ff7805b5ceaa382841466f203663eb6f7ca694fe84f`。OPENING-NOTE区分模板谱系标签与实际结构模板；PROVENANCE-NOTE澄清继承函数曾计算后丢弃旧提示词，新请求未使用它。父封印、输入和GT未改写。

开发方仅接收新集public计数/合同/SHA，不读private、生成器或验证源码。仅最终冻结候选可在完整来源/二进制/配置/依赖/计划/独占窗口/OPEN绑定及新增开发语料指纹检查齐备后开考；不可预跑、调参或按命中重抽。holdout-native-v1仍只用于旧v7/旧v3，绝不打开新集。新集正确命中/误复用/实际回源均NOT_RUN。

公开结果以 public/SOURCE-RESULT-SUMMARY.md / .json 为准：两臂各576请求，非精确正确L3均0/180，只有精确重复各6/60命中；无误答案/禁止复用，各570保守判决。实测安全回源为 NOT_RUN。guard 按独立种子去重允许12/60、拒绝48/60个合法种子。不能以零误复用把本轮判为泛化通过。

## 封存与来源

- 当前输入版本 v3：60 个全新规范原题组件、60 个私有种子、576 个查询；十个语义族、十类变换。逐类分母在 public/STATISTICS.json。
- 已按原审计身份复算并核对 996 组中的 377 个跨侧组、762 条记录及逐族分布；审计原件不改写，不重跑旧服务审计。旧集合仅作为已暴露开发数据。
- 继承 fresh-v7/generator.py 的八个纯函数，经 AST 提取，不导入旧驱动，不触发旧数据生成/测试。来源 SHA、独立审查回执副本在 private/inherited/PROVENANCE.json。576 条非取消 GT 已用独立算式复算，60 条取消题为固定指令回应。
- 输入/GT/完整规范身份/请求身份/作用域/模板族/组件映射及继承工具在 public/SEAL.json 绑定；评测器和控制契约在 public/EVALUATOR-SEAL.json 绑定。
- 已登记 20 个旧数据文件的 SHA，检查规范原题与数值抽象模板、请求身份均不与它们重合；只对登记范围作此声明。十个算子继承旧工具，不声称未见任务领域或任意自然语言证明。
- v1/v2 在任何候选运行前被 v3 取代：新增 36 条物理单位缩放负例，并将规则/目标/作用域加入规范身份。v3 独立编写新题干，避免只改旧模板前缀。原封存全部文件在 evidence/seal-v1/ 与 evidence/seal-v2/，已逐 SHA 校验；不是依据终测结果换题。
- 首次准备中遇到旧硬负例改变输入 schema 的 KeyError，未运行服务/模型；失败记录在 evidence/generation-failed-01/。修正后保留完整旧任务身份而不假设其使用基础算子 schema。

## 隔离与候选

开发线仅接收 public/STATISTICS.json、public/SEAL.json、public/EVALUATOR-SEAL.json、public/CONTRACT.md。不得读取 private/、生成器、题目、GT、映射、逐题错误或来源 oracle 做开发。共享文件系统是流程隔离；未声称密钥隔离或开发方无法自行打开文件。

每个原题种子与全部变换处于同一个 evaluator_holdout 组件；没有开发侧题目。最终原生两臂各用空库学习相同私有种子，排空后重启 read_only=true，查询回源不能污染后续命中。

已运行工程接口候选 functional4-G0 / functional4-v7-guard：同一 v7 封存源码 ZIP SHA `3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3`，所属生产 gateway SHA `a5fe0bc09ae6a2456d6fb9dba8425e332b7c4288ae23e7ad925d154e80c5673b`。生产 829 文件副本逐字节复验，仅追加评测测试文件。配置 builder、完整测试参数及源码/二进制 SHA 分别绑定于 candidates/*/BINDING.json；此前未执行查询的接口绑定亦保留。

实际成功批次 runs/source-gate-02c，两臂均 Go test exit0，独立逐行复算见 summarize_source.py。输入 seal SHA `156a35830766ea2db7953243f13fb912b4ddd8be02a7e98f419ede52364b9947`；实际 evaluator seal SHA `62714b9199c4e479e7beb181f5af9323e07dd8314ebba1e237a2624248c74d9e`。先前工具链版本、auto校验和不存在 Close 方法的适配器编译失败均保留 runs/source-gate-01 / 02 / 02b，均在零留出查询时发生；未改候选生产代码或GT，修正适配器为公开 RequestSemanticQuiesce 后才开考。固定 Go1.27.4 工具链 SHA `8328d44e29aafb5779e4424c639fa18cbd0a437cf71faa0b0f1ccc7b2c6fb98c`。窗口已清场交回，见 WINDOW-RETURN-01.md。

接口短测直接编译私有源码中的真实 L3 lookup/guard 路径，控制 embedding/rerank 和内存单种子候选库；不启动网关 exe，不使用真实 BGE/Qdrant，不运行 reviewer，也不将查询 GT 给被测逻辑。返回命中是真实原生逻辑判决；未命中只记保守判决，安全回源必须由后续 HTTP 原生终测实测。上述生产 gateway SHA 是来源绑定，不冒充实际执行过该 exe。

本线可以使用原已冻结 v7 工程对照完成既定比较，无须额外等待“最优参数”提名。native/plan-v1/ 已继承 control-profiles-v7/FROZEN.json 的 G0 / guard-only 完整参数并做显式隔离：私有模型/租户/版本/端口/集合、闭集单origin、只读终测。两设置除守卫与集合不同外参数完全相同，seed到query仅read_only不同，源码/二进制仍是上述原冻结v7，未按本轮反馈改动。候选名 native-v7-G0-v1 / native-v7-guard-v1；完整配置及差异列表均留档，保留 score=.7/margin=.06、TTL、上下文及其它参数。不是最终性能采用方案。主线集成 v7 的 c9e20e944ad8fdcf2fec440e5a4ac5e3e089531f8979692c115f56d482898abe 未在本线受测，不继承性能结论。

## 完整原生批次已准备

native_run.py / native_evaluate.py 已连通私有进程启动、原生HTTP种子学习、17秒以上既有刷新窗口等待、严格零队列关闭、只读重启、576请求的逐行日志、原始响应、终测前后库内容比较和所有进程清理。native_origin.py 仅给原封存 origin 增加正常 Windows break 处理；继承 cyclic judge 原字节不改，不使用GT/题号决策。真实依赖exe/GGUF在首个种子请求前逐SHA绑定，两个臂共用同一组BGE进程。每次正确回源还需按origin接收序列区间与完整请求哈希找到实际完成的来源记录。

native/NATIVE-SEAL.json 封存原生评测器和完整计划；原源码评测器seal不变。四项离线契约检查通过，入口为 python -B -m unittest -v test_native_contract。尚未启动原生服务或请求；窗口请求为 WINDOW-REQUEST-native-01.md（约12分钟，上限15分钟）。路由正在运行的批次和先排专线优先，只有明确 holdout-native-v1 grant 后才可执行：

```powershell
python -B native_run.py --window <实际原生窗口回执.json> --run native-v7-01
python -B native_evaluate.py --run native-v7-01 --publish
```

原生失败也须保留原始记录，不改候选/GT或放宽门重考。后续受本轮反馈影响的新版本另设盲测；本批只补全原已冻结v7两设置的实际服务证据。源码阶段的输入、评测器、候选和运行观察封存均保持不变，可用 summarize_source.py 复验。早期交付索引包含可变STATE，准备原生批次后其摘要已变化；当前版本索引不再封存可变状态，也不声称已重建完整旧STATE历史快照。历史运行证据没有改写。

## 复算入口

在本目录执行：

```powershell
python -B runner.py verify
python -B -m unittest -v test_runner test_oracle
python -B summarize_source.py
```

summarize_source.py 默认只读复算，核对源码/配置/输入/评测器/原始观察 SHA、576行唯一身份、完整状态和逐类计数，不重编译或发请求。原始 runner 生成的 reports/source-gate-02c.md 将未调用 origin 的安全回源列显示为0；该列只是格式占位，不能作实测值，交付版公开汇总已明确改为 NOT_RUN。原生成件保留，不覆盖历史。

重跑同一个已冻结设置需重新取得独占源码窗口，并用新结果目录；不得用已有结果目录覆盖原证据。不得用本轮反馈开发候选后在同集上当作新盲测通过。以下仅为将来已授权的复现实验形式：

```powershell
python -B run_source_gate.py --window <真实新窗口回执.json> --run <全新目录>
python -B runner.py evaluate --run <同一全新目录> --baseline functional4-G0 --candidate functional4-v7-guard
```

原生服务入口见 NATIVE-LAUNCH-CONTRACT.json、WINDOW-REQUEST.md：origin.py 为闭集准确合成上游；seed_native.py 发种子，runner.py http-arm 逐请求收集只读终测，runner.py evaluate 复算两臂报告。窗口负责人须提供真实的私有 launch、端口、配置、排空、只读重启及正常关闭收据；当前没有申请到完整服务窗口，启动命令不能自行越过该条件。

## 已通过与未测

- PASS：输入/GT/映射 SHA、旧377组核对、已登记规范/模板隔离、独立算式复算、缺失/重复/未知状态/截断拒绝、同文跨租户复用拒绝计数、全部命中判不安全、全部回源判无效、工程保守判决不冒充安全回源，共十项轻量检查。
- EXECUTED / UTILITY_FAIL：私有 Go 源码两臂短测，576请求/臂、十族非精确正确命中均0；源码判决零误复用不等于已证明实际回源安全。
- NOT_RUN：真实 BGE/Qdrant/原生网关留出、最终冻结完整配置 G0/候选配对、逐题实际安全回源、独立重复。
- NOT_TESTED：三对同期直连 D/完整 G 的全流量 TTFT P99 ≥40% 和全请求平均 TPOT ≥30%（冲刺50%/40%）。闭集 oracle、工程短测和旧 Mock 结果均不替代该验收。

报告必须分别判断安全门和效用门：零误答案/禁止复用/协议/缺失/源答案错误；非精确正例在十个族各至少一个正确 L3 命中，且相对 G0 命中率损失不超过5个百分点。全部回源、仅精确重复命中、未知分母都不能算通过。失败候选与完整逐类/逐族交叉表保留。
