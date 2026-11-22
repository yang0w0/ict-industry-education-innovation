# C30联合验证与解析修复：最终交付

原解析器八臂原生AIPerf对照已完成，13449条请求全部保留。最小解析补丁另用真实embedding/reranker/Qdrant/Mock的正常Lookup→LookupSemantic验证，实际恢复318/544次历史机会；没有把补丁混进主八臂，没有把历史机会或功能结果当性能成绩。

## 三个基线的答案

|比较|正序TTFT P99降低|反序TTFT P99降低|正序平均TPOT降低|反序平均TPOT降低|裁决|
|---|---:|---:|---:|---:|---|
|D/A：DG22完整缓存 / B24关缓存|43.14%|39.67%|31.96%|33.82%|两对数值均达30%/20%；A波动8.69%>5%，且CPU/RSS相对门失败，不能判通过|
|D/B：两边均完整缓存|35.61%|39.74%|9.24%|14.85%|P99达30%，TPOT未达20%；B波动3.85%合格，仍未达到双目标|
|D/C：同轮DG22开/关缓存|2.61%|-4.05%|23.28%|26.63%|未守住：首对D=487.578ms>479；反序D=474.240ms>C=455.779ms。C波动9.38%亦超门|

A/B都是B24网关，不是比赛直连。逐对判断，不以两对平均掩盖失败；原B24基线保留，旧9.0187001%噪声裁决保持。没有触发独立新输入顺序的正式复验。

|DG22完整缓存臂|全请求|HIT数/TPOT|MISS数/TPOT|全请求平均TPOT|同轮关缓存TPOT|
|---|---:|---|---|---:|---:|
|D正序|2007|451 / 0|1556 / 15.317900|11.875761|15.479056|
|D反序|2159|560 / 0|1599 / 15.344899|11.364749|15.488992|

TPOT单位ms/Mock工作单位。MISS仅快约1.04%/0.93%，全请求改善主要来自正确HIT的单次完整回放；不是后端模型生成加速。各臂请求等权HIT/MISS/其它状态分区重构均与全请求平均值相符。1775个主实验实际HIT均完成来源适用性与Do=0验真。

[主实验完整结果](../dg22-cache-c30-infra2-20261105/MAIN-RESULT.md) · [原生JSON/CSV/实际CLI/逐请求索引](../dg22-cache-c30-infra2-20261105/results-recovery-01/evidence-index.json) · [逐对裁决](../dg22-cache-c30-infra2-20261105/results-recovery-01/verdict.json) · [全部门与比较CSV](../dg22-cache-c30-infra2-20261105/results-recovery-01/comparisons.csv)

## 544次历史机会实际恢复了多少

|旧臂分母|原解析正确HIT|补丁正确HIT|仍回源|
|---|---:|---:|---:|
|② 282|0|164|118|
|③ 262|0|154|108|
|合计544|0|318（58.46%）|226|

固定输入ID去重为169/297（56.90%），any/every occurrence两种定义均169；没有把去重分母与出现次数分母混用。两组各21个实体、数值、范围及隔离硬负例全部MISS，错误HIT和UNKNOWN均0。

原/补实际Mock调用分别569/251：各包含4次初始化、21次硬负例；机会查询回源544→226，准确少318次。所有实际HIT为Do=0，每次MISS为一次真实完成的Mock调用，计数与Mock原始状态及SSE逐条对账。

仅两处M8解析/规范化overlay：补足明确配置事实的关系/词法识别，以及默认状态和完整词汇覆盖，使原有尾句规则能够生效。阈值0.55、margin0.05及七维隔离未改；在线匹配没有使用固定输入ID/标签/标准答案。372次query的embedding模型输入改变，reranker原文不变，不声称dense分数数学不变。四个来源的原始问题、正文、slots、实际模型输入和真实512维向量相同；完整缓存值SHA因响应id/created元数据不同而不同。

代表性正常lookup结果：

- 000016“跨实例共享缓存…有效多长时间？我只需要了解这一配置”：missing_slot→accepted，score/margin=0.967459533，真实point ID已记录，Do 1→0。
- 000071“L1缓存最大条目容量”：missing_slot→accepted，score/margin=0.914210965，Do 1→0。
- 000038“单批重排候选条目上限…我只需要了解这一配置”：仍target_mismatch，Do 1→1；没有把事实槽修正等同于最终HIT。

剩余226次明确保留：target_mismatch147、slot_conflict75、low_score4。纯解析兼容322不是实际恢复数；真实分数门额外拒绝4次，因此最终为318。

此处只有四条正式查询前已可见的真实初始化来源，查询MISS的答案均未写入缓存。没有复制历史后续竞争候选或复刻旧闭环时序。因此318是受控正常lookup中的实测恢复次数，不代表历史C30会多318个HIT，也不是补丁TTFT/TPOT成绩。Mock合成回放正确不代表真实模型事实答案正确。

逐条原/补配对及真实候选ID、分数、判门、Do（原始记录路径 `../pf30v2/analysis/paired-recovery/paired-recovery.csv`） · 机器可读恢复结果（原始记录路径 `../pf30v2/analysis/paired-recovery/functional-recovery.json`） · 独立原始证据验真：原解析（原始记录路径 `../pf30v2/analysis/independent-original`） · 补丁（原始记录路径 `../pf30v2/analysis/independent-patched`） · [最小补丁](../../../../../../deliverables/routecache-c30-20261106/variants/DG22-to-parser-P.patch) · [功能冻结计划](functional-infra2/plan.json)

## 资源、费用与保留的失败

先只读复核，八臂原预测634MiB不变，缺口约106.68MiB。经用户批准，21份相同dataset.dat原路径改为硬链接，全部原路径/字节/SHA保留；实际净释放303419392字节（含审计增长，约289.36MiB），恢复映射及物理ID不可恢复边界均保留。各次启动仍重新过内存、库存、磁盘、归属门，没有移出库存范围或清理共享服务，没有操作MC等其它应用。

- 首次八臂准备漏运行配置哈希，AIPerf启动前失败，250秒保留；独立infra2修运行契约和完整缓存参数复制后，原解析器8臂成功计2000秒。
- 首次功能阶段长路径布局建Qdrant集合失败，未启动Go/lookup，1500秒保留，所有自有进程已退出。长路径为高置信推断，具体失败syscall未获日志证明。
- 短目录pf30v2新命名空间功能阶段成功，独立1500秒计费；514MiB预测、64MiB编码输出硬界与全部资源门通过。旧失败文件、计划、日志不改不删。
- 本次续接共计5250秒，累计56012/86400秒。保护14640秒、C64独立待用1000秒保持，真正未预留14748秒。

所有功能自有进程已退出。主实验已核对峰并发30/worker4/RP2；功能C1无网关/AIPerf，不混同。DG22全局精确accepted训练计数因冻结网关没有公开快照而UNKNOWN，记录的是实际学习锚、逐cell可见fit/cal与覆盖/下界，submitted不冒充accepted。

空间方案及恢复映射（原始记录路径 `storage/PROPOSAL.md`） · 实际空间回执（原始记录路径 `storage/application-receipt.json`） · [首次功能失败](functional/failure-receipt.json) · 短路径见证（原始记录路径 `functional-infra2/path-witness.json`） · 成功功能关闭证明（原始记录路径 `../pf30v2/owned-closure.json`） · 最终复核（原始记录路径 `final-verification.json`）

未测C64、比赛直连、真实PPU/Qwen模型；本轮没有正式保留DG22或发布补丁。后续执行提示词（原始记录路径 `next-execution-prompt.txt`）属于交接草案，不是本轮已执行内容。
