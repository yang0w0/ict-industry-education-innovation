# resource-collector-v2：已采用契约的离线实现

采用契约SHA `afbf6803f4b53675458c0932747ddc263d0012f3b4c38e67ad674670c82d1828`，固定33根身份SHA `3c81dbb22a142830e9073a77a7b3ed3be789150750a36a1dd5c616539f239d69`。本包实现**纯记录验证/计数引擎**和默认拒绝采集的provider边界。没有实现或调用Windows实测adapter，没有新票、target/卷查询、旧scanner、probe、RAM、HTTP/服务/Go/native。旧e94机器票不能复用。

`ADOPTION-SCOPE.json`记录本轮实际转发决定只采用离线实现/验证契约；旧契约文件原字节不改，其历史“proposed”状态不被回写。财务分工已按最终更正交回原编制人，本线未建立或发布拟核销工件。

|文件|可审内容|
|---|---|
|collector.py|typed mount闭环、图遍历/防环/越界、完整子树与读失败、host/namespace独立计数、别名去重及精确子项absence|
|provider.py|默认DisabledMeasurementProvider；合成/历史RecordProvider；所有未来实测接口在I/O前拒绝|
|main.py|默认不采集；显式合成demo、固定原件回放；`--execute`实际拒绝exit2|
|fixtures.py / test_collector.py|明确SYNTHETIC的最小图、18项短小正反控/计数守恒验证|
|SHORT-CONTROLS.json|9个合成图控制、2个独立子项控制；不是真实测量|
|SYNTHETIC-POSITIVE-FINAL.json|最终代码的合成正控结果，实际33根/当前资源资格均未建立|
|ORIGINAL-FAIL-REPLAY-FINAL.json|原18错误/11缺失原件回放，仍FAIL，无真实子项结果可补|
|MOUNT-CANDIDATES-18.json|原18路径关联，仅候选，不是当前target白名单|
|CONTROLLER-AUTHORITY-INTEGRATION.json|既有17模块、关闭适配器、解释器、授权来源与消费登记，不改原控制器|
|SOURCE-INDEX.json / SOURCE-READONLY-PROOF.json|原件路径/字节SHA及只读核对|
|NEXT-DECISION.json|实现边界、M1—M4缺项和下一离线审阅决定；无新测量申请|

## 已实现的拒绝与计数规则

- 未知reparse不跟随。已知路径仍须当前记录中的raw tag/target、GUID/serial/geometry、volume/device/backing关系、backing同对象fileID/EOF/allocation/fixed footer、caller/SID/精确读取scope和权限闭合；缺失或变化即失败。模型中的授权数据始终标SYNTHETIC或SEALED_HISTORY，不被当作实际用户批准。
- 图按(volume identity,完整fileID)识别物理对象；每条namespace边保留。文件/挂载别名不重复累计，目录别名仍重新验证记录覆盖；ancestor环路、越界组件、非typed卷跨越、同identity却不同内容、缺节点/子树、短读/未知权限全部失败。每个mount backing必须实际出现在记录图的host枚举中，不能由关系声明自动补计。
- host物理backing只计一次：`max(unique host EOF之和, unique host allocated之和)`。inner namespace文件及bitmap单列，不能加到同一host总数；重复target/容器关系矛盾或inner allocation超过完整bitmap则失败。失败时完整host及namespace totals均null，只保留明确partial的已观察贡献，不能空成功或旧数/模拟数补全。
- 新子项协议检查第一缺失组件、锚定父与祖先、精确名字、非跟随实际NOT_FOUND结果/错误码/完整回复、同域有序时钟。共享Temp父stamp变化仍报告`parent_changed=true`；一个子项的NotFound不传递到另一个子项。只证明两个记录点，连续缺失/零增长/写入者始终UNKNOWN。

上述规则都只在记录图上运行。合成正控使用2个模型根验证规则，**不是33个真实根已遍历**；输出明确`production33_scope_complete=false`，没有实际资源/正式准入PASS。RecordProvider拒绝ACTUAL/CURRENT模式；未来实测provider、真实授权来源和kernel获取代码仍不存在。

## 验证结果

18项离线测试通过，最终日志`OFFLINE-TESTS-FINAL.log`。包括未知重解析、GUID/backing/identity/权限/target变化、短读、漏子树、环路、越界、容器映射冲突、alias守恒、bitmap覆盖、精确子项独立性和默认无I/O拒绝。9个可读图控制（2正7负）和2个子项控制另存原始结果。

正控中：host backing allocation + 普通host文件allocation = **16785408 B**；inner namespace唯一文件logical300/allocated4096 B独立报告；host文件与namespace文件别名不再次增加物理总量。全部为显式合成数字，不填任何当前资源表。

原窗口回放仍`READ_WINDOW_FAIL_RETAINED`、18个reparse错误、11项缺失、2个Temp父变化；11项真实精确子查询全部缺失，故新协议对实际child点值均UNKNOWN。没有把模型NotFound或SYNTHETIC_CONTRACT_PASS回填旧测。早期输出/attempt01日志保留；只以`*-FINAL.json`及最终日志作为当前代码验证结果。

```powershell
python -B main.py
python -B main.py --synthetic-demo
python -B main.py --replay-original
python -B -m unittest test_collector -v
python -B verify_delivery.py
```

前3条分别是默认无采集、合成图、固定历史文件回放；都不探测实际目标。`python -B main.py --execute`已实际拒绝exit2，不会接受已消费票或启动provider。

## 尚未建立的边界

M1真实target/volume/backing/当前权限原件；M2每个缺失路径的实际子项查询；M3实际完整33根/子树/物理计数；M4连续覆盖/冻结增长/新quota，都仍缺实测证据。代码也尚未证明新增真实adapter能在45/55/60秒及输出包络内完成，不能沿用旧window wall推断。旧101包/analysis16包及原失败保持原字节。

下一步仅审阅这份离线实现。只有拥有者明确新实测adapter的实际源、权限、对象、计量单位、预算、controller/authority及精确新代码后，才整理一个新的具体测量决定；当前没有新机器票申请、实际Windows采集实现、可执行测量命令或生产修改。891 E2E准备不依赖本包的文书或采集。
