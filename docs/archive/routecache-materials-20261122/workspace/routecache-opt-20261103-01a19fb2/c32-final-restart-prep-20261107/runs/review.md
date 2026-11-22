# 唯一增量决定：新增230秒转拨及一次新建卷尝试

状态：离线准备完成，未获增量批准，未转拨、扣费、取真实锁、建卷、启动服务或压测。

本次材料在独立新包，旧包与失败记录保持原样。

- 唯一决定文件（原始记录路径 `INCREMENT-DECISION-final.json`）
- 唯一入口（原始记录路径 `../executor/restart_entry.py`）与封存（原始记录路径 `package-seal.json`）
- 完整源码差分（原始记录路径 `SOURCE-DIFF.patch`）、身份表（原始记录路径 `SOURCE-DIFF.json`）
- [临时财务验证](finance-validation/FINANCE-RECEIPT-final.json)、[入口验证](entry-validation/ENTRY-RECEIPT.json)
- 真实装配默认dry（原始记录路径 `ACTUAL-ASSEMBLY-DRY.json`）、[未批准执行拒绝](OFFLINE-REFUSAL-RECEIPT.json)
- [源码证据复用](SOURCE-EVIDENCE-REUSE.json)：966项身份一致，构建/race/干净副本/B24回退不重跑。

新会话：`8afe815050d24c739fea115df1f4bdc7`。
源码seal SHA256：`24b1c1aa2e53322c9e58ec7fbb1fee27d9d4e02a8792a5cf45744b362e512729`。
决定文件SHA256：`6de1f91542e7a4855f4a0c8f21e6ccca9f016516906a2e2521c7afbe8ab8a856`。
入口SHA256：`fe867ce11a50589d149fe8239fbc03ea11a211f3bfab5bbb04b60bf99ad7300e`。

| 预算 | 当前实际 | 批准并转拨后 | 新组全部消费后 |
|---|---:|---:|---:|
| 累计消费 | 65142 | 65142 | 74777 |
| 未预留 | 8405 | 8635 | 0 |
| 保护 | 11853 | 11623 | 11623 |
| C64专项预留 | 1000 | 1000 | 0 |
| 活跃预留 | 0 | 0 | 0 |

完整有限计划9635秒：建卷230＋真实L3/停止605＋C32六臂7800＋C64两臂1000。按阶段预留和计费，失败不退款，不补臂，不第二次建卷。原2787秒已转拨、原230秒失败费均保留；本次只增230秒，不重复旧转拨。

十八卷路径/几何、十六项管理员helper、180秒工作/最迟220秒清理/230秒外层、全组9635秒和26GiB early/32GiB hard、原内存/磁盘余量与业务/性能门均不变。C32每臂600秒、并发32、4worker、2结果进程，DG/GD/DG逐对要求P99改善至少40%、全请求平均TPOT改善至少30%；P50、RPS、分母和错误完整报告。C64按原短测单列。

旧RunAs的取消历史和原HANDLE/PID/exit仍UNKNOWN，缺失的就是原ShellExecute返回或可核的取消/退出回执。未见进程不能补造该回执。已用原16helper/plan/proof SHA和原纯校验函数证明：旧付款proof固定的完整账本SHA已失效，旧精确请求即使迟到启动，也会在任何卷API和日志根创建之前拒绝；180/220时限亦已过期。本次不将取消UNKNOWN改判成功。

执行前先重核旧源/proof/进程/目录和账本，取得既有global byte0排他锁后再复核；失败不收费、不启动。当前锁owner未查询，本轮不声称实际互斥准入已通过。新组Mutex及永久O_EXCL marker贯穿本次入口，拒绝重复启动；建卷完整闭合后到host重新取byte0间没有业务运行，第三方抢锁即失败，不把跨PID交接称连续持锁。

默认入口只读，命令可直接审查：

```powershell
Set-Location -LiteralPath 'workspace/routecache-opt-20261103-01a19fb2\c32-final-restart-prep-20261107'
python -X utf8 -B executor/restart_entry.py --index runs/pending-entry-index.json --approved-index-sha256 28ccd169639fd8362459ca5b46dfaaba813668bd0bc6f0928c61c6345482fafc
```

用户只需对本页绑定的唯一增量回复“批准本项”或“不批准本项”。原四项技术批准从原实际grant继承，不能重写为用户曾批准新SHA。

收到真实批准后，由已实现的[回复记录入口](record-increment.py)用原始回复文件及带外SHA生成不可覆盖的新grant、approval、finance packet和actual entry index；该步骤仍不写财务。实际执行必须同时提供actual index SHA、入口SHA和actual grant SHA，模板/PREP或测试grant均拒绝。生成真实回复材料是绑定新回复，不是待实现的新入口。

新鲜完整空间、增长预留、30秒稳定RAM、预算及真实锁必须在批准后由唯一入口再验；本轮没有可复用的资源GO。线程修复只经离线验证，真实RunAs/卷/L3/停止/性能均仍NOT_RUN。项目尚未完成；全部必需项通过后才发布到两个指定分支。
