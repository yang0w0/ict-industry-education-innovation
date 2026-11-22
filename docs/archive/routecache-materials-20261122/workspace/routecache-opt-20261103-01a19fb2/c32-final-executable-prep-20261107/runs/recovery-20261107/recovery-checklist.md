# 恢复验收清单

本次只读状态详见 `STATE-RECEIPT.json`。966份最终源码与交付manifest逐一相符，ZIP及manifest身份与原receipt相符；复用原全源构建、16包普通单测、核心race、新调度race、17模块检查、干净副本二进制一致及B24回退证据，不重跑旧套件。此前失败继续保留。正式provision及九业务阶段均未运行。

## 剩余必需项

1. 将真实r2批准、同范围deadline差分、新seal及独立bootstrap脚本身份显式绑定；保留原批准记录。
2. 验证现有受限token启动路径可行性；不得增权、取消受限token或用普通业务Popen回退。
3. 新鲜完整库存及30秒RAM准入；过去GO不能用于当前启动。
4. 唯一财务入口按session幂等执行转拨及各阶段预留/计费；首次provision实际charge起点固定全组9635秒，不因UAC或聊天恢复刷新。
5. provision、diag01、C32六臂DG/GD/DG、C64两臂串行执行；失败不退款，不增替补臂。
6. 完整指标及每对40%/30%门、资源/退出/身份/缓存/回源验收；L2为memory，不能称真实Redis互操作通过。
7. 全部必需验收通过后才交付两个目标分支，核远端提交及链接、最终账本和自有进程闭合。

## provision实际衔接

- `financial_provider.py prepare-provision`取得真实`precharge-input.json`引用，位置为`c32-final-control-20261107/finance-<nonce>/provision-receipts/precharge-input.json`。
- 从该引用调用`volume.provision.runtime_from_financial_origin(ref, nonce)`；此函数只核真实账本line并派生截止，不写账本。proof要求当前完整账本SHA仍等于付款后SHA，在provision完成前不得插入后续财务事件。
- 将静态volume-plan复制为独立运行输入，保持18行及16 helper，添加真实`execution_admission=APPROVED`、`ordinary_user_sid`、`provision_runtime`；计划SHA是运行输入身份，不篡改旧批准。
- 单次RunAs可信Python的固定argv：`-E -S -B volume/provision.py --plan <runtime-plan> --approved-plan-sha256 <runtime-plan-sha> --session-nonce <nonce> --execute`。保留原进程HANDLE与creation，使用隐藏窗口；外层使用同一付款起点+230秒，不重新给UAC窗口。
- 本地结果固定为`volume/runs/<nonce>/volume-manifest.json`，进度为`provision-progress.jsonl`；`provision-finalization-failure.json`存在则失败。权威manifest固定为`local-input/provision-manifest.json`。
- 成功必须同时确认原provision进程实际exit=0、本地终态完整且无finalization failure、18卷权威manifest与工具/卷身份相符。权威manifest在handle-close及最终本地确认前写入，不能仅凭其`MOUNTED_NOT_ACCEPTED`状态判成功。
- 只有上述真实成功后，才用真实本地收据结束provision PASS，绑定host真实manifest/session，然后从普通bootstrap唯一启动host/coordinator。

## 停止规则

任何正式阶段失败、权限拒绝、身份漂移、截止耗尽、资源门失败或卷/进程退出UNKNOWN即停止后续阶段。仅释放未消费预留；已收费不退款。保留所有失败、backing、WIP、B24、23归档及恢复映射；不操作MC或其他任务。没有完整必需验收不得标记项目完成或推送最终默认版本。
