# L3 私有观测候选与单次 Go 申请

状态：离线收尾；M11 独立评审、签票与全部 Go 产品 oracle 尚待执行。最终包的源、申请、清单与控制器 SHA 见 FINAL-RECEIPT.json。旧版材料保留在 history，旧891资格只作父版本参考。

本次导出修复按实际 normal / reuse_enforce 分支解释阶段；明确早停后的后续阶段与另一分支不适用；粗终因、缺失或非法记录保持未知。候选 A REJECT、B PASS 与最终 HIT 可以同时保留；request_lookup_outcome 只由最终请求事件确定，阶段 any(REJECT) 不能代替请求失败。fixtures/exporter/controls.json 与 Python 输出仅证明导出分类，没有实际 Go/M8 HIT 或历史运行背书。

正常入口与申请只交缓存组长，由其合并原 M11/API 只读评审后报置顶1。唯一源作者、唯一执行 actor、唯一签发者及所有确切哈希在 NATIVE-TICKET-REQUEST.json。当前未获授权；不得自行签/消费票或直接运行 Go。没有服务、压测、大库扫描或资格复跑。

签发者需把本申请复制成新票，保留冻结字段，填入 GRANTED、granted_by_thread、ticket_id、nonce、完整600秒有效时段与 request_sha256；只读总登记 delegated-window.json 须为本 run_id/owner/owner_thread，指向本实际 grant 绝对路径与外部完整 SHA，且 ticket_id、签发人匹配。总登记在进场、运行、收尾保持原 GRANTED 字节，直到总协调核实实际归还后变更。它不是普通 peer；普通 GRANTED/ACTIVE 占用仍拒绝。执行器不写总登记。CLAIM/RESULT 固定登记 SHA；改票、改 owner、错路径/SHA/签发人/唯一ID、撤回或任何登记变化均拒绝并进行本线清理。

```powershell
& 'local-input/python.exe' -B 'workspace/l3-lifecycle-goal-20261113-01\development-v13-891-observability-01\qualification_controller.py' inspect
# 下面两条只有实际独占票批准后才执行；不是本次授权。
& 'local-input/python.exe' -B 'workspace/l3-lifecycle-goal-20261113-01\development-v13-891-observability-01\qualification_controller.py' run --grant '<实际票绝对路径>' --grant-sha256 '<外部实际票SHA256>'
# 等上条原始会话真实退出，再运行；同一600秒内完成。
& 'local-input/python.exe' -B 'workspace/l3-lifecycle-goal-20261113-01\development-v13-891-observability-01\qualification_controller.py' finalize --grant-sha256 '<同一外部实际票SHA256>'
```

精确子命令、环境、18个测试顶层名、16个新增必达叶见 PLAN.json。仅一次定向 Go 测试和实际新 gateway 构建，任何失败/skip/缺叶立即停，不扩范围或延长。相关回归的实际叶分母由原始 Go JSON 计算，不借旧门的112等计数。CGO=0、GOMAXPROCS=2、GOTOOLCHAIN=local，网络下载关闭。复用891/04工具链/控制器运行依赖和2197文件本地modcache冻结清单；签票预算内复制到私有目录并逐项核查，当前不重新扫描大库或运行 Go。

总计600秒从正常入口首个 wall/monotonic 时钟开始，含所有校验、哈希、metadata和实际 finalize/归还：前置和私有依赖120秒、定向测试240秒、构建150秒、清理归还90秒。全程双时钟与签票到期共同约束，晚归 FAIL，不重试或扩时。2核；Job总private commit上限3072MiB，采样进程树RSS阈值3072MiB，actor在Job外单列；新增磁盘2048MiB，日志64MiB，另保留共享4096MiB+归还1024MiB。无固定服务端口，仅 Go httptest 短时loopback。保留测试原始JSON、错误、PID+创建身份、进程树/Job状态、源码前后SHA及实际新二进制SHA。

运行完成仍保持本地 HELD，原actor、所有创建根、Job、后代均实际退出后才 finalize；最终 finalizer 退出由总协调外部核实并消费票。登记变化/撤回不能绕过清理，也不能冒充 RELEASED。归还只说明本组件窗口真实排空；不代表完整公开门、race、性能、参数最优或正式验收。

原M11静态反馈已并入：shadow/enforce raw路径由实际模式区分；64hex raw ID也按字段语义强制摘要，真正scope/*_sha256保持；enqueue opaque断言保留captured stage/admission检查。新增路径、ID序列化控制仅编写，Go尚未运行。

M8/M11 公共契约、默认关闭条件、opaque ID与七scope、精确整数、候选集合边界见 INTERFACE-DELTA.json 和源内 docs/interfaces/cache.md、api.md。本作者只改M8及其契约；M11实现保持父版本不变。完整上下文、TTL/version/Reset/cancel、score0.7/margin0.06、缓存读写和8秒停止预算未获放宽。新源不能沿用旧891网关二进制；Go通过也不能直接开展native对照，仍需对应资格/新二进制绑定及新票。

历史161行主表保持 SHA ca58a96263232b2f7e76694ceffde832d188c7ee3ab197f440be79308363ad56：81+80请求、103事实并集/38交集、158 reuse_unproved+3 stage2_admission_rejected，候选诊断0/161。全库校验不能补成逐请求运行证据；本次不改历史、不重扫库。历史4个B臂实际round_robin的纠正另存原准备目录。原Goal中的联合参数搜索、独立ABBA及正式D/G40%/30%仍未完成，默认配置与采纳状态不变。
