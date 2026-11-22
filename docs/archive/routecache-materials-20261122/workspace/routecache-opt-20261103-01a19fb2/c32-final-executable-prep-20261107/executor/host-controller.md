# 普通单控制入口（仅离线准备）

`host_controller.py`默认只读四份精确文件及SHA，不创建token、pipe、卷、服务或库存。当前包的PREP/NO_GO不能执行。未来正式入口为：

```powershell
<ordinary-python.exe> -B executor/host_controller.py --session <session-template.json> --approved-session-sha256 <sha> --manifest <protected-provision-manifest.json> --approved-manifest-sha256 <sha> --approval <approval.json> --approved-approval-sha256 <sha> --seal <package-seal.json> --approved-seal-sha256 <sha>
```

只有批准及真实前提全部齐备后才可加`--execute --approved-user-decision-sha256 <实际用户回复授权记录SHA>`。四个文件任一漂移、PREP/NO_GO、错phase/nonce、错固定目录均先拒绝；本轮没有执行此参数。默认dry不构造财务提供器；future execute由唯一同步financial_provider执行明确授权的财务追加，host不另造writer、不提权、不运行任意shell命令。缺少实际用户回复记录或out-of-band SHA不匹配时，模板中的bool不能授权收费。

## 接口及人工管理员边界

session采用现有`routecache-admin-coordinator-v1`，max_session_seconds=9635，phase_order固定diag01、D/G/G/D/D/G六个C32、C64 D/G，allow_exact_detach=true。另含`host_plan={path,sha256}`；plan为`routecache-host-plan-v1`，含runtime_admission、control_root和恰9个phase_inputs，单项为：

```json
{"phase_id":"diag01","template":{"path":"...","sha256":"..."},"proof_inputs":{"mode":"DEFERRED_EXACT_PATH","path":"<该phase report>/host-resource/precharge-input.json","sha256":null},"worker_python":{"path":"...python.exe","sha256":"..."}}
```

r2也支持`proof_inputs={"mode":"PROVIDER_SYNCHRONOUS"}`，不带备用路径或旧SHA；发布目标仍唯一从已绑定template的report_root推导。

未来项不要求提前付款或提前出现。NativeBackend.prearm首先同步调用FinancialProvider.ensure_phase(item)；授权的reserve→charge持久化以及精确snapshot/proof原子发布完成后，该调用才返回plain path/SHA。host随后只读该phase精确proof一次（256KiB以内），核返回SHA再进入原准入；不抢读尚未生成的deferred文件、不靠轮询等待外部代理、不预扣九臂。对应snapshot实际bytes/SHA必须与证据根**当前**load-ledger.jsonl完全一致，且唯一真实LOAD_CHARGED_BEFORE_ACTIVATION事件的phase/nonce/605、1300或500秒吻合；转拨2787、保护11853也须真实匹配。自报snapshot不能替代实际账本。snapshot/input仍只位于该phase report，不能复用失败输出。provision230须先由同一provider的独立prepare/complete流程真实paid并closed PASS，host不补造此记录。

FinancialProvider.from_packet(packet,owner=None)用于execute前的纯授权/来源预检；bootstrap取得实际controller后用owner=真实PID/FILETIME/SID重新纯构造，不持锁、不写。每phase真实finalize后同步complete_phase(PASS/FAIL,evidence)，失败费用保留；finally先做唯一end_session，再close_session释放仅未消费reserve并关闭组。provider失败锁存首错，阻断baseline/库存/helper或后续phase；财务关闭错误也使整组FAIL。

finance_complete只从最终phase结果取closing_receipt plain path/SHA、真实核SHA，再交provider；不把native完整summary或逐请求数据重复写进canonical/WAL。启用provider的host结果写finance_provider_managed=true，省略未知的ledger_mutations数量；没有provider的旧fake才保留0。

实际owner绑定后，bootstrap先取得与legacy bench相同的ledger.parent/dispatch.global.lock第0字节互斥，保持至end_session后的financial close；不拿每笔transaction writer.lock冒充运行期互斥。bootstrap源校验失败或人工admin超时也调用financial close，未ensure时只释放锁、不写收费；若清理又失败，保留原首错及独立secondary记录。

host复用admit.validate_financial_inputs：proof.transfer_event_ledger_line_sha256须指实际账本唯一PROTECTED_BUDGET_TRANSFER行（不含换行）；该行含同nonce、transfer2787、from_bucket protected、protected14640→11853、unreserved5848→8635、ceiling86400，且在当前phase真实charge之前。同nonce重复转拨或任意phase重复收费均拒；保留旧scalar但没有真实转拨行也不能激活。

execute首次只读查询真实ordinary PID/GetProcessTimes原始creation FILETIME/SID，拒elevated/restricted源token；原session只有controller的这三个字段可据实替换。actual-session是普通控制文件，明确不是authority文件，保存其SHA后打印`WAIT_MANUAL_SINGLE_ADMIN`。管理员以这个真实SHA手动启动唯一已批准admin_coordinator；host不调用UAC。等待计入同一9635秒组截止。coordinator再以kernel pipe client PID、creation及SID核同一host。host在进程内调用restricted_launcher.launch，不以子进程代发pipe。

## 时间与取样

每phase开始先读真实财务输入，再固定budget_started_unix_ns。共享45秒内首次ordinary负向probe baseline先创建一次，随后的原完整库存single-call45cap与RAM>=14495514624字节/至少30秒采样并行；RAM持续至库存已完成且可准入，最长仍45。baseline retained目录在库存之前形成并在完整scope中。库存/RAM任一失败、未完成或超期均NO_GO，无重试。若同步库存OS调用未返回，保留scanner_inflight=UNKNOWN_NOT_INTERRUPTED；不声称45秒必能打断OS调用。

native8臂的phase_started=budget_started，因此45包含在原startup180内；diag额外45后phase_started=prearm_completed，旧10/200/180/120/40截止不变。diag605、C32每臂1300、C64每臂500、provision230，总9635； proposed累计74547、保护11853，实际账本未由本文件改变。所有时钟、helper首样本、token/probe/物化和模型启动消耗原截止，不能重给启动时间。

phase_start返回两个真实helper PID/FILETIME/header路径。host核same-file header、nonce、phase、manifest、工具链、GUID及几何，在原diag10/native180内等待**既有producer**两个首个完整sample，然后才启动worker；没有新FSCTL或扫描重试。原资源绑定只将两个helper文件放paths；专项另设fullscope_path，避免等首库存又等首HTTP的死锁。

diag唯一host扫描线程等卷内http-meta/q-e0-upsert-0-a01.json的真实完成记录，随后串行执行恰两次原完整库存，每次原scope/排除/物理去重不变、最多45秒、不重试，完整原stock及JSONL位于report/host-resource。worker独立核两份均与实际mutation区间重叠；窗口不够就FAIL，不延长epoch或用停库库存补齐。scanner失败写一次host-abort.json，原worker StopControl锁存首错并清理；其后phase全部NOT_RUN。

## 停止与证据

host保留launcher真实worker退出、Job active count、精确FILETIME及stdio释放证明。coverage从closed中真实work_started_unix_ns起算，不能从含prearm的native预算原点起算；末sample的call_before须覆盖真实最后API、worker退出、stdio释放的最晚时刻。phase_stop继承第一次close的原40秒截止；不因等待、helper停止、卸载、校验或新RPC续期。成功需要两个helper实际0退出、无forced/首错/丢流以及精确卸载；失败只发一次end_session，最多领取既有provision unused40，不重试当前phase。所有backing保留。

业务/内部流全关闭后且detach前，host逐项真实hash核native-final原source_receipts，保存每phase一个witness bundle（每项index保持完整顺序）；不是重新计算历史成绩。native-final原字节复制到controlmetadata。卸载后以同一WindowsBackend.file_identity读取backing的完整FileID/EOF/allocation/fixed footer，与detach前完全相等，生成container回执；**此身份不是整个VHD内容哈希**。原内层path/SHA、真实witness、容器回执和实际closing链一同保留。外层source_receipts只放卸载后仍可读的plain path/SHA；reports可以直接校验，不能以自报integrity布尔替代闭合。

普通host只给自己新建/明确owned的control及host-resource设置ACL，通过同一deny-delete句柄修改DACL并读回精确owner/protected ACL；普通SID可写、phase SID只读、OWNER RIGHTS仅ReadControl。先验证目录无reparse，外部当前precharge文件也逐项核同一owner/DACL。真正restricted拒写、实际volume身份、pipe、token、helper stop及卸载仍须未来实机验证，当前没有此类PASS。

接口依据：[Microsoft SetSecurityInfo](https://learn.microsoft.com/en-us/windows/win32/api/aclapi/nf-aclapi-setsecurityinfo)、[GetSecurityInfo](https://learn.microsoft.com/en-us/windows/win32/api/aclapi/nf-aclapi-getsecurityinfo)；源码只请求DACL修改及READ_CONTROL，不借此请求WRITE_OWNER。

## 空间和有限离线证据

每phase stock/proof/binding/launcher均在该phase report固定容器。ordinary外部控制总门修订为3.125MiB=3276800字节，单文件256KiB，64KiB保守allocation取整，整组同一BoundedReceipts不重置；finance368KiB=376832、probe16KiB以及ordinary共3.5MiB，authority journal4MiB+static512KiB保持不变，总计仍为原8MiB子包络，不追加门。正常静态最少文件为8native×5（原native字节、witnessbundle、两container、closing）+diag3+session/bootstrap/baseline/end/result5=48。

新9phase完整fake fixture在3276800门下保留48文件、保守allocated3145728字节，余量131072；见revision-20261107-finance-quota/host-handoff-fixtures-run02/new-quota/sizing.json。r1旧fixture的3653632门及195137 logical字节结果只属历史，原件已保留。这是离线fixture测量，不证明真实session/长测输出可装下。任何实际record/file/group/container容量不足均FAIL并保留，不裁剪证据。

fresh prearm remaining_growth固定184549376字节（完整audit112+finish64保守余量）。fresh库存已含本轮prep仍再全额预留会更严；旧规划缺口1118221233字节不是未来实际准入必然足额的保证。真实空间、业务输出需求、OS/API退出时延与性能全部未验证。

新增离线记录：host-controller-run01.log 8/8；host-assembly-run01.log 3/3；host-coverage-run01.log 1/1；host-financial-prearm-run01.log 4/4；host-deferred-financial-run01.log 6/6（其中两个prearm与财务组因相关输入协议变化定向回归）。旧13/5/1/4及已验收生产源构建、历史benchmark未重跑。本轮服务、HTTP、volume/token/pipe API、真实库存、账本写入均0。

最终新增host-module-deps-run01.log 1/1（真正加载固定volume源码但任何WinDLL调用即失败，修复两个跨目录依赖）；host-finance-shared-run01.log 7/7（新增共享转拨证明1项及受影响财务/deferred/prearm6项定向回归）。合并覆盖18个不同host用例，不把各日志重复执行项相加冒充独立重复证据。

本轮修订旧源码/文档/回执保存在revision-20261107-finance-quota/prior。新host-handoff-run02.log仅6项交接/生命周期/新quota，host-decision-run01.log仅1项默认dry/out-of-band/source绑定；使用接口fixture和真实临时ledger/snapshot共享admit校验，实际provider writer测试由其独立证据承担。首轮host-handoff-run01.log因直接导入旧TestCase意外多执行3项旧离线装配用例，源码和日志均保留；已改module namespace并显式选择新class，未冒充新增独立稳定性证据。本轮没有写真实ledger，也未启动服务/卷/token/pipe API或真实库存。

最后新增host-actual-provider-run01.log仅2/2：使用真正FinancialProvider temporary ctor及其provision helper，先临时230并closedPASS，再经NativeBackend.prearm实际reserve/charge605、原子发布并由共享admit核临时canonical；模拟FAIL后complete/close，临时charged保留65747且没有未来臂收费，兼容dispatch锁在close后释放。另验证bootstrap失败仍关锁并保留first error。库存/RAM/ACL和业务API仍为fake，整个测试不触碰真实账本；这些结果证明财务文件交接，不是正式运行或性能验收。

补充host-full-nine-run01.log仅新2/2：真正temporary provider贯穿HostController完整九阶段，逐阶段NativeBackend.prearm同步ensure及canonical admit、九次complete、一次final close；临时最终charged74547/protected11853/unreserved0/C64 reserved0/active reserve0，10次收费含provision，单次转拨，finance376832门内。服务/卷/库存/RAM均为fake，无性能发压。另验证closing真实SHA变更在provider调用前拒绝，finance事件仅含plain ref，原大summary标记不出现在canonical。该修订之前的host/source/receipt保存在prior-host-full-nine；不把它并入先前测试数冒充稳定性重复。
