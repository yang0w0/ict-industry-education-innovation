# R2 D 离线验收草案

本轮只写新 R2 D 输出，R1 保持停放。D 没有 source 副本，已读新 baseline 契约；没有扫描整个旧仓库或修改成员源码。

按协调者最新优先级，已先交`mechanism-plan.json`及相同的`mechanism-config.json`：Q_OFF不加flag，Q_ON同时启用原Mock已有的`-diagnostic-timings`和`-stage-timing-header`。两臂统一打开既有info/access/decision日志，其余报告M7配置不改，差异在`mechanism-config-diff.json`。每臂原前缀32请求、最多C8、128输出、无生成预热/L3、总180秒、GOMAX4，预检与owned-handle收口明确；行政HTTP另计。仅反馈元数据组功能资格，不是单旗因果或C128计分。`mechanism_plan.py`无执行能力，当前没有fixture执行器，也未获运行票。

`READINESS-R2.json` 与 `BENCHMARK-R2.json` 预声明调度单独、L3 自身诊断和最终组合三个阶段。调度与最终组合各至少三独立配对，含正反序；每一对及完整汇总必须同时满足未经四舍五入的 P99 改善≥30%、P50≤同期 RR。历史 cap 只作参考，不用低于30%的尾改善交换中位数。

普通文件复核从原 `requests.csv` 按 nearest-rank 重算：B0 为1566条，P50=634.4481999999999/P99=2213.7234；M7 为1624条，P50=1041.142/P99=1552.2748，P99改善29.87946009876392%、P50退化64.10197%，旧结果双门失败。M8_serial1558条的P50=747.7036999999999/P99=2757.8372999999997。native receive RPS+7.12369%和N/60+3.70370%分别列出。完整 raw/native/阶段关联复审尚未执行。

`ROOTCAUSE-R2.json` 记录快节点流量增加同时排队由约37ms增至约604ms的关联，尚不声称某条源码是原因。旧串行L3的1558 lookup、696 busy、524 embedding RPC、389 rerank RPC及阶段计数不可混作一个分母。另一诊断组 rerank work P99≈669.7ms，不能拿其1561条样本拼到主组1558条；缓存首正文缺测24条仍为UNKNOWN。

原 AIPerf0.13.0/C128/60秒、128服务端输出单位、四个原语义seed、CPU策略、独立快2慢2旧Mock及全部启动/尾/错误样本保持。闭环各臂自然消费不同长度的同一冻结输入前缀，不能截成较短公共集。M7诚实包含M4/M5，最终L3保留非命中exact层；不为独立开关重构挤占主线。Mock是问题片段加词表，不能使用R1的x128断言或把0业务错误当语义GT。

`COUNTEREXAMPLES-R2.json` 给出精确30%边界、P50交换、配对重用、输入删尾、查询skip伪加速、memo错误键、低召回及取消/join反例。`test_r2_acceptance.py` 有九项可运行草案，未执行。

`r2_acceptance.py` 只处理文件，不启动进程或网络；须新R2工单才执行。它检查精确有理数门、完整CSV前缀/失败/实际并发、配对独立身份及控制者证据收据绑定。数值通过仍明确依赖另行独立核准的raw/native/Mock证明/生命周期收据，不能从布尔标记造真实资格。`r2_plan.py` 仅生成固定阶段排程，没有执行入口。工单与证据适配schema在`contract-proposal.json`，尚待协调者冻结，不新增M0字段。

当前仅普通文件读写、哈希、算术及语法核对获准；外部验收器、控制器、单测、Go/gofmt/build/race、HTTP/native/服务/pprof/发压全部NOT_RUN。候选配置和源码清单到达后再定向静审。实际窗口由唯一协调者下新R2票，旧票无效。
