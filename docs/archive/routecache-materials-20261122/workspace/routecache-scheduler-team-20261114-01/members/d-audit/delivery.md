# D-audit 离线交付

本轮只写本目录。未改任何成员、基线、旧证据或生产源码，未启动服务、HTTP、Go、native 或负载。`CHANGES.json` 记录本轮新增文件的前后 SHA；`delivery.patch` 相对本目录应用，只包含列明的审计文件。协议仍是可评审提案，不是运行工单。

`audit_evidence.py` 实读旧六臂的108项清单、2880条业务和24条 primes，重算原始 SSE 首正文/末正文及客户端指标、输入顺序和调度日志，结果为文件证据一致。S1/S2 共960条完整响应均有 usage/finish/DONE，全部缺 `mock_diagnostic` 和 `timings`；服务曲线均记录 `backend_timing_unavailable`、source none。缺测时的默认单位标签不能被当作实际单位冲突。

旧640次增强评估因4候选不满足旧二候选范围而跳过，但745次 lowest_cost 与215次 tie-break说明基础 weighted_cost 在工作。旧性能比较仍描述该配置，不能用它证明正常 general-N guard 的收益，也不能把≈0都归因于DG。固定fit/cal与60秒有效期只作源码契约推论，600秒未测。

`READINESS-GATES.json` 将P1a A/B时序、P1b M7纯组件和P1c集成分开。A/B功能资格无需等待C统计方案或未来resource_group评分。`BENCHMARK-PROTOCOL.json` 预声明均质、异构、偏斜、混合长度、突发、C32/C256和600秒阶段；每场景固定输入/画像/开关/冷态、四primes和完整失败分母，启动样本保留。严格完整输入的固定ledger与600秒固定arrival/cap实验分别命名，实际在途必须报告。RR对比、原weighted_cost增量对比、直连问题分开。

`C-PROPOSAL-REVIEW.json` 独立算出strict_family的N2/4/8最低cal79/159/319；旧7.565RPS在N4每cell乐观60秒仅56.74条，TTL60不可达。当前提案已保留pending跨窗，不能继续误报每10秒无条件替换。经验残差最大值方案可作默认关闭研究启发式，但不能宣称family保证；模式、节点/cell局部目标前角色、不可变代次和过期回退须显式。18.5秒理想估算漏了完成可见延迟，冷态fit也可能不足。协调者已用`CONTRACT-03-M7.json`冻结独立组件边界，尚不代表源码或运行合格。

`A-STATIC-REVIEW.json` 对指定七文件及前后哈希接收，结论`ACCEPT_FOR_NARROW_TEST`。默认false、发布前冻结、短锁只复制标量、原同钟N步窗口和最终usage附加未见静态阻断。兼容字节、race、取消/最终commit及开销均未动态验证。

`B-STATIC-REVIEW-rev1.json` 固定rev1补丁SHA，结论阻断：Mock N1仍拒绝，冲突重复键/跨事件共识尚未证明失效关闭；真实timings旧N−1分支必须保持。另列A文档要求stop而B正例无finish的契约一致性依赖。没有阅读清单外collector源码或代替B修复；修订须由协调者提供新清单后接收。

`COUNTEREXAMPLES.json` 和 `test_audit_evidence.py` 是有明确输入与断言的测试草案；Python草案未执行，更不是生产资格。文件语法和实际离线证据复核记录于`offline-checks.json`。

最窄可立即重复的普通文件检查（从本目录执行）：

```text
python -B audit_evidence.py --evidence-root <absolute-old-02-root> --output <absolute-D-audit>/evidence-audit.json
```

Go/gofmt/build/test/race、真实HTTPAdapter/handler测试及native资格都须协调者在本团队tickets内下发有边界的工单。A的窄检查见A静审；B须先处理rev1阻断；P1b可独立票据执行。候选C32/C256/600秒和真实GPU全部`NOT_RUN`，不预设性能提升。
