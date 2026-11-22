# M11 首段正文合同独立复核 02

本回执只审查冻结 v02 对协调者 Q01–Q10 的合同差量及 ORD-01/02 普通路径申请设计。结论为：**A，两例目标合同可实施；B，执行绑定仍 NOT_READY、未签票；C，整链内存与全局时限仍 UNKNOWN。** A 是受控设计可实施性判断，既不是候选代码存在的证明，也不是 891 已符合合同、用例通过或允许执行。没有因 C 未知而否定 A。

本轮 Go、测试、用例、HTTP、服务、压测与原生实验执行均为 0。新路由反馈、评分保持关闭；所有 live 路径排除本轮新 M4 训练。未修改 canonical891、资格验证、控制器、共享冻结件、原审查或原最小申请。

## 冻结对象与旧证据

以本目录 `inputs/FROZEN-RECEIPT.json` 所绑定 v02 为对象，协调者裁定 SHA256 为 `ee9102523d7910d0d52948c042de99078d873fcc604802c4ef836d51a400cc46`。冻结回执 SHA256 为 `dbc4eb254852769f657b263c7ccfee68762eef85be7ec51a80ebe27537000436`；原最小申请 SHA256 为 `579bde31311340ab69c16a29ee495636e4198d7381ab660697d1d58d4be10a8f`。实际输入校核见 `INPUT-VERIFIED.json`、`BOUNDARY-INPUTS-VERIFIED.json`。

沿用 review-01 的 26 项源引用及原逐项决定，47 个旧回执文件哈希一致。canonical891 源包 SHA256 为 `2ad1e77f4defb4d18b8f7365885acf3c5ae457fb45b1d826d0bbbdfef17709d0`，源映射为 `22b43cc257cc39c14a9785208b31b004f1df2e03e2ab2f6a5cab4bde2a222528`。本轮补充的账户细节只读源引用见 `SOURCE-EVIDENCE-DELTA.json`，不是补丁。

20 项旧审查处置保持原样：5 项原则接受、12 项需澄清、V12/V18 两项冲突、V19 一项未覆盖。这是旧审查分类，不能重写为本轮通过率。v02 的 V19 八个局部子项不增加根用例数；六项 M4 原始断言逐对象保留。新差量判断与原处置分栏，全部执行状态仍 NOT_RUN。

## Q01–Q10 差量裁定

| 项 | 独立复核 | 留待实施或绑定的证据 |
|---|---|---|
| Q01 | 接受 v02 规范对齐。沿 891 完整 SSE 事件及 `choices[].delta.content`/既有 parts 兼容，O 与 P 分开；tool-only 全扫描 absent、不完整 unknown，JSON not_streaming。 | 不能把措辞扩成任意顶层或 message.content；新 O 观察器及边界时间尚未实现。可见性不证明答案或缓存正确。 |
| Q02 | 接受原始 E 字节定义，字段、换行、结束空行每字节一次；观察、透传、回放独立。 | E/S/depth、1,667,584 B 与 561,152 B 都是设计值。分配、backing、别名、槽位、CPU 与 N_owner 未证。 |
| Q03 | 接受完整 frame A、从头完整前缀准入及现有显式失败语义。保留普通 live 功能验证范围。 | pending 先增长后检查，不能证明任意巨帧峰值。fragment B、全局堆界是延期项；不据此否定所有 live 功能。实际五项限额配置待绑定。 |
| Q04 | 接受各原模式的真实 C/winner/reason，O/P 不参与选胜；C 前不泄露，C 后不倒转。 | 24 个正确 HIT 的历史 O 仍未知，45 个冷派发不回填；历史 888 不是 891 新测量。 |
| Q05 | 接受实际 transport cleanup 与真实 pumpJoin 的双屏障先于每个 reader/上游账户终态归还的目标偏序；lookupJoin 独立。 | 原 891 异常分支静态冲突保留。必须逐个绑定真实账户、CloseInBackground 的实际完成能力和独立 spy；普通两例细则见下及配套文件。 |
| Q06 | 接受 V19 八个局部子项对源材料、当前缓存策略、服务端交付、可选 R 的拆分。 | 完整 2xx 源 JSON 即使下游写失败，也按原策略判断缓存；不能新增全局禁止缓存。缺少文本不自动等同于材料不完整。 |
| Q07 | 接受 producer 一次 O、各 subscriber 自有结果；本轮所有 live 排除新 M4 训练。 | 普通流最终资格仍需真实 origin、源正常终态、自身服务端完整写出及其余必需事实。事实记录不等于训练入口已存在。 |
| Q08 | 接受 first-valid usage、每类 last-valid timings、来源与整流覆盖分开；协议终态后 HTTP drain 不训练。 | 不可用后续诊断值补造未知区间的最终覆盖；Mock 工作单位不等于模型 token。 |
| Q09 | 接受既有 generation 与新增 epoch/token/同代跨请求 seq 的区分，实际 Do 才生成 attempt，身份失败只抑制反馈。 | epoch、不可变 token、CAS seq、同域时钟仍为 NOT_IMPLEMENTED；构造计数与 generation 耗尽也须给出拒绝复用证明。现有请求最终字段不可回填重试。 |
| Q10 | 接受 W/F-only 丢失保留独立 O；只有最早事件范围/身份损失才使首次性 unknown。 | 缺时间与缺必需 final 事实分别拒绝训练。若只有 W/F 关联缺失而独立服务端完整交付证据齐全，不能自动清 O 或自动拒训。 |

完整的逐项对应、原对象及剩余证据要求见 `Q01-Q10-DECISIONS.json`、`V01-V20-DELTA-DECISIONS.json`、`M4-A01-A06-DELTA-DECISIONS.json`。

## A：普通两例目标合同可实施

ORD-01 正常 DONE 可在未来经单独授权的隔离候选中，用唯一 reader、同 reader 尾部 drain、真实传输资源完成通知和真实 pump 退出 join 实施。必须证明以下偏序对每个实际持有的终态账户成立：

`transportCleanupDone AND pumpJoinDone` → `readerReturn`，以及 → 各账户的有效终态归还。

readerReturn 与账户之间不强加总顺序；Close API 调用次数可大于一，但有效 transport cleanup、reader 入池与各账户终态结算各一次。lookupJoin 不代替上述任一屏障。

ORD-02 写失败与上游 Read 阻塞并存的调度，**只对未来实际运行独立读取 pump 的候选可达**。891 的 `server.go:2993–3016` 在同一循环同步 ReadBytes→Write；该读取者在 Write 失败这一刻不可能同时阻塞于下一次上游 Read。未经修改的 891 可作为写失败及已知收尾顺序冲突的基线，不能伪造第二个 reader、虚设 pumpJoinDone 或将未到达的 HOLD 记 PASS。

未来候选可以让实际 pump 先交出一个业务片段，再进入下一次可中断 Read；writer 在独立门上等待，到 reader 确实阻塞后才返回错误。单一收尾 owner 发取消、唤醒队列、非 drain abort 解除 Read，随后等待实际 transport cleanup 和真实 pump 退出。此设计并不需要任意 Write、远端停止或全局 RSS 的上界才能在可控 fake 中实施。未来 candidate、runner 与门的源映射不存在，故这里没有声称已实现。

fake transport 的实际 cleanup 指该受控 transport 所拥有资源的真实终结。它可被独立门延迟，并可与 Close API 返回分离；这既不能假定 M3 现有 API 已暴露 done，也不能推广成真实 HTTP 连接复用或远端停止证明。候选若拿不到真实完成能力，P04 仍阻止入场。

## B：仍缺执行绑定，NOT_READY

| 缺口 | 入场前必须提交 |
|---|---|
| P02 | 单独实现授权、隔离副本、相对 891 的精确差量及不可变 candidate/runner/source SHA；本轮不授权制作候选。 |
| P03 | ORD-01/02 各自原始 payload、预期字节/状态/终态、故障变体、实际配置及 Response.headerTimeout/排空参数 SHA。 |
| P04 | 实际 Do、reader、transport 完成、pump/lookup join、ReleaseSSEReader、真实并发计数、WorkTicket、lease 的源代码挂点与适用性；不能用测试标签替代资源。 |
| P05 | HOLD 可达且非空证明；独立资源、writer 与归还 spy；每个门的解除能力、abort、全部真实任务 join 和失败 teardown。watchdog 只判 fixture 失败。 |
| P06 | 新的精确命令、预检、有效 Go 窗口签票与归还条件；旧窗口、旧合格结果和 891 资格票不适用于本申请。 |

P01 的独立审查交付证据仅在本回执封存之后单独生成，原申请保持原字节。它只证明本次复核已交付，不自动改变 P02–P06、签票或执行状态。

实际挂点、账户适用性、门间调度、最小反控与 teardown 必须满足 `ORDINARY-SPY-AND-TEARDOWN.md`。若 fixture 根本没有真实 lease/lookup worker，应给出源证明和 N/A；若缺实际 pump，则 ORD-02 并发情景为不可达，不能用 N/A 将该用例升为通过。

尤其是 lease.Commit/CommitRegistered 在 Do 前将 reservation 移交给已登记的真实 in-flight/work，是合法开始阶段动作。它不同于流终态归还，不得误报为违反双屏障。`inflightTicket.doneMark` 也只标账；必须另盯实际 OnRequestEnd/OnRequestEndCanceled 的并发减少与 WorkTicket.Finish 的状态变化。

## C：仍未知且不影响上述 A 的有限判断

设计预算没有证明整链实际分配峰值、全进程 RSS、所有活跃 owner 数、CPU 或巨帧内存上界。5,000 ms 是适用网络写路径的逐帧截止配置，不是任意 writer、全部 join、cleanup 或远端停止的统一 SLA。fake 的可控门和 watchdog 不填补这些未知项。真实服务、模型、性能和资格接受均不在本回执中。

## 交付与封存

`REVIEW-RECEIPT.json` 固化本次决定；`FILES-SHA256.json` 列出封存前全部审查文件（不含自身、封条与后生成 P01），`REVIEW-SEAL.json` 绑定回执和清单。随后 `P01-INDEPENDENT-REVIEW-EVIDENCE.json` 绑定该封条及原冻结输入。`NEXT-MERGE-PROMPT.txt` 可直接交给 cache/correctness lead 合并回执和收集 B 项，不含运行或实施授权。
