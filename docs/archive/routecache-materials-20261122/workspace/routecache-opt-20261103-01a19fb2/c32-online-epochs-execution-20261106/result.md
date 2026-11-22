# 精确16份归档成功；ABBA在A1依赖启动失败后停止

**归档PASS、完整资源准入PASS；A1的Qdrant创建collection返回HTTP500/OS error3，尚未启动网关、四条初始化生成或AIPerf。B1/B2/A2均NOT_RUN，没有重试。候选性能NOT_EVALUATED，不能记为REJECT或CONDITIONAL_KEEP。** B24及旧实验结论不变。

## 实际四臂及配对数值

| 臂 | 状态 | 原生发出请求 | TTFT均/P50/P95/P99 | TPOT均/P50/P95/P99 | RPS/Mock工作单位每秒 |
| --- | --- | ---: | --- | --- | --- |
| A1 | FAILED_STARTUP | 0（控制流推导未启动） | NOT_RUN | NOT_RUN | NOT_RUN |
| B1 | NOT_RUN | 0（未dispatch） | NOT_RUN | NOT_RUN | NOT_RUN |
| B2 | NOT_RUN | 0（未dispatch） | NOT_RUN | NOT_RUN | NOT_RUN |
| A2 | NOT_RUN | 0（未dispatch） | NOT_RUN | NOT_RUN | NOT_RUN |

直接原生计数器未创建，指标JSON保留null；0请求不是伪造的独立计数器读数。两对改善百分比、七项2%保护、共同3%收益、P50/快节点MISS/HIT/MISS分布及60秒后模型更新全部未评价。没有任何600秒测量窗口，不能报告0ms或0RPS，也不拿旧D/G指标填表。见失败指标及分母（原始记录路径 `postrun/failure-metrics.json`）和[说明](postrun/failure-metrics.md)。冻结裁决v2未改，未对不存在的四臂数据调用性能判定器。

## 归档实际结果与恢复

- 按用户批准SHA `665d72da8d2f683b73e052bfb9a96a759182d706b3dc5e26b7e9f50b46f55e69` 的16份清单和execution_order严格串行处理；未增加第17份、未清Go缓存。
- 同Python3.14.4/zlib1.3.1.zlib-ng、gzip level6/mtime0/空filename。每项源READ+DELETE独占、目标CREATE_NEW及只读降权保护，完整source/gzip SHA+长度+解压roundtrip通过；不可变恢复映射和delete-ready均fsync先于原句柄disposition。前序归档保护保持至批次持久回执完成。
- 原文3,348,926,833 B→归档242,337,276 B；实际逻辑净省 **3,106,589,557 B**、allocated净省 **3,106,598,912 B**；逐文件取小的保守净省 **3,106,583,109 B**。这些净值不扣本轮新工具/回执体积，真实准入已将新增项计入库存。
- 新归档仍在原RouteCache扫描根内；旧报告、失败状态及原SHA清单未修改。实际逐文件几何/净省（原始记录路径 `archive-completion.json`）、[批次回执](archive-tool/state/batch-receipt.json)、原批准恢复映射（原始记录路径 `../c32-online-epochs-space-plan-20261106/restore-map.json`）及每项state/rank/restore-map.json均保留。
- 工具15项完整合成＋3项最终定向补测通过，含14个中断边界、校验失败保源、目标不覆盖、部分目标保留停止、重复执行和恢复字节/mtime。恢复入口见[归档工具契约](archive-tool/CONTRACT.md)；它禁止覆盖现有原路径，明确不恢复原NTFS FileID。本轮没有为了验证恢复而再次生成16份大原文。
- 实际NTFS写入期间allocation会大于简单ceil(gzip/4096)，回执同时保留close前和close后实值，没有把预测roundup冒充实际峰值。

## 运行准备和真实准入

四G arm适配保留原NativeStack、双Mock、完整缓存、四初始化、native C32/4workers/2processors/600s/grace120/cap48000及原停止排空/计费。A保留原P；B仅增加online_epochs/64cell/256samples三项配置。observer只替换TASK_BASE一个literal，其余字节/caps不变。真实启动绑定与4臂离线装配测试通过；离线fixture禁止网络、端口和实际服务。准备时的Read1 fixture失败与修复日志、各次plan快照均保留，不追认为真实服务启动验证。

有界reporter通过8项测试、旧G只读fixture与4个实际protocol核验；fit/cal计数宽度从3扩到5，发压前容量v2重算 **189,076,632 B≤192MiB（201,326,592 B）**，整组增长仍2,924,431,086 B。请求与反馈不丢行、不截断异常；B cell输出明确是每20秒最后一次真实读取的两节点投影，完整驻留快照UNKNOWN。详情：[report-contract](reporter/report-contract.json)、容量v2（原始记录路径 `reporter/capacity-v2.json`）、准备冻结（原始记录路径 `preparation-readiness.json`）。

归档、runner和reporter全部准备后才执行原库存函数，原13唯一根＋candidate工作树、原排除项和硬链接去重不变；底层自动alias仍保留（实际16条root记录/14唯一根）。结果：

| 发压前项目 | 实值 |
| --- | ---: |
| gate=max(唯一逻辑,唯一allocated) | 22,722,216,086 B |
| 完整四臂增长（含B日志、192MiB报告、64MiB未知裕量、49,167,026 B归档瞬时） | 2,924,431,086 B |
| 原24GiB门下预测余量 | 123,156,604 B |
| 30秒稳定检查实长 | 30.015s |
| 稳定样本可用内存最小值 | 19,659,489,280 B |
| 原稳定门 | 14,495,514,624 B（13.5GiB） |

库存errors=0、所有权、预算、磁盘及资源门通过，A1激活前又执行原per-arm同规则门。没有用旧95,594,074 B预测余量当通过，也没降低任何门槛。legacy resource helper自带旧TARGETS只是继承元数据，本组唯一性能裁决仍为v2。

## 启动失败：证实点与边界

直接观测：Qdrant PUT collection返回HTTP500，原始body为`Service internal error: 系统找不到指定的路径。(os error 3)`；对应5号有界HTTP错误记录。此前4次503是依赖模型加载健康轮询，已通过ready，与最终失败分开。

最有根据的解释为新运行根过长导致Qdrant内部原子写路径兼容问题：新storage root124字符、旧有效根84字符；实际payload_storage目录229字符，其config未写成；按同版本依赖临时文件布局推导路径260字符（不含NUL），旧约220。**这是源码支持的强推断，实际失败OS调用与随机临时路径没有trace，仍未直接证实。** 完整日志、源码版本边界与引用见[STARTUP-FAILURE.md](postrun/STARTUP-FAILURE.md)。未启动Qdrant对照、未发新的RPC或性能负载验证假设。

离线fixture把collection创建响应设为成功，未覆盖实际嵌套路径，是明确的准备覆盖缺口。下一步最小改动应局限于全新自有campaign的短物理根及路径预检，不碰网关算法/Mock/cache/权重；先完成离线修复，再另行决定依赖启动验证及新的计费组。本轮不改失败目录、不覆盖证据、不重试。

## 清理与实际预算

实际仅启动qdrant、embedding、reranker、快慢Mock五个角色；gateway和原生AIPerf没有启动。五角色均已退出，含各级控制器共13个PID/create_time独立核对：存活0、UNKNOWN0，检查未发送任何进程信号、未操作MC/其它任务。原CTRL_BREAK的0xc000013a退出码原样保留；不能当正常业务成功。

双Mockstop前实际探测passed=true、before_Mock_stop=true，completed/failed/inflight/waiting/decoding_tokens均0。generic role-closed的semantic_drained=unverified、window的snapshot_failure/cost_incomplete等原值仍在，不能因此将失败启动追认为完整测量。见进程退出复核（原始记录路径 `postrun/process-cleanup.json`）、[独立启动/清理证据](postrun/startup-cleanup-receipt.json)。

| 账目 | 秒 |
| --- | ---: |
| 原累计 | 61,562 |
| 本组纸面预留（与计费分开） | 5,200 |
| 实际A1失败激活计费 | **1,300** |
| 已释放未花预留 | **3,900** |
| 当前组预留 | **0** |
| 实际累计／总限额 | **62,862／86,400** |
| 保护／C64预留 | 14,640／1,000 |
| 未预留余额 | **7,898** |

原账本前缀SHA不变，仅追加本组授权的reserve/charge/close事件；失败启动按原1300秒规则保留成本，不退还、不覆盖。见[预算对账](postrun/budget-receipt.json)。最终只读库存快照gate22,756,957,289 B、errors0；这是失败后库存，不构成重新准入或重试授权，少量收尾索引随后落盘计入下一次真实库存。

候选来源453项和正常二进制未变，Windows race21项及负对照复用，未重跑；最终577项冻结记录再次哈希通过。B24保留，无提交、推送、部署或追加实验。到此按失败停止规则结束。
