# 普通路径最小可证伪请求建议（不申请窗口）

本轮没有Go候选代码、没有测试执行，下面只供合同冻结后的独立任务签票参考。原V01–V20与M4-A01–A06全NOT_RUN；不跑891资格流程、fullGo、race、native、C32、真实模型、私有GT或终测792。本建议不修改现有runner，也不授权实现。

## 当前具体缺证前置

1. 合并负责人完成Q01–Q10差量/20+6映射冻结，再由协调员转M11独立复核。保留V12异常顺序冲突及V18巨帧+全heap冲突，不把审查接受算PASS。
2. 新reader尚无可运行实现。需要另立明确实现任务与独立候选源SHA/补丁归属；不可在本轮把新合同偷偷改入891封存或资格runner。
3. M4补registry epoch生命周期、同generation跨request uint64 attempt_seq唯一/耗尽与(O,seq)顺序映射；普通final所需source/server-delivery/取消/cleanup事实和缺证拒绝规则须固定。新反馈继续关闭，live全部排除新训练。
4. M11提供公开、可复现的模式配置/正确性fixture ID+SHA+expected结果，覆盖24历史headers先到正确HIT等价反控、普通正确答案与错误复用0、JSON/tool-only/部分材料。历史标签、888旧O未知记录或旧native03不能替代新oracle，不读取私有GT/792。
5. 针对V12提供可阻塞Read、可控Write、独立transport-cleanup完成gate、pumpJoin和pool/work/lease release spies；不能只凭Close API调用/返回或queue唤醒认定transport完成。任意writer无统一中止保证，fixture解除阻塞只证明该fixture调度。
6. 需要测试用实际Response headerTimeout、运行mode及相关配置快照；live若另验，记录实际S_max/N_live/journal/global/queue/deadline，不能拿默认代运行值。backing/cap/alias/CPU与全部N_owner仍需独立证明，不预报RSS或总体退出SLA。

## 建议的最小普通路径验证批次

| 批次 | 复用ID | 最小输入/spy与可证伪断言（均NOT_RUN） |
|---|---|---|
| T1 predicate+raw E | V01–V07、V16、V20 | E−1/E/E+1按完整原始event计数；所有字段/换行/结束空行一次，CRLF/UTF8跨Read、多data整体校验；second-choice、content:[""]可visible而""/[]不可，tool-only完整absent/不完整unknown。只丢writer marker保留O、W/F unknown；丢earliest scope才firstness unknown。下一chunk被gate时不等待新chunk才转发已有可写字节。 |
| T2 arbitration+正确性 | V08、V10、V11、V15、V17；A05/A06 | D/headers/O/P/lookup的受控顺序，C取原commit；staged/legacy和非lookupPriority modular原行为分别断言，C前零origin泄露、C后不反转；24正确HIT反控保留、错误复用0；45冷dispatch历史不回填未来O，不把fallback0当样本。 |
| T3 cleanup+背压 | V09、V11–V13、V20；A04 | raw Q满、读阻塞、写失败/断连、EOF、正常DONE各受控gate；Close API可多次但有效cleanup一次。hold cleanupDone或pumpJoin时pool/work/lease不得先归还；lookupJoin另列。单Do/reader不竞读drain，业务不丢片；首次前停读记censored/unknown。watchdog是测试防挂，不是产品SLA。 |
| T4 JSON/tool与四事实 | V19及V01/V13；A01/A03 | 完整JSON、缺正文、工具调用、部分材料、完整源后Write短写/错误。O_SSE=not_streaming；SSE tool-only全扫描absent/截断unknown；source/cache_policy/server_written/R四栏独立。允许原策略保留完整源而下游写失败，不新增cache全局政策。 |
| T5 metadata+资格 | V05、V14–V17、V19；A01–A05 | B跨界片段仍有有效尾字段；重复usage/冲突、最近llama/Mock分槽、未知覆盖后最终完整性；terminal后drain夹带伪usage不训练。重试、换代、重复first/final和乱序(O,seq)不越权更新，missing final必需事实不训练。 |

只请求受控fake adapter/spy的普通路径和所需原predicate回归，不自动扩成服务/native/压测；具体命令必须等实际候选及测试入口存在后由负责人列出，并取得新票。没有可运行入口时结果只能NOT_RUN，不能写预期PASS或声称修复完成。

完整回放和现行live A的功能可分别另立最小受控验证：完整条目/守卫/版本、健康两订阅者、慢者独立显式错误、完整prefix latejoin与拒绝不完整prefix；这些已有oracle，不必等fragment B。live本轮仍无新训练。任意巨帧透明+全链heap上界、外部fragment协议B与总Join SLA不塞进普通批次，也不假装已有证据。
