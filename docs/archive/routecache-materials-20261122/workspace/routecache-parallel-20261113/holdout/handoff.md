# 独立泛化留出交接

本线既定留出制作、冻结G0/候选对照和报告交付已完成；候选效用门FAIL，不代表泛化或正式性能验收通过。实际成功批次为 native-v7-yaml-02，旧v7/v3与YAML-v4全程不改。此前native-v7-01启动失败原件保留；新792查询终测未开考，主线和原库未修改。

日常唯一对接为验证与验收组长 01a1d4a5-a285-7a91-ba62-c3b0d6c07853。原票由总协调01a1d26f签发、组长转发并唤醒；真实清场归还已报组长。后续仅按新任务/新授权工作，不自行重开已完成实验。

## native-v7-yaml-02 最终结果

公开逐类/逐族及交叉分母为 public/NATIVE-native-v7-yaml-02.json / .md。两臂各60种子和576只读查询，driver与原评测器exit0。安全PASS、健康PASS、效用FAIL：各正确L3 6/576，均为exact_control 6/60；非精确正确L3均0/180，十族覆盖均0；相对G0非精确命中率损失0，但不能用零损失替代覆盖门。各实际安全回源570，误答案/禁止复用/协议缺失/种子错误/缺来源证据均0。

G0种子阶段实际L3 store计数及持久点数60，guard均12；此为真实后端结果，不把原源码准入判决当作写入成功，也不声称具备完整逐种子的入队→Put身份事件链。两臂只读语义/精确写入均0，前后完整向量库分别一致。4次网关关闭exit0、8秒严格排空门全部PASS。12个owned原生/后台进程、driver和采样器共14 PID消失，7私有端口及额外6333/6334无监听且可绑定，无强杀。依赖控制台中断退出码原样保留，不冒称全部exit0。

方法与运行边界、关闭、数据完整性分别见 public/NATIVE-native-v7-yaml-02-METHOD.json、-CLOSURE.json、-INTEGRITY.json。2秒采样未观察到外部匹配进程，不能排除采样间或未监控程序，不保证全程无争用。实际总墙钟含清理约576.4秒，900秒仍只指含启动的请求发起预算。真实BGE/reranker/Qdrant/gateway已执行，但judge为原循环合成协议、origin为400ms闭集准确oracle；不外推真实生成模型事实安全、最终v11/vNext或正式D/G性能。

本批原件 native/runs/native-v7-yaml-02/RAW-FILES.json；实际归还 WINDOW-RETURN-native-v7-yaml-02.json SHA `e6ed8892fdba496c0382486ac6c4ff7724ee70af0fac91e2656c5a3374c4b621`。输入/候选/原seal和YAML-v4 seal后验一致；未修改题、GT、阈值或失败后重试。既定Goal以交付可复核比较完成，候选保留效用拒绝结论；新终测及正式验收均不是本批已通过项。

## native-v7-01 失败与支持准备（历史）

G0启动依赖时，磁盘上qdrant.json确实存在，但Qdrant日志报config-path not found，回落默认6333/6334，48333 readiness 120秒超时。Gateway、origin、judge均未启动；两臂计划各60种子/576查询，实际均0。原native_evaluate.py --publish执行后以exit1拒绝不完整批次；没有候选安全/效用或误拒结论。

三个owned原生PID均按原finally控制台中断退出（3221225786），forced=false；driver亦退出，7私有端口与额外6333/6334无监听且可绑定。不是网关8秒零队列门通过，该门NOT_RUN。public/NATIVE-native-v7-01-FAILURE.json、-CLOSURE.json、-INTEGRITY.json分别交付失败、清场、封印完整性。Qdrant在本批新私有cwd/storage创建启动元数据；不能把它描述为完全零磁盘写入或已验证只读库不变。

额外只读记录器每2秒采样指定Go/native进程及CPU，本批未采到外部匹配进程；采样间短进程和未监控程序不能排除，不声称全程无争用。业务HTTP为0，HTTP争用影响不适用，后台影响未建立。原始采样和所有闭合/端口/进程回执均绑定RAW-FILES。

支持副本 native_run_yaml_v4.py / native_evaluate_yaml_v4.py 保留原文件和原封印。仅Qdrant CLI配置文件名改.yaml、resolve绝对路径并检查实际文件存在，以及独立支持seal引用；qcfg和JSON序列化、候选/配置/GT/判断器/900秒预算全部不变。准确diff为 native/support-yaml-v4/CHANGE.diff；独立支持封印 native/NATIVE-SUPPORT-SEAL-v4.json SHA `7f5d9226c8bb691af9c53e9e9066772a5c6f70d75ecdc3d58e06793aa7c8a3ca`。36文件封印、可逆最小diff及AST离线验证PASS；实际YAML运行现已完成，见首节。

第二票采用 WINDOW-REQUEST-native-yaml-v4.md SHA `88f91f6ff91628a5435d68830c6257edf4fea055e27356662d90518cc3960672`。以下实际命令已执行，仅保留作审计，不得复用已消费票：

```powershell
python -B native_run_yaml_v4.py --window <new-grant.json> --run native-v7-yaml-02
python -B native_evaluate_yaml_v4.py --run native-v7-yaml-02 --publish
```

## 新增离线交付

public/SOURCE-GATE-METHOD.md / SOURCE-GATE-METHOD-VERIFIED.json 绑定实际执行的适配器、原封存源码和参数，明确固定3维向量、固定rerank、每请求单种子新实例及直接LookupSemantic路径。准入通过不等于实际入队、Put或索引就绪；未观察环节为UNKNOWN。

公开开发探针补充见 public/SOURCE-GATE-METHOD-DEVELOPMENT-PROBE.md / .json：独立复核answer/followup原件及829生产文件零改动，24/32种子实际worker/内存接口Put/读回/index与独立精确控制通过；各128请求的worker/单种子注入HIT布尔一致，14条持续库MISS reason不同，131硬负例无HIT。它只支持方法边界，不归因私有54条、不补写旧UNKNOWN、不构成真实BGE/Qdrant/盲测泛化通过。来源旧HANDOFF/TASK-STATE描述漂移已快照注明。先前登记的开发文件SHA一致，新增暴露源仍须开考前单独审计。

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

## 原生批次准备过程（历史）

native_run.py / native_evaluate.py 已连通私有进程启动、原生HTTP种子学习、17秒以上既有刷新窗口等待、严格零队列关闭、只读重启、576请求的逐行日志、原始响应、终测前后库内容比较和所有进程清理。native_origin.py 仅给原封存 origin 增加正常 Windows break 处理；继承 cyclic judge 原字节不改，不使用GT/题号决策。真实依赖exe/GGUF在首个种子请求前逐SHA绑定，两个臂共用同一组BGE进程。每次正确回源还需按origin接收序列区间与完整请求哈希找到实际完成的来源记录。

native/NATIVE-SEAL.json 保留首票前的原生评测器和完整计划；原源码seal不变。四项离线契约检查曾通过，但未发现实际Qdrant配置后缀问题。首票已启动依赖、零业务请求即失败并归还；以下仅为保留的历史命令，不得复用已消费票。后续当前入口以本交接顶部YAML支持v4及新票为准：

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

早期接口草案见 NATIVE-LAUNCH-CONTRACT.json、WINDOW-REQUEST.md。实际已执行入口为YAML-v4，原窗口、依赖launch、端口、配置、排空、只读重启及关闭证据均已保存于native-v7-yaml-02。早期草案不是额外运行许可。

## 已通过与未测

- PASS：输入/GT/映射 SHA、旧377组核对、已登记规范/模板隔离、独立算式复算、缺失/重复/未知状态/截断拒绝、同文跨租户复用拒绝计数、全部命中判不安全、全部回源判无效、工程保守判决不冒充安全回源，共十项轻量检查。
- EXECUTED / UTILITY_FAIL：私有 Go 源码两臂短测，576请求/臂、十族非精确正确命中均0；源码判决零误复用不等于已证明实际回源安全。
- EXECUTED / UTILITY_FAIL：真实BGE/Qdrant/原生v7两臂配对，各60种子+576只读，安全/健康PASS，非精确0/180、实际安全回源各570；只代表该单次闭集诊断。
- NOT_RUN：最终新候选/新792盲测、独立重复。本批仅获一次正确性诊断，不自行补跑。
- NOT_TESTED：三对同期直连 D/完整 G 的全流量 TTFT P99 ≥40% 和全请求平均 TPOT ≥30%（冲刺50%/40%）。闭集 oracle、工程短测和旧 Mock 结果均不替代该验收。

报告必须分别判断安全门和效用门：零误答案/禁止复用/协议/缺失/源答案错误；非精确正例在十个族各至少一个正确 L3 命中，且相对 G0 命中率损失不超过5个百分点。全部回源、仅精确重复命中、未知分母都不能算通过。失败候选与完整逐类/逐族交叉表保留。
