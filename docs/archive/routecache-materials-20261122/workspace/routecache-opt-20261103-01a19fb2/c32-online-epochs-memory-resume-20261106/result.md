# 内存恢复观察与唯一冻结ABBA结果

状态：**STOPPED_ACTIVATED_GROUP**；冻结v2裁决：**INCONCLUSIVE**。B24继续保留。

一次只读观察共1个样本，持续0.0秒，首次恢复样本即结束观察。只有一次完整准入；30秒稳定内存通过为True。

A1在原生benchmark启动至终态的508.681854秒wall区间失败；该区间包含失败终止清理，不是发出窗口或RPS分母。未完成600秒，B1/B2/A2均NOT_RUN，未重试。

失败为live_inventory_nonretryable_error，一次扫描28.90600000001723秒记录35个Qdrant payload_index .sst/.log文件stat时FileNotFoundError2；完整logical/allocated/gate均null。部分字节不能证明持续容量门通过，也未证实超过容量门。动态文件消失与compaction相符仅为推断，根因未确认。

已持久完整解码行：processed export 16548；两个raw文件合计16558；SSE end记录16560。三方完成交集16548条。全部已发/已完成/错误总数UNKNOWN，不能将残存记录数当完整计数。

| PARTIAL_UNACCEPTED完成交集描述统计 | 均值 | P50 | P95 | P99 |
| --- | ---: | ---: | ---: | ---: |
| ttft ms | 294.21078691080487 | 318.7549 | 489.27086999999995 | 512.22151 |
| tpot ms | 12.576073034156133 | 13.556280118798043 | 24.01013840484363 | 24.542370294600136 |
| request_latency ms | 928.4784305293691 | 952.9375499999999 | 2086.52985 | 2343.6167930000006 |

统计仅含16548条已导出、raw有HTTP200/DONE、observer完成标记的交集；不含未完成/缺失/未匹配请求。gzip/JSON流完整性错误3项保留。以上不是可验收的全请求指标。

正式TTFT/TPOT/RPS与快节点MISS P50不可验收；无标准profile_export_aiperf.json及合并raw聚合，RPS保持UNKNOWN。两个observer status closed/accepted未通过。

按冻结v2因完整性/指标缺失裁决INCONCLUSIVE，两配对改善和七保护NOT_EVALUATED；候选online_epochs未运行，不能判为性能REJECT。P50只有上列失败A1完成子集描述值。60秒后仅A frozen运行，B模型更新UNKNOWN_NOT_RUN，没有完整模型query汇总。


累计64412/86400秒；本组实际预留5200秒、实际计费1300秒，终态活动预留0秒。保护14640秒和C64预留1000秒不动，未预留6348秒。历史继承22402＋后续实际计费42010；失败费用保留，不退款。

身份保护复核True；精确进程退出复核True；账本复核True。完整原生字段、逐请求及20秒/cell/配对表见report目录，未知值不补0。

旧FAILED_STARTUP组、eq32诊断、第17份归档及旧16份恢复映射/历史SHA保留。旧原路径需恢复后读取，恢复禁止覆盖已有文件。Mock单位不是模型token，单组不证明真实模型、跨轮稳定性或C64。

按冻结规则裁决后收尾，不追加优化实验，不推送、部署或操作MC及其他任务。
