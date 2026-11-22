# 有界持续 fit/cal 候选：实现与离线验收

2026-11-06，Asia/Shanghai。性能 **NOT_RUN**；性能收益 **UNKNOWN**；新增性能计费与预扣均为 **0 秒**。B24与原DG22＋P身份保留。

## 结论

**一次性学习后必然永久过期的结构限制已解除。** 显式 `online_epochs` 模式在受控600秒多轮epoch测试和历史事实流回放中，20秒后仍接纳完成样本并发布新版本。默认仍为 `frozen`，历史16,282条测量决策的chosen/reason/node支持状态逐项复现，差异0。

原60秒样本年龄门、8/8默认最小样本数、同cell校准、严格时间可见性、22.2保守改派不等式、S1回退及原子预留/交接保持。没有调整S1、Mock、缓存阈值或解析补丁；本候选**没有证明解决P50退化**。

功能、构建、结构、资源与历史回放条件通过；**race未通过**，测试进程以 `0xc0000139` 提前退出。普通并发测试不替代race检测。候选可提交下一轮固定Mock控制变量方案审阅，属于**有条件就绪**；执行前仍需用户决定、重新准入，并明确处理race覆盖缺口。没有部署或发压。

## 隔离身份与补丁基准

- 本聊天新建独立managed worktree，路径见 `WORKSPACE.txt`；没有修改原DG22、B24或其他聊天工作区。
- 从冻结build receipt指定的源码验证133个生产输入；以Git revision `2c4bdebb1a6efdbe46070e05ae35f86b4d6475ac` 的其余未变文件为底，复制带hash的必要源码、测试、契约和配置。P overlay的两个解析替换已原样实体化。449份初始输入和原字节保留于 [baseline-identity.json](baseline-identity.json) 与 `baseline/`。
- [candidate.patch](candidate.patch) 是**相对冻结DG22＋P物化基准**的本轮补丁，不是相对裸Git HEAD混入历史调度修改的diff。原源码、原二进制和原实验保持。
- [source-identity.json](source-identity.json) 绑定候选文件、补丁与二进制；二进制仅供审阅，未用于发压。SHA256：`943d5100e7ebb0352a390e4964083fe718c22c85442b051001c0b2b1f1cc0a7f`。
- `candidate-config-diff.json` 对照本次实际脱敏配置：仅新增mode=online_epochs、maximum_cells=64、samples_per_cell=256；其余配置逐项相等。脱敏快照仅供审阅/仅校验，不是部署凭据。

## 实现及统一边界

M0新增mode/容量配置与校验，M12原样映射，M11保留原反馈资格并增加接受结果；M7只改guard生命周期与有界容器。各模块「对外接口」和「变更记录」已同步。

| 环节 | online_epochs行为 |
| --- | --- |
| anchor | 保留首个非初始化成功选择的最终SelectedAt |
| builder | epoch为相对anchor的20秒整数窗；前10秒fit，后10秒cal；边界左闭右开，10秒整封存fit，20秒整关闭cal并尝试发布 |
| active | builder期间继续使用尚有效active；首次无active或某node不支持时保留S1 |
| 训练身份 | 最终SelectedAt锁存BuilderEpoch/BuilderPhase；与负载snapshot、锁内ModelReadAt及派发使用的active版本分别记录 |
| 接纳 | 选择、ObservedAt与真实锁内processingAt必须属于同一epoch及同一训练阶段；迟到、跨窗、未来、无效、错误/重试/HIT按原资格或新增时间边界拒绝，不回填历史 |
| cal | 仅对本epoch已封存fit均值计算独立完成样本残差；不拿旧active的误差，不复用fit样本自我校准 |
| 推进 | 决策/处理在同一状态锁下使用共同推进规则；时间不得倒退，空闲跨多epoch直接跳到当前窗，不循环重放空窗 |
| 发布 | 一个cell的fit/cal、计数、四个真实样本时间戳及版本按值一并发布；两node在同一锁内读取完整状态 |
| 不合格新版本 | 保留仍有效旧active；不修改其样本时间。旧active超过原TTL仍回退S1 |
| 过期与容量 | 优先回收已过期且无当前builder样本的slot；仍满只跳过新key训练，不拒业务、不强制改派 |

`ModelReadAt` 在锁内取，避免把较晚发布状态冒充锁前负载快照；`SelectedAt`跨snapshot阶段边界时重算训练身份，不改此前实际派发使用的版本。builder epoch从0开始，active版本为其来源epoch+1，0表示未查询到发布版本；早期基础校验拒绝且processing phase为空时，不能用零值推断没有模型。

API日志中submitted、accepted、reason分别记录；nested decision保存selection训练身份和派发active版本，flat processing_epoch/phase表示处理时窗，observation_active_version表示反馈处理后该cell版本。无完整提示词、密钥或新增无界日志字段。

## 资源上界与开销

固定64slot，每slot包含最多256条fit、256条cal、两个256元素有序残差工作区和按值active统计。node key采用最多256字节的精确固定存储；超长ID只失去可选预测/训练能力，不影响S1业务准入。没有online map、全局去重表、旧模型引用链、工作队列或按历史数量增长的容器。路由只查固定slot和active统计，不扫描样本或排序。

| 实测结构 | 字节 |
| --- | ---: |
| online state，含全部固定数组 | 1,614,376 |
| 外层guard state，含legacy字段头部但online保持nil/空 | 104 |
| 持久guard数据合计 | **1,614,480（约1.54 MiB，低于4 MiB）** |
| 每活请求Decision | 328，其中新增56 |
| 每候选node决策副本 | 224，其中新增8 |

该界含所有样本、排序工作区、key和active/builder；没有旧版本对象滞留。时间戳规范到共享anchor的时间基准，避免每条样本滞留任意外部Location。配置/共享时区及原有每请求上下文另属调用者生命周期，**不宣称整个进程RSS或所有HTTP上下文总量小于4MiB**。

去重键是一次真实Pick返回的唯一Decision对象，使用其原有private observationTaken bit并在状态锁下置位；随请求context释放，不建全局map、不淘汰仍可能重复的键。32并发同context只接受一次。复制/伪造context不属于生产调用契约。

本机CPU微基准三轮中位数，非网络/模型性能：

| 操作 | ns/op | 分配 |
| --- | ---: | --- |
| mutex基线 | 9.537 | 0 B / 0 alloc |
| 最后一个slot的锁内读取 | 313.1 | 0 B / 0 alloc |
| 满256 fit的真实Observe更新 | 1,274 | 0 B / 0 alloc |
| 满256 cal的真实Observe更新 | 1,540 | 0 B / 0 alloc |
| 64cell发布，含基准元数据预置 | 3,778 | 0 B / 0 alloc |
| 4CPU争用读取 | 399.2 aggregate ns/op | 0 B / 0 alloc |

发布临界区三轮为3224/3156/3166ns，计时包含时钟读取；并行aggregate值不是单请求锁等待或P99。fit/cal仍有有界O(256)维护，发布至多扫描64slot。测试中重置去重bit仅隔离计算开销，生产不重置。完整原始值、边界和SHA见 resources.json（原始记录路径 `validation/resources.json`） 与日志。

## 测试与实际结果

- `go build -p=2 ./...`、完整 `go test -p=2 -parallel=4 -timeout=180s ./...`、17模块结构检查、显式trimpath候选构建和二进制 `-check-config`：PASS。仅校验在装配/监听前返回，没有部署服务。
- 定向测试覆盖600秒多epoch持续更新、active在builder期间可用、同epoch fit/cal隔离、8样本与10/20/60秒切点、迟到/乱序/同刻/跨窗/future/重复/无效、HIT/重试排除、空闲跳跃、64slot及256ring满额/覆盖、超长node、失败不刷新TTL、有限值/Duration溢出、Location与去重容量。
- 并发测试覆盖reader与epoch发布的一致状态、32路同context去重、真实online Pick→单次原tryReserve→CommitRegistered回调一次→取消/完成清零。frozen原有行为测试通过。
- **race：NOT_PASSED。** `go test -race ... ./internal/routing` 编译后测试进程提前返回 `exit status 0xc0000139`（0.012秒），未执行完检测；退出码1。原日志 race-routing.log（原始记录路径 `validation/race-routing.log`） 保留，不能用普通并发PASS代替。

## 历史事件回放

真实候选Go函数消费捕获决策/最终选择/完成事件；Python只提取事件和生成报告。16,282测量MISS＋4初始化，48,858事件；3,746 HIT保留人口，不伪造guard事件。

| 观测 | frozen | online_epochs历史shadow |
| --- | ---: | ---: |
| submitted（含4初始化） | 16,286 | 16,286 |
| accepted | 484 | 14,367 |
| rejected | 15,802 | 1,919 |
| 双节点supported / 16,282测量MISS | 740（4.545%） | 14,910（91.574%） |
| 60秒以后accepted | 0 | 12,962 |
| 60秒以后双supported | 22 | 14,119 |
| 实际/假设改派 | 历史733 | shadow 5,459 |

online观察到88个cell版本发布、3个过期版本，最多使用10slot；与历史实际node不同4,726次。每epoch提交/接纳/拒绝原因、fit/cal覆盖、样本年龄、发布/过期/回退、分母、存储和函数计时见 [REPLAY-RESULT.md](replay/REPLAY-RESULT.md) 及JSON/CSV。

旧日志没有新增锁内ModelReadAt/processingAt，回放使用原SnapshotCompletedAt/ObservedAt作为受控逻辑时钟。216组decision/observation同ns顺序不明，采用decision-first；这是明确的保守规则，不冒充真实锁顺序。frozen逐条chosen/reason/node支持差异0，提供历史还原校验。

online若假设改到其他节点，仍只用历史实际节点的合法反馈训练该实际node，不虚构替代节点响应。改派将改变占用、缓存、请求长度前缀及反馈轨迹，故固定历史回放**不预测任何候选TTFT、TPOT或RPS**，也不证明P50受损人群改善。

## 下一步及停止点

唯一后续计划是 [固定Mock ABBA预注册](replay/PERFORMANCE-PREREGISTRATION.md)：当前原DG22＋P对仅增加持续更新的候选，两配对反序，所有其他条件固定；同时保留P99、均TPOT、RPS、P50、快节点MISS、HIT/MISS及回源工作。2%保护/3%同向主收益阈值已预先写明，属于工程判断，不是已测噪声置信界。该组仅拟议5200秒，**未预扣、未启动**。

全量原交付427项及原生产源码133项仍匹配；账本字节与SHA不变：61562/86400、保护14640、C64预留1000、未预留9198。原失败证据不改，无Git提交、推送或部署。

本轮Go缓存逐文件清理也被自动审批策略拒绝，工具理由仅为 `blocked by policy`。约752MB可再生缓存保留在本目录scratch中，排除交付索引但仍占实际存储；不能在下轮准入时忽略。详见清理回执。本轮实现和离线验收到此停止，等待用户决定是否进入下一步。
