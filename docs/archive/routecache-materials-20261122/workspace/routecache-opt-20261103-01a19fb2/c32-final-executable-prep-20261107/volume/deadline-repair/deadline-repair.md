# provision共享期限实现修复

原r2源码、旧计划和旧索引/收据另保留于本目录；完整r2此前已由root保留。此次只修`provision.py`与`windows_backend.py`的执行期限和有归属进度，不新增角色、权限、目标或容量。16项helper集合、18行容量/路径保持相同；生产网关源码不变。

用户已批准r2四项并授权继续修复普通实现。新源码是此授权范围内的停止控制修复派生身份，**不声称用户曾逐SHA批准这些新字节**。root仍须在实际批准/执行收据中将原r2批准、修复原因与新source/plan/seal身份逐项映射，不能重用旧SHA伪称未变。

## 实际派生接口

`provision.runtime_from_financial_origin({path,sha256}, nonce)`只读真实已发布provision `precharge-input.json`及其引用的**canonical** `load-ledger.jsonl`。它核唯一收费行SHA、event/phase_id/session_nonce/fee230，用收费行带时区`at_utc`精确转换纳秒，不以管理员启动或UAC返回时间重起时钟。

root以该函数返回值填入新派生计划的`provision_runtime`：schema为`routecache-provision-deadlines-v1`，含financial_origin、charged_at_unix_ns，以及原收费起点+180/+220/+230秒的work/cleanup/accounting_deadline_unix_ns。除此之外仍保留18对象路径、几何及完整工具身份表；传入`--approved-plan-sha256`的是实际派生文件SHA。

helper在构造真实backend前重新验证此来源和全部期限精确相等。当前base计划不凭此次修复改成APPROVED；真正执行派生还须root持有实际授权及资源准入。

## 截止与证据

- 每个创建/attach/身份/API映射/Storage/authority动作前后都核共享work截止。返回的created/attached归属先登记，再做返回后时间检查，所以晚返回的自有handle仍可准确收尾。
- Storage仅启动冻结PowerShell脚本。journal登记自有子PID/真实creation FILETIME；`communicate`只给剩余work时间，不给每卷180秒。超时仅停止该Popen持有的实际自有child，保留raw stdout/stderr及真实退出或UNKNOWN，不搜索进程名/猜PID。
- 第一个异常固定`effective_cleanup_end=min(first_error+40s, origin+220s)`；后续异常、authority失败和每个对象均不重新领40秒。仅detach这里已创建且已成功attach的原handle；existingC/E及其他对象不参与。
- 正常成功的handle关闭和最终确认仍在work180内；不能先把40花在普通关闭，再保留一份deferred40。晚关闭转FAIL并消费唯一异常额度。Storage实际退出未证的卷禁止detach；该writer状态保留UNKNOWN，不能以已请求kill替代已退出。
- 独立watchdog按上述更早cleanup end退出124，不依赖journal写入、不续期、不强停其他进程。同步API或inflight工作未回时，最后已fsync的意图和owned对象表保留为FAIL/attached UNKNOWN，不能据强退出声称完成。
- `provision-progress.jsonl`按动作意图/结果写入并fsync，单条64KiB、累计2MiB；记录精确目标、file ID/API物理映射、created/attached/detached/handle_closed状态。成功authority提交也必须在work截止内；本地结果与root真实退出码须共同核对。
- authority先于最后关闭写出，因此存在“authority已MOUNTED但随后关闭/确认失败”的可保留证据。root必须同时核真实exit0、本地`volume-manifest.json`及任何`provision-finalization-failure.json`、完整journal与期限后才能记provision PASS；不能只看authority.status。
- +230秒为既定含记账费用外界，不给work或cleanup再加10秒。实际root控制器沿同一原始起点观测；hard exit/超时不退款，不把未完成或附着状态变成PASS。

仅新增3个pure/fake-clock/process/backend测试：真实收费来源/不重置截止、剩余work Storage timeout及原始失败字节、晚attach登记后只清自有handle。未运行原23/65项、真实卷、服务或账本。本轮修复本身新增运行计费0；后续实际执行由root唯一控制。
