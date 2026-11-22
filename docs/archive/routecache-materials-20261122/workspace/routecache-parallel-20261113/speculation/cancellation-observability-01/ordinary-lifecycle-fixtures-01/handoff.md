# ORD-01/02 fixture / runner 静态审包

状态：实现材料已准备，NOT_COMPILED / NOT_RUN / P06未签。仅在本新根写入；不改产品源、891资格流程或旧收据。执行人固定为01a1d356-98b8-7c51-b720-c7a844826d25，缓存组长负责一次联合申请。未取得新票时不得运行runner、Go、gofmt、fixture、服务/native/C32。

## 冻结输入与精确范围

- 产品只从封存 `delivery/source.zip` 31c9684d…和 `SOURCE-MAP.json` fed3d4f5…取892文件；逐entry校验、拒重复/case冲突/unsafe/special/reparse。实际未来stage为892源+2个同包api测试文件=894文件，不写working source。
- 两个overlay文件：`overlay/ordinary_lifecycle_fixture_support_test.go`、`overlay/ordinary_lifecycle_fixture_test.go`。真实接口采用最终源的HANDOFF03 BeforeRead及04 M3 Abort/Notifier能力。12个相关最终ZIP条目已静态验SHA，见SOURCE-HOOK-BINDING.json；未编译。
- BINDING.json、CONFIG.json、fixtures/CASES.json冻结源、工具链、装配及原字节。ORD01原流/expected均142B，role/content/DONE原字节与分隔符逐一留文件。ORD02首Write冻结n=1、err=fixture_ord02_write_failure，实际接受仅hex64（d），wire200和真实access log499分列；正常ORD01两者200。
- 单次Go命令见COMMAND.json：仅api的两个ORD根+oracle负控根，及backend的6个已存在纯fake兼容根。ORD02包含err子调度及额外nil-error短写负控，共3次真实handler/Do；oracle自检不执行SUT。无HTTP listener、真实网络复用或动态HTTP Abort实测。
- nil-error负控在独立wire spy确认部分接受后主动取消并回收，不宣称891/候选已处理nil-error短写。其失败交付与source正常完成、client收到、cache准入均不混同。其他18根项、6项M4训练断言、live/性能/全heap不由本包替代。

## 真实门、资源和数据来源

| 对象/ID | 实际入口与独立证据 | 适用性 |
|---|---|---|
| adapter/attempt | 真实Server.Handler→fake Adapter.Do，计数与endpoint/model/body留账 | 各SUT调度恰好1 Do；不另造reader |
| reader/pump/response | 实际ordinarySSEPump的p、p.reader、p.resp；底层Read即时enter/exit、并发峰值 | reader_pool为正持有终态账户；必须同reader清理，ReadPeak=1 |
| fake transport | Close异步先返回；独立resource owner收到Close请求→真实cleanup HOLD→资源释放→最外层done | StreamCleanupDone getter咨询计数、真实done与held独立；不是API返回/假bool |
| M3 owner | 真Response.CleanupDone，包含drain、body/notifier、timer callback/lifecycle收尾 | 与fake resourceDone及pumpDone均独立；不代表net/http全部后台或远端停止 |
| pump exit | 真BeforePumpExit HOLD；真p.done最外层退出、p.watcherDone | cleanup_joined/exit入口立即独立采样fake资源，遗漏notifier不能被exit门掩盖 |
| reader return | actual reader_return_enter前端快照 | 快照在任何observer锁/日志之前；真实调用早到立即留违例，不替SUT等门 |
| instance concurrency | 真dispatch_registered之后Snapshot.Concurrency=1；OnRequestEnd前/后公开计数1→0 | 逐ID/generation正held、终态减计数1次，非guard替代 |
| guard | 真doneMark入口/返回、同api包guard.done按源时点复制 | 正持有→封账1次，单列不冒充真实并发decrement |
| WorkTicket | 真Work、Outstanding与LiveWorkSnapshot正值→真实FinishWork→Finish后0 | 按同步源因果证明Finish，进度Advance不替代；不跨M4读私有done/反射 |
| lease reservation | 真lease指针、RequiredTokens>0、reserved1/Committed=false→reserved0/Committed=true | transfer_only；开始阶段移交，不伪造流末第二次release；defer Cancel已提交则no-op |
| longInput/poolHeld | InputIsolation/OutputPools明确关闭，source-based N/A | 未覆盖这些pool持有类型，不用N/A混称正覆盖 |
| capacity notification | Queue明确false，publishCapacityRelease直接返回 | N/A未覆盖通知；NewScheduler→NewQueue仅if cfg.Enabled才go q.loop，根本未创建该worker，不拿Close冒充join |
| lookup | 未EnableCache，实际语义/overlap分支不创建worker | N/A_NO_WORKER；不关闭假lookupDone |

正常调度证明两个可达HOLD：cleanup已进入且资源仍held，raw Close return及BG API return已见，仍不能归还；放cleanup后，M3真done但实际pump仍在exit HOLD，仍不能归还。候选真实依赖是cleanup→pump exit，不声称覆盖“pump先退出、cleanup仍未完”的反向次序。

ORD02严格顺序：真pump交首片段→实际writerEntered HOLD→真实BeforeRead(seq2，针对本冻结role完整片段且buffered=0)等待该writer→同pump实际raw Read.enter/blocked→才放writer返回n/err。未进入/未仍持有/未触发真实raw Read均INVALID；不得把Read.enter晚记或wrapper另起reader。

## 非阻塞观察与全失败teardown

Event不取observer/ledger/log锁、不I/O、不等队列；固定128槽，满/捕获异常只置atomic INVALID。所有真实before/after公开账户标量在源入口同步按值采集；四类release和cleanup入口的独立资源快照最先采集，后续consumer不补读变好后的状态。source capture ns与observer处理时间分开。缺/丢记录永远不能PASS。

独立observer worker和stopper均属fixture owned任务。实际request返后，stopper还等真pump、watcher、M3以及fake resource owner完成，才关闭Event队列；consumer排空并完成所有晚注册join observer的登记后退出。joinQuiescent等全部实际任务done后seal，不以一张任务列表长度猜收敛。ORD02在首次heldSnapshot前等consumer已处理pump_started，通知在该包处理结束才发。

成功、断言失败、watchdog统一finally：先装不可跳过的资源cleanup，再best-effort保存原违例；证据I/O失败不跳过解门/abort/join。逐一解除writer/read/cleanup/exit和beforeRead取消条件，非drain body abort与真实request cancel；join request、transport、M3、pump、watcher、observer/stopper/子join观察者，再核正账户有效一次和无持有。Read观察门放开本身不会返回ErrClosedPipe，仍须真实abortCtx结束。不可回收/时限失证只能INVALID，不能后台遗留后报通过；watchdog不证明SLA。

oracle负控复用真实判定器，涵盖Close API返回替代、单屏障、lookup/queueWake替代、各类早归还/重复/并发drain、HOLD未入/未held、短写冒完整；另有真实observer mutex被占时保留旧入口快照、实际Event面对满队列和忙锁仍非阻塞的自检。模型反控明确SUT_execution=false，不能当相反真实HOLD已覆盖。

## runner、资源边界与归还

- Python解释器路径/SHA/3.14.4元数据与Go exe路径/SHA一起冻结；不调用go version。Win32 CREATE_SUSPENDED采用0x4，不依赖不存在的subprocess属性。PLATFORM-STATIC仅核64位、单processor group、允许mask及API exports；没有创建Job/应用限额。
- 新P06票必须绑定两个组长独立审查收据、source ZIP/map、fixture manifest、BINDING、runner/COMMAND/CONFIG及解释器的精确SHA/版本、命令和资源字段。未签请求字段见P06-REQUEST-UNSIGNED.json，state不可执行，时间/票号/lease/out/审查及当前封存hash均待缓存组长在单独新请求填入；不得回写本封存草稿。旧票、重跑或自申均不接受。所有staging、模块缓存、raw和输出只写全新私有out；只读旧私有seed按2282项/31,774,123B签定图复制校验，不触碰旧收据/seed。
- GO/CGO/RC_ORD继承环境清空后白名单配置；GOFLAGS/EXPERIMENT/PRIVATE/NOPROXY/NOSUMDB空，GOVCS=*:off、proxy/sumdb/telemetry off。raw和overlay复制前后验签定SHA，测试只读私有runtime/fixtures，封存ZIP/map与stage/fixture前后复验。
- 两组长同意的admission账：disk8GiB、可用RAM4GiB、copy128MiB、cache1GiB、tmp512MiB、evidence64MiB、return disk1GiB；日志增长guard16MiB。数字是预算/门槛，不是实测峰值/最低硬件。
- 将Python actor和Go Job都设并核回mask3（当前可用最低两个逻辑CPU，非CPUrate），Go Job聚合private commit硬限4GiB+KILL_ON_CLOSE；RSS不是commit，Python不受该Job内存限额。无FS/log OS硬配额。RSS/PrivateUsage与cache/tmp/evidence/log采样guard名义1000ms，含开销/调度及interval overshoot；超限终止自有Job并FAIL。Parent PID/creation、CPU100ns、RSS/commit及监控开销单列，不冒称strict whole-tree/whole-host瞬时RSS峰值。
- Go前预检及已Assign但未Resume时各自重新枚举竞争Go/service进程；非ERROR_NO_MORE_FILES终止的枚举不能算完整。Go先suspended创建、Assign入有硬限的Job后才Resume；Create成功到Assign间任何异常，均按独立root HANDLE terminate+wait证明退出，空Job不能代替root退出。query/kill异常也经嵌套finally关闭process/thread/job全部句柄，未知不记0。
- 300s为从runner启动、预检/所有复制/编译/测试/清理到return的总窗，monotonic elapsed与wall expiry独立约束；test-timeout120s，StopGo预留45s清理/复验。失败不重Go/不延窗。posthash/资源/进程检查后方可报告完成，晚于任一deadline记FAIL/OVERRUN。OS调用统一硬实时上界未证，不能把已过期回收说成按时完成。
- 归还需实际Go root退出、owned Job active=0/PID list空、所有fixture真实actor/账户闭合、原违例保留、freeze不漂移、预算与余量合格；归还再合并核gotmp+temp、cache、evidence/log及主机RAM/disk reserve，短命Go也不能跳过末次guard。只产真实RECEIPT供协调消费，不自授global RELEASED。当前ticket/lease均null，所有这些运行结果仍NOT_RUN。

下一步由路由组fixture静态审查和缓存组runner独立审查收口，再由缓存组长一次联合申请；接续提示词见NEXT-PROMPT.txt。

静态复验：`python tools/check_static.py`，仅AST/词法/哈希/元数据核对，不导入runner或fixture。首次封存前已用`--write-report`写STATIC-VALIDATION.json，78项通过；既有报告不会覆写。该结果不等于Go语法/type检查或编译/运行通过。
