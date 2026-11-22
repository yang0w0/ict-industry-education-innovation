# 第17份归档与冻结ABBA收尾

状态：**STOPPED_BEFORE_ACTIVATION**；裁决：**NOT_EVALUATED**。B24继续保留。

仅授权第17份原件无损归档；旧16份映射/归档/历史SHA不变。原路径读取前须恢复，恢复禁止覆盖已有文件。

第17份归档7309708 B，SHA256 `7b2d383280acac95ad6e8bb90b19fb6ae4d665ee71600c90855a79a453299d2a`；解压回核原文118631831 B及SHA `4524353fa589e65ab2d342496e3d0f98601bc03f5c427d0c07ffab17aaf9499c`通过，恢复映射/原mtime/删除前回执已持久保存后移除原件。

| 臂 | 状态 | TTFT 均/P50/P95/P99 ms | TPOT 均/P50/P95/P99 ms/Mock单位 | 成功RPS | 快MISS TTFT/TPOT P50 ms |
| --- | --- | --- | --- | --- | --- |
| A1 | NOT_RUN | NOT_RUN/NOT_RUN/NOT_RUN/NOT_RUN | NOT_RUN/NOT_RUN/NOT_RUN/NOT_RUN | NOT_RUN | NOT_RUN/NOT_RUN |
| B1 | NOT_RUN | NOT_RUN/NOT_RUN/NOT_RUN/NOT_RUN | NOT_RUN/NOT_RUN/NOT_RUN/NOT_RUN | NOT_RUN | NOT_RUN/NOT_RUN |
| B2 | NOT_RUN | NOT_RUN/NOT_RUN/NOT_RUN/NOT_RUN | NOT_RUN/NOT_RUN/NOT_RUN/NOT_RUN | NOT_RUN | NOT_RUN/NOT_RUN |
| A2 | NOT_RUN | NOT_RUN/NOT_RUN/NOT_RUN/NOT_RUN | NOT_RUN/NOT_RUN/NOT_RUN/NOT_RUN | NOT_RUN | NOT_RUN/NOT_RUN |

两配对改善、七项保护、共同3%收益均NOT_EVALUATED/UNKNOWN；候选未获性能裁决，不能判为性能REJECT。缺失值保持null，未用0ms/0RPS填充。

P50与快节点MISS见上表及两对七保护。60秒后模型更新仅报告SUMMARY中epoch≥3实际读取的可见版本/反馈；完整驻留、发布/过期总数仍UNKNOWN。

- A1：UNKNOWN；可见版本 []；完整观测见result.json。
- B1：UNKNOWN；可见版本 []；完整观测见result.json。
- B2：UNKNOWN；可见版本 []；完整观测见result.json。
- A2：UNKNOWN；可见版本 []；完整观测见result.json。

重新准入实际库存gate 22735435178 B，加完整四臂2924431086 B，24GiB门内余量109937512 B。

30秒稳定内存准入首样本14158188544 B，要求14495514624 B；实际采样时长0.0秒。首样本低于门槛即停止，未完成30秒稳定检查，不能记为通过。

累计63112/86400秒（历史继承22402＋后续40710）；本组实际计费0秒，纸面预留0秒，当前活动预留0秒；保护14640秒、C64预留1000秒；未预留7648秒。失败费用保留，不退款。

证据身份复核：True；账本复核：True；自有精确进程退出复核：True。

最终准入失败项：['prearm_stable_memory']。

原FAILED_STARTUP组和eq32诊断数据保留。本次不追加实验、不改门槛，不推送/部署/操作MC或其他任务。Mock工作单位不代表真实模型token；单组ABBA不认证真实模型、跨轮稳定性或C64。
