# R4下一比较的冻结选择依据

本记录在下一采集前写入。当前Goal/50%、20%、附加NEW窗口30%目标、原数据/资源/预算和正式三次独立配对要求不变。当前负载计费30112/86400秒，正式保护预留14640秒，正式完成0。

已有证据：diagnostic-miss-001 CapturedV1 + OfflineV3独审accepted（offline-recovery-review-v2.json，内容版本优先于文件名），两臂各8192完整请求。旧incomplete和V2拒绝不改。新诊断不是65536计分筛选或600秒正式验收。

|已观测拒绝子群|数量/8192|实际逐请求TPOT均值(ms)|假定该组全部瞬时命中、其余不变的均值绝对上界(ms)|
|---|---:|---:|---:|
|workflow/capacity|683|26.987598|2.250065|
|rerank/acquire_timeout|653|26.725787|2.130364|
|embedding/pool_full|28|26.941345|0.092085|
|合计|1364|见逐请求来源|4.472513|

这些都是REPEAT。上界不是恢复预测，准入后还可能被正确性、分数或margin拒绝。前缀/在线学习状态不同，不能将该上界直接代入R3完整成绩。

唯一主要假设：保持共享模型池4、vector32及所有语义门，取槽等待从2ms增至8ms，能让部分rerank短等待拒绝取得刚释放的槽并形成真实同意图L3命中，使全量交付TPOT均值下降。直接机会仅653/8192，单次允许额外等待最多6ms；实际profile重试等受同字段影响的路径全部列为候选配置效应，不假称rerank专用开关。

最小新观测：workflow所选limit/active keys/memo witness、rerank门返回时pool occupancy/limit/continuations，以及明确可观察的真实槽持有计数/总时长。请求、共享worker、RPC分别计；后台profile或迟到worker无可靠证据则null并报覆盖率。不得为完整占用而回填已返回快照。所有新增观测对两臂完全相同。

只比较两个Gateway窗口：control-2ms→treatment-8ms，使用同一个新构建/源码身份、同一冻结8192前缀和顺序、C1024/16workers、各4096 NEW/REPEAT、同四条prime与独立初始缓存/Mock/collection。不启动四臂矩阵，不用历史2ms与新8ms拼接。管理Stats只在采集前后有界抓取，正式期间只复用既有轻量监视。必须在新候选/脚本独审、全量资源预测及同账本500秒预扣后才准入。

预设判据：任何请求错误、计划ID缺失/重复、NEW误复用、L1/L2/MERGED污染或证据/资源保护失败，窗口无效且保留，不解释性能。完整比较报告两臂TTFT全分位/全量TPOT算术均值/NEW附加窗口/有效输出吞吐、命中与拒绝去向、实际后端计数/在途和等待占用；等待转移计入端到端结果。

假设支持的最低信号预设为：真实L3命中增加、rerank取槽超时比例下降至少20%、全量TPOT均值减少至少0.25ms；同时请求吞吐不低于control的98%，TTFT P99不高于control的101%，NEW生成窗口P99不高于control的100.5%。这些仅是选择规则，不是放宽验收线；一对短诊断不能证明因果或稳定性，启动连接/学习漂移另报，不删慢请求。若信号不满足则不以该方向消耗完整配对；只有均值至少减少1ms且端到端/正确性判据全满足，才进一步评估一次完整筛选是否值得，并明确仍未解决的NEW门。

NEW现证据：4096/4096 handler→dispatch均0.350240ms，dispatch→上游首正文1176.508950ms；入站优化无法自行消除该后端阶段。单物理endpoint下改评分无快节点可选，盲降后端在途会大幅增加网关等待，暂不做该完整实验。此判断不证明所有合法策略不可能达标。来源gate-opportunity-and-new-local-summary.json、phase-gate-fact-coverage-summary.md、admission-decision-audit-r004.md、m7-miss-route-decision-r004.md。

采集前接续修订：001在before快照401失败，未启动AIPerf、没有任何本比较成绩，500秒失败预扣不退。002改用实际只读GET/cache业务凭据并保存有界原始错误body；生产鉴权/白名单不改。v16只修API契约，freshbuild与v15逐字相同，按未变字节复用运行验证。

共享模型进程的retained slot/idle cache初态无法可靠认证（model-service-fairness-readonly.json），没有宣称已证结果memo或KV收益。因此002每role顺序fresh整套同配置依赖、Mock/Gateway和collection，前套全部关闭后才后套启动；同GGUF、flags、线程、单实例资源和四prime，不改Mock曲线或模型。新增目录全部计入384MiB/arm、768MiB/pair及全局24GiB提前保护。独立服务初态是两臂共同控制条件，唯一候选策略变量仍为取槽2/8ms，原支持/否定判据保持。

纯load账本口径保持500秒预扣，当前30612、启动002后31112；原授权的纯负载24小时与总工期分账。新全流程wall保守预测4000秒单独覆盖启动、探针、预热、排空、审计，服从原硬截止并按每12小时复核。它不加入或重置纯load计费、不挪用14640秒正式保护预留。所有后续成绩仍仅为非计分诊断。

003收尾后的决策证据（当前32012）：配对1/2无效，不能判断2→8收益。独立完整control8192提供真实事实：workflow/capacity697全部冷limit4、memoFalse，activekeys4/5/6/7为434/227/31/5；顺序采样modelpool used4/3/2/1为608/84/4/1（非同锁，不据89个较低值断言有免费容量）。rerank2ms超时644全部实际pool4/4，continuations1/2/3为576/66/2；另外embeddingpoolFull14。各组理想TPOT全归零贡献2.291835/2.105721/0.047249ms，只是本窗口上界，不预测恢复、更不能代入R3成绩。

同epoch1真实持槽完成均值：embedding26.563264ms（284完成）、continuation45.302401（1003）、spec46.349716（95）、vector1.259698（2060）、profile9.030010（剔除prime后1268完成，after active1右删失）。worker类别互斥但完成寿命可跨统计前界，独立atomic读不构成占用积分；helper calls、shared worker、slot owner与RPC不混计。真实阶段到达率仍未测。NEW dispatch→上游首正文1176.617991ms，handler→dispatch0.353988ms，各4096/4096，NEW辅助路径仍unknown/null。

下一选择仍限一次有效的小规模2→8比较：完整control已证明短等待拒绝触及真实共享池，延长最多6ms是最小可证伪调度变量；收益可为0，后门仍可能拒绝，NEW主阶段没有直接改善机制。新库存实现先仅对已观测active WAL原子临时文件有界重盘，不能泛化忽略历史/请求/目录消失；原003永远无效，新配对不得拼旧control。未先取得完整新配对和原预设信号，不启动65536复测、不扩并发/四臂矩阵。原支持/否定阈值保持，若不支持即淘汰本方向而不是连续扫等待值。
