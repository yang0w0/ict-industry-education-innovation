# 库存修复与单次真实Qdrant专项收尾

**下一组完整ABBA：NO_GO。B24保留。** 本轮无AIPerf；旧ep32 A1失败组不能续B，未授权新组。

1. **已证实问题与最小补丁**：旧A1的35个Qdrant payload_index文件在stat时消失；旧scanner存在path stat与新handle allocation混拼窗口。v3同批量目录record取ID/EOF/allocation，动态目标同handle核身份；默认拒绝权限、替换、reparse、未知变化。compaction只是与文件消失相符的推断。旧A1停止/双节点排空保留；3个gzip EOF及observer closed/accepted false不修补，原裁决INCONCLUSIVE不改。

2. **动态文件及负向测试**：scanner 11项、retry16项、binding 7项通过。真实删除、同名替换、增加、父路径阻断/替换、junction、DACL/handle denial、hardlink、共享deadline和跨attempt父身份均按独立回执保留。

3. **完整扫描和重试耗时**：原16行/14唯一根全量口径静态parity=True；v3完整扫描5.171999999962281秒，旧实现11.48399999999674秒；实际受控删除后两次完整扫描/重试共12.969000000040978秒，低于原45秒。该重试是fixture真实文件操作，不冒充自然Qdrant重试。

4. **真实Qdrant覆盖范围**：专项 **FAILED_NONRETRYABLE_MIXED_MUTATIONS**；script=failed / passed=False，HTTP实际70/84次（非health 69/83），wall=63.06199999997625秒，业务流程未完成。全程实际同目标创建后消失197个；两次全库存完整=True，各次wall区间耗时=[18.64000000001397, 18.030999999959022]秒、扫描期目标生灭=[24, 90]。natural retry=NOT_OBSERVED_SYNTHETIC_RETRY_ONLY。覆盖事实 **OBSERVED_REAL_DYNAMIC_SCAN_OVERLAP** 与专项失败分开，不能据此判生产GO。

后续own collector失败：poll22 / attempt1 / scan0.17199999996228144秒 / 原始error18条 / unique路径9 / 类型{'entry_disappeared': 16, 'identity_mismatch': 2}。重复观测条目全保留；segment.json同名替换不在SST/LOG消失白名单，混合错误default-deny，不放宽规则、不重试专项。

5. **原资源口径**：原roots、三项dependency exclusions、硬链接物理ID去重、max(logical,allocated)、24GiB/32GiB及单臂门、192MiB报告与64MiB未知增长裕量均未降。错误保留typed完整snapshot且全量字段null；partial只作已观测下界。fresh库存事实与已观测最大值保守guard分开，后者不是真实峰值上界。

6. **能否容纳完整下一组**：最终全库存扫描时gate=22991758753 B；完整四臂forecast=2924431086 B；合计25916189839 B，24GiB门25769803776 B，余量-146386063 B。**最终全库存扫描时缺口146386063 B（非原子快照）**。旧A1、ir32实物与本轮准备文件已计入该扫描。结论 **NO_GO**：['complete_four_arm_forecast_exceeds_or_equals_original24GiB_gate', 'FAILED_NONRETRYABLE_MIXED_MUTATIONS', 'new_ABBA_group_not_authorized_old_ep32_failed_not_resumable']。

扫描后新增尾部文件没有冒充已在扫描值内；same-handle实际L/A字节另列finalization-tail.json。该处另加self/index2MiB预注册上界列保守current+future估算，完整2924431086 B预测不降低、也不对扫描缺口打折。既有64MiB未知/报告增长裕量的说明不改变扫描时点实际值。

预算：累计64662/86400秒，本次诊断计费250秒（失败不退），活动预留0；保护14640秒、C64预留1000秒不动，未预留6098秒。假设另行获准5200秒完整组后财务余额898秒，该假设不是准入或预留。

身份复用/历史保护=True；所有记录的本轮精确PID/create_time已退出=True；原34进程退出证据另存旧组。旧16+第17归档/恢复映射/原mtime/历史SHA保留；原路径读取前需恢复，恢复禁止覆盖。

按本轮授权停止。不推送、部署、清缓存、扩大归档或追加实验，不操作MC及其他任务。

专项自有存储采样/guard观测最大119803744 B，预注册监控门268435456 B；记录中的观测未越门。离散扫描不能证明间隙真实峰值或全时刻hard peak≤cap，沿用peak字段名不改变这一语义。
